"""Stacked bar chart of cost per day by model, written by hand (no plotting library).

The output depends only on the report, so the same logs give the same file byte for byte.
"""

from __future__ import annotations

import re
from decimal import Decimal
from xml.sax.saxutils import escape

from ..aggregate import Report
from . import usd

COLORS = ("#4e79a7", "#f28e2b", "#59a14f", "#e15759", "#76b7b2", "#edc948", "#b07aa1", "#9c755f")
BAR, GAP, LEFT, TOP, PLOT_H = 56, 28, 80, 48, 220


def render(report: Report) -> str:
    days = sorted(report.by_day)
    models = sorted(
        {m for (_d, m), b in report.by_day_model.items() if b.cost > 0},
        key=lambda m: (-report.by_model[m].cost, m),
    )
    color = {m: COLORS[i % len(COLORS)] for i, m in enumerate(models)}
    top = max([report.by_day[d].cost for d in days] + [Decimal(0)])
    scale = Decimal(PLOT_H) / top if top > 0 else Decimal(0)
    legend_w = 16 + 8 * max([len(m) for m in models] + [10])
    width = LEFT + max(len(days), 1) * (BAR + GAP) + legend_w + 24
    height = TOP + PLOT_H + 72
    base = TOP + PLOT_H
    out = [
        f'<svg xmlns="http://www.w3.org/2000/svg" width="{width}" height="{height}" '
        f'viewBox="0 0 {width} {height}" font-family="monospace" font-size="12">',
        f'<rect width="{width}" height="{height}" fill="#ffffff"/>',
        f'<text x="{LEFT}" y="24" font-size="14">Cost per day by model, USD</text>',
        f'<line x1="{LEFT - 4}" y1="{base}" x2="{width - legend_w - 16}" y2="{base}" '
        'stroke="#333333"/>',
        f'<text x="{LEFT - 8}" y="{TOP + 4}" text-anchor="end">{usd(top)}</text>',
        f'<text x="{LEFT - 8}" y="{base}" text-anchor="end">0</text>',
    ]
    for i, day in enumerate(days):
        x = LEFT + GAP // 2 + i * (BAR + GAP)
        y = Decimal(base)
        for model in models:
            bucket = report.by_day_model.get((day, model))
            if bucket is None or bucket.cost <= 0:
                continue
            h = bucket.cost * scale
            y -= h
            out.append(
                f'<rect x="{x}" y="{y:.2f}" width="{BAR}" height="{h:.2f}" '
                f'fill="{color[model]}"><title>{escape(day)} {escape(model)}: '
                f"{usd(bucket.cost)}</title></rect>"
            )
        label = day[5:] if re.fullmatch(r"\d{4}-\d\d-\d\d", day) else day
        out.append(
            f'<text x="{x + BAR // 2}" y="{base + 16}" text-anchor="middle">{escape(label)}</text>'
        )
        out.append(
            f'<text x="{x + BAR // 2}" y="{y - 4:.2f}" text-anchor="middle">'
            f"{usd(report.by_day[day].cost)}</text>"
        )
    lx = width - legend_w
    for i, model in enumerate(models):
        y = TOP + i * 18
        out.append(f'<rect x="{lx}" y="{y}" width="10" height="10" fill="{color[model]}"/>')
        out.append(f'<text x="{lx + 16}" y="{y + 10}">{escape(model)}</text>')
    if report.unpriced:
        out.append(
            f'<text x="{LEFT}" y="{base + 40}">{len(report.unpriced)} unpriced record(s) '
            "not in the bars; see the table</text>"
        )
    out.append("</svg>")
    return "\n".join(out) + "\n"
