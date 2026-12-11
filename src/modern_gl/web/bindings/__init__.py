"""«Коды привязки счетов» in the browser (D294): where each module posts by itself, as
the company says it — one page of the sidebar, a block a module. The page names no module:
a section gives its block as it registers (`sections.Bindings`), and saves it itself."""

from __future__ import annotations

from modern_gl.application.ledger import Ledger
from modern_gl.i18n import tr
from modern_gl.web.sections import Answer, Asked, Read, Section, Sent, Write, register, registered


def labels() -> dict[str, str]:
    return {
        "bindings": tr("Коды привязки счетов"),
        "bindingsHint": tr("Куда программа проводит сама. Счёт меняется щелчком по нему."),
        "bindingsEmpty": tr("Привязок пока нет"),
        "bindingWhat": tr("Что"),
        "bindingState": tr("Состояние"),
        "stateSet": tr("задано"),
        "stateAuto": tr("программа выбирает сама"),
        "stateAsk": tr("спросит при загрузке"),
        "countSet": tr("задано: {n}", n="{n}"),
        "countAuto": tr("программа сама: {n}", n="{n}"),
        "countAsk": tr("спросит: {n}", n="{n}"),
    }


def page(asked: Asked) -> Answer:
    """Every section's block, in the order of the sections."""
    view = asked.view
    ledger = Ledger(view.conn)
    return {
        "blocks": [
            {"section": s.name, **s.bindings.read(ledger, view.company_id)}
            for s in registered()
            if s.bindings is not None
        ]
    }


def save(sent: Sent) -> Answer:
    """A block saved by its own section; a section without a block — an error of the form."""
    owner = next((s for s in registered() if s.name == sent.params["section"] and s.bindings), None)
    if owner is None or owner.bindings is None:
        raise ValueError(tr("Неверные данные формы"))
    with sent.ledger() as (ledger, company_id):
        return owner.bindings.save(ledger, company_id, sent.data)


register(
    Section(
        "bindings",
        reads=(Read("bindings", page, page=True),),
        writes=(Write("bindings/{section}", save),),
        labels=labels,
        nav=True,
        settings=True,
    )
)
