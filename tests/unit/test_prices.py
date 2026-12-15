from __future__ import annotations

import datetime as dt
from decimal import Decimal

import pytest

from llm_cost_meter.calc import price_record
from llm_cost_meter.prices import PriceError, find, parse_prices
from llm_cost_meter.records import KINDS, Record, Usage

SOURCES = {
    "anthropic": "https://platform.claude.com/docs/en/about-claude/pricing",
    "openai": "https://developers.openai.com/api/docs/pricing",
}

# The whole bundled table as read from the pricing pages on 2026-12-15, in the order of
# prices.toml: id -> ((input, output, cache_write, cache_write_long, cache_read),
# long_prompt_over, long-prompt rates). Any changed rate, threshold or row turns this red.
EXPECTED_TABLE = {
    "claude-fable-5-2": (("8", "40", "10", "16", "0.20"), None, None),
    "claude-opus-5-5": (("4", "20", "5", "8", "0.20"), None, None),
    "claude-sonnet-5-5": (("2", "10", "2.50", "4", "0.10"), None, None),
    "claude-haiku-5-5": (
        ("0.10", "0.50", "0.125", "0.20", "0.01"),
        100000,
        ("0.50", "2.50", "0.625", "1", "0.05"),
    ),
    "claude-mythos-5-2": (("8", "40", "10", "16", "0.20"), None, None),
    "claude-fable-5-1": (("10", "50", "12.50", "20", "0.25"), None, None),
    "claude-mythos-5-1": (("10", "50", "12.50", "20", "0.25"), None, None),
    "claude-fable-5": (("10", "50", "12.50", "20", "1"), None, None),
    "claude-mythos-5": (("10", "50", "12.50", "20", "1"), None, None),
    "claude-opus-5": (("5", "25", "6.25", "10", "0.50"), None, None),
    "claude-opus-4-8": (("5", "25", "6.25", "10", "0.50"), None, None),
    "claude-opus-4-7": (("5", "25", "6.25", "10", "0.50"), None, None),
    "claude-opus-4-6": (("5", "25", "6.25", "10", "0.50"), None, None),
    "claude-opus-4-5-20251101": (("5", "25", "6.25", "10", "0.50"), None, None),
    "claude-opus-4-1-20250805": (("15", "75", "18.75", "30", "1.50"), None, None),
    "claude-opus-4-20250514": (("15", "75", "18.75", "30", "1.50"), None, None),
    "claude-sonnet-5": (("2", "10", "2.50", "4", "0.20"), None, None),
    "claude-sonnet-4-6": (("3", "15", "3.75", "6", "0.30"), None, None),
    "claude-sonnet-4-5-20250929": (("3", "15", "3.75", "6", "0.30"), None, None),
    "claude-sonnet-4-20250514": (("3", "15", "3.75", "6", "0.30"), None, None),
    "claude-haiku-4-5-20251001": (("1", "5", "1.25", "2", "0.10"), None, None),
    "gpt-6.3-astra": (("8.00", "40.00", "10.00", "20.00", "0.40"), 272000, None),
    "gpt-6.2-sol": (("2.00", "10.00", "2.50", "5.00", "0.10"), 272000, None),
    "gpt-6.1-terra": (("1.00", "5.00", "1.25", "2.50", "0.05"), 272000, None),
    "gpt-6-luna": (("0.10", "0.50", "0.125", "0.25", "0.01"), 272000, None),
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


def test_the_whole_bundled_table_is_what_the_pages_said(prices):
    def rates(r):
        return tuple(str(getattr(r, k)) for k in KINDS)

    got = {
        mid: (rates(p.rates), p.long_prompt_over, p.long_rates and rates(p.long_rates))
        for mid, p in prices.items()
    }
    assert got == EXPECTED_TABLE
    assert list(got) == list(EXPECTED_TABLE)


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


def test_a_snapshot_priced_from_another_row_is_noted(prices):
    priced = price_record(record("claude-opus-4-20991231", input=1_000_000), prices)
    assert priced.cost == Decimal("15")  # 1000000 * 15, the claude-opus-4-20250514 row
    assert priced.notes == (
        "claude-opus-4-20991231 is not in the price table: priced from the "
        "claude-opus-4-20250514 row",
    )
    assert price_record(record("claude-opus-5-5", input=1), prices).notes == ()


def test_each_request_gets_its_own_long_prompt_tier(prices):
    small, big = Usage(input=40_000, output=100), Usage(input=100_001, output=100)
    three = Record("x:1", "t", "claude-haiku-5-5", None, None, small + small + small)
    split = Record("x:1", "t", "claude-haiku-5-5", None, None, three.usage, requests=(small,) * 3)
    mixed = Record("x:1", "t", "claude-haiku-5-5", None, None, small + big, requests=(small, big))
    # one request of 120000: long rates, 120000*0.50 + 300*2.50 = 60750 per MTok
    assert price_record(three, prices).cost == Decimal("0.06075")
    # three of 40000: short rates, 120000*0.10 + 300*0.50 = 12150 per MTok
    assert price_record(split, prices).cost == Decimal("0.01215")
    # 40000*0.10 + 100*0.50 + 100001*0.50 + 100*2.50 = 4050 + 50250.5 per MTok
    assert price_record(mixed, prices).cost == Decimal("0.0543005")


def test_summed_requests_without_breakdown_use_short_rates_and_a_caveat(prices):
    usage = Usage(input=120_000, output=300)
    rec = Record("x:1", "t", "claude-haiku-5-5", None, None, usage, turns=3)
    priced = price_record(rec, prices)
    assert priced.cost == Decimal("0.01215")
    assert "3 requests summed without a per-request breakdown" in priced.notes[0]
    under = Record("x:1", "t", "claude-haiku-5-5", None, None, Usage(input=90_000), turns=3)
    assert price_record(under, prices).notes == ()  # under the threshold: no tier to decide
