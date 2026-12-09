"""The words of the bank's pages (D268)."""

from __future__ import annotations

from modern_gl.i18n import tr


def labels() -> dict[str, str]:
    """The words of the bank's pages."""
    return {
        "bank": tr("Банк и касса"),
        "lastStatement": tr("Последняя выписка"),
        "withBank": tr("Сверка с банком"),
        "remainder": tr("Остаток"),
        "statement": tr("Выписка"),
        "atStart": tr("На начало"),
        "moneyIn": tr("Приход"),
        "moneyOut": tr("Расход"),
        "atEnd": tr("На конец"),
        "lines": tr("Строк"),
        "counterparty": tr("Контрагент"),
        "purpose": tr("Назначение"),
    }
