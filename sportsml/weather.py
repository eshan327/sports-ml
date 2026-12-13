"""H14. Replay HRRR temperature vintages and paired outdoor totals."""
import argparse
from collections import Counter, defaultdict
from concurrent.futures import ThreadPoolExecutor
import csv
import ctypes as ct
from ctypes.util import find_library
from datetime import UTC, datetime, timedelta
from email.utils import parsedate_to_datetime
import hashlib
from io import TextIOWrapper
import json
import math
from pathlib import Path
from statistics import median
import struct
from urllib.request import urlopen
from zipfile import ZipFile

import duckdb

from . import baseball, fetch, replay

ROOT = Path("data/weather")
PIN = Path("research/runs/weather.json")
BASE = "https://hrrrzarr.s3.amazonaws.com/sfc/"
PARKS = {"NYN": ("NYC20", 40.757134, -73.845840), "BOS": ("BOS07", 42.346561, -71.097337),
         "PHI": ("PHI13", 39.905833, -75.166667)}
UNIVERSE = Path("data/replay/universe.jsonl")
LOG = Path("data/baseball/raw/gl2026.zip")
MIN = timedelta(minutes=1)


def decode(data, expected):
    library = find_library("blosc") or "/opt/homebrew/lib/libblosc.dylib"
    lib = ct.CDLL(library)
    lib.blosc_cbuffer_validate.argtypes = [ct.c_void_p, ct.c_size_t, ct.POINTER(ct.c_size_t)]
    lib.blosc_decompress_ctx.argtypes = [ct.c_void_p, ct.c_void_p, ct.c_size_t, ct.c_int]
    size = ct.c_size_t()
    if lib.blosc_cbuffer_validate(data, len(data), ct.byref(size)) or size.value != expected:
        raise ValueError("Bad Blosc buffer or unexpected size")
    out = ct.create_string_buffer(expected)
    if lib.blosc_decompress_ctx(data, out, expected, 1) != expected:
        raise ValueError("Decompression failed")
    return out.raw


def project(lat, lon):
    """Spherical Lambert conformal, HRRR tangent at 38.5 N and 97.5 W."""
    lat0 = math.radians(38.5)
    n = math.sin(lat0)
    theta = n * math.radians(lon + 97.5)
    r0 = 6371229 * math.cos(lat0) / n
    r = r0 * (math.tan(math.pi/4+lat0/2) / math.tan(math.pi/4+math.radians(lat)/2))**n
    return r*math.sin(theta), r0-r*math.cos(theta)


def acquire(key, offline, frozen):
    directory = ROOT / "raw"
    path = directory / hashlib.sha256(key.encode()).hexdigest()
    header = path.with_suffix(".json")
    limit = 1_700_000 if "/0." in key else 32_000
    if not offline and not (path.exists() and header.exists()):
        with urlopen(BASE+key, timeout=25) as response:
            raw = response.read(limit+1)
            if len(raw) > limit or response.status != 200:
                raise ValueError(f"Unexpected size or response for {key}")
            modified = parsedate_to_datetime(response.headers["Last-Modified"]).isoformat()
        meta = dict(bytes=len(raw), sha256=hashlib.sha256(raw).hexdigest(), modified=modified)
        if frozen is not None and meta != frozen[key]:
            raise ValueError(f"HRRR archive changed: {key}")
        baseball.write_atomic(path, raw)
        baseball.write_atomic(header, json.dumps(meta).encode())
    meta = json.loads(header.read_text())
    if (frozen is not None and meta != frozen[key]) or fetch.checksum(path) != meta["sha256"]:
        raise ValueError(f"HRRR digest mismatch: {key}")
    return path.read_bytes(), meta


def vintage(args):
    day, hour, parks, offline, frozen = args
    prefix = f"{day}/{day}_{hour}z_fcst.zarr/2m_above_ground/TMP/"
    manifest = {}

    def read(suffix):
        key = prefix+suffix
        data, manifest[key] = acquire(key, offline, frozen)
        return data

    metadata = json.loads(read(".zmetadata"))["metadata"]
    field = "2m_above_ground/TMP/"
    array = metadata[field+".zarray"]
    if (array["dtype"] != "<f4" or array["chunks"] != [18, 150, 150]
            or array["order"] != "C" or metadata[field+".zattrs"]["units"] != "K"
            or metadata["time/.zattrs"]["units"] != "hours since 1970-01-01"):
        raise ValueError("Unexpected HRRR schema")
    cycle = datetime.strptime(day, "%Y%m%d").replace(hour=hour, tzinfo=UTC)
    valid = cycle.replace(hour=23)
    ref, = struct.unpack("<d", read("forecast_reference_time/0"))
    times = struct.unpack("<18d", decode(read("time/0"), 18*8))
    if ref != cycle.timestamp()/3600 or times != tuple(ref+i for i in range(1, 19)):
        raise ValueError("Inconsistent model cycle or valid hours")
    index = times.index(valid.timestamp()/3600)
    axes = [struct.unpack(f"<{n}d", decode(read(f"projection_{axis}_coordinate/0"), n*8))
            for axis, n in (("x", 1799), ("y", 1059))]
    shared = list(manifest.values())
    cache, results = {}, {}
    for team in parks:
        xy = project(*PARKS[team][1:])
        x, y = [min(range(len(a)), key=lambda i: abs(a[i]-p)) for a, p in zip(axes, xy)]
        distance = math.hypot(axes[0][x]-xy[0], axes[1][y]-xy[1])
        key = f"{field}0.{y//150}.{x//150}"
        if key not in cache:
            cache[key] = decode(read(key), 18*150*150*4)
        offset = ((index*150+y%150)*150+x%150)*4
        kelvin, = struct.unpack_from("<f", cache[key], offset)
        if distance > 2200 or not 230 < kelvin < 330:
            raise ValueError("Bad grid location or missing forecast")
        stamps = [datetime.fromisoformat(o["modified"]) for o in shared+[manifest[prefix+key]]]
        if min(stamps) < cycle:
            raise ValueError("Publication clock predates cycle")
        results[team] = dict(cycle=cycle, valid=valid, lead=index+1, last_modified=max(stamps),
                             buffered=max(stamps)+10*MIN, key=prefix+key, x=x, y=y,
                             distance_m=round(distance), temp_c=round(kelvin-273.15, 5))
    return day, hour, results, manifest


def games():
    with ZipFile(LOG) as archive, archive.open("gl2026.txt") as stream:
        parks = {(r[0], r[6], r[3]): r[16] for r in csv.reader(TextIOWrapper(stream, encoding="latin1"))
                 if r[1] == "0"}
    with UNIVERSE.open() as fh:
        for r in map(json.loads, fh):
            if (r["home"] in PARKS and r["eligibility"] == "kept"
                    and "2026-07-07" <= r["day"] <= "2026-07-31"
                    and "22:30" <= r["start"][11:16] <= "23:30"):
                day = r["day"].replace("-", "")
                park = parks.get((day, r["home"], r["away"]))
                if park is not None and park != PARKS[r["home"]][0]:
                    raise ValueError("Unexpected venue")
                yield dict(game=r["id"], day=day, home=r["home"], park=park,
                           start=datetime.fromisoformat(r["start"]))


def totals(rows):
    paths = [str(fetch.RAW / (str(datetime.strptime(d, "%Y%m%d").date())+".parquet"))
             for d in sorted({r["day"] for r in rows})]
    with duckdb.connect() as db:
        db.read_parquet(paths).create_view("ticks")
        marks = db.execute("""
            SELECT game_id, line, side, ts, odds, is_deleted, is_suspended, is_alt
            FROM ticks WHERE game_id IN (SELECT unnest(?)) AND market='total runs'
            AND book='draftkings' AND side IN ('over','under') AND ts IS NOT NULL
        """, [[r["game"] for r in rows]]).fetchall()
    boards = defaultdict(lambda: defaultdict(lambda: defaultdict(list)))
    for gid, line, side, ts, price, deleted, suspended, alt in marks:
        key = ("draftkings", "home" if side == "over" else "away")
        boards[gid][line][key].append((ts.replace(tzinfo=UTC), price, deleted, suspended, alt))
    return boards


def mark(lines, at):
    pairs = []
    for line, legs in sorted(lines.items()):
        streams = {}
        for key, ticks in legs.items():
            # Promotion to an alternate invalidates the earlier main posting.
            streams[key] = replay.collapse((t, p, deleted if alt is False else True, suspended)
                                           for t, p, deleted, suspended, alt in ticks if t <= at)
        board = replay.board(streams, "draftkings", at)
        if board["state"] == "open":
            board["over"] = board.pop("home")
            pairs.append(dict(line=line, **board))
    if len(pairs) != 1:
        return {"state": "multiple" if pairs else "unavailable"}
    return pairs[0]


def run(offline):
    (ROOT/"raw").mkdir(exist_ok=True, parents=True)
    frozen = json.loads(PIN.read_text())["objects"] if PIN.exists() else None
    rows = sorted(games(), key=lambda r: (r["day"], r["home"]))
    if len(rows) != 16:
        raise ValueError("Study frame changed")
    unmatched = [r["game"] for r in rows if r["park"] is None]
    rows = [r for r in rows if r["park"] is not None]
    parks = defaultdict(list)
    for r in rows:
        parks[r["day"]].append(r["home"])
    args = [(day, h, teams, offline, frozen) for day, teams in parks.items() for h in (15, 19)]
    objects, forecasts = {}, {}
    with ThreadPoolExecutor(5) as pool:
        for day, hour, values, manifest in pool.map(vintage, args):
            forecasts[day, hour] = values
            objects.update(manifest)
    boards = totals(rows)
    for row in rows:
        start = row["start"]
        decision = start - 60*MIN
        first, last = [mark(boards[row["game"]], start - lag*MIN) for lag in (60, 5)]
        old, new = [forecasts[row["day"], h][row["home"]] for h in (15, 19)]
        usable = max(old["buffered"], new["buffered"]) <= decision
        row.update(old=old, new=new, change_c=round(new["temp_c"]-old["temp_c"], 5),
                   decision=decision, in_time=usable, first=first, last=last)
        if not usable:
            row["status"] = "late_archive"
        elif first["state"] != "open" or last["state"] != "open":
            row["status"] = "price_gap"
        elif first["line"] != last["line"]:
            row["status"] = "line_change"
        else:
            row["status"] = "matched"
            row["both_refreshed"] = min(last["ts"]) > decision
            row["change_p"] = last["over"] - first["over"]
            product = row["change_p"] * row["change_c"]
            row["direction"] = "same" if product > 0 else "opposite" if product < 0 else "flat"
    audit = ROOT / "games.jsonl"
    audit.write_text("".join(json.dumps(r, default=str, sort_keys=True)+"\n" for r in rows))
    report = dict(credit=baseball.CREDIT, noaa="Derived from NOAA HRRR via University of Utah Zarr, "
                  "accessed December 13, 2026. No affiliation or endorsement.",
                  prices="Derived from SmartStake MLB mainlines, CC BY 4.0", base=BASE,
                  parks=PARKS, objects=objects, bytes=sum(o["bytes"] for o in objects.values()),
                  inputs={str(p): fetch.checksum(p) for p in
                          (UNIVERSE, fetch.PIN, LOG, Path("research/protocol-v15.md"), audit)},
                  unmatched=unmatched, games=len(rows), dates=len(parks), verified_receipts=0,
                  on_time=sum(r["in_time"] for r in rows),
                  first=dict(Counter(r["first"]["state"] for r in rows)),
                  last=dict(Counter(r["last"]["state"] for r in rows)),
                  status=dict(Counter(r["status"] for r in rows)),
                  direction=dict(Counter(r["direction"] for r in rows if "direction" in r)),
                  both_refreshed=sum(r.get("both_refreshed", False) for r in rows),
                  median_abs_change_c=median(abs(r["change_c"]) for r in rows))
    (ROOT/"report.json").write_text(json.dumps(report, indent=2, sort_keys=True)+"\n")
    print({k: v for k, v in report.items() if k not in ("objects", "inputs")})


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--offline", action="store_true")
    run(parser.parse_args().offline)
