"""One-use local seeding for a new, empty, private archive. Never import the historical research tree."""

import hashlib
import io
import json
from pathlib import Path
import sqlite3
from contextlib import closing

import modal
from sportsml import credentials, paper, lineup_paper


def main():
    from hosted import VOLUME, NAMES, SECRET

    volume = modal.Volume.from_name(VOLUME)
    if volume.listdir("/"):
        raise RuntimeError("Refusing to seed a nonempty archive")
    keys = {
        env: credentials.file_key(src)
        for src, env in zip(
            ("odds", "baseball", "fastball", "sportsapi"), NAMES, strict=True
        )
    }
    paper.checked()
    lineup_paper.checked()
    root = Path("data")
    files = [root / "capture.sqlite3"]
    for name in (
        "paper/P02",
        "paper/P03",
        "paper-maintenance",
        "kalshi",
        "polymarket",
        "exchanges",
        "lineupfeed",
        "playerfeed",
    ):
        files.extend(
            p
            for p in (root / name).rglob("*")
            if p.is_file() and not p.name.startswith(".")
        )
    hashes = {}
    for p in files:
        if (
            p.is_symlink()
            or not p.resolve().is_relative_to(root.resolve())
            or p.name.endswith(("-shm", "-wal", "-journal", ".tmp"))
        ):
            raise RuntimeError("Unsafe seed file or busy database")
        if p.suffix == ".sqlite3":
            with closing(
                sqlite3.connect(p.resolve().as_uri() + "?mode=ro", uri=True)
            ) as db:
                if db.execute("pragma quick_check").fetchone() != ("ok",):
                    raise RuntimeError("Unhealthy source database")
        data = p.read_bytes()
        if any(key.encode() in data for key in keys.values()):
            raise ValueError("Secret in plaintext data")
        hashes[str(p.relative_to(root))] = hashlib.sha256(data).hexdigest()
    manifest = json.dumps(hashes, sort_keys=True).encode()
    with volume.batch_upload() as upload:
        for p in files:
            upload.put_file(p, "/" + str(p.relative_to(root)))
        upload.put_file(io.BytesIO(manifest), "/seed.json")
    for name, expected in hashes.items():
        if hashlib.sha256((root / name).read_bytes()).hexdigest() != expected:
            raise RuntimeError("Seed changed during migration")
    print(
        "Uploaded",
        len(hashes),
        "collector files. Manifest SHA-256",
        hashlib.sha256(manifest).hexdigest(),
    )
    modal.Secret.objects.create(SECRET, keys)
    print("Four credentials stored in private Modal Secrets")


if __name__ == "__main__":
    main()
