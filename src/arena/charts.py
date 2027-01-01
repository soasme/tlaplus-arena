"""Charts as inline SVG, drawn from the data when the site is built.

Colors are CSS classes, so a chart follows the page's light or dark theme.
Every mark has a `data-tip`, which site.js shows on hover and keyboard focus;
every chart sits beside a table with the same numbers. Rows are drawn winner first.
"""

from __future__ import annotations

import html

from . import order

e = html.escape
WIDTH = 640
LABEL = 112  # the left column of names
ROW = 30


def legend(names: dict[str, str]) -> str:
    """A legend of `class: name`, in the order the parts are drawn."""
    return '<div class="legend">' + "".join(f'<span><i class="{c}"></i>{e(n)}</span>' for c, n in names.items()) + "</div>"


def figure(title: str, svg: str, caption: str = "", key: str = "") -> str:
    cap = f'<figcaption class="muted">{caption}</figcaption>' if caption else ""
    return f'<figure class="chart"><div class="chart-title">{e(title)}</div>{key}{svg}{cap}</figure>'


def _svg(height: int, body: str, label: str) -> str:
    return (
        f'<svg viewBox="0 0 {WIDTH} {height}" width="100%" role="img" aria-label="{e(label)}" '
        f'preserveAspectRatio="xMinYMin meet">{body}</svg>'
    )


def _name(y: float, text: str) -> str:
    return f'<text class="t-label" x="0" y="{y:.1f}" dominant-baseline="middle">{e(text)}</text>'


def _share(parts: dict[str, int]) -> float:
    return next(iter(parts.values())) / (sum(parts.values()) or 1)


def segmented(rows: list[tuple[str, dict[str, int]]], names: dict[str, str], label: str) -> str:
    """One 100% bar per row, split into its parts; the first part's share is printed at the end, highest first.

    `names` maps each part's CSS class to its name, in drawing order.
    """
    rows = sorted(rows, key=lambda r: (-_share(r[1]), order.name(r[0])))
    span = WIDTH - LABEL - 64
    body = []
    for i, (row, parts) in enumerate(rows):
        y = 8 + i * ROW
        total = sum(parts.values())
        body.append(_name(y + 6, row))
        x = float(LABEL)
        for cls, n in parts.items():
            if not n:
                continue
            w = span * n / total
            tip = f"{row}: {names[cls]} {n:,} of {total:,} ({100 * n / total:.1f}%)"
            body.append(
                f'<rect class="{cls} mark" x="{x:.1f}" y="{y}" width="{max(w - 2, 1):.1f}" height="12" rx="3" '
                f'tabindex="0" data-tip="{e(tip)}"/>'
            )
            x += w
        share = f"{100 * _share(parts):.1f}%" if total else "—"
        body.append(f'<text class="t-value" x="{WIDTH}" y="{y + 6}" text-anchor="end" dominant-baseline="middle">{share}</text>')
    return _svg(len(rows) * ROW + 6, "".join(body), label)


def counts(rows: list[tuple[str, dict[str, int]]], names: dict[str, str], label: str) -> str:
    """One bar per row, its parts stacked by count on a shared scale; the total is printed at the end, lowest first."""
    rows = sorted(rows, key=lambda r: (sum(r[1].values()), order.name(r[0])))
    top = max((sum(p.values()) for _, p in rows), default=0) or 1
    span = WIDTH - LABEL - 48
    body = []
    for i, (row, parts) in enumerate(rows):
        y = 8 + i * ROW
        body.append(_name(y + 6, row))
        x = float(LABEL)
        for cls, n in parts.items():
            if not n:
                continue
            w = span * n / top
            body.append(
                f'<rect class="{cls} mark" x="{x:.1f}" y="{y}" width="{max(w - 2, 1):.1f}" height="12" rx="3" '
                f'tabindex="0" data-tip="{e(f"{row}: {n} {names[cls]}")}"/>'
            )
            x += w
        body.append(f'<text class="t-value" x="{x + 6:.1f}" y="{y + 6}" dominant-baseline="middle">{sum(parts.values())}</text>')
    return _svg(len(rows) * ROW + 6, "".join(body), label)


def bars(
    rows: list[tuple[str, float | None, str]], label: str, *, higher: bool = False, cls: str = "s-1", scale: bool = False
) -> str:
    """One bar per row from zero, its formatted value printed at its end; a row without a value is left out.

    Rows go lowest first, or highest first when `higher` is better. When `scale` is true, bars shift from
    green (best) to red (worst) by rank position.
    """
    rows = sorted((r for r in rows if r[1] is not None), key=lambda r: (-(r[1] or 0) if higher else r[1] or 0, order.name(r[0])))
    top = max((v for _, v, _ in rows if v), default=0) or 1
    span = WIDTH - LABEL - 72
    body = []
    n = len(rows)
    for i, (row, v, text) in enumerate(rows):
        y = 8 + i * ROW
        body.append(_name(y + 6, row))
        w = span * (v or 0) / top
        if v:  # a zero draws only its value
            if scale:
                hue = round(140 * (1 - (i / (n - 1) if n > 1 else 0)))
                paint = f'class="mark" style="fill: hsl({hue}, var(--ramp-s), var(--ramp-l))"'
            else:
                paint = f'class="{cls} mark"'
            body.append(
                f'<rect {paint} x="{LABEL}" y="{y}" width="{max(w, 2):.1f}" height="12" rx="3" '
                f'tabindex="0" data-tip="{e(f"{row}: {text}")}"/>'
            )
        body.append(f'<text class="t-value" x="{LABEL + w + 6:.1f}" y="{y + 6}" dominant-baseline="middle">{e(text)}</text>')
    return _svg(len(rows) * ROW + 6, "".join(body), label)
