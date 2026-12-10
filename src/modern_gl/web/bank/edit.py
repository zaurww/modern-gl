"""One line of a statement corrected in the browser (F2): what the line says now — its day,
amount, text, counterparty, and whether the bank said the amount — and the correction
saved. The rules are `application.bank.edit_commands`; here only JSON."""

from __future__ import annotations

from collections.abc import Mapping
from typing import Any

from modern_gl.application.bank import WITH_COUNTERPARTY, load_bank_operation, operation_of
from modern_gl.application.bank.operations import BankOperation
from modern_gl.application.catalog import Catalog
from modern_gl.application.ledger import Ledger
from modern_gl.domain.dates import ru_date
from modern_gl.domain.money import format_minor, to_minor
from modern_gl.i18n import tr
from modern_gl.infrastructure.db import Connection
from modern_gl.web.bank.line import form_id
from modern_gl.web.bank.places import place_of


def _operation(conn: Connection, company_id: int, key: str, number: object) -> BankOperation:
    if type(number) is not int:
        raise ValueError(tr("Неверные данные формы"))
    place = place_of(conn, company_id, key)
    op = load_bank_operation(conn, company_id, operation_of(conn, company_id, number))
    if (op.account_id, tuple(op.subconto)) != (place.account_id, tuple(place.subconto)):
        raise ValueError(tr("№{n} — не этого счёта", n=number))
    return op


def fact(conn: Connection, company_id: int, key: str, number: int) -> dict[str, Any]:
    """The line №`number` as it is: `byBank` — the bank said the amount, it stays;
    `parts` — how many parts it has (the amount of several is changed in «Разделить»);
    `party` — whether a line of its kind names a counterparty."""
    op = _operation(conn, company_id, key, number)
    cat = Catalog(conn, company_id)
    who = op.counterparty_id
    return {
        "number": number,
        "date": op.doc_date,
        "direction": op.direction,
        "amount": format_minor(op.total).replace(" ", ""),
        "memo": op.memo,
        "counterparty": None if who is None else {"id": who, "label": cat.value(who).name},
        "byBank": op.bank_amount is not None,
        "parts": len(op.lines),
        "party": op.kind in WITH_COUNTERPARTY,
    }


def change(ledger: Ledger, company_id: int, key: str, data: Mapping[str, Any]) -> dict[str, Any]:
    """`{number, date, amount, memo, counterparty, from, to}` saved (one `Ledger`
    scenario); `message` — the line left the statement shown, and to which day."""
    op = _operation(ledger.conn, company_id, key, data.get("number"))
    day = str(data.get("date") or "")
    typed = str(data.get("amount") or "").strip()
    ledger.bank.correct_bank_line(
        company_id,
        op.id,
        doc_date=day,
        memo=str(data.get("memo") or ""),
        counterparty_id=form_id(data.get("counterparty")),
        amount=to_minor(typed) if typed else None,
    )
    start, end = str(data.get("from") or ""), str(data.get("to") or "")
    left = bool(start and end) and not start <= day <= end
    said = tr("Строка №{n} перенесена на {day}", n=op.number, day=ru_date(day)) if left else ""
    return {"done": True, "message": said}
