"""The company's own kinds of bank operations in the browser (D282): offered in the portal's
list under their nature, a new one added from it — `application.bank.operation_types`
decides; here only JSON."""

from __future__ import annotations

from collections.abc import Callable, Mapping, Sequence
from typing import Any

from modern_gl.application.bank.deposit_words import deposit_kinds
from modern_gl.application.bank.operation_types import OperationType, operation_types
from modern_gl.application.ledger import Ledger
from modern_gl.i18n import tr

OWN = "#"  # a value of the page: «#12» — the company's own kind 12, else a nature


Words = Callable[[str], list[tuple[str, str]]]  # the way → the kinds with their words


def options(
    direction: str, own: Sequence[OperationType], of: Words = deposit_kinds
) -> list[dict[str, str]]:
    """What an operation going this way may be: each nature, the company's kinds under it;
    `of` — the kinds of the account loaded (the ƏDV deposit's; a bank statement's)."""
    out = []
    for nature, words in of(direction):
        out.append({"kind": nature, "label": words})
        out += [
            {"kind": f"{OWN}{t.id}", "label": f"{words} · {t.name}"}
            for t in own
            if t.nature == nature
        ]
    return out


def said(value: object) -> str | int:
    """A kind the page sent: the company's own (its id) or a nature."""
    text = str(value)
    if text.startswith(OWN):
        try:
            return int(text[len(OWN) :])
        except ValueError as e:
            raise ValueError(tr("Неверный тип операции")) from e
    return text


def company_types(ledger: Ledger, company_id: int) -> list[OperationType]:
    return operation_types(ledger.conn, company_id)


def add(ledger: Ledger, company_id: int, data: Mapping[str, Any]) -> dict[str, Any]:
    """A new kind of the company's own: its nature, name and (maybe) the account."""
    account = data.get("account")
    try:
        account_id = None if account in (None, "") else int(account)
    except (TypeError, ValueError) as e:
        raise ValueError(tr("Неверный выбор счетов")) from e
    type_id = ledger.bank.add_operation_type(
        company_id, str(data.get("nature") or ""), str(data.get("name") or ""), account_id
    )
    return {"kind": f"{OWN}{type_id}"}
