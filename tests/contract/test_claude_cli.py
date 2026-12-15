"""Claude Code CLI envelope: every token priced once, at the rate of the model that used it.

Inputs are synthetic envelopes in the key structure of a real success envelope (modelUsage keyed
by model id, camelCase counters, costUSD per model, 5m/1h cache split, usage.iterations).
Expected costs are worked out by hand from prices.toml.
"""

from __future__ import annotations

import copy
from decimal import Decimal

from conftest import load_captured

from llm_cost_meter.aggregate import aggregate
from llm_cost_meter.calc import price_record
from llm_cost_meter.parsers import parse_line, parse_object
from llm_cost_meter.prices import load_prices
from llm_cost_meter.records import Usage

SUCCESS = load_captured("claude-cli-success-derived.json")


def entry(i, o, w5, w1, r, cost):
    return {
        "inputTokens": i,
        "outputTokens": o,
        "cacheReadInputTokens": r,
        "cacheCreationInputTokens": w5 + w1,
        "cacheCreationEphemeral5mInputTokens": w5,
        "cacheCreationEphemeral1hInputTokens": w1,
        "costUSD": cost,
        "canonicalModel": "x",
    }


def envelope(model_usage, usage=None, **extra):
    obj = copy.deepcopy(SUCCESS)
    obj["modelUsage"] = model_usage
    if usage is not None:
        obj["usage"] = usage
    obj.update(extra)
    return obj


def report_of(obj):
    table = load_prices()
    return aggregate([price_record(r, table) for r in parse_line(obj, "x:1")])


def test_success_fixture_is_priced_from_model_usage(prices):
    record = parse_object(SUCCESS, "captured")
    assert record.model == "claude-sonnet-5-5"  # the envelope names it; no logger key needed
    assert record.day is None  # but it has no time: the logger must add `ts`
    assert record.usage == Usage(input=4, output=5, cache_write_long=3100, cache_read=11000)
    assert record.reported_cost_usd == Decimal("0.013558")
    # 4*2 + 5*10 + 3100*4 (1h write) + 11000*0.10 = 13558 per MTok
    assert price_record(record, prices).cost == Decimal("0.013558")


def test_raw_envelope_without_logger_keys_is_priced():
    report = report_of(envelope({"claude-sonnet-5-5": entry(10, 100, 0, 5000, 20000, 0.02302)}))
    # 10*2 + 100*10 + 5000*4 + 20000*0.10 = 23020 per MTok
    assert report.total.cost == Decimal("0.02302")
    assert report.unpriced == [] and report.strict_failures() == []


def test_logger_model_that_disagrees_is_priced_as_model_usage_and_fails_strict():
    obj = envelope({"claude-opus-5-5": entry(10, 100, 0, 5000, 20000, 0.04604)})
    obj["model"] = "claude-sonnet-5-5"
    report = report_of(obj)
    assert list(report.by_model) == ["claude-opus-5-5"]
    # 10*4 + 100*20 + 5000*8 + 20000*0.20 = 46040 per MTok
    assert report.total.cost == Decimal("0.04604")
    assert report.total.reported == Decimal("0.04604")
    (failure,) = report.strict_failures()
    assert "logger model claude-sonnet-5-5 is not in modelUsage" in failure


def test_two_models_in_one_call_each_at_its_own_rate():
    obj = envelope(
        {
            "claude-sonnet-5-5": entry(10, 100, 0, 5000, 20000, 0.02302),
            "claude-haiku-5-5": entry(3000, 200, 0, 0, 0, 0.0004),
        }
    )
    obj["model"] = "claude-sonnet-5-5"
    report = report_of(obj)
    assert report.by_model["claude-sonnet-5-5"].cost == Decimal("0.02302")
    # 3000*0.10 + 200*0.50 = 400 per MTok
    assert report.by_model["claude-haiku-5-5"].cost == Decimal("0.0004")
    assert report.total.reported == Decimal("0.02342")
    assert report.total.records == 2 and report.strict_failures() == []


def test_failed_call_falls_back_to_usage_and_the_logger_model(prices):
    obj = envelope({}, model="claude-sonnet-5-5", total_cost_usd=0.0123)
    obj["usage"]["cache_creation"] = {"ephemeral_5m_input_tokens": 3100}
    record = parse_object(obj, "x")
    assert record.model == "claude-sonnet-5-5"
    assert record.reported_cost_usd == Decimal("0.0123")
    # 4*2 + 5*10 + 3100*2.50 + 11000*0.10 = 8908 per MTok
    assert price_record(record, prices).cost == Decimal("0.008908")


def iteration(i, o):
    return {"input_tokens": i, "output_tokens": o, "cache_read_input_tokens": 0,
            "cache_creation_input_tokens": 0, "type": "example-type"}  # fmt: skip


def test_multi_turn_haiku_is_tiered_per_request(prices):
    usage = {
        "input_tokens": 120000,
        "output_tokens": 300,
        "iterations": [iteration(40000, 100)] * 3,
    }
    obj = envelope({"claude-haiku-5-5": entry(120000, 300, 0, 0, 0, 0.01215)}, usage, num_turns=3)
    record = parse_object(obj, "x")
    assert record.requests == (Usage(input=40000, output=100),) * 3
    # 3 * (40000*0.10 + 100*0.50) = 12150 per MTok, not the long rates on the 120000 sum
    assert price_record(record, prices).cost == Decimal("0.01215")


def test_multi_turn_without_breakdown_keeps_short_rates_and_fails_strict():
    usage = {"input_tokens": 120000, "output_tokens": 300, "iterations": []}
    obj = envelope({"claude-haiku-5-5": entry(120000, 300, 0, 0, 0, 0.01215)}, usage, num_turns=3)
    report = report_of(obj)
    assert report.total.cost == Decimal("0.01215")
    (failure,) = report.strict_failures()
    assert "3 requests summed without a per-request breakdown" in failure


def test_iterations_that_do_not_add_up_are_not_used_as_a_breakdown():
    usage = {"input_tokens": 120000, "output_tokens": 300, "iterations": [iteration(40000, 100)]}
    obj = envelope({"claude-haiku-5-5": entry(120000, 300, 0, 0, 0, 0.01215)}, usage, num_turns=3)
    record = parse_object(obj, "x")
    assert record.requests is None and record.turns == 3


def test_model_usage_without_split_prices_writes_at_the_5m_rate_with_a_note(prices):
    item = entry(0, 0, 0, 0, 0, 0.0025)
    item.pop("cacheCreationEphemeral5mInputTokens")
    item.pop("cacheCreationEphemeral1hInputTokens")
    item["cacheCreationInputTokens"] = 1000
    record = parse_object(envelope({"claude-sonnet-5-5": item}), "x")
    assert record.usage == Usage(cache_write=1000)
    assert "cache write lifetime unknown" in record.notes[0]
    assert price_record(record, prices).cost == Decimal("0.0025")  # 1000 * 2.50
