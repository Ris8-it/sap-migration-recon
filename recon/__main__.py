"""python -m recon demo | run LEGACY TARGET | bench"""

import argparse
import sys
import tempfile
import time
from pathlib import Path

from . import engine, load, report, synth

ROOT = Path(__file__).parent.parent
NOTE = "Invented company, planted mistakes, three practice loads."
SITE = "https://ris8-it.github.io/RC_Portfolio"
CREDIT = (f'<footer class="credit"><p>Built by <b>Riccardo Cammarata</b>. I have not worked on a live S/4HANA migration yet. '
          f'What would you check first?</p><p><a href="{SITE}/about.html">Tell me</a>'
          f'<a href="{SITE}/projects/migration-recon.html">How it works</a>'
          f'<a href="https://github.com/Ris8-it/sap-migration-recon">Code</a></p></footer>')


def summary(r):
    counts = ", ".join(f"{n} {s}" for s, n in r.counts.items() if n) or "no findings"
    print(f"{r.name:16} {'GO' if r.go else 'NO-GO':6} {counts}")
    for reason in r.reasons:
        print(f"{'':16} - {reason}")


def demo(args, settings):
    results = []
    for n, (name, breaks) in enumerate(synth.LOADS.items(), 1):
        folder = args.out / f"load_{n}"
        legacy, target = synth.write(folder, *synth.build(breaks=breaks))
        results.append(engine.reconcile(load.open_run(legacy, target, settings), name, settings))
        report.write_csv(folder / "findings.csv", results[-1])
        summary(results[-1])
    page = args.out / "report.html"
    page.write_text(report.html(results, NOTE, CREDIT), encoding="utf-8", newline="\n")
    print(f"\nreport: {page}")
    return 0


def run(args, settings):
    r = engine.reconcile(load.open_run(args.legacy, args.target, settings), args.name, settings)
    args.out.mkdir(parents=True, exist_ok=True)
    (args.out / "report.html").write_text(report.html([r]), encoding="utf-8", newline="\n")
    report.write_csv(args.out / "findings.csv", r)
    summary(r)
    print(f"\nreport: {args.out / 'report.html'}")
    return 0 if r.go else 1


def bench(args, settings):
    with tempfile.TemporaryDirectory() as tmp:
        files, truth = synth.build(n_vendors=args.items // 20, n_items=args.items, breaks=synth.LOADS["Mock load 1"])
        legacy, target = synth.write(tmp, files, truth)
        start = time.perf_counter()
        con = load.open_run(legacy, target, settings)
        loaded = time.perf_counter()
        r = engine.reconcile(con, "bench", settings)
        done = time.perf_counter()
        con.close()
    print(f"{args.items:,} open items, {args.items // 20:,} vendors: read {loaded - start:.1f}s, "
          f"checked {done - loaded:.1f}s, {len(r.findings)} findings, {len(truth)} planted")
    return 0


def main(argv=None):
    p = argparse.ArgumentParser(prog="recon", description=__doc__)
    p.add_argument("--settings", type=Path, default=ROOT / "settings.toml")
    sub = p.add_subparsers(required=True)
    d = sub.add_parser("demo", help="invent a company, migrate it three times, report")
    d.add_argument("--out", type=Path, default=Path("build"))
    d.set_defaults(do=demo)
    r = sub.add_parser("run", help="reconcile two folders of extracts; exit code 1 means no-go")
    r.add_argument("legacy", type=Path)
    r.add_argument("target", type=Path)
    r.add_argument("--name", default="Load")
    r.add_argument("--out", type=Path, default=Path("build"))
    r.set_defaults(do=run)
    b = sub.add_parser("bench", help="time a bigger load")
    b.add_argument("--items", type=int, default=100_000)
    b.set_defaults(do=bench)
    args = p.parse_args(argv)
    try:
        return args.do(args, load.read_settings(args.settings))
    except load.LoadError as e:
        print(f"stopped: {e}", file=sys.stderr)
        return 2


if __name__ == "__main__":
    sys.exit(main())
