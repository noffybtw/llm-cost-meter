"""docs/RESULTS.md values must be what their raw files say (CONVENTIONS 4.2)."""

from __future__ import annotations

import csv
import re
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]


def rows() -> list[dict[str, str]]:
    lines = [
        ln for ln in (ROOT / "docs" / "RESULTS.md").read_text().splitlines() if ln[:3] == "| R"
    ]
    header = ["ID", "Metric", "Value", "Unit", "Command", "Date", "Environment", "Commit", "Raw"]
    return [
        dict(zip(header, [c.strip() for c in ln.strip("|").split("|")], strict=True))
        for ln in lines
    ]


def raw_value(row: dict[str, str]) -> str:
    raw = ROOT / row["Raw"].strip("`")
    if row["Metric"] == "tests passed":
        return re.search(r"(\d+) passed", raw.read_text()).group(1)
    if row["Metric"].startswith("demo total cost"):
        total = next(r for r in csv.DictReader(raw.open()) if r["group"] == "total")
        return total["cost_usd"]
    if row["Metric"].startswith("demo unpriced records"):
        total = next(r for r in csv.DictReader(raw.open()) if r["group"] == "total")
        return total["unpriced"]
    raise AssertionError(f"no reader for metric {row['Metric']!r}")


def test_every_results_value_is_read_from_its_raw_file():
    for row in rows():
        assert row["Value"] == raw_value(row), row["ID"]
