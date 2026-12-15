"""Helpers shared by the parsers."""

from __future__ import annotations

import datetime as dt


class ParseError(ValueError):
    """The line is JSON but its usage block cannot be read."""


def count(block: dict, key: str) -> int:
    """A token count; missing or null is 0, anything else must be a non-negative int."""
    value = block.get(key)
    if value is None:
        return 0
    if not isinstance(value, int) or isinstance(value, bool) or value < 0:
        raise ParseError(f"{key} is not a non-negative integer: {value!r}")
    return value


def _day(value) -> str:
    if isinstance(value, bool):
        raise ParseError(f"bad timestamp {value!r}")
    if isinstance(value, int | float):
        try:
            return dt.datetime.fromtimestamp(value, dt.UTC).date().isoformat()
        except (ValueError, OverflowError, OSError):
            # e.g. milliseconds where seconds are expected: year 58916 is out of range
            raise ParseError(f"bad timestamp {value!r} (Unix seconds expected)") from None
    if isinstance(value, str):
        try:
            stamp = dt.datetime.fromisoformat(value.replace("Z", "+00:00"))
        except ValueError:
            raise ParseError(f"bad timestamp {value!r}") from None
        if stamp.tzinfo is None:
            stamp = stamp.replace(tzinfo=dt.UTC)
        return stamp.astimezone(dt.UTC).date().isoformat()
    raise ParseError(f"bad timestamp {value!r}")


def text_of(obj: dict, key: str) -> str | None:
    """An optional string key (`model`, `project`); missing, null or empty is None."""
    value = obj.get(key)
    if value is None or value == "":
        return None
    if not isinstance(value, str):
        raise ParseError(f"{key} is not a string: {value!r}")
    return value


def day_of(obj: dict) -> str | None:
    """UTC day of the record: the logger's `ts` key, else the provider's own creation time.

    The file modification time is never used: one long log would put all its cost on one day.
    """
    for key in ("ts", "created_at", "created"):
        if obj.get(key) is not None:
            return _day(obj[key])
    return None
