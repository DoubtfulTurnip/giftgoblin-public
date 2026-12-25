"""Local archive tests and an opt-in real PostgreSQL disposable fixture drill."""
import io
import os
import tarfile
import tempfile
import unittest
import uuid
from contextlib import closing
from hashlib import sha256
from datetime import datetime, timedelta, timezone
from pathlib import Path
from unittest.mock import patch

from app.core import backup_store as store, database_recovery as recovery


class ArchiveTests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name)
        self.enterContext(patch.object(store, "ROOT", self.root))
        self.schema = ({"users": [("id", "integer")]}, ["users_id_seq"])
        self.enterContext(patch.object(recovery, "catalogue", return_value=self.schema))
        self.sql = (recovery.HEADER + recovery.signature(self.schema) +
                    b"\n-- PostgreSQL database dump\nCOPY public.users (id) FROM stdin;\n7\n\\.\n"
                    b"SELECT pg_catalog.setval('public.users_id_seq', 7, true);\n"
                    b"-- PostgreSQL database dump complete\n")

    def pack(self, members=None):
        path = self.root / "upload"
        with tarfile.open(path, "w:gz") as archive:
            for name, payload in members or [("giftgoblin_db_v1.sql", self.sql)]:
                member = tarfile.TarInfo(name)
                member.size = len(payload)
                archive.addfile(member, io.BytesIO(payload))
        return path

    def test_upload_is_separate_and_duplicate_is_rejected(self):
        with patch.object(recovery, "stage", side_effect=AssertionError):
            store.import_archive(self.pack(), "example.tar.gz")
            self.assertEqual(store.inventory(store.state())[0]["origin"], "uploaded")
            with self.assertRaises(store.BackupError):
                store.import_archive(self.pack(), "example.tar.gz")

    def test_invalid_uploads_remain_unlisted(self):
        for members in [
            [("../other.sql", self.sql)], [("giftgoblin_db_v1.sql", self.sql), ("extra", b"")],
            [("giftgoblin_db_v1.sql", self.sql.replace(b"COPY public.users", b"COPY public.secrets"))],
            [("giftgoblin_db_v1.sql", self.sql + b"DELETE FROM users;\n")],
            [("giftgoblin_db_v1.sql", self.sql.replace(b"\\.\n", b""))],
        ]:
            with self.subTest(name=members[0][0]), self.assertRaises((store.BackupError, recovery.IncompatibleBackup)):
                store.import_archive(self.pack(members), "bad.tar.gz")
        path = self.pack()
        path.write_bytes(path.read_bytes()[:-4])
        with self.assertRaises(store.BackupError):
            store.import_archive(path, "bad.tar.gz")
        with patch.object(store, "MAX_ARCHIVE", 2), self.assertRaises(store.BackupError):
            store.import_archive(self.pack(), "bad.tar.gz")
        with patch.object(store, "MAX_EXPANDED", 64), self.assertRaises(store.BackupError):
            store.import_archive(self.pack(), "bad.tar.gz")
        self.assertEqual(store.inventory(store.state()), [])

    def test_concurrent_inventory_readers_exclude_writers(self):
        with store.locked(shared=True), store.locked(shared=True):
            self.assertEqual(store.inventory(store.state()), [])
            with self.assertRaises(store.BackupError):
                with store.locked():
                    self.fail("A writer obtained the lock while readers held it")
        with store.locked(), self.assertRaises(store.BackupError):
            with store.locked(shared=True):
                self.fail("A reader obtained the lock while a writer held it")

    def test_scheduled_backup_prunes_to_the_newest_ten(self):
        fixed = datetime(2026, 7, 1, tzinfo=timezone.utc)
        data = store.state()
        for i in range(12):
            name = f"point-{i:02}.tar.gz"
            (self.root / name).write_bytes(b"fixture")
            data["archives"][name] = dict(origin="scheduled", pinned=i == 11, verified_at=None,
                                          created_at=(fixed - timedelta(days=1 + i)).isoformat())
        (self.root / "manual.tar.gz").write_bytes(b"fixture")
        data["archives"]["manual.tar.gz"] = dict(origin="manual", pinned=False, verified_at=None,
                                                 created_at=(fixed - timedelta(days=90)).isoformat())
        (self.root / "legacy.tar.gz").touch()
        (self.root / "uploaded.tar.gz").touch()
        data["archives"]["uploaded.tar.gz"] = dict(origin="uploaded")
        store.save(data)
        with patch.object(recovery, "dump", side_effect=RuntimeError), self.assertRaises(RuntimeError):
            store.create("scheduled")
        self.assertTrue((self.root / "point-10.tar.gz").exists())
        with patch.object(recovery, "dump", side_effect=lambda path: path.write_bytes(self.sql)):
            store.create("manual")
            self.assertTrue((self.root / "point-10.tar.gz").exists())
            store.create("scheduled")
        left = {p.name for p in self.root.glob("*.tar.gz")}
        self.assertFalse({"point-09.tar.gz", "point-10.tar.gz"} & left)
        self.assertTrue({f"point-{i:02}.tar.gz" for i in range(9)} <= left)
        self.assertTrue({"point-11.tar.gz", "manual.tar.gz", "legacy.tar.gz", "uploaded.tar.gz"} <= left)
        self.assertEqual(store.state()["last_cleanup"]["count"], 2)


@unittest.skipUnless(os.getenv("GIFTGOBLIN_DRILL_DSN"),
                     "set GIFTGOBLIN_DRILL_DSN to a disposable PostgreSQL server")
class PostgresDrill(unittest.TestCase):
    def test_round_trip_and_failed_restore_preserves_source(self):
        import psycopg2
        from psycopg2 import sql
        from psycopg2.extensions import make_dsn

        base = os.environ["GIFTGOBLIN_DRILL_DSN"]
        source = "giftgoblin_fixture_" + uuid.uuid4().hex
        targets = [source]
        with closing(psycopg2.connect(base)) as maintenance, maintenance.cursor() as cur:
            maintenance.autocommit = True
            cur.execute(sql.SQL("CREATE DATABASE {} TEMPLATE template0").format(sql.Identifier(source)))
            try:
                with patch.dict(os.environ, DATABASE_URL=make_dsn(base, dbname=source)), tempfile.TemporaryDirectory() as tmp:
                    personal_hash = sha256(b"fixture-existing-santa-link").hexdigest()
                    with closing(recovery.connect()) as conn, conn, conn.cursor() as seed:
                        seed.execute("""
                            CREATE TABLE users (id serial PRIMARY KEY, role text);
                            CREATE TABLE groups (id serial PRIMARY KEY, name text);
                            CREATE TABLE group_members (user_id int REFERENCES users, group_id int REFERENCES groups);
                            CREATE TABLE wishlists (id serial PRIMARY KEY, owner_id int REFERENCES users, name text);
                            CREATE TABLE items (id serial PRIMARY KEY, wishlist_id int REFERENCES wishlists, title text);
                            CREATE TABLE item_reservations (item_id int REFERENCES items, user_id int REFERENCES users);
                            CREATE TABLE secret_santa_events (
                                id serial PRIMARY KEY, group_id int REFERENCES groups,
                                status text NOT NULL, join_token text UNIQUE
                            );
                            CREATE TABLE secret_santa_participants (
                                id serial PRIMARY KEY, event_id int REFERENCES secret_santa_events,
                                user_id int REFERENCES users, token_hash text UNIQUE,
                                display_name text NOT NULL
                            );
                            CREATE TABLE secret_santa_assignments (
                                id serial PRIMARY KEY, event_id int REFERENCES secret_santa_events,
                                giver_participant_id int REFERENCES secret_santa_participants,
                                receiver_participant_id int REFERENCES secret_santa_participants,
                                purchased boolean NOT NULL,
                                UNIQUE (event_id, giver_participant_id)
                            );
                            INSERT INTO users(role) VALUES ('admin'),('member');
                            INSERT INTO groups(name) VALUES ('Family');
                            INSERT INTO group_members VALUES (2,1);
                            INSERT INTO wishlists(owner_id,name) VALUES (1,'Birthday');
                            INSERT INTO items(wishlist_id,title) VALUES (1,'Book');
                            INSERT INTO item_reservations VALUES (1,2);
                            INSERT INTO secret_santa_events(group_id, status, join_token)
                                VALUES (1, 'drawn', 'fixture-join-link');
                            INSERT INTO secret_santa_participants(event_id, user_id, token_hash, display_name)
                                VALUES (1, NULL, %s, 'Guest'), (1, 2, NULL, 'Member');
                            INSERT INTO secret_santa_assignments(
                                event_id, giver_participant_id, receiver_participant_id, purchased
                            ) VALUES (1, 1, 2, true), (1, 2, 1, false);
                        """, (personal_hash,))
                    root = Path(tmp)
                    instance_a = root / "a"
                    instance_b = root / "b"
                    with patch.object(store, "ROOT", instance_a):
                        name = store.create("manual")
                    with patch.object(store, "ROOT", instance_b):
                        instance_b.mkdir()
                        upload = root / "upload"
                        upload.write_bytes((instance_a / name).read_bytes())
                        store.import_archive(upload, name)
                        with closing(recovery.connect()) as conn, conn, conn.cursor() as seed:
                            seed.execute("UPDATE wishlists SET name='Still active'")
                        result = store.restore(name)
                        targets.append(result["database"])
                        print(f"PostgreSQL recovery drill: {result['duration_seconds']} seconds")
                        with closing(recovery.connect(targets[-1])) as conn, conn.cursor() as verify:
                            verify.execute("""SELECT u.role,g.name,w.name,i.title FROM item_reservations r
                                              JOIN users u ON u.id=r.user_id JOIN group_members m ON m.user_id=u.id
                                              JOIN groups g ON g.id=m.group_id JOIN items i ON i.id=r.item_id
                                              JOIN wishlists w ON w.id=i.wishlist_id""")
                            self.assertEqual(verify.fetchall(), [("member", "Family", "Birthday", "Book")])
                            verify.execute("""
                                SELECT event.status, event.join_token, receiver.display_name, assignment.purchased
                                FROM secret_santa_participants giver
                                JOIN secret_santa_assignments assignment ON assignment.giver_participant_id = giver.id
                                JOIN secret_santa_events event ON event.id = assignment.event_id
                                JOIN secret_santa_participants receiver ON receiver.id = assignment.receiver_participant_id
                                WHERE giver.token_hash = %s AND giver.event_id = event.id
                            """, (personal_hash,))
                            self.assertEqual(verify.fetchall(), [("drawn", "fixture-join-link", "Member", True)])
                            verify.execute("""
                                SELECT giver_participant_id, receiver_participant_id, purchased
                                FROM secret_santa_assignments ORDER BY giver_participant_id
                            """)
                            self.assertEqual(verify.fetchall(), [(1, 2, True), (2, 1, False)])
                        sql_path = store.unpack(instance_b / name, root)
                        # Break a foreign key while preserving valid COPY syntax.
                        dump = sql_path.read_bytes()
                        marker = b"COPY public.item_reservations (item_id, user_id) FROM stdin;\n1\t2\n"
                        self.assertIn(marker, dump)
                        sql_path.write_bytes(dump.replace(marker, marker.replace(b"1\t2", b"99999\t2")))
                        with self.assertRaises(RuntimeError):
                            recovery.stage(sql_path, root, keep=True)
                        with closing(recovery.connect()) as conn, conn.cursor() as verify:
                            verify.execute("SELECT name FROM wishlists")
                            self.assertEqual(verify.fetchone(), ("Still active",))
                            verify.execute("""
                                SELECT giver_participant_id, receiver_participant_id, purchased
                                FROM secret_santa_assignments ORDER BY giver_participant_id
                            """)
                            self.assertEqual(verify.fetchall(), [(1, 2, True), (2, 1, False)])

                        # Seed ten scheduled archives with the real dump path. The next scheduled
                        # backup is the eleventh, so it prunes the oldest one automatically.
                        old = datetime.now(timezone.utc) - timedelta(days=45)
                        with patch.object(store, "now", return_value=old):
                            old_names = [store.create("scheduled") for _ in range(10)]
                        self.assertTrue(all((instance_b / n).is_file() for n in old_names))
                        fresh = store.create("scheduled")
                        state = store.state()
                        self.assertEqual(state["last_cleanup"]["count"], 1)
                        self.assertGreater(state["last_cleanup"]["bytes"], 0)
                        self.assertEqual(
                            {n for n in old_names if not (instance_b / n).exists()},
                            {min(old_names)},
                        )
                        self.assertTrue((instance_b / fresh).is_file())
                        self.assertTrue((instance_b / name).is_file())
            finally:
                for target in reversed(targets):
                    cur.execute(sql.SQL("DROP DATABASE {}").format(sql.Identifier(target)))
