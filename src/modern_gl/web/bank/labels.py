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
        "removeLoaded": tr("Удалить загруженное за период…"),
        "removeLoadedAsk": tr(
            "Удалить строки, загруженные из банка и с портала, за {period}? Введённые вручную "
            "останутся, остальные удалятся совсем — потом загрузите выписку заново.",
            period="{period}",
        ),
        "yes": tr("Да"),
        "no": tr("Нет"),
        "portalReads": tr("Читаю портал…"),
        "seconds": tr("{n} с", n="{n}"),
        "portalWaits": tr(
            "Жду вход на портал: поверх браузера открылось отдельное окно «Вход на портал "
            "e-taxes» — войдите в нём (ASAN İmza) и выберите фирму, окно закроется само."
        ),
        "loadAgain": tr(
            "Период уже загружен: загрузка снова ничего не задвоит — добавятся только новые "
            "операции."
        ),
        "loadFile": tr("Загрузить выписку…"),
        "chooseFiles": tr("Выберите файлы выписок банка (Excel, CSV) — или перетащите их сюда"),
        "chooseAccount": tr("— выберите счёт —"),
        "makeDrafts": tr("Создать черновики"),
        "done": tr("Готово"),
        "vat": tr("VÖEN"),
        "becomes": tr("Станет"),
        "state": tr("Состояние"),
        "reading": tr("Читаю файлы…"),
        "lineAccount": tr("Счёт: поставщик, покупатель, налог…"),
        "changeAccount": tr("Другой счёт — для всех операций этого контрагента"),
        "kind": tr("Вид"),
        "changeKind": tr("Вид — для всех операций этого контрагента; счёт — по виду"),
        "invoices": tr("E-qaimə"),
        "newKind": tr("+ Новый вид…"),
        "tickAll": tr("Отметить все / снять все"),
        "makeOwn": tr("Создать этот счёт — строка пройдёт"),
        "cancel": tr("Отмена"),
        "makeOwnShort": tr("+ Создать счёт"),
        "kindName": tr("Название вида: аренда, капвложения…"),
        "kindAccount": tr("Счёт вида — пусто: как у группы"),
        "lineHint": tr("Enter — дальше, на сумме — провести; Esc — очистить"),
        "addLine": tr("+ Добавить строку вручную"),
        "enterAmount": tr("Впишите сумму"),
        "newAccount": tr("Новый счёт"),
        "accountKind": tr("Вид"),
        "iban": tr("IBAN"),
        "accountCurrency": tr("Валюта"),
        "accountName": tr("Название"),
        "nameHint": tr("Пусто — по банку из IBAN и валюте"),
        "cardDigits": tr("Последние 4 цифры карты"),
        "add": tr("Добавить"),
        **split_labels(),
    }


def split_labels() -> dict[str, str]:
    """The words of a line split into parts (D283)."""
    return {
        "split": tr("Разделить"),
        "splitTitle": tr("Разделить строку банка на части"),
        "splitLeft": tr("Осталось разнести {x}", x="{x}"),
        "splitOver": tr("Лишнее {x}", x="{x}"),
        "splitFits": tr("Сходится с суммой банка"),
        "splitHint": tr("Уменьшите сумму — остаток перейдёт в новую часть"),
        "addPart": tr("+ Ещё часть"),
        "removePart": tr("Убрать часть"),
        "partMemo": tr("Что оплачено"),
        "sum": tr("Сумма"),
        "save": tr("Сохранить"),
        "takeOffer": tr("Разделить так"),
        "splitUndo": tr("Как было"),
    }
