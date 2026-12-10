"""«Зачесть авансы» in the browser (D78): what was paid ahead to a counterparty (or by it)
set against its e-qaimə that came later, oldest first — first a look at what would be
offset, nothing written; then the offset, one scenario of `BankModule`. Here only JSON."""

from __future__ import annotations

from collections.abc import Mapping
from datetime import date
from typing import Any

from modern_gl.application.catalog import Catalog
from modern_gl.application.ledger import Ledger
from modern_gl.domain.money import format_minor
from modern_gl.i18n import tr
from modern_gl.web.bank.line import form_id


def _money(amount: int) -> str:
    return format_minor(amount).replace(" ", "")


def _asked(data: Mapping[str, Any]) -> tuple[int, str]:
    """(the counterparty, the day) of a request; ValueError — what to fix."""
    counterparty = form_id(data.get("counterparty"))
    if counterparty is None:
        raise ValueError(tr("Выберите контрагента"))
    try:
        day = date.fromisoformat(str(data.get("date") or "")).isoformat()
    except ValueError as e:
        raise ValueError(tr("Неверная дата")) from e
    return counterparty, day


def check(ledger: Ledger, company_id: int, data: Mapping[str, Any]) -> dict[str, Any]:
    """Each advance of the counterparty on the day against its unpaid e-qaimə; `can` —
    there is something to offset. The advance's account is said by name (D276)."""
    counterparty, day = _asked(data)
    cat = Catalog(ledger.conn, company_id)
    offsets = ledger.bank.plan_advance_offsets(company_id, day, counterparty)
    return {
        "offsets": [
            {
                "account": cat.accounts[o.advance].name,
                "amount": _money(o.advance_amount),
                "parts": [{"invoice": n, "amount": _money(a)} for n, a in o.parts],
            }
            for o in offsets
        ],
        "can": any(o.parts for o in offsets),
    }


def offset(ledger: Ledger, company_id: int, data: Mapping[str, Any]) -> dict[str, Any]:
    """«Зачесть»: every offset of the plan in one transaction."""
    counterparty, day = _asked(data)
    ledger.bank.offset_all_advances(company_id, day, counterparty)
    return {"message": tr("Авансы зачтены")}
