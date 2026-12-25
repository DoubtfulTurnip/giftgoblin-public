"""Restore row data into a fresh database using the installed application's schema.

Only local pg_dump output supplies executable DDL. Archive rows use PostgreSQL's
COPY protocol and sequence values are bound parameters. Uploaded SQL is never
passed to psql, including SQL in older GiftGoblin archives.
"""
import hashlib
import json
import os
import re
import subprocess
import tempfile
import time
import uuid
from contextlib import closing
from pathlib import Path


class IncompatibleBackup(ValueError):
    pass


COPY = re.compile(rb"COPY public\.([a-z_][a-z0-9_]*) \(([a-z0-9_, ]+)\) FROM stdin;")
SEQ = re.compile(rb"SELECT pg_catalog\.setval\('public\.([a-z_][a-z0-9_]*)', (-?[0-9]+), (true|false)\);")
HEADER = b"-- GiftGoblin database transfer 1 "
MAX_LINE = 16 * 1024 * 1024
REQUIRED = {"users", "groups", "group_members", "wishlists", "items", "item_reservations"}


def connection_args(database=None):
    from psycopg2.extensions import parse_dsn
    args = parse_dsn(os.environ["DATABASE_URL"].replace("postgresql+psycopg2://", "postgresql://", 1))
    if database:
        args["dbname"] = database
    return args


def connect(database=None):
    import psycopg2
    return psycopg2.connect(**connection_args(database))


def command(program, options, database=None):
    from psycopg2.extensions import make_dsn
    args = connection_args(database)
    env = os.environ.copy()
    password = args.pop("password", None)
    if password is not None:
        env["PGPASSWORD"] = password
    result = subprocess.run([program, "--no-password", "--dbname", make_dsn(**args), *options],
                            stdout=subprocess.DEVNULL, stderr=subprocess.PIPE, env=env, timeout=1800)
    if result.returncode:
        # Avoid logging rows, DSNs or provider secrets echoed by SQL tools.
        raise RuntimeError(f"{program} failed during database recovery (exit {result.returncode}).")


def catalogue():
    with closing(connect()) as conn, conn.cursor() as cur:
        cur.execute("""SELECT c.relname, a.attname, pg_catalog.format_type(a.atttypid, a.atttypmod)
                       FROM pg_class c JOIN pg_namespace n ON c.relnamespace=n.oid
                       JOIN pg_attribute a ON a.attrelid=c.oid
                       WHERE n.nspname='public' AND c.relkind='r' AND a.attnum>0
                         AND NOT a.attisdropped AND a.attgenerated=''
                       ORDER BY c.relname, a.attnum""")
        tables = {}
        for name, column, datatype in cur:
            tables.setdefault(name, []).append((column, datatype))
        cur.execute("SELECT sequencename FROM pg_sequences WHERE schemaname='public' ORDER BY sequencename")
        sequences = [row[0] for row in cur]
    if not REQUIRED.issubset(tables):
        raise RuntimeError("The configured database lacks required GiftGoblin tables.")
    return tables, sequences


def signature(schema):
    return hashlib.sha256(json.dumps(schema, sort_keys=True).encode()).hexdigest().encode()


def dump(path):
    catalogue_hash = signature(catalogue())
    payload = path.with_suffix(".data")
    command("pg_dump", ["--data-only", "--schema=public", "--encoding=UTF8", "--file", str(payload)])
    with path.open("wb") as out, payload.open("rb") as source:
        import shutil
        out.write(HEADER + catalogue_hash + b"\n")
        shutil.copyfileobj(source, out)
    payload.unlink()


def checked_line(stream):
    row = stream.readline(MAX_LINE + 1)
    if len(row) > MAX_LINE:
        raise IncompatibleBackup("A backup row exceeds the 16 MiB limit.")
    return row


def inspect_dump(path, schema, cursor=None):
    from contextlib import nullcontext
    tables, sequences = schema
    counts, seen_sequences = {}, set()
    postgres_header = complete = False
    with path.open("rb") as src:
        first = checked_line(src)
        versioned = first.startswith(HEADER)
        if versioned and first.rstrip() != HEADER + signature(schema):
            raise IncompatibleBackup("The backup schema differs from this GiftGoblin installation.")
        if not versioned:
            src.seek(0)
        while raw := checked_line(src):
            line = raw.rstrip(b"\r\n")
            if line == b"-- PostgreSQL database dump":
                postgres_header = True
            if line == b"-- PostgreSQL database dump complete":
                complete = True
            copy = COPY.fullmatch(line)
            seq = SEQ.fullmatch(line)
            if copy:
                name = copy[1].decode()
                columns = copy[2].decode().split(", ")
                if name in counts or columns != [c for c, _ in tables.get(name, ())]:
                    raise IncompatibleBackup("A backup table or its columns differ from the installed schema.")
                counts[name] = 0
                with (tempfile.TemporaryFile(dir=path.parent) if cursor else nullcontext()) as rows:
                    while True:
                        row = checked_line(src)
                        if row == b"\\.\n" or row == b"\\.\r\n":
                            break
                        if not row or len(row.rstrip(b"\r\n").split(b"\t")) != len(columns):
                            raise IncompatibleBackup("Invalid or incomplete COPY data.")
                        counts[name] += 1
                        if cursor:
                            rows.write(row)
                    if cursor:
                        from psycopg2 import sql
                        rows.seek(0)
                        stmt = sql.SQL("COPY public.{} ({}) FROM STDIN").format(
                            sql.Identifier(name), sql.SQL(", ").join(map(sql.Identifier, columns)))
                        cursor.copy_expert(stmt.as_string(cursor), rows)
            elif seq:
                name = seq[1].decode()
                if name in seen_sequences or name not in sequences:
                    raise IncompatibleBackup("Unexpected sequence in the backup.")
                seen_sequences.add(name)
                if cursor:
                    cursor.execute("SELECT pg_catalog.setval(%s::regclass, %s, %s)",
                                   ("public." + name, int(seq[2]), seq[3] == b"true"))
            elif versioned and line and not line.startswith((b"--", b"SET ", b"\\restrict ",
                        b"\\unrestrict ", b"SELECT pg_catalog.set_config(")):
                raise IncompatibleBackup("Unsupported statement in the database transfer.")
    if not postgres_header or not complete or set(counts) != set(tables) or seen_sequences != set(sequences):
        raise IncompatibleBackup("Incomplete database dump or incompatible GiftGoblin schema.")
    return counts


def stage(source, work, keep):
    from psycopg2 import sql
    started = time.monotonic()
    schema = catalogue()
    inspect_dump(source, schema)
    target = "giftgoblin_recovery_" + uuid.uuid4().hex
    with closing(connect()) as creator, creator.cursor() as control:
        creator.autocommit = True
        control.execute(sql.SQL("CREATE DATABASE {} TEMPLATE template0").format(sql.Identifier(target)))
        validated = False
        try:
            for section in ("pre-data", "post-data"):
                script = Path(work) / f"{section}.sql"
                command("pg_dump", ["--schema=public", "--schema-only", "--no-owner", "--no-acl",
                                    *(["--clean", "--if-exists"] if section == "pre-data" else []),
                                    f"--section={section}", "--file", str(script)])
                command("psql", ["-X", "--set=ON_ERROR_STOP=1", "--single-transaction", "-f", str(script)], target)
                if section == "pre-data":
                    with closing(connect(target)) as conn, conn, conn.cursor() as cur:
                        conn.set_client_encoding("UTF8")
                        counts = inspect_dump(source, schema, cur)
            with closing(connect(target)) as conn, conn.cursor() as cur:
                for name, count in counts.items():
                    cur.execute(sql.SQL("SELECT count(*) FROM public.{}").format(sql.Identifier(name)))
                    if cur.fetchone()[0] != count:
                        raise IncompatibleBackup(f"Restored row count differs for {name}.")
                cur.execute("""SELECT w.id, w.name, u.id, i.title FROM public.wishlists w
                               JOIN public.users u ON u.id=w.owner_id
                               LEFT JOIN public.items i ON i.wishlist_id=w.id LIMIT 1""")
                cur.fetchone()
            validated = True
        finally:
            if not validated or not keep:
                control.execute(sql.SQL("DROP DATABASE {}").format(sql.Identifier(target)))
    return target, counts, round(time.monotonic() - started, 3)
