"""The usual periods, one click each, of the period window (D105) — the program's and the
browser's take them from here: the reports' (this month… last year) and the portal's
(D53: days and weeks, the period ends today)."""

from __future__ import annotations

from datetime import date

from modern_gl.domain.period_input import Period, parse_period
from modern_gl.domain.periods import DAY, LAST_MONTH, LAST_WEEK, MONTH, WEEK, span_period
from modern_gl.i18n import N_

# what is typed for them (so the field and the window agree), the caption
PRESETS = (
    (N_("м"), N_("Этот месяц")),
    ("пм", N_("Прошлый месяц")),
    ("кв", N_("Этот квартал")),
    ("пк", N_("Прошлый квартал")),
    ("сг", N_("С начала года")),
    ("г", N_("Этот год")),
    ("пг", N_("Прошлый год")),
)
# the portal's (D53): its pages look at days and weeks, not at quarters and years
PORTAL_PRESETS = (
    (DAY, N_("Вчера")),
    (WEEK, N_("Эта неделя")),
    (LAST_WEEK, N_("Прошлая неделя")),
    (MONTH, N_("Этот месяц")),
    (LAST_MONTH, N_("Прошлый месяц")),
)

Preset = tuple[str, str, Period]  # a key, the caption (to translate), the period


def report_presets(today: date) -> list[Preset]:
    """The reports' usual periods on `today`."""
    return [
        (typed, caption, period)
        for typed, caption in PRESETS
        if (period := parse_period(typed, today)) is not None
    ]


def portal_presets(today: date) -> list[Preset]:
    """The portal's usual periods on `today`: yesterday… last month."""
    return [(span, caption, span_period(span, today)) for span, caption in PORTAL_PRESETS]
