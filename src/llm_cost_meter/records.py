"""Normalised usage records: every parser turns its log shape into these."""

from __future__ import annotations

from dataclasses import dataclass, field, fields
from decimal import Decimal

KINDS = ("input", "output", "cache_write", "cache_write_long", "cache_read")


@dataclass(frozen=True)
class Usage:
    """Token counts by billing kind. `input` is uncached input only: no kind overlaps another."""

    input: int = 0
    output: int = 0
    cache_write: int = 0
    cache_write_long: int = 0
    cache_read: int = 0

    def __post_init__(self):
        for f in fields(self):
            value = getattr(self, f.name)
            if not isinstance(value, int) or isinstance(value, bool) or value < 0:
                raise ValueError(f"{f.name} must be a non-negative int, got {value!r}")

    def __add__(self, other: Usage) -> Usage:
        return Usage(*(getattr(self, k) + getattr(other, k) for k in KINDS))

    @property
    def prompt(self) -> int:
        """All input tokens of the request: uncached, cache writes and cache reads."""
        return self.input + self.cache_write + self.cache_write_long + self.cache_read

    @property
    def total(self) -> int:
        return self.prompt + self.output


@dataclass(frozen=True)
class Record:
    source: str  # "<file>:<line>"
    shape: str  # claude-cli | anthropic | openai-responses | openai-chat
    model: str | None
    day: str | None  # YYYY-MM-DD (UTC) from the record itself, never from the file time
    project: str | None
    usage: Usage
    reported_cost_usd: Decimal | None = None  # cost the tool itself reports (Claude Code CLI)
    is_error: bool = False
    notes: tuple[str, ...] = field(default_factory=tuple)  # pricing caveats for this record
    inconsistent: bool = False  # the usage block contradicts itself (see notes)
    # One Usage per API request when the log breaks the record down (CLI `usage.iterations`);
    # they add up to `usage`. None: `usage` is one request, or `turns` requests not broken down.
    requests: tuple[Usage, ...] | None = None
    turns: int = 1  # API requests summed into `usage`
