"""Claude Code CLI result envelope (`claude -p --output-format json`, `"type": "result"`).

Shape from two live captures: a successful call and an auth failure (claude CLI, 2026-12-15).
A successful envelope names its models: `modelUsage` is keyed by model id, each entry with
camelCase token counters (5-minute and 1-hour cache writes apart) and its own `costUSD`; the
CLI's `total_cost_usd` is their sum. So a line gives one record per `modelUsage` entry, priced
at that model's rate. Only when `modelUsage` is empty (the failed call) is the top-level `usage`
read, with the `model` key the logger added. The envelope has no timestamp: the logger adds `ts`
and `project`. Counters follow the Anthropic rule: cache tokens are not inside input tokens.
`costUSD` / `total_cost_usd` are kept as the cost the tool reports (API-equivalent; under a
subscription it is not money paid). Success is read from `is_error` only: the captured failure
has `"subtype": "success"`. `usage.iterations` holds one entry per API request; when they add up
to the record's usage, each request gets its own long-prompt tier.
"""

from __future__ import annotations

from decimal import Decimal, InvalidOperation

from ..records import Record, Usage
from .anthropic import cache_writes, tier_notes, usage_of
from .common import ParseError, count, day_of, text_of

SHAPE = "claude-cli"


def matches(obj: dict) -> bool:
    return obj.get("type") == "result" and isinstance(obj.get("usage"), dict)


def _reported(value, key: str = "total_cost_usd") -> Decimal | None:
    if value is None:
        return None
    if isinstance(value, bool) or not isinstance(value, int | float | str):
        raise ParseError(f"{key} is not a number: {value!r}")
    try:
        cost = Decimal(str(value))
    except InvalidOperation:
        raise ParseError(f"{key} is not a number: {value!r}") from None
    if not cost.is_finite() or cost < 0:
        raise ParseError(f"{key} is not a non-negative number: {value!r}")
    return cost


def _model_usage(entry: dict, notes: list[str]) -> tuple[Usage, bool]:
    """Usage from one `modelUsage` entry (camelCase counters)."""
    short = count(entry, "cacheCreationEphemeral5mInputTokens")
    long_ = count(entry, "cacheCreationEphemeral1hInputTokens")
    total = entry.get("cacheCreationInputTokens")
    written = None if total is None else count(entry, "cacheCreationInputTokens")
    short, long_, inconsistent = cache_writes(written, short, long_, notes)
    usage = Usage(
        input=count(entry, "inputTokens"),
        output=count(entry, "outputTokens"),
        cache_write=short,
        cache_write_long=long_,
        cache_read=count(entry, "cacheReadInputTokens"),
    )
    return usage, inconsistent


def _iterations(usage: dict) -> tuple[Usage, ...]:
    """One Usage per API request from `usage.iterations`; () when there is no breakdown."""
    items = usage.get("iterations")
    if not isinstance(items, list):
        return ()
    requests = []
    for item in items:
        if not isinstance(item, dict):
            raise ParseError(f"usage.iterations entry is not an object: {item!r}")
        notes: list[str] = []
        request, inconsistent = usage_of(item, notes)
        if inconsistent:
            return ()
        requests.append(request)
    return tuple(requests)


def _breakdown(
    usage: Usage, requests: tuple[Usage, ...], turns: int
) -> tuple[tuple[Usage, ...] | None, int]:
    """(per-request usages, request count) for a record, if the iterations add up to it."""
    if requests and sum(requests, Usage()) == usage:
        return requests, len(requests)
    return None, max(turns, len(requests), 1)


def parse(obj: dict, source: str) -> list[Record]:
    block = obj["usage"]
    logger_model = text_of(obj, "model")
    day, project = day_of(obj), text_of(obj, "project")
    is_error = obj.get("is_error") is True
    turns = obj.get("num_turns")
    turns = turns if isinstance(turns, int) and not isinstance(turns, bool) else 1
    requests = _iterations(block)
    by_model = obj.get("modelUsage")
    if by_model is not None and not isinstance(by_model, dict):
        raise ParseError(f"modelUsage is not an object: {by_model!r}")
    if not by_model:
        notes: list[str] = []
        usage, inconsistent = usage_of(block, notes)
        tier_notes(block, notes)
        breakdown, turns_ = _breakdown(usage, requests, turns)
        return [
            Record(
                source=source,
                shape=SHAPE,
                model=logger_model,
                day=day,
                project=project,
                usage=usage,
                reported_cost_usd=_reported(obj.get("total_cost_usd")),
                is_error=is_error,
                notes=tuple(notes),
                inconsistent=inconsistent,
                requests=breakdown,
                turns=turns_,
            )
        ]
    records = []
    for model, entry in by_model.items():
        if not model or not isinstance(entry, dict):
            raise ParseError(f"modelUsage entry {model!r} is not a model id with an object")
        notes = []
        usage, inconsistent = _model_usage(entry, notes)
        tier_notes(block, notes)
        if logger_model and logger_model not in by_model:
            notes.append(f"logger model {logger_model} is not in modelUsage: priced as {model}")
        # iterations do not name their model: they break a record down only in a one-model call
        one_model = len(by_model) == 1
        breakdown, turns_ = _breakdown(
            usage, requests if one_model else (), max(turns, len(requests))
        )
        records.append(
            Record(
                source=source,
                shape=SHAPE,
                model=model,
                day=day,
                project=project,
                usage=usage,
                reported_cost_usd=_reported(entry.get("costUSD"), "costUSD"),
                is_error=is_error,
                notes=tuple(notes),
                inconsistent=inconsistent,
                requests=breakdown,
                turns=turns_,
            )
        )
    return records
