import os
from datetime import datetime, timezone

from app.core import backup_store


def _archive(root, data, name, origin, day, pinned=False):
    path = root / name
    path.write_bytes(b"x")
    stamp = 1_700_000_000 + day * 86400
    os.utime(path, (stamp, stamp))
    data["archives"][name] = dict(origin=origin, verified_at=None, pinned=pinned,
                                  created_at=datetime.fromtimestamp(stamp, timezone.utc).isoformat())


def test_scheduled_backups_keep_only_the_newest_ten(tmp_path, monkeypatch):
    monkeypatch.setattr(backup_store, "ROOT", tmp_path)
    data = {"archives": {}, "last_cleanup": None}
    for day in range(12):
        _archive(tmp_path, data, f"s{day:02d}.tar.gz", "scheduled", day, pinned=day == 0)
    _archive(tmp_path, data, "manual.tar.gz", "manual", 0)
    _archive(tmp_path, data, "uploaded.tar.gz", "uploaded", 0)

    backup_store.cleanup(data)

    left = {p.name for p in tmp_path.glob("*.tar.gz")}
    assert "s01.tar.gz" not in left
    assert {"s00.tar.gz", "manual.tar.gz", "uploaded.tar.gz"} <= left
    assert len([n for n in left if n.startswith("s")]) == 11
    assert data["last_cleanup"]["count"] == 1


def test_ten_or_fewer_scheduled_backups_are_all_kept(tmp_path, monkeypatch):
    monkeypatch.setattr(backup_store, "ROOT", tmp_path)
    data = {"archives": {}, "last_cleanup": None}
    for day in range(10):
        _archive(tmp_path, data, f"s{day:02d}.tar.gz", "scheduled", day)

    backup_store.cleanup(data)

    assert len(list(tmp_path.glob("*.tar.gz"))) == 10
