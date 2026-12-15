"""Output formats: text table, SVG chart, CSV."""

from __future__ import annotations

from decimal import ROUND_HALF_UP, Decimal


def usd(value: Decimal | None, places: int = 4) -> str:
    if value is None:
        return "-"
    return str(value.quantize(Decimal(1).scaleb(-places), rounding=ROUND_HALF_UP))
