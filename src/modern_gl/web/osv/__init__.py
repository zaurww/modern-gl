"""«Оборотно-сальдовая ведомость» in the browser (D258, D190): the trial balance and
the rows under a row."""

from __future__ import annotations

from modern_gl.i18n import tr
from modern_gl.web.osv.answers import osv_split, trial_balance
from modern_gl.web.sections import Read, Section, register


def labels() -> dict[str, str]:
    """The words of the osv pages."""
    return {
        "osv": tr("Оборотно-сальдовая ведомость"),
        "turnover": tr("Обороты"),
        "total": tr("Итого"),
        "balanced": tr("Дебет и кредит сходятся  ✓"),
        "unbalanced": tr("Дебет и кредит не сходятся"),
        "expand": tr("Развернуть"),
        "collapse": tr("Свернуть"),
        "splitBy": tr("развернуть по…"),
    }


register(
    Section(
        "osv",
        reads=(Read("osv", trial_balance, page=True), Read("split", osv_split)),
        labels=labels,
        nav=True,
    )
)
