"""Sum priced records by model, day and project; keep unpriced and doubtful records listed."""

from __future__ import annotations

from dataclasses import dataclass, field
from decimal import Decimal

from .calc import Priced
from .parsers import STRICT_KINDS, LogWarning
from .records import Usage

NO_MODEL = "(no model)"
NO_DAY = "(no date)"
NO_PROJECT = "(no project)"


@dataclass
class Bucket:
    records: int = 0
    errors: int = 0
    unpriced: int = 0
    usage: Usage = field(default_factory=Usage)
    cost: Decimal = Decimal(0)  # priced records only; unpriced ones are counted, not guessed
    reported: Decimal | None = None  # sum of the cost the tool reported, where it did
    # computed cost of the same records that carry a reported cost, so the two compare like
    # with like; None when one of them is unpriced (the comparison would be incomplete)
    cost_beside_reported: Decimal | None = None
    reported_unpriced: int = 0

    def add(self, item: Priced) -> None:
        rec = item.record
        self.records += 1
        self.errors += rec.is_error
        self.usage = self.usage + rec.usage
        if item.cost is None:
            self.unpriced += 1
        else:
            self.cost += item.cost
        if rec.reported_cost_usd is not None:
            self.reported = (self.reported or Decimal(0)) + rec.reported_cost_usd
            if item.cost is None:
                self.reported_unpriced += 1
            else:
                self.cost_beside_reported = (self.cost_beside_reported or Decimal(0)) + item.cost

    @property
    def priced_cost(self) -> Decimal | None:
        """Cost of the priced records; None when every record in the bucket is unpriced."""
        return None if self.records and self.unpriced == self.records else self.cost

    @property
    def computed_where_reported(self) -> Decimal | None:
        """Computed cost of the records with a reported cost; None if not all of them priced."""
        if self.reported is None or self.reported_unpriced:
            return None
        return self.cost_beside_reported or Decimal(0)


@dataclass
class Report:
    total: Bucket = field(default_factory=Bucket)
    by_model: dict[str, Bucket] = field(default_factory=dict)
    by_day: dict[str, Bucket] = field(default_factory=dict)
    by_project: dict[str, Bucket] = field(default_factory=dict)
    by_day_model: dict[tuple[str, str], Bucket] = field(default_factory=dict)  # for the chart
    unpriced: list[Priced] = field(default_factory=list)
    noted: list[Priced] = field(default_factory=list)  # priced with a caveat
    warnings: list[LogWarning] = field(default_factory=list)

    def strict_failures(self) -> list[str]:
        """Reasons `--strict` exits non-zero: anything that makes the total doubtful.

        Every caveat counts: each one says the cost may be wrong (a rate not applied, a
        lifetime or tier guessed, a usage block that contradicts itself).
        """
        out = [f"{p.record.source}: unpriced ({p.unpriced_reason})" for p in self.unpriced]
        out += [
            f"{p.record.source}: "
            f"{'inconsistent usage' if p.record.inconsistent else 'caveat'} ({'; '.join(p.notes)})"
            for p in self.noted
        ]
        out += [f"{w.source}: {w.message}" for w in self.warnings if w.kind in STRICT_KINDS]
        return out


def aggregate(items: list[Priced], warnings: list[LogWarning] | None = None) -> Report:
    report = Report(warnings=list(warnings or []))
    for item in items:
        rec = item.record
        report.total.add(item)
        for groups, key in (
            (report.by_model, rec.model or NO_MODEL),
            (report.by_day, rec.day or NO_DAY),
            (report.by_project, rec.project or NO_PROJECT),
        ):
            groups.setdefault(key, Bucket()).add(item)
        day_model = (rec.day or NO_DAY, rec.model or NO_MODEL)
        report.by_day_model.setdefault(day_model, Bucket()).add(item)
        if item.cost is None:
            report.unpriced.append(item)
        if item.notes:
            report.noted.append(item)
    return report
