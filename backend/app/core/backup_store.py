"""Archive inventory, publication and retention. API and worker share this directory."""
import fcntl
import gzip
import json
import os
import re
import shutil
import tarfile
import tempfile
import uuid
import zlib
from contextlib import contextmanager
from datetime import datetime, timezone
from pathlib import Path

from app.core import database_recovery as recovery

ROOT = Path("/app/backups")
MAX_ARCHIVE = 256 * 1024 * 1024
MAX_EXPANDED = 1024 * 1024 * 1024
CHUNK = 1024 * 1024
KEEP_COUNT = 10


class BackupError(Exception):
    def __init__(self, message, status=422):
        super().__init__(message)
        self.status = status


def now():
    return datetime.now(timezone.utc)


@contextmanager
def locked(*, shared=False):
    ROOT.mkdir(parents=True, exist_ok=True)
    with (ROOT / ".lock").open("a+b") as handle:
        try:
            mode = fcntl.LOCK_SH if shared else fcntl.LOCK_EX
            fcntl.flock(handle, mode | fcntl.LOCK_NB)
        except BlockingIOError:
            raise BackupError("Another backup operation is running. Try again shortly.", 409)
        yield


def state():
    path = ROOT / ".inventory.json"
    if not path.exists():
        return {"archives": {}, "last_cleanup": None}
    return json.loads(path.read_text())


def save(data):
    with tempfile.NamedTemporaryFile(dir=ROOT, mode="w", delete=False) as out:
        try:
            json.dump(data, out)
            out.flush()
            os.fsync(out.fileno())
            os.replace(out.name, ROOT / ".inventory.json")
        finally:
            Path(out.name).unlink(missing_ok=True)


def archive_path(name, existing=True):
    if not re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9._-]{0,180}\.tar\.gz", name):
        raise BackupError("Choose a .tar.gz backup with a simple filename.", 400)
    path = ROOT / name
    if path.is_symlink():
        raise BackupError("Invalid archive path.")
    if existing and not path.is_file():
        raise BackupError("Backup file not found.", 404)
    return path


def inventory(data):
    rows = []
    for path in ROOT.glob("*.tar.gz"):
        if path.is_symlink() or not path.is_file() or path.name.startswith("."):
            continue
        stat = path.stat()
        metadata = data["archives"].get(path.name, {})
        rows.append(dict(filename=path.name, size=stat.st_size,
                         created_at=datetime.fromtimestamp(stat.st_mtime, timezone.utc).isoformat(),
                         origin="unknown", pinned=False, verified_at=None) | metadata)
    return sorted(rows, key=lambda r: (r["created_at"], r["filename"]), reverse=True)


def expired(data):
    """Scheduled archives beyond the newest KEEP_COUNT. Manual, uploaded, unknown and pinned ones stay."""
    scheduled = [r for r in inventory(data) if r["origin"] == "scheduled"]
    return [r for r in scheduled[KEEP_COUNT:] if not r["pinned"]]


def cleanup(data):
    removed = []
    try:
        for row in expired(data):
            archive_path(row["filename"]).unlink()
            data["archives"].pop(row["filename"], None)
            removed.append(row)
    finally:
        data["last_cleanup"] = dict(at=now().isoformat(), count=len(removed),
                                    bytes=sum(r["size"] for r in removed))
        save(data)


def unpack(path, work):
    """Bound gzip expansion before parsing tar. Never extract a member by its name."""
    if path.stat().st_size > MAX_ARCHIVE:
        raise BackupError("Archive exceeds the 256 MiB limit.", 413)
    sql = work / "source.sql"
    try:
        with gzip.open(path, "rb") as src, tempfile.TemporaryFile(dir=work) as raw:
            size = 0
            while block := src.read(CHUNK):
                size += len(block)
                if size > MAX_EXPANDED:
                    raise BackupError("Expanded archive exceeds 1 GiB.", 413)
                raw.write(block)
            raw.seek(0)
            # A single ordinary USTAR member. Older Python tarballs also use a
            # small POSIX metadata record for fractional modification times.
            header = raw.read(512)
            if len(header) != 512:
                raise BackupError("Incomplete backup archive.")
            if header[156:157] == b"x":
                length = int(header[124:136].strip(b"\0 "), 8)
                if length > 4096:
                    raise BackupError("Archive metadata is too large.")
                raw.seek(((length + 511) // 512) * 512, 1)
                header = raw.read(512)
            if header[156:157] not in (b"0", b"\0"):
                raise BackupError("Expected one ordinary SQL dump.")
            raw.seek(0)
            with tarfile.open(fileobj=raw, mode="r:") as tar:
                member = tar.next()
                if not member or not member.isreg() or member.sparse or not re.fullmatch(
                        r"(giftgoblin_db_v1|giftgoblin_backup_\d{8}_\d{6})\.sql", member.name):
                    raise BackupError("Expected a supported GiftGoblin database dump.")
                with tar.extractfile(member) as src, sql.open("wb") as out:
                    shutil.copyfileobj(src, out, CHUNK)
                end = member.offset_data + ((member.size + 511) // 512) * 512
                raw.seek(end)
                tail = raw.read(1025)
                if len(tail) < 1024 or any(tail) or any(any(b) for b in iter(lambda: raw.read(CHUNK), b"")):
                    raise BackupError("Unexpected or incomplete archive contents.")
    except (gzip.BadGzipFile, EOFError, tarfile.TarError, ValueError, zlib.error) as exc:
        raise BackupError("Invalid or damaged database backup.") from exc
    return sql


def publish(staged, name, origin, data):
    dest = archive_path(name, existing=False)
    if dest.exists():
        raise BackupError("An archive with this filename already exists.", 409)
    data["archives"].pop(name, None)
    save(data)  # A crash after publication leaves an unknown, protected archive.
    os.chmod(staged, 0o600)
    os.replace(staged, dest)
    data["archives"][name] = dict(origin=origin, created_at=now().isoformat(),
                                 verified_at=None, pinned=False)
    save(data)


def import_archive(staged, name):
    with locked(), tempfile.TemporaryDirectory(dir=ROOT) as tmp:
        dest = archive_path(name, existing=False)
        if dest.exists():
            raise BackupError("An archive with this filename already exists.", 409)
        sql = unpack(staged, Path(tmp))
        recovery.inspect_dump(sql, recovery.catalogue())
        publish(staged, name, "uploaded", state())
        return {"filename": name, "message": "Imported database backup."}


def create(origin):
    with locked(), tempfile.TemporaryDirectory(dir=ROOT) as tmp:
        work = Path(tmp)
        data = state()
        sql = work / "database.sql"
        recovery.dump(sql)
        recovery.inspect_dump(sql, recovery.catalogue())
        archive = work / "completed.tar.gz"
        with tarfile.open(archive, "w:gz", format=tarfile.USTAR_FORMAT) as tar:
            tar.add(sql, arcname="giftgoblin_db_v1.sql")
        name = f"giftgoblin_{now():%Y%m%d_%H%M%S}_{uuid.uuid4().hex[:10]}.tar.gz"
        # Reopen the finished archive before making it visible.
        unpack(archive, work)
        publish(archive, name, origin, data)
        if origin == "scheduled":
            cleanup(data)
        return name


def restore(name):
    with locked(), tempfile.TemporaryDirectory(dir=ROOT) as tmp:
        data = state()
        work = Path(tmp)
        target, counts, duration = recovery.stage(unpack(archive_path(name), work), work, keep=True)
        stamp = now().isoformat()
        data["archives"].setdefault(name, {})["verified_at"] = stamp
        data["drill_at"] = stamp
        save(data)
        return dict(database=target, counts=counts, duration_seconds=duration,
                    message=f"Verified recovery database {target}. To activate it, stop the API, worker and scheduler, "
                            "set their DATABASE_URL to this database, then restart and check sign-in and a wishlist. "
                            "Keep the previous database URL for rollback.")


def protect(name, pinned):
    with locked():
        archive_path(name)
        data = state()
        data["archives"].setdefault(name, {})["pinned"] = pinned
        save(data)


def delete(name):
    with locked():
        path = archive_path(name)
        data = state()
        path.unlink()
        data["archives"].pop(name, None)
        save(data)
