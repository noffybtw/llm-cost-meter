"""Properties from the card: cost is additive and never negative (hypothesis)."""

from __future__ import annotations

from decimal import Decimal

from hypothesis import given
from hypothesis import strategies as st

from llm_cost_meter.aggregate import aggregate
from llm_cost_meter.calc import cost_at, price_record
from llm_cost_meter.parsers import parse_object
from llm_cost_meter.prices import Rates
from llm_cost_meter.records import Record, Usage

tokens = st.integers(min_value=0, max_value=10**7)
usages = st.builds(Usage, tokens, tokens, tokens, tokens, tokens)
rate = st.decimals(min_value=0, max_value=100, places=3, allow_nan=False, allow_infinity=False)
rates = st.builds(Rates, rate, rate, rate, rate, rate)
MODELS = ["claude-sonnet-5-5", "claude-haiku-5-5", "gpt-6.2-sol", "not-a-listed-model", None]
records = st.builds(
    lambda u, m: Record(source="x:1", shape="anthropic", model=m, day=None, project=None, usage=u),
    usages,
    st.sampled_from(MODELS),
)


@given(usages, usages, rates)
def test_cost_is_additive(a, b, r):
    assert cost_at(a + b, r) == cost_at(a, r) + cost_at(b, r)


@given(usages, rates)
def test_cost_is_never_negative(u, r):
    assert cost_at(u, r) >= 0


@given(st.lists(records, max_size=20), st.lists(records, max_size=20))
def test_report_total_of_two_logs_is_the_sum_of_their_totals(prices, left, right):
    priced = [price_record(r, prices) for r in left + right]
    both = aggregate(priced).total
    one = aggregate(priced[: len(left)]).total
    two = aggregate(priced[len(left) :]).total
    assert both.cost == one.cost + two.cost
    assert both.unpriced == one.unpriced + two.unpriced
    assert both.usage == one.usage + two.usage


@given(tokens, tokens, tokens, tokens)
def test_parsed_openai_usage_is_never_negative(prices, total_in, cached, written, out):
    obj = {
        "object": "response",
        "model": "gpt-6.2-sol",
        "usage": {
            "input_tokens": total_in,
            "input_tokens_details": {"cached_tokens": cached, "cache_write_tokens": written},
            "output_tokens": out,
        },
    }
    record = parse_object(obj, "x")
    assert record.usage.input >= 0
    cost = price_record(record, prices).cost
    assert cost is None or cost >= Decimal(0)
