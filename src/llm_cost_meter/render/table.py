"""Plain text report for the terminal."""

from __future__ import annotations

from ..aggregate import Bucket, Report
from . import usd

COLUMNS = ("records", "input", "output", "cache write", "cache read", "cost USD", "unpriced")


def _row(key: str, b: Bucket, width: int, reported: bool) -> str:
    u = b.usage
    cells = [
        str(b.records),
        str(u.input),
        str(u.output),
        str(u.cache_write + u.cache_write_long),
        str(u.cache_read),
        usd(b.priced_cost),
        str(b.unpriced),
    ]
    if reported:
        cells += [usd(b.computed_where_reported), usd(b.reported)]
    line = key.ljust(width) + "".join(c.rjust(13) for c in cells[:7])
    if reported:
        line += cells[7].rjust(21) + cells[8].rjust(13)
    return line


def _section(title: str, groups: dict[str, Bucket], total: Bucket, reported: bool) -> list[str]:
    width = max([len(k) for k in groups] + [len(title), 5]) + 2
    head = title.ljust(width) + "".join(c.rjust(13) for c in COLUMNS)
    if reported:
        head += "cost where reported".rjust(21) + "reported USD".rjust(13)
    lines = [head, "-" * len(head)]
    lines += [_row(k, groups[k], width, reported) for k in sorted(groups)]
    lines.append(_row("total", total, width, reported))
    return lines


def render(report: Report) -> str:
    reported = report.total.reported is not None
    out = ["Cost from prices.toml, standard rates; unpriced records add nothing to cost USD."]
    if reported:
        out.append(
            "reported USD = cost the Claude Code CLI reported (API-equivalent, not money paid "
            "under a subscription);"
        )
        out.append(
            "cost where reported = cost USD of only the records that carry a reported cost "
            "(- if one of them is unpriced)."
        )
    for title, groups in (
        ("model", report.by_model),
        ("day", report.by_day),
        ("project", report.by_project),
    ):
        out += [""] + _section(title, groups, report.total, reported)
    if report.unpriced:
        out += ["", f"Unpriced records: {len(report.unpriced)}"]
        for p in report.unpriced:
            rec = p.record
            out.append(f"  {rec.source}  {rec.model or '-'}  {p.unpriced_reason}")
    if report.noted:
        out += ["", f"Priced with a caveat: {len(report.noted)}"]
        for p in report.noted:
            out.append(f"  {p.record.source}  {p.record.model or '-'}  {'; '.join(p.notes)}")
    if report.warnings:
        out += ["", f"Skipped lines: {len(report.warnings)}"]
        for w in report.warnings:
            out.append(f"  {w.source}  {w.kind}: {w.message}")
    return "\n".join(out) + "\n"
