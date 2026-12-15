"""Cost of one record: tokens of each kind times its rate, in Decimal, no rounding."""

from __future__ import annotations

from dataclasses import dataclass
from decimal import Decimal

from .prices import Price, Rates, find
from .records import KINDS, Record, Usage

MTOK = Decimal(1_000_000)


@dataclass(frozen=True)
class Priced:
    record: Record
    cost: Decimal | None  # None = unpriced, never a silent zero
    unpriced_reason: str | None = None
    price: Price | None = None


def cost_at(usage: Usage, rates: Rates) -> Decimal:
    """USD for `usage` at `rates`; linear in every kind, so cost(a + b) = cost(a) + cost(b)."""
    return sum((getattr(usage, k) * getattr(rates, k) for k in KINDS), Decimal(0)) / MTOK


def price_record(record: Record, table: dict[str, Price]) -> Priced:
    if record.usage.total == 0:
        return Priced(record, Decimal(0))  # no tokens cost nothing at any price
    price = find(table, record.model)
    if price is None:
        reason = "no model in the record" if not record.model else "model not in the price table"
        return Priced(record, None, reason)
    rates = price.rates
    # Each request is priced on its own: the tier depends on this request's prompt length.
    if price.long_prompt_over is not None and record.usage.prompt > price.long_prompt_over:
        if price.long_rates is None:
            reason = f"prompt over {price.long_prompt_over} tokens: no long-context rates"
            return Priced(record, None, reason, price)
        rates = price.long_rates
    return Priced(record, cost_at(record.usage, rates), None, price)
