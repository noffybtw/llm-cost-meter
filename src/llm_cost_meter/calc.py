"""Cost of one record: tokens of each kind times its rate, in Decimal, no rounding."""

from __future__ import annotations

from dataclasses import dataclass, field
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
    price_notes: tuple[str, ...] = field(default_factory=tuple)  # caveats found while pricing

    @property
    def notes(self) -> tuple[str, ...]:
        return self.record.notes + self.price_notes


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
    notes: list[str] = []
    if price.id != record.model:
        notes.append(f"{record.model} is not in the price table: priced from the {price.id} row")
    over = price.long_prompt_over
    summed = record.requests is None and record.turns > 1
    if summed and over is not None and record.usage.prompt > over:
        # The sum of several requests is above the threshold, but no single request is known
        # to be: the long-prompt tier cannot be decided, so short rates and a caveat.
        notes.append(
            f"{record.turns} requests summed without a per-request breakdown: priced at "
            f"short-prompt rates, a request over {over} prompt tokens would cost more"
        )
        return Priced(record, cost_at(record.usage, price.rates), None, price, tuple(notes))
    cost = Decimal(0)
    # Each request is priced on its own: the tier depends on this request's prompt length.
    for request in record.requests or (record.usage,):
        rates = price.rates
        if over is not None and request.prompt > over:
            if price.long_rates is None:
                reason = f"prompt over {over} tokens: no long-context rates"
                return Priced(record, None, reason, price, tuple(notes))
            rates = price.long_rates
        cost += cost_at(request, rates)
    return Priced(record, cost, None, price, tuple(notes))
