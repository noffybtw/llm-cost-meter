from __future__ import annotations

import csv
import json
import os
import subprocess
import sys
import xml.etree.ElementTree as ET
from decimal import Decimal
from pathlib import Path

from conftest import BAD

from llm_cost_meter.cli import build_report, main
from llm_cost_meter.render import svg
from llm_cost_meter.render.csv import render as csv_render

ROOT = Path(__file__).resolve().parents[2]
SAMPLES = ROOT / "samples"
DEMO_CSV = ROOT / "results" / "20261215-demo-2" / "cost.csv"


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
    # Set and dict order of strings changes with the hash seed, so render in fresh interpreters
    # with different seeds: within one process the same order would come out twice.
    code = (
        "import sys; from pathlib import Path; from llm_cost_meter.cli import build_report; "
        "from llm_cost_meter.render import svg; "
        "sys.stdout.write(svg.render(build_report([Path(sys.argv[1])])))"
    )
    outputs = {
        subprocess.run(
            [sys.executable, "-c", code, str(SAMPLES)],
            env={**os.environ, "PYTHONHASHSEED": seed},
            capture_output=True,
            text=True,
            check=True,
        ).stdout
        for seed in ("1", "2", "3", "4")
    }
    assert len(outputs) == 1


def test_demo_csv_is_the_committed_raw_result_byte_for_byte():
    # Pins every money cell of the demo, the reported column included.
    assert csv_render(build_report([SAMPLES])) == DEMO_CSV.read_text()


def test_caveats_fail_strict(tmp_path, capsys):
    log = tmp_path / "x.jsonl"
    base = {"type": "message", "model": "claude-opus-5-5", "usage": {"input_tokens": 1000000}}
    fast = {**base, "usage": {**base["usage"], "speed": "fast"}}
    no_split = {**base, "usage": {**base["usage"], "cache_creation_input_tokens": 1000000}}
    for obj, note in ((fast, "speed=fast"), (no_split, "cache write lifetime unknown")):
        log.write_text(json.dumps(obj) + "\n")
        assert main(["report", str(log), "--out", str(tmp_path)]) == 0
        assert main(["report", str(log), "--out", str(tmp_path), "--strict"]) == 1
        assert note in capsys.readouterr().err
    log.write_text(json.dumps(base) + "\n")
    assert main(["report", str(log), "--out", str(tmp_path), "--strict"]) == 0


def test_cost_where_reported_compares_like_with_like():
    report = build_report([SAMPLES])
    sonnet = report.by_model["claude-sonnet-5-5"]
    # the CLI sample's sonnet records only; the Anthropic Messages sonnet record has no
    # reported cost and stays out of this column
    assert sonnet.computed_where_reported == sonnet.reported == Decimal("0.0235")
    assert sonnet.cost > sonnet.computed_where_reported


def test_an_unreadable_log_is_not_a_price_table_error(tmp_path, capsys):
    folder = tmp_path / "logs.jsonl"
    folder.mkdir()
    (folder / "a.jsonl").mkdir()  # a folder named like a log: reading it fails
    assert main(["report", str(folder), "--out", str(tmp_path / "out")]) == 2
    assert "cannot read log" in capsys.readouterr().err


def test_committed_demo_svg_is_what_the_demo_writes():
    assert (ROOT / "docs" / "demo.svg").read_text() == svg.render(build_report([SAMPLES]))
