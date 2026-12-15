from __future__ import annotations

import csv
import xml.etree.ElementTree as ET
from pathlib import Path

from conftest import BAD

from llm_cost_meter.cli import build_report, main
from llm_cost_meter.render import svg

ROOT = Path(__file__).resolve().parents[2]
SAMPLES = ROOT / "samples"


def test_demo_prints_the_table_and_writes_svg_and_csv(tmp_path, capsys):
    assert main(["demo", "--samples", str(SAMPLES), "--out", str(tmp_path)]) == 0
    out = capsys.readouterr().out
    for heading in ("model", "day", "project", "Unpriced records: 1", "Skipped lines: 1"):
        assert heading in out
    assert f"chart written to {(tmp_path / 'cost.svg').as_posix()}" in out
    assert (tmp_path / "cost.csv").is_file()
    ET.fromstring((tmp_path / "cost.svg").read_text())  # well-formed XML


def test_bad_sample_unpriced_model_is_listed_and_strict_exits_1(tmp_path, capsys):
    log = str(BAD / "unpriced_model.jsonl")
    assert main(["report", log, "--out", str(tmp_path)]) == 0
    out = capsys.readouterr().out
    assert "Unpriced records: 1" in out
    assert "claude-example-unlisted  model not in the price table" in out
    assert main(["report", log, "--out", str(tmp_path), "--strict"]) == 1
    assert "unpriced (model not in the price table)" in capsys.readouterr().err


def test_strict_passes_when_every_record_is_priced(tmp_path):
    log = str(BAD / "truncated_last_line.jsonl")
    assert main(["report", log, "--out", str(tmp_path), "--strict"]) == 0


def test_missing_input_and_bad_price_file_exit_2(tmp_path, capsys):
    assert main(["report", str(tmp_path / "nope.jsonl"), "--out", str(tmp_path)]) == 2
    bad = tmp_path / "prices.toml"
    bad.write_text('[[model]]\nid = "m"\n')
    log = str(BAD / "unpriced_model.jsonl")
    assert main(["report", log, "--prices", str(bad), "--out", str(tmp_path)]) == 2
    assert "price table error" in capsys.readouterr().err


def test_csv_total_row_matches_the_report(tmp_path):
    main(["demo", "--samples", str(SAMPLES), "--out", str(tmp_path)])
    rows = list(csv.DictReader((tmp_path / "cost.csv").open()))
    report = build_report([SAMPLES])
    total = next(r for r in rows if r["group"] == "total")
    assert total["cost_usd"] == f"{report.total.cost:.6f}"
    assert int(total["unpriced"]) == len(report.unpriced) == 1
    by_model = {r["key"]: r for r in rows if r["group"] == "model"}
    assert by_model["gpt-example-unlisted"]["cost_usd"] == ""  # unpriced, not 0


def test_svg_is_the_same_for_the_same_logs():
    assert svg.render(build_report([SAMPLES])) == svg.render(build_report([SAMPLES]))


def test_committed_demo_svg_is_what_the_demo_writes():
    assert (ROOT / "docs" / "demo.svg").read_text() == svg.render(build_report([SAMPLES]))
