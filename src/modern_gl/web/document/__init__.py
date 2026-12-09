"""A document of the journal in the browser (D258, D259, D266, D267): seen, entered,
copied, unposted, deleted — each a `Ledger` scenario; the form's cells ask `web.cells`."""

from __future__ import annotations

from modern_gl.i18n import tr
from modern_gl.web.document import answers as a
from modern_gl.web.sections import Read, Section, Write, register


def labels() -> dict[str, str]:
    """The words of a document's page and its form."""
    return {
        "document": tr("Документ"),
        "debitFull": tr("Дебет"),
        "creditFull": tr("Кредит"),
        "newDocument": tr("Новый документ"),
        "post": tr("Провести"),
        "copy": tr("Копировать"),
        "more": tr("Ещё"),
        "unpost": tr("Отменить проведение"),
        "delete": tr("Удалить"),
        "cancel": tr("Отмена"),
        "reason": tr("Причина"),
        "unpostAsk": tr("Отменить проведение документа №{n}?", n="{n}"),
        "deleteDraftAsk": tr("Удалить черновик №{n}?", n="{n}"),
        "deletePostedAsk": tr(
            "Удалить проведённый документ №{n}? Его проводки исчезнут из отчётов, "
            "а полная копия останется в журнале действий.",
            n="{n}",
        ),
        "saveDraft": tr("Сохранить черновик"),
        "subconto": tr("Субконто"),
        "quantity": tr("Кол-во"),
        "currency": tr("Валюта"),
        "inCurrency": tr("В валюте"),
        "rate": tr("Курс"),
        "invoice": tr("E-qaimə"),
        "invoiceNumber": tr("Номер «{name}»", name="{name}"),
        "addLine": tr("Добавить строку"),
        "removeLine": tr("Удалить строку"),
        "noMatches": tr("Ничего не найдено"),
        "addValue": tr("+ Добавить «{name}» в «{kind}»", name="{name}", kind="{kind}"),
        "draft": tr("Черновик"),
        "preview": tr("Проводки"),
        "previewHint": tr("F7 — проводки документа"),
        "willPost": tr("Проведётся  ✓"),
        "wontPost": tr("не проведётся"),
        "restored": tr("Восстановлен несохранённый ввод — Ctrl+Z вернёт сохранённое"),
    }


register(
    Section(
        "document",
        reads=(
            Read("doc/new", a.new_document, page=True, writable=True),
            Read("doc/{number:int}", a.document, page=True),
        ),
        writes=(
            Write("doc", a.save),
            Write("doc/check", a.check),
            Write("doc/paste", a.paste),
            Write("doc/unpost", a.unpost),
            Write("doc/delete", a.delete),
        ),
        labels=labels,
    )
)
