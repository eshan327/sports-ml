"""Opt-in H17 training and replay. No live API calls or wagers from this CLI."""

import argparse
import json
from pathlib import Path

from . import capture, fetch
from .studydata import OUT, save

RUN = Path("research/runs/h17.json")
PROTOCOL = Path("research/protocol-v18.md")


def read(name):
    return json.loads((OUT / (name + ".json")).read_text())


def prepare(offline):
    import joblib

    from . import form, studydata, tbquotes

    studydata.prepare(offline)
    quotes = tbquotes.prepare()
    joblib.dump(form.assemble(), OUT / "2026form.joblib")
    form.assemble(quotes, train=False)


def rounded(d):
    if isinstance(d, dict):
        return {k: rounded(v) for k, v in d.items()}
    if isinstance(d, (tuple, list)):
        return [rounded(x) for x in d]
    return round(d, 9) if isinstance(d, float) else d


def evaluate():
    from threadpoolctl import threadpool_limits

    from . import scoring, tbmarket

    with threadpool_limits(limits=1):
        validation = scoring.evaluate()
        save(OUT / "validation.json", validation)
        pricing = tbmarket.replay()
        save(OUT / "pricing.json", pricing)
    diffs = {
        "baseball": validation["pooled"]["vs_ridge"]["stack"],
        **pricing["test"]["differences"],
    }
    report = rounded(
        dict(
            protocol=fetch.checksum(PROTOCOL),
            lock=fetch.checksum(Path("uv.lock")),
            quote_audit=fetch.checksum(OUT / "tbquotes.json"),
            audit=read("audit"),
            components=read("components"),
            weights=read("weights"),
            validation=validation,
            pricing=pricing,
            holm=scoring.holm(diffs),
        )
    )
    save(OUT / "report.json", report)
    print(
        json.dumps(
            dict(
                holm=report["holm"],
                differences=diffs,
                economics=pricing["test"]["economics"],
            ),
            indent=2,
        )
    )
    return report


def verify():
    expected = json.loads(RUN.read_text())
    audit = expected["audit"]
    for path, sha in audit["inputs"].items():
        if fetch.checksum(Path(path)) != sha:
            raise ValueError(f"Input changed: {path}")
    for name, sha in audit["panels"].items():
        if fetch.checksum(OUT / name) != sha:
            raise ValueError(f"Panel changed: {name}")
    if fetch.checksum(RUN.with_name("tbquotes.json")) != expected["quote_audit"]:
        raise ValueError("Unexpected price audit")
    if evaluate() != expected:
        raise ValueError(
            "Study differs from recorded H17. Inspect data/study/report.json"
        )
    from . import gradeaudit

    audit = gradeaudit.run()
    if audit != json.loads(RUN.with_name("h17-diagnostics.json").read_text()):
        raise ValueError("H17 grade sensitivity differs from saved audit")
    save(OUT / "diagnosis.json", audit)
    print("Reproduced H17 validation, pricing, paper replay and grade diagnosis.")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(dest="action", required=True)
    for name in ("prepare", "run"):
        commands.add_parser(name).add_argument("--offline", action="store_true")
    for name in ("train", "replay", "verify", "freeze", "status", "audit"):
        commands.add_parser(name)
    check = commands.add_parser("reconcile")
    check.add_argument("--archive", type=Path, required=True)
    check.add_argument("--sha256", required=True)
    args = parser.parse_args()
    action = args.action
    if action in ("prepare", "run"):
        prepare(args.offline)
    if action in ("train", "run"):
        from . import learning

        learning.train()
    if action in ("replay", "run"):
        evaluate()
    if action in ("verify", "freeze"):
        verify()
    if action in ("freeze", "status", "reconcile", "audit"):
        from . import paper

        if action == "freeze":
            report = paper.freeze()
        elif action == "reconcile":
            from . import reconcile

            report = paper.settle(
                reconcile.games(args.archive, args.sha256), archive=True
            )
        else:
            report = paper.status(capture.DB, audit=action == "audit")
        print(json.dumps(report, indent=2, sort_keys=True, allow_nan=False))


if __name__ == "__main__":
    main()
