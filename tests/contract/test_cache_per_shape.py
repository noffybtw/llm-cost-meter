"""Bad sample 2 of the card: cache tokens must be charged once, by each shape's own rule.

OpenAI counts cached and cache-write tokens inside input_tokens / prompt_tokens; Anthropic and
the Claude Code CLI do not. Expected costs are worked out by hand from prices.toml.
"""

from __future__ import annotations

from decimal import Decimal

import pytest
from conftest import load_bad, load_captured

from llm_cost_meter.calc import price_record
from llm_cost_meter.parsers import parse_object
from llm_cost_meter.records import Usage


@pytest.mark.parametrize(
    ("fixture", "shape", "usage", "cost"),
    [
        # 1000*2 + 100*10 + 2000*2.50 + 50000*0.10 = 13000 per MTok
        (
            "cache_anthropic.json",
            "anthropic",
            Usage(input=1000, output=100, cache_write=2000, cache_read=50000),
            "0.013",
        ),
        # modelUsage counters, all writes 1h: 10*4 + 200*20 + 3000*8 + 40000*0.20 = 36040 per MTok
        (
            "cache_claude_cli.json",
            "claude-cli",
            Usage(input=10, output=200, cache_write_long=3000, cache_read=40000),
            "0.03604",
        ),
        # (10000 - 8000 - 1000)*2 + 500*10 + 1000*2.50 + 8000*0.10 = 10300 per MTok
        (
            "cache_openai_responses.json",
            "openai-responses",
            Usage(input=1000, output=500, cache_write=1000, cache_read=8000),
            "0.0103",
        ),
        # (6000 - 5000)*1 + 300*5 + 5000*0.05 = 2750 per MTok
        (
            "cache_openai_chat.json",
            "openai-chat",
            Usage(input=1000, output=300, cache_read=5000),
            "0.00275",
        ),
    ],
)
def test_bad_sample_cached_tokens_charged_once(prices, fixture, shape, usage, cost):
    record = parse_object(load_bad(fixture), fixture)
    assert record.shape == shape
    assert record.usage == usage
    assert price_record(record, prices).cost == Decimal(cost)


def test_captured_cli_auth_failure_is_an_error_with_zero_cost(prices):
    record = parse_object(load_captured("claude-cli-error-auth.json"), "captured")
    assert record.shape == "claude-cli"
    assert record.is_error is True  # subtype says "success"; is_error is what counts
    assert record.model is None and record.day is None
    assert record.reported_cost_usd == Decimal(0)
    priced = price_record(record, prices)
    assert priced.cost == Decimal(0) and priced.unpriced_reason is None


def test_one_hour_cache_writes_use_the_long_rate(prices):
    obj = load_bad("cache_anthropic.json")
    obj["usage"]["cache_creation"] = {
        "ephemeral_5m_input_tokens": 500,
        "ephemeral_1h_input_tokens": 1500,
    }
    record = parse_object(obj, "x")
    assert (record.usage.cache_write, record.usage.cache_write_long) == (500, 1500)
    # 1000*2 + 100*10 + 500*2.50 + 1500*4 + 50000*0.10 = 15250 per MTok
    assert price_record(record, prices).cost == Decimal("0.01525")


def test_bad_sample_openai_cached_over_input_never_goes_negative(prices):
    record = parse_object(load_bad("openai_cached_exceeds_input.json"), "x")
    assert record.usage == Usage(input=0, output=10, cache_read=1500)
    assert record.inconsistent is True
    assert "exceed input" in record.notes[0]
    assert price_record(record, prices).cost >= 0


def test_data_residency_and_tiers_are_noted_not_hidden():
    obj = load_bad("cache_anthropic.json")
    obj["usage"]["inference_geo"] = "us"
    obj["usage"]["service_tier"] = "priority"
    notes = parse_object(obj, "x").notes
    assert any("inference_geo=us" in n for n in notes)
    assert any("service_tier=priority" in n for n in notes)


def test_cache_writes_without_a_split_are_priced_at_5m_with_a_note(prices):
    obj = load_bad("cache_anthropic.json")
    del obj["usage"]["cache_creation"]
    record = parse_object(obj, "x")
    assert record.usage.cache_write == 2000 and record.usage.cache_write_long == 0
    assert record.notes == ("cache write lifetime unknown: all writes priced at the 5-minute rate",)
    assert price_record(record, prices).cost == Decimal("0.013")  # 2000 * 2.50, not free


def test_a_split_without_its_total_is_kept_not_made_free(prices):
    obj = load_bad("cache_anthropic.json")
    del obj["usage"]["cache_creation_input_tokens"]
    obj["usage"]["cache_creation"] = {"ephemeral_1h_input_tokens": 1_000_000}
    record = parse_object(obj, "x")
    assert record.usage.cache_write_long == 1_000_000 and not record.inconsistent
    # 1000*2 + 100*10 + 1000000*4 + 50000*0.10 = 4008000 per MTok
    assert price_record(record, prices).cost == Decimal("4.008")
    obj["usage"]["cache_creation_input_tokens"] = 10  # a total smaller than its split
    record = parse_object(obj, "x")
    assert record.usage.cache_write_long == 1_000_000 and record.inconsistent


def test_anthropic_speed_is_noted():
    obj = load_bad("cache_anthropic.json")
    obj["usage"]["speed"] = "fast"
    assert parse_object(obj, "x").notes == ("speed=fast: priced at standard rates",)


def test_openai_service_tier_is_noted():
    obj = load_bad("cache_openai_responses.json")
    obj["service_tier"] = "flex"
    assert parse_object(obj, "x").notes == ("service_tier=flex: priced at standard rates",)
    obj["service_tier"] = "default"
    assert parse_object(obj, "x").notes == ()
