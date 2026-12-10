"""The period window of the browser's pages (D105): its usual periods and its months —
the same as the program's (`domain.period_presets`)."""

from __future__ import annotations

from modern_gl.domain.dates import month_short, month_title
from modern_gl.domain.period_input import Period
from modern_gl.i18n import tr


def presets(found: list[tuple[str, str, Period]]) -> list[dict[str, str]]:
    """The usual periods of the window, one click each: the caption and the dates."""
    return [
        {"caption": tr(caption), "from": first.isoformat(), "to": last.isoformat()}
        for _key, caption, (first, last) in found
    ]


def calendar() -> dict[str, list[str]]:
    """The months of the window — short in its grid (the same in every language, D129),
    long in the field: «Oktyabr 2026» without the year is «Oktyabr»."""
    return {
        "monthsShort": [month_short(m) for m in range(1, 13)],
        "months": [month_title(f"2000-{m:02d}")[:-5] for m in range(1, 13)],
    }
