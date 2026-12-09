"""The words of the bank's pages (D268, D269, D270)."""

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
        "fromFile": tr("Выписка из файла"),
        "loadFile": tr("Загрузить выписку…"),
        "chooseFiles": tr("Выберите файлы выписок банка (Excel, CSV) — или перетащите их сюда"),
        "chooseAccount": tr("— выберите счёт —"),
        "makeDrafts": tr("Создать черновики"),
        "done": tr("Готово"),
        "vat": tr("VÖEN"),
        "becomes": tr("Станет"),
        "state": tr("Состояние"),
        "reading": tr("Читаю файлы…"),
        "lineAccount": tr("Счёт: 60, 70, 68…"),
        "lineHint": tr("Enter — дальше, на сумме — провести; Esc — очистить"),
        "enterAmount": tr("Впишите сумму"),
    }
