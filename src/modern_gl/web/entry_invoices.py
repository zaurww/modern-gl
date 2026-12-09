"""E-qaimə numbers of the browser's form (D38, D-new-web-invoice): the number each line
names — typed, or its companions' (`application.journal.invoice_lines`) — written as the
portal does; and what a payment's cell offers: the counterparty's e-qaimə still to pay."""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any

from modern_gl.application.catalog import Catalog
from modern_gl.application.invoices import open_invoices
from modern_gl.application.invoices.rules import invoice_accounts
from modern_gl.application.journal.invoice_lines import invoices_of
from modern_gl.domain.errors import ValidationError
from modern_gl.domain.invoice import normalize_invoice
from modern_gl.domain.money import format_minor
from modern_gl.i18n import fold, tr

LIMIT = 50


@dataclass(frozen=True)
class _Line:
    debit: int | None
    credit: int | None
    invoice: str
    debit_sc: list[int | None] = field(default_factory=list)
    credit_sc: list[int | None] = field(default_factory=list)


def numbers(cat: Catalog, lines: list[Any]) -> tuple[list[str], list[bool]]:
    """The number of each line (only a line on a settlement or ƏDV account names one) and
    whether it came from its companions; a wrong number is said at its cell."""
    read = [_read(i, line) for i, line in enumerate(lines, start=1)]
    found = invoices_of(cat, read)
    kept = [
        number if cat.takes_invoice(ln.debit) or cat.takes_invoice(ln.credit) else ""
        for number, ln in zip(found, read, strict=True)
    ]
    inherited = [bool(n) and not ln.invoice for n, ln in zip(kept, read, strict=True)]
    return kept, inherited


def _read(i: int, line: Any) -> _Line:
    if not isinstance(line, dict):
        return _Line(None, None, "")
    try:
        number = normalize_invoice(str(line.get("invoice") or "")) or ""
    except ValidationError as e:
        raise ValidationError(
            tr("строка {line}: {error}", line=i, error=e), line=i, cell="invoice"
        ) from e

    def account(key: str) -> int | None:
        value = line.get(key)
        return value if type(value) is int else None

    def values(key: str) -> list[int | None]:
        found = line.get(key)
        return [v if type(v) is int else None for v in found] if isinstance(found, list) else []

    return _Line(
        account("debit"),
        account("credit"),
        number,
        values("debit_subconto"),
        values("credit_subconto"),
    )


def invoice_choices(
    cat: Catalog, side: str, account_id: int, values: list[int | None], day: str, text: str
) -> list[dict[str, Any]]:
    """The e-qaimə of the line's counterparty not yet settled on the day, oldest first: on
    the debit — what is owed to it (a payment to a supplier), on the credit — what it owes
    (a customer pays)."""
    partner_at = invoice_accounts(cat.conn, cat.company_id).get(account_id)
    position = partner_at.partner_at if partner_at else None
    counterparty = values[position - 1] if position and position <= len(values) else None
    if counterparty is None:
        return []
    found = open_invoices(cat.conn, cat.company_id, counterparty, side == "debit", day)
    wanted = fold(text.strip())
    return [
        {
            "id": n,
            "label": i.invoice,
            "owed": format_minor(i.amount).replace(" ", ""),
            "date": i.doc_date,
        }
        for n, i in enumerate(found)
        if wanted in fold(i.invoice)
    ][:LIMIT]
