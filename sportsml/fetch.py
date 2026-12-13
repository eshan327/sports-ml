"""Pin the two historical price archives and verify every local input."""
import argparse
import hashlib
import json
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timezone
from pathlib import Path
from subprocess import run
from tempfile import TemporaryDirectory
from zipfile import ZipFile

RAW = Path("data/raw")
PIN = Path("research/price-inputs.json")
REV = "2f2bbc6e315e93a32bf417fc2e53be7bc84e14d8"
DATASET = "SmartStake/mlb-mainlines"
MARKETS = "https://www.kaggle.com/api/v1/datasets/download/archangel0x01/mlb-sportsbook-odds-and-results?datasetVersionNumber=4"
KAGGLE_HASH = "6c6f6fd684348286aa36bdcac5f3b09c809fa6f6fa8be055dfbf59c5ccd12057"


def checksum(path):
    with path.open("rb") as fp:
        return hashlib.file_digest(fp, "sha256").hexdigest()


def curl(url, dest):
    run(["curl", "-q", "-fsSL", "--proto", "=https", "--retry", "2",
         "--max-time", "150", "-o", str(dest), url], check=True)


def pin():
    if PIN.exists():
        raise FileExistsError(PIN)
    items = {"markets.zip": {"url": MARKETS, "sha256": KAGGLE_HASH}}
    with TemporaryDirectory() as folder:
        tree = Path(folder) / "tree.json"
        curl(f"https://huggingface.co/api/datasets/{DATASET}/tree/{REV}?recursive=true", tree)
        for entry in json.loads(tree.read_text()):
            name = entry["path"]
            if name.endswith("/part-000.parquet"):
                day = datetime.strptime(name, "game_date=%Y-%m-%d/part-000.parquet").date()
                items[f"{day}.parquet"] = {
                    "url": f"https://huggingface.co/datasets/{DATASET}/resolve/{REV}/{name}",
                    "sha256": entry["lfs"]["oid"], "bytes": entry["size"]}
    if len(items) != 38:
        raise ValueError(f"Unexpected count {len(items)}")
    PIN.write_text(json.dumps(items, indent=2, sort_keys=True) + "\n")


def inputs():
    return json.loads(PIN.read_text())


def acquire(item, offline=False):
    name, meta = item
    path = RAW / name
    if not offline and not path.exists():
        with TemporaryDirectory(dir=RAW) as folder:
            tmp = Path(folder) / name
            curl(meta["url"], tmp)
            if checksum(tmp) != meta["sha256"]:
                raise ValueError(f"{name} changed upstream")
            tmp.replace(path)
    if checksum(path) != meta["sha256"]:
        raise ValueError(f"Invalid input {name}, quarantine and re-fetch")
    if not offline:
        print(name, "verified", flush=True)


def prepare(offline=False):
    RAW.mkdir(parents=True, exist_ok=True)
    with ThreadPoolExecutor(max_workers=3) as pool:
        list(pool.map(lambda pair: acquire(pair, offline), inputs().items()))
    with ZipFile(RAW / "markets.zip") as archive:
        for table in ["games", "bookmaker_odds", "line_history"]:
            path = RAW / (table + ".parquet")
            raw = archive.read(path.name)
            if not path.exists() or checksum(path) != hashlib.sha256(raw).hexdigest():
                path.write_bytes(raw)
    if not offline:
        event = {"verified_utc": datetime.now(timezone.utc).isoformat(),
                 "manifest_sha256": checksum(PIN)}
        with (RAW / "verification.jsonl").open("a") as out:
            print(json.dumps(event), file=out)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--pin", action="store_true", help="Initialize the release manifest once")
    parser.add_argument("--offline", action="store_true")
    args = parser.parse_args()
    if args.pin:
        pin()
    prepare(args.offline)
