"""A name typed in a cell that its directory lacks (D-new-web-new-value): added — or, for a
counterparty entered already under another spelling (case, İ/I, quotes, «MMC» or the legal
form in full), that one is taken: two people do not enter one supplier twice. One rule
for the program's cells and the browser's form."""

from __future__ import annotations

from dataclasses import dataclass

from modern_gl.application.invoices.counterparties import entered_already
from modern_gl.application.ledger import Ledger
from modern_gl.domain.errors import ValidationError
from modern_gl.i18n import tr


@dataclass(frozen=True)
class TypedValue:
    id: int
    name: str
    added: bool  # False: one entered already was taken


def add_typed_value(
    ledger: Ledger, company_id: int, kind_id: int, text: str, owner_id: int | None = None
) -> TypedValue:
    """The element for `text` in directory `kind_id` (a contract — of `owner_id`)."""
    name = " ".join(text.split())
    if not name:
        raise ValidationError(tr("название не может быть пустым"))
    if owner_id is None and _is_counterparty(ledger, company_id, kind_id):
        found = entered_already(ledger.conn, company_id, name)
        if found is not None:
            row = ledger.conn.execute(
                "SELECT name FROM subconto_values WHERE company_id = ? AND id = ?",
                (company_id, found),
            ).fetchone()
            return TypedValue(found, row["name"], added=False)
    value_id = ledger.add_subconto_value(company_id, kind_id, name, owner_id=owner_id)
    return TypedValue(value_id, name, added=True)


def _is_counterparty(ledger: Ledger, company_id: int, kind_id: int) -> bool:
    row = ledger.conn.execute(
        "SELECT code FROM subconto_kinds WHERE company_id = ? AND id = ?", (company_id, kind_id)
    ).fetchone()
    if row is None:
        raise ValidationError(tr("справочник не найден"))
    return row["code"] == "counterparty"
