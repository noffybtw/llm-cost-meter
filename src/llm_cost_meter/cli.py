"""Command line.

  python -m llm_cost_meter [demo]            the synthetic logs in samples/, offline
  python -m llm_cost_meter report PATH...    JSONL files or folders of them

Prints the table and writes cost.svg and cost.csv to --out. Exit 0; 1 with --strict when a record
is unpriced or priced with a caveat (the usage block contradicts itself or says a rate was used
that is not applied) or a line was unreadable (a truncated last line does not count); 2 on a bad
argument, a missing or unreadable file or a malformed price file.
"""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

from .aggregate import Report, aggregate
from .calc import price_record
from .parsers import LogRead, read_logs
from .prices import PriceError, load_prices
from .render import csv, svg, table


def build_report(paths: list[Path], prices: Path | None = None) -> Report:
    return price_logs(read_logs(paths), load_prices(prices))


def price_logs(logs: LogRead, table_) -> Report:
    return aggregate([price_record(r, table_) for r in logs.records], logs.warnings)


def run(paths: list[Path], prices: Path | None, out: Path, strict: bool) -> int:
    missing = [p for p in paths if not p.exists()]
    if missing:
        print(f"no such file or folder: {', '.join(map(str, missing))}", file=sys.stderr)
        return 2
    try:
        table_ = load_prices(prices)
    except (PriceError, OSError) as exc:
        print(f"price table error: {exc}", file=sys.stderr)
        return 2
    try:
        logs = read_logs(paths)
    except OSError as exc:
        print(f"cannot read log: {exc}", file=sys.stderr)
        return 2
    report = price_logs(logs, table_)
    out.mkdir(parents=True, exist_ok=True)
    (out / "cost.svg").write_text(svg.render(report), encoding="utf-8")
    (out / "cost.csv").write_text(csv.render(report), encoding="utf-8")
    sys.stdout.write(table.render(report))
    print(f"\nchart written to {(out / 'cost.svg').as_posix()}")
    print(f"csv written to {(out / 'cost.csv').as_posix()}")
    failures = report.strict_failures()
    if strict and failures:
        print(f"strict: {len(failures)} problem(s)", file=sys.stderr)
        for line in failures:
            print(f"  {line}", file=sys.stderr)
        return 1
    return 0


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="llm_cost_meter", description=__doc__.splitlines()[0])
    sub = parser.add_subparsers(dest="command")
    common = argparse.ArgumentParser(add_help=False)
    common.add_argument("--prices", type=Path, help="price table (default: the bundled one)")
    common.add_argument("--strict", action="store_true", help="exit 1 if any total is doubtful")
    demo = sub.add_parser("demo", parents=[common], help="report on the bundled samples")
    demo.add_argument("--samples", type=Path, default=Path("samples"))
    demo.add_argument("--out", type=Path, default=Path("results/tmp/demo"))
    rep = sub.add_parser("report", parents=[common], help="report on your logs")
    rep.add_argument("paths", type=Path, nargs="+")
    rep.add_argument("--out", type=Path, default=Path("results/tmp/report"))
    args = parser.parse_args(argv)
    if args.command is None:
        args = parser.parse_args(["demo", *(argv if argv is not None else sys.argv[1:])])
    if args.command == "demo":
        return run([args.samples], args.prices, args.out, args.strict)
    return run(args.paths, args.prices, args.out, args.strict)
