"""Make a private, verified daily collector backup. Never write to the live database."""
import argparse
from contextlib import closing
import fcntl
import hashlib
import json
import marshal
import os
from pathlib import Path
import re
import sqlite3
from tempfile import TemporaryDirectory
import time

from . import capture, health
from .fetch import checksum

ROOT = Path(__file__).resolve().parents[1] / "data"
NAME = re.compile(r"capture-(\d{4}-\d{2}-\d{2})-([0-9a-f]{64})\.sqlite3")
KEEP = 7


def logical_digest(db):
    """Hash schema and typed rows in snapshot order, independent of SQLite file headers."""
    # Version 2 frames SQLite's primitive values without object references. Hashing
    # bytes directly avoids expanding large BLOBs into hex SQL or truncating NUL text.
    # This comparison is local to one copy. Only file SHA-256 is persisted.
    h = hashlib.sha256()
    schema = list(db.execute("""
        SELECT type,name,tbl_name,sql FROM main.sqlite_schema ORDER BY type,name
    """))
    h.update(marshal.dumps(schema, 2))
    for kind, name, _, _sql in schema:
        if kind == "table":
            table = name.replace('"', '""')
            # NOT INDEXED keeps a consistent table scan including WITHOUT ROWID tables.
            h.update(b"T")
            for row in db.execute(f'SELECT * FROM main."{table}" NOT INDEXED'):
                h.update(marshal.dumps(row, 2))
    return h.hexdigest()


def copy_database(source, destination):
    deadline = time.monotonic() + 120
    def progress(status, remaining, total):
        if time.monotonic() > deadline:
            raise TimeoutError("SQLite backup deadline")

    destination.touch(mode=0o600, exist_ok=False)
    with closing(sqlite3.connect(source.resolve().as_uri()+"?mode=ro", uri=True)) as src, \
            closing(sqlite3.connect(destination)) as dst:
        src.execute("PRAGMA query_only=ON")
        src.execute("BEGIN")
        src.backup(dst, pages=512, progress=progress)
        if logical_digest(src) != logical_digest(dst):
            raise ValueError("copy_mismatch")


def verified_copy(path, folder, day, now):
    managed = []
    for item in sorted(folder.iterdir()):
        match = NAME.fullmatch(item.name)
        if not match:
            continue
        if item.is_symlink() or not item.is_file() or item.samefile(path):
            raise ValueError("unsafe_archive")
        if match[1] > day or checksum(item) != match[2]:
            raise ValueError("archive_date_or_digest_mismatch")
        managed.append(item)

    with TemporaryDirectory(dir=folder) as tmp:
        today = [a for a in managed if a.name.startswith(f"capture-{day}-")]
        if len(today) > 1:
            raise ValueError("duplicate_daily_archives")
        if today:
            archive = image = today[0]
            if not health.report(path, now)["integrity_ok"]:
                raise ValueError("live_integrity_failed")
        else:
            image = Path(tmp) / "staged.sqlite3"
            copy_database(path, image)
            archive = folder / f"capture-{day}-{checksum(image)}.sqlite3"

        restored = Path(tmp) / "restored.sqlite3"
        copy_database(image, restored)
        check = health.report(restored, now)
        if not check["integrity_ok"]:
            raise ValueError("restored_integrity_failed")
        if not today:
            with image.open("rb") as fp:
                os.fsync(fp.fileno())
            os.link(image, archive)  # Publish atomically, refusing an existing name.
            managed.append(archive)

    # Only recognized archives with verified hashes reach retention cleanup.
    for old in managed[:-KEEP]:
        old.unlink()
    return dict(state="existing" if today else "created", archive=str(archive),
                sha256=NAME.fullmatch(archive.name)[2], bytes=archive.stat().st_size,
                restored=True, retained=min(KEEP, len(managed)), health=check["state"],
                verified_mlb_payloads=check["verified_payloads"])


def backup(path=capture.DB, *, drill=False, late=False):
    """First successful snapshot per Eastern date. Drills have independent retention."""
    path = Path(path)
    if not path.is_file():
        return dict(state="error", restored=False, reason="missing_source")
    folder = ROOT / ("restore-drills" if drill else "late-backups" if late else "backups")
    now = capture.now()
    try:
        folder.mkdir(mode=0o700, exist_ok=True)
        if folder.is_symlink() or folder.stat().st_uid != os.getuid() or folder.stat().st_mode & 0o077:
            raise ValueError("unsafe_directory")
        with (folder / ".lock").open("ab") as lock:
            fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
            return verified_copy(path, folder, now.astimezone(capture.EAST).date().isoformat(), now)
    except (OSError, sqlite3.Error, ValueError) as exc:
        return dict(state="error", restored=False, reason=str(exc) if type(exc) is ValueError else type(exc).__name__)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--drill", action="store_true", help="Use independent drill retention")
    outcome = backup(drill=parser.parse_args().drill)
    print(json.dumps(outcome, indent=2))
    raise SystemExit(2 if outcome["state"] == "error" else 0)
