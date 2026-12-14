"""Private Modal app. Deploy from the project root using the separate ops guide."""

from datetime import UTC, datetime
import json
import os
from pathlib import Path
import subprocess
import sys
from zoneinfo import ZoneInfo

import modal

BASE = Path("/opt/sportsml")
DATA = BASE / "data"
NAMES = ("ODDS_API_KEY", "BASEBALL_API_KEY", "FASTBALL_API_KEY", "SPORTSAPI_API_KEY")
APP = "sportsml-collector"
VOLUME = "sportsml-observations"
SECRET = "sportsml-providers"
app = modal.App(APP)
archive = modal.Volume.from_name(VOLUME)
guard = modal.Dict.from_name("sportsml-clock", create_if_missing=True)
image = (
    modal.Image.debian_slim(python_version="3.13")
    .apt_install("curl", "ca-certificates", "libgomp1")
    .workdir(str(BASE))
    .env(
        {
            "PYTHONDONTWRITEBYTECODE": "1",
            "OMP_NUM_THREADS": "1",
            "OPENBLAS_NUM_THREADS": "1",
            "MKL_NUM_THREADS": "1",
            "NUMEXPR_NUM_THREADS": "1",
            "VECLIB_MAXIMUM_THREADS": "1",
        }
    )
    .uv_sync(uv_version="0.13.15")
    .add_local_file("uv.lock", str(BASE / "uv.lock"), copy=True)
    .add_local_dir(
        "sportsml",
        str(BASE / "sportsml"),
        ignore=lambda p: p.is_file() and p.suffix != ".py",
        copy=True,
    )
)
for n in (18, 19, 20, 25):
    file = f"research/protocol-v{n}.md"
    image = image.add_local_file(file, str(BASE / file), copy=True)

OPTIONS = dict(
    image=image,
    volumes={str(DATA): archive},
    max_containers=1,
    scaledown_window=2,
    retries=0,
    timeout=228,
    include_source=True,
)


def command(*args, public=False):
    env = {
        k: v
        for k, v in os.environ.items()
        if (not public or k not in NAMES) and not k.startswith("MODAL_")
    }
    return subprocess.Popen(
        [sys.executable, "-B", "-m", "sportsml." + args[0], *args[1:]],
        cwd=BASE,
        env=env,
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        text=True,
    )


@app.function(**OPTIONS)
def inspect_archive():
    """Read-only on collector data. Exercise filesystem semantics with a throwaway database."""
    archive.reload()
    from contextlib import closing
    from tempfile import TemporaryDirectory
    import sqlite3

    with TemporaryDirectory(dir=DATA) as tmp:
        with closing(sqlite3.connect(Path(tmp) / "test.sqlite3")) as db, db:
            db.execute("CREATE TABLE sample(i INTEGER PRIMARY KEY)")
            db.execute("INSERT INTO sample VALUES(1)")
            db.commit()
            assert db.execute("PRAGMA integrity_check").fetchone() == ("ok",)
    import numpy, duckdb, sklearn

    info = dict(
        python=sys.version.split()[0],
        sklearn=sklearn.__version__,
        numpy=numpy.__version__,
        duckdb=duckdb.__version__,
        sqlite=True,
        clock=datetime.now(UTC).isoformat(),
    )
    if (DATA / "capture.sqlite3").exists():
        from sportsml import paper, lineup_paper, online

        info.update(
            p02=paper.checked(),
            p03=paper.digest(lineup_paper.checked()),
            monitor=online.status()["state"],
        )
        import joblib

        for file in (
            paper.BUNDLE / "model-2027.joblib",
            paper.BUNDLE / "2026form.joblib",
            lineup_paper.MODEL / "order.joblib",
        ):
            joblib.load(file)
        for path in (
            "capture.sqlite3",
            "playerfeed/receipts.sqlite3",
            "lineupfeed/receipts.sqlite3",
            "exchanges/clean.sqlite3",
        ):
            db_file = DATA / path
            if db_file.exists():
                with closing(
                    sqlite3.connect(db_file.as_uri() + "?mode=ro", uri=True)
                ) as db:
                    if db.execute("PRAGMA quick_check").fetchone() != ("ok",):
                        raise ValueError("Database check failed")
                    if path == "capture.sqlite3":
                        info["attempts"] = db.execute(
                            "SELECT count(*) FROM attempts"
                        ).fetchone()[0]
        info["latest"] = (
            json.loads((DATA / "host.json").read_bytes())
            if (DATA / "host.json").exists()
            else None
        )
    return info


keys = modal.Secret.from_name(SECRET, required_keys=list(NAMES))


@app.function(**OPTIONS, secrets=[keys])
def preflight():
    """Check the complete seed before the first tick and exercise zero-credit sport discovery."""
    import hashlib
    from sportsml import capture

    if (DATA / "host.json").exists():
        raise RuntimeError("Archive already in use")
    manifest = (DATA / "seed.json").read_bytes()
    entries = json.loads(manifest)
    for key, expected in entries.items():
        if hashlib.sha256((DATA / key).read_bytes()).hexdigest() != expected:
            raise RuntimeError("Initial transfer inconsistent")
    discovery = capture.acquire(
        "mlb", os.environ[NAMES[0]], capture.now(), probe_only=True
    )[0]
    return dict(
        seed=hashlib.sha256(manifest).hexdigest(),
        files=len(entries),
        discovery=discovery,
        present=sum(bool(os.environ.get(k)) for k in NAMES),
    )


@app.local_entrypoint()
def check():
    print(json.dumps(inspect_archive.remote(), sort_keys=True))
    print(json.dumps(preflight.remote(), sort_keys=True))


def collect():
    """Use independent processes at shared minutes. No collector can change the other’s clock."""
    from sportsml.exchanges import SLOTS

    now = datetime.now(UTC)
    local = now.astimezone(ZoneInfo("America/New_York"))
    stamp = now.isoformat(timespec="minutes")
    if local.minute % 5 or not 8 <= local.hour <= 22:
        return {"state": "outside_window"}
    if not (DATA / "seed.json").exists() or not (DATA / "capture.sqlite3").exists():
        raise RuntimeError("Missing archive")
    if not guard.put(stamp, True, skip_if_exists=True):
        return {"state": "duplicate"}
    result = {"started": now.isoformat(), "returns": {}}
    jobs = {"mlb": command("schedule", "tick", "mlb")}
    if local.strftime("%H:%M") in SLOTS:
        jobs["exchanges"] = command("exchanges", "tick", public=True)
    for name, job in jobs.items():
        stdout, _ = job.communicate()
        result["returns"][name] = job.returncode
        if name == "mlb":
            # Only fixed status strings may be surfaced in scheduler logs.
            safe = {
                "ok",
                "offseason",
                "idle",
                "duplicate",
                "paused",
                "no_pairs",
                "diagnostics_failed",
                "network_error",
                "lineup_error",
            }
            status = stdout.strip().splitlines()[-1] if stdout.strip() else "idle"
            result["mlb"] = status if status in safe else "review"
    if local.strftime("%H:%M") in ("10:05", "18:05", "22:05"):
        from sportsml import online

        try:
            (DATA / "p04.json").write_text(json.dumps(online.status(), allow_nan=False))
        except Exception:
            result["returns"]["monitor"] = 1
    result["finished"] = datetime.now(UTC).isoformat()
    result["state"] = "review" if any(result["returns"].values()) else "complete"
    journal = DATA / "host" / local.date().isoformat()
    journal.mkdir(parents=True, exist_ok=True)
    (journal / (now.strftime("%H%M") + ".json")).write_text(json.dumps(result))
    (DATA / "host.json").write_text(json.dumps(result))
    return result


@app.function(
    **OPTIONS,
    secrets=[keys],
    schedule=modal.Cron("*/5 8-22 * * *", timezone="America/New_York"),
)
def scheduled():
    os.umask(0o077)
    archive.reload()
    try:
        result = collect()
    finally:
        archive.commit()
    print(json.dumps(result))
    if result["state"] == "review":
        raise RuntimeError("Collector reported a failure. Check the private journals.")
    return result


@app.local_entrypoint()
def report():
    print(json.dumps(inspect_archive.remote(), sort_keys=True))
