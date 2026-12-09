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
        "fromPortal": tr("ƏDV depozit с портала"),
        "loadPortal": tr("Загрузить с портала"),
        "portalWaits": tr("Ждём вход на портал от расширения E-Taxes Reporter…"),
        "noExtension": tr(
            "Нет расширения E-Taxes Reporter: оно передаёт программе вход на портал. "
            "Установите или обновите его в Chrome и обновите эту страницу."
        ),
        "otherFirm": tr(
            "Портал открыт для другой фирмы ({firm}). Выберите на портале фирму с VÖEN {own}.",
            firm="{firm}",
            own="{own}",
        ),
        "notSignedIn": tr(
            "Нет входа на портал: откройте new.e-taxes.gov.az в Chrome, войдите (ASAN İmza) "
            "и выберите компанию."
        ),
        "loadAgain": tr(
            "Период уже загружен: загрузка снова ничего не задвоит — добавятся только новые "
            "операции."
        ),
        "portalReading": tr("Читаю портал…"),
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
