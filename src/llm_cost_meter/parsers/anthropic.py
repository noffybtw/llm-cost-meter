"""Anthropic Messages API response (`"type": "message"`) and its usage block.

Shape read from the official reference, https://platform.claude.com/docs/en/api/messages/create
(response example and `usage` fields) and the caching guide,
https://platform.claude.com/docs/en/build-with-claude/prompt-caching (both read 2026-12-15):
`input_tokens` counts only tokens that were neither read from nor written to a cache, so
total input = input_tokens + cache_creation_input_tokens + cache_read_input_tokens, and
`cache_creation_input_tokens` equals the sum of `cache_creation.ephemeral_5m_input_tokens` and
`cache_creation.ephemeral_1h_input_tokens`. Nothing is subtracted from input_tokens here.
"""

from __future__ import annotations

from ..records import Record, Usage
from .common import count, day_of, text_of

SHAPE = "anthropic"


def matches(obj: dict) -> bool:
    return obj.get("type") == "message" and isinstance(obj.get("usage"), dict)


def cache_writes(
    written: int | None, short: int, long_: int, notes: list[str]
) -> tuple[int, int, bool]:
    """(5-minute writes, 1-hour writes, inconsistent) from the total and its split.

    `written` is None when the total key is missing. A split that is larger than the total, or
    has no total, is kept as it is: a missing or short total never makes the writes free.
    """
    if written is None:
        return short, long_, False
    inconsistent = False
    if short + long_ != written:
        if short + long_:
            inconsistent = True
            notes.append("cache_creation split does not add up to cache_creation_input_tokens")
        if short + long_ > written:
            return short, long_, inconsistent
        if long_:
            notes.append("cache writes outside the split priced at the 5-minute rate")
            return written - long_, long_, inconsistent
        if written:
            notes.append("cache write lifetime unknown: all writes priced at the 5-minute rate")
        short, long_ = written, 0
    return short, long_, inconsistent


def tier_notes(usage: dict, notes: list[str]) -> None:
    """Caveats for rates the usage block says were used but prices.toml does not hold."""
    geo = usage.get("inference_geo")
    if geo not in (None, "", "global", "not_available"):
        notes.append(f"inference_geo={geo}: data residency multiplier not applied")
    tier = usage.get("service_tier")
    if tier not in (None, "standard"):
        notes.append(f"service_tier={tier}: priced at standard rates")
    if usage.get("speed") not in (None, "standard"):
        notes.append(f"speed={usage.get('speed')}: priced at standard rates")


def usage_of(usage: dict, notes: list[str]) -> tuple[Usage, bool]:
    """Usage from an Anthropic-style usage block (also the CLI's `usage` and its iterations)."""
    split = usage.get("cache_creation")
    short = long_ = 0
    if isinstance(split, dict):
        short = count(split, "ephemeral_5m_input_tokens")
        long_ = count(split, "ephemeral_1h_input_tokens")
    total = usage.get("cache_creation_input_tokens")
    written = None if total is None else count(usage, "cache_creation_input_tokens")
    short, long_, inconsistent = cache_writes(written, short, long_, notes)
    parsed = Usage(
        input=count(usage, "input_tokens"),
        output=count(usage, "output_tokens"),
        cache_write=short,
        cache_write_long=long_,
        cache_read=count(usage, "cache_read_input_tokens"),
    )
    return parsed, inconsistent


def parse(obj: dict, source: str) -> Record:
    notes: list[str] = []
    usage, inconsistent = usage_of(obj["usage"], notes)
    tier_notes(obj["usage"], notes)
    return Record(
        source=source,
        shape=SHAPE,
        model=text_of(obj, "model"),
        day=day_of(obj),
        project=text_of(obj, "project"),
        usage=usage,
        notes=tuple(notes),
        inconsistent=inconsistent,
    )
