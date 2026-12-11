"""The words of the bank's pages (D268, D269, D270)."""

from __future__ import annotations

from modern_gl.i18n import tr
from modern_gl.web.bank.waiting import cause_labels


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
        "drafts": tr("Черновик"),
        "allLines": tr("Все строки за период"),
        "recheck": tr("Проверить заново"),
        "onlyShown": tr("Показаны только:"),
        "showAllLines": tr("показать все"),
        **cause_labels(),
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
        "done": tr("Готово"),
        "vat": tr("VÖEN"),
        "becomes": tr("Станет"),
        "state": tr("Состояние"),
        "reading": tr("Читаю файлы…"),
        "lineAccount": tr("Счёт: поставщик, покупатель, налог…"),
        "changeAccount": tr("Другой счёт — для всех операций этого контрагента"),
        "kind": tr("Вид"),
        "changeKind": tr("Вид — для всех операций этого контрагента; счёт — по виду"),
        "newKind": tr("+ Новый вид…"),
        "tickAll": tr("Отметить все / снять все"),
        "makeOwn": tr("Создать этот счёт — строка пройдёт"),
        "makeOwnShort": tr("+ Создать счёт"),
        "kindName": tr("Название вида: аренда, капвложения…"),
        "kindAccount": tr("Счёт вида — пусто: как у группы"),
        "lineHint": tr("Enter — дальше, на сумме — провести; Esc — очистить"),
        "enterAmount": tr("Впишите сумму"),
        "newAccount": tr("Новый счёт"),
        "accountKind": tr("Вид"),
        "iban": tr("IBAN"),
        "accountCurrency": tr("Валюта"),
        "accountName": tr("Название"),
        "nameHint": tr("Пусто — по банку из IBAN и валюте"),
        "cardDigits": tr("Последние 4 цифры карты"),
        "add": tr("Добавить"),
        "offsetAdvances": tr("Зачесть авансы…"),
        "offset": tr("Зачесть"),
        "noAdvances": tr("Авансов к зачёту нет."),
        "advanceLine": tr("{account}: аванс {amount}", account="{account}", amount="{amount}"),
        "noUnpaid": tr("неоплаченных e-qaimə нет"),
        **split_labels(),
        **marked_labels(),
        **newcomer_labels(),
        **review_labels(),
    }


def review_labels() -> dict[str, str]:
    """The portal's operations looked through by counterparty, and what came of it (D290)."""
    return {
        "withPortal": tr("Сверка с порталом"),
        "reviewAll": tr("Все: {n}", n="{n}"),
        "reviewDoubts": tr("Проверьте: {n}", n="{n}"),
        "reviewWithout": tr("Без e-qaimə: {n}", n="{n}"),
        "toCheck": tr("Проверьте"),
        "theRest": tr("Остальные контрагенты"),
        "operationsCount": tr("Операций"),
        "withoutInvoice": tr("без e-qaimə: {n}", n="{n}"),
        "noInvoice": tr("без e-qaimə"),
        "allRight": tr("Всё верно"),
        "leaveOut": tr("Не загружать"),
        "takeBack": tr("Вернуть"),
        "notLoaded": tr("не загружаем"),
        "leftSome": tr("не загружаем: {n}", n="{n}"),
        "markedKindAsk": tr("Вид для отмеченных…"),
        "markedAccountAsk": tr("Счёт для отмеченных…"),
        "markedFolderAsk": tr("Группа для отмеченных…"),
        "chooseFolder": tr("— выберите группу —"),
        "newFolder": tr("Новая группа…"),
        "folderName": tr("Название группы"),
        "folderHint": tr("Счёт группы задаётся в «Коды привязки счетов»."),
        "reviewMarkedHint": tr(
            "Отмечено контрагентов: {n}. Применится ко всем их операциям.", n="{n}"
        ),
        "postCount": tr("Провести: {n}", n="{n}"),
        "byParty": tr("По контрагентам"),
        "byLine": tr("По строкам"),
        "showAll": tr("Показать все операции: {n}", n="{n}"),
        "hideAll": tr("Скрыть операции"),
        "openingTaken": tr("Начальный остаток введён."),
        "openingBack": tr("Убрать остаток"),
    }


def newcomer_labels() -> dict[str, str]:
    """What a newcomer is told (2026-12-10, D284): an empty place says what to do, an
    empty cell offers its choice, the rare is named in «⋯»."""
    return {
        "handLine": tr("Добавить строку вручную"),
        "chooseInvoice": tr("Выбрать e-qaimə"),
        "bankClosing": tr("Остаток по банку на конец"),
        "portalClosing": tr("Остаток по порталу на конец"),
        "toCheckHint": tr("без ответа операция не проводится — ждёт черновиком"),
        "portalClosingHint": tr("с портала"),
        "previousStatement": tr("Предыдущая выписка"),
        "nextStatement": tr("Следующая выписка"),
        "bankClosingHint": tr("из выписки банка"),
        "uncheckedLegend": tr(
            "С полосой слева — проведено загрузкой и ещё не проверено: {n}.", n="{n}"
        ),
        "uncheckedHow": tr("Проверили — отметьте строки галочкой и выберите «Проверено»."),
        "postDraft": tr("Провести"),
        "answerTitle": tr("Что оплачено этой строкой"),
        "cashLine": tr("Операция кассы"),
        "draftsOnly": tr("Не проводить — создать черновики"),
        "chooseKind": tr("— выберите вид —"),
        "chooseLineAccount": tr("Выбрать счёт…"),
        "accountOfParty": tr("Счёт — для всех строк этого контрагента"),
        "noStatements": tr("выписок ещё нет"),
        "emptyBank": tr(
            "Выписок за этот период нет. Скачайте выписку в интернет-банке (Excel) и нажмите "
            "«Загрузить выписку…»."
        ),
        "emptyDeposit": tr(
            "Операций за этот период нет. «Загрузить с портала» прочитает депозитный счёт "
            "ƏDV на портале e-taxes."
        ),
        "emptyCash": tr(
            "Операций кассы за этот период нет. «Операция кассы» — записать приход или расход."
        ),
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
        "takeOffer": tr("Разделить так"),
        "splitUndo": tr("Как было"),
        "reconciledTitle": tr("Сверка с порталом"),
        "markReconciled": tr("Отметить сверенным"),
        "reconciledAlready": tr("Период отмечен сверенным"),
        "whatDiffers": tr("Что отличается"),
        "ratesMenu": tr("Курсы валют…"),
        "ratesTitle": tr("Курсы валют"),
        "loadRates": tr("Загрузить курсы ЦБА"),
        "ratesToLoad": tr("За этот период нет курса ЦБА — дней: {n}", n="{n}"),
        "ratesLoaded": tr("Курсы ЦБА за этот период уже загружены"),
        "ratesNeeded": tr("Операции в валюте без курса своего дня — дней: {n}", n="{n}"),
        "noCurrencies": tr("У компании нет валют, кроме маната"),
        "rateCurrency": tr("Валюта"),
        "rateValue": tr("Курс"),
        "rateSource": tr("Откуда"),
        "noRate": tr("курса нет"),
        "rateByHand": tr("Курс вручную"),
        "accountDetails": tr("Реквизиты счёта…"),
        "accountClosed": tr("Счёт закрыт"),
        "closedHint": tr("Закрытый счёт остаётся в списке — в конце своей группы"),
        "editLine": tr("Изменить"),
        "editTitle": tr("Исправить строку №{n}", n="{n}"),
        "amountByBank": tr("Сумму сказал банк — она не меняется"),
        "amountInParts": tr("Строка разделена на части — сумму меняйте в «Разделить»"),
    }


def marked_labels() -> dict[str, str]:
    """The words of the search and of the marked lines of a statement (D256, D243)."""
    return {
        "lineSearch": tr("Поиск: имя, VÖEN, сумма"),
        "lineSearchHint": tr(
            "Несколько слов — строки со всеми сразу; «-AA» — без строк с «AA». Esc очищает"
        ),
        "tickFound": tr("Отметить найденные: {n}", n="{n}"),
        "markedCount": tr("Отмечено: {n}", n="{n}"),
        "unmark": tr("Снять отметки"),
        "markedPost": tr("Провести отмеченные"),
        "markedUnpost": tr("Вернуть отмеченные в черновики"),
        "markedChecked": tr("Проверено — снять полосу"),
        "markedMove": tr("Перенести отмеченные на другой счёт…"),
        "markedAccount": tr("Сменить счёт у отмеченных…"),
        "markedNotThis": tr("Не этот счёт — убрать отмеченные"),
        "accountNow": tr("Счёт сейчас"),
        "markedCounterparty": tr("Сменить контрагента у отмеченных…"),
        "markedKind": tr("Сменить вид операции у отмеченных…"),
        "markedValue": tr("Статья, договор у отмеченных…"),
        "markedDelete": tr("Удалить отмеченные  Del"),
        "markedDuplicates": tr("Удалить как дубли — загружены дважды"),
        "markedHint": tr(
            "Отмечено операций: {n}. Каждая сохранит номер и статус, проведённая будет "
            "проведена заново; прежний вид — в журнале действий.",
            n="{n}",
        ),
        "markedKindHint": tr(
            "Строки уйдут на счёт вида (60, 62, 70…), «Прочее» оставит их как есть."
        ),
        "markedValueHint": tr("Строкам, у счёта которых нет справочника, — нет."),
        "markedNoDirectories": tr("У счетов отмеченных строк нет справочников"),
        "notChanged": tr("Ничего не изменено: {e}", e="{e}"),
        "operationKind": tr("Вид операции"),
        "directory": tr("Справочник"),
        "element": tr("Элемент"),
        "apply": tr("Применить"),
        "undo": tr("Отменить"),
        "restore": tr("Восстановить"),
        "restoreMarked": tr("Восстановить отмеченные"),
        "isDuplicate": tr("Это дубль — не нужна"),
        "notDuplicate": tr("Не дубль: вернуть в недостающие"),
        "removedLine": tr("Удалена"),
        "removedDuplicate": tr("Удалена · дубль"),
    }
