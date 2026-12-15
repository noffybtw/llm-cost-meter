from __future__ import annotations

import datetime as dt
import json
import os
from decimal import Decimal

import pytest
from conftest import BAD

from llm_cost_meter.calc import price_record
from llm_cost_meter.cli import build_report
from llm_cost_meter.parsers import parse_object, read_logs
from llm_cost_meter.parsers.common import ParseError


def test_bad_sample_truncated_last_line_is_skipped_and_the_rest_add_up(prices):
    logs = read_logs([BAD / "truncated_last_line.jsonl"])
    assert len(logs.records) == 2
    ((warning),) = logs.warnings
    assert warning.kind == "truncated-last-line"
    assert warning.source.endswith("truncated_last_line.jsonl:3")
    report = build_report([BAD / "truncated_last_line.jsonl"])
    # (1000*2 + 1000*10) + 2000*2 = 16000 per MTok
    assert report.total.cost == Decimal("0.016")
    assert report.strict_failures() == []


def test_bad_sample_corrupt_middle_line_is_skipped_and_fails_strict():
    report = build_report([BAD / "corrupt_middle_line.jsonl"])
    assert report.total.records == 2
    assert report.total.cost == Decimal("0.016")
    ((warning),) = report.warnings
    assert warning.kind == "invalid-line" and warning.source.endswith(":2")
    assert len(report.strict_failures()) == 1


def test_unknown_shape_is_reported(tmp_path):
    log = tmp_path / "x.jsonl"
    log.write_text('{"object": "embedding", "usage": {"prompt_tokens": 5}}\n')
    logs = read_logs([log])
    assert logs.records == []
    assert [w.kind for w in logs.warnings] == ["unknown-shape"]


@pytest.mark.parametrize("value", [-5, "12", 1.5, True])
def test_a_bad_token_count_rejects_the_line(value):
    obj = json.loads((BAD / "cache_anthropic.json").read_text())
    obj["usage"]["input_tokens"] = value
    with pytest.raises(ParseError):
        parse_object(obj, "x")


def test_day_comes_from_the_record_not_the_file_time(tmp_path):
    log = tmp_path / "x.jsonl"
    obj = json.loads((BAD / "cache_openai_chat.json").read_text())
    log.write_text(json.dumps(obj) + "\n")
    os.utime(log, (0, 0))  # file time 1970-01-01
    (record,) = read_logs([log]).records
    assert record.day == "2026-12-01"
    obj["ts"] = "2026-12-02T23:30:00-02:00"  # the logger's own stamp wins, read as UTC
    assert parse_object(obj, "x").day == "2026-12-03"


def test_a_folder_is_read_recursively_in_name_order(tmp_path):
    (tmp_path / "b").mkdir()
    one = (BAD / "cache_anthropic.json").read_text().replace("\n", "")
    (tmp_path / "b" / "2.jsonl").write_text(one + "\n")
    (tmp_path / "1.jsonl").write_text(one + "\n")
    (tmp_path / "notes.txt").write_text("not a log\n")
    sources = [r.source for r in read_logs([tmp_path]).records]
    assert [s.rsplit("/", 2)[-1] for s in sources] == ["1.jsonl:1", "2.jsonl:1"]


def test_unpriced_model_is_never_a_silent_zero(prices):
    obj = json.loads((BAD / "cache_anthropic.json").read_text())
    obj["model"] = "claude-example-unlisted"
    priced = price_record(parse_object(obj, "x"), prices)
    assert priced.cost is None
    assert priced.unpriced_reason == "model not in the price table"


@pytest.mark.parametrize(
    ("key", "value", "message"),
    [
        ("ts", int(dt.datetime(2026, 12, 15, tzinfo=dt.UTC).timestamp()) * 1000, "bad timestamp"),
        ("ts", 10**20, "bad timestamp"),
        ("model", ["claude-sonnet-5-5"], "model is not a string"),
        ("project", {"name": "x"}, "project is not a string"),
    ],
)
def test_a_bad_logger_key_skips_the_line_with_a_warning(tmp_path, key, value, message):
    # a timestamp in milliseconds, a year out of range, a model or project that is not a string
    obj = json.loads((BAD / "cache_anthropic.json").read_text())
    good = json.dumps(obj)
    obj[key] = value
    log = tmp_path / "x.jsonl"
    log.write_text(json.dumps(obj) + "\n" + good + "\n")
    report = build_report([log])
    assert report.total.records == 1  # the good line still counts
    ((warning),) = report.warnings
    assert warning.kind == "invalid-line" and message in warning.message
    assert warning.source.endswith("x.jsonl:1")
    assert len(report.strict_failures()) == 1


def test_the_same_file_given_twice_is_read_once():
    log = BAD / "truncated_last_line.jsonl"
    report = build_report([log, log, BAD / ".." / "bad_samples" / log.name])
    assert report.total.records == 2
    assert report.total.cost == Decimal("0.016")
