"""Claude Code CLI result envelope (`claude -p --output-format json`, `"type": "result"`).

Shape from one live capture (claude CLI 2.1.299, an auth failure: tests/fixtures/captured/).
The envelope has no model and no timestamp; the logger adds `model`, `ts` and `project` keys.
`usage` has the Anthropic keys, so the Anthropic rule applies: cache tokens are not inside
input_tokens. `total_cost_usd` is kept as the cost the tool reports (API-equivalent; under a
subscription it is not money paid). Success is read from `is_error` only: the captured failure
has `"subtype": "success"`. `modelUsage` was empty in the capture and is not read.
"""

from __future__ import annotations

from decimal import Decimal, InvalidOperation

from ..records import Record
from .anthropic import usage_of
from .common import ParseError, day_of

SHAPE = "claude-cli"


def matches(obj: dict) -> bool:
    return obj.get("type") == "result" and isinstance(obj.get("usage"), dict)


def _reported(value) -> Decimal | None:
    if value is None:
        return None
    if isinstance(value, bool) or not isinstance(value, int | float | str):
        raise ParseError(f"total_cost_usd is not a number: {value!r}")
    try:
        cost = Decimal(str(value))
    except InvalidOperation:
        raise ParseError(f"total_cost_usd is not a number: {value!r}") from None
    if not cost.is_finite() or cost < 0:
        raise ParseError(f"total_cost_usd is not a non-negative number: {value!r}")
    return cost


def parse(obj: dict, source: str) -> Record:
    usage, notes, inconsistent = usage_of(obj["usage"])
    return Record(
        source=source,
        shape=SHAPE,
        model=obj.get("model") or None,
        day=day_of(obj),
        project=obj.get("project") or None,
        usage=usage,
        reported_cost_usd=_reported(obj.get("total_cost_usd")),
        is_error=obj.get("is_error") is True,
        notes=tuple(notes),
        inconsistent=inconsistent,
    )
