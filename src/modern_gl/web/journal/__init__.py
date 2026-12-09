"""«Журнал» in the browser (D258): the documents of the period, by a search."""

from __future__ import annotations

from modern_gl.i18n import tr
from modern_gl.web.journal.answers import journal
from modern_gl.web.sections import Read, Section, register


def labels() -> dict[str, str]:
    """The words of the journal pages."""
    return {
        "journal": tr("Журнал"),
        "status": tr("Статус"),
        "search": tr("Поиск"),
        "addDocument": tr("+ Документ"),
    }


register(Section("journal", reads=(Read("journal", journal, page=True),), labels=labels, nav=True))
