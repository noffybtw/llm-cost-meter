"""Dated price table (TOML, stdlib tomllib). Rates are USD per million tokens, kept as Decimal."""

from __future__ import annotations

import datetime as dt
import re
import tomllib
from dataclasses import dataclass
from decimal import Decimal, InvalidOperation
from importlib import resources
from pathlib import Path

from .records import KINDS

DATE_SUFFIX = re.compile(r"-\d{8}$")


class PriceError(ValueError):
    """The price file is malformed."""


@dataclass(frozen=True)
class Rates:
    input: Decimal
    output: Decimal
    cache_write: Decimal
    cache_write_long: Decimal
    cache_read: Decimal


@dataclass(frozen=True)
class Price:
    id: str
    provider: str
    rates: Rates
    source_url: str
    retrieved: dt.date
    long_prompt_over: int | None = None  # prompt tokens above this use long_rates
    long_rates: Rates | None = None  # None with long_prompt_over set: long prompts unpriced


def _rates(table: dict, where: str) -> Rates:
    values = {}
    for kind in KINDS:
        raw = table.get(kind)
        if not isinstance(raw, str):
            raise PriceError(f"{where}: {kind} must be a decimal string, got {raw!r}")
        try:
            value = Decimal(raw)
        except InvalidOperation:
            raise PriceError(f"{where}: {kind} is not a number: {raw!r}") from None
        if not value.is_finite() or value < 0:
            raise PriceError(f"{where}: {kind} must be a non-negative number, got {raw!r}")
        values[kind] = value
    return Rates(**values)


def parse_prices(text: str) -> dict[str, Price]:
    try:
        data = tomllib.loads(text)
    except tomllib.TOMLDecodeError as exc:
        raise PriceError(f"not valid TOML: {exc}") from None
    table: dict[str, Price] = {}
    for n, row in enumerate(data.get("model", []), 1):
        mid = row.get("id")
        where = f"model #{n} ({mid})"
        if not isinstance(mid, str) or not mid:
            raise PriceError(f"model #{n}: missing id")
        if mid in table:
            raise PriceError(f"{where}: duplicate id")
        url, retrieved = row.get("source_url"), row.get("retrieved")
        if not isinstance(url, str) or not url.startswith("https://"):
            raise PriceError(f"{where}: source_url must be an https URL")
        if not isinstance(retrieved, dt.date):
            raise PriceError(f"{where}: retrieved must be a TOML date")
        over = row.get("long_prompt_over")
        if over is not None and (not isinstance(over, int) or over <= 0):
            raise PriceError(f"{where}: long_prompt_over must be a positive integer")
        long_table = row.get("long_prompt")
        if long_table is not None and over is None:
            raise PriceError(f"{where}: long_prompt rates need long_prompt_over")
        table[mid] = Price(
            id=mid,
            provider=str(row.get("provider", "")),
            rates=_rates(row, where),
            source_url=url,
            retrieved=retrieved,
            long_prompt_over=over,
            long_rates=_rates(long_table, f"{where} long_prompt") if long_table else None,
        )
    return table


def load_prices(path: Path | None = None) -> dict[str, Price]:
    """Prices from `path`, or the table shipped with the package."""
    if path is None:
        text = resources.files(__package__).joinpath("prices.toml").read_text(encoding="utf-8")
    else:
        text = path.read_text(encoding="utf-8")
    return parse_prices(text)


def find(table: dict[str, Price], model: str | None) -> Price | None:
    """Exact id first; then the same id without a -YYYYMMDD snapshot suffix on either side."""
    if not model:
        return None
    if model in table:
        return table[model]
    base = DATE_SUFFIX.sub("", model)
    for mid, price in table.items():
        if DATE_SUFFIX.sub("", mid) == base:
            return price
    return None
