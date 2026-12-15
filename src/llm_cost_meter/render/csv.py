"""CSV with one row per group key; costs with 6 decimal places."""

from __future__ import annotations

import csv
import io

from ..aggregate import Report
from . import usd

HEADER = (
    "group",
    "key",
    "records",
    "errors",
    "unpriced",
    "input",
    "output",
    "cache_write",
    "cache_write_long",
    "cache_read",
    "cost_usd",
    "cost_usd_where_reported",
    "reported_cost_usd",
)


def render(report: Report) -> str:
    buf = io.StringIO()
    writer = csv.writer(buf, lineterminator="\n")
    writer.writerow(HEADER)
    groups = [("total", {"all": report.total})]
    groups += [("model", report.by_model), ("day", report.by_day), ("project", report.by_project)]
    for group, buckets in groups:
        for key in sorted(buckets):
            b, u = buckets[key], buckets[key].usage
            writer.writerow(
                (
                    group,
                    key,
                    b.records,
                    b.errors,
                    b.unpriced,
                    u.input,
                    u.output,
                    u.cache_write,
                    u.cache_write_long,
                    u.cache_read,
                    "" if b.priced_cost is None else usd(b.cost, 6),
                    "" if b.computed_where_reported is None else usd(b.computed_where_reported, 6),
                    "" if b.reported is None else usd(b.reported, 6),
                )
            )
    return buf.getvalue()
