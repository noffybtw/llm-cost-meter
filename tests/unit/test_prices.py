from __future__ import annotations

import datetime as dt
from decimal import Decimal

import pytest

from llm_cost_meter.calc import price_record
from llm_cost_meter.prices import PriceError, find, parse_prices
from llm_cost_meter.records import Record, Usage

SOURCES = {
    "anthropic": "https://platform.claude.com/docs/en/about-claude/pricing",
    "openai": "https://developers.openai.com/api/docs/pricing",
}

ROW = """
[[model]]
id = "m"
provider = "anthropic"
input = "1"
output = "2"
cache_write = "3"
cache_write_long = "4"
cache_read = "0.5"
source_url = "https://example.com/pricing"
retrieved = 2026-12-15
"""


def record(model, **usage):
    usage_ = Usage(**usage)
    return Record(source="x:1", shape="t", model=model, day=None, project=None, usage=usage_)


def test_every_bundled_row_names_its_page_and_date(prices):
    assert len(prices) >= 20
    for price in prices.values():
        assert price.source_url == SOURCES[price.provider]
        assert price.retrieved == dt.date(2026, 12, 15)


def test_bundled_rows_match_the_pages_as_read(prices):
    sonnet = prices["claude-sonnet-5-5"].rates
    assert (sonnet.input, sonnet.output, sonnet.cache_read) == (
        Decimal("2"),
        Decimal("10"),
        Decimal("0.10"),
    )
    assert prices["claude-haiku-5-5"].long_rates.input == Decimal("0.50")
    assert prices["gpt-6.2-sol"].rates.cache_write_long == Decimal("5.00")


@pytest.mark.parametrize(
    ("change", "message"),
    [
        (('input = "1"', "input = 1.0"), "decimal string"),
        (('input = "1"', 'input = "-1"'), "non-negative"),
        (("https://example.com/pricing", "http://example.com/pricing"), "https URL"),
        (("retrieved = 2026-12-15", 'retrieved = "yesterday"'), "TOML date"),
    ],
)
def test_malformed_rows_are_rejected(change, message):
    with pytest.raises(PriceError, match=message):
        parse_prices(ROW.replace(*change))


def test_duplicate_ids_are_rejected():
    with pytest.raises(PriceError, match="duplicate"):
        parse_prices(ROW + ROW)


def test_snapshot_suffix_finds_the_same_model(prices):
    assert find(prices, "claude-sonnet-4-5").id == "claude-sonnet-4-5-20250929"
    assert find(prices, "claude-opus-5-5-20261201").id == "claude-opus-5-5"
    assert find(prices, "claude-opus-5") is prices["claude-opus-5"]
    assert find(prices, None) is None


def test_haiku_long_prompt_tier_starts_above_the_threshold(prices):
    at = price_record(record("claude-haiku-5-5", input=100_000), prices)
    over = price_record(record("claude-haiku-5-5", input=100_001), prices)
    assert at.cost == Decimal("0.01")  # 100000 * 0.10
    assert over.cost == Decimal("0.0500005")  # 100001 * 0.50


def test_long_prompt_without_long_rates_is_unpriced(prices):
    priced = price_record(record("gpt-6.2-sol", input=200_000, cache_read=72_001), prices)
    assert priced.cost is None
    assert "no long-context rates" in priced.unpriced_reason
