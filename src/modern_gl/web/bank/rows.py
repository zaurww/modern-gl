"""Lines loaded from outside — a bank's statement files (D269), the portal's ƏDV deposit
(D272) — as the browser shows them: what each becomes (became), ticked to load, its tone
as in the program's window, its document once written. An account is said by its name,
never its number (D276); a firm — by its short name, the full one under the mouse. The
deposit's lines say it apart (D282): the kind, the account, the e-qaimə."""

from __future__ import annotations

from collections.abc import Mapping, Sequence
from typing import Any

from modern_gl.application.bank.file_words import CHOICES, state
from modern_gl.application.bank.import_commands import way_key
from modern_gl.application.bank.imported import (
    DRAFT,
    KNOWN,
    POSTED,
    SKIPPED,
    ImportedOperation,
    ImportRow,
)
from modern_gl.application.bank.new_account import currency_of_iban
from modern_gl.application.bank.operations import IN, TRANSFER
from modern_gl.application.invoices.counterparties import short_name
from modern_gl.domain.money import format_minor
from modern_gl.i18n import tr
from modern_gl.web.bank.types import OWN


def _tone(row: ImportRow, written: bool) -> str | None:
    """As the program's window: red — not loaded, or not as the bank says; amber — to
    check; muted — nothing to do."""
    if row.state == SKIPPED or (row.state == KNOWN and row.reason):
        return "red"
    if row.state == DRAFT or (row.reason and row.state != KNOWN):
        return "amber"
    if row.state == KNOWN or (written and row.state == POSTED):
        return "muted"
    return None


def rows_json(
    rows: Sequence[ImportRow],
    ticked: Sequence[ImportRow],
    written: bool,
    numbers: Mapping[int, int],
    names: Mapping[int, str],
    deposit: bool = False,
) -> list[dict[str, Any]]:
    """`names` — the GL accounts' names; `deposit` — the ƏDV deposit's lines
    (D282): the kind, the account and the e-qaimə apart too."""
    out, taken = [], {id(r) for r in ticked}
    for row in rows:
        op = row.op
        money = format_minor(op.amount).replace(" ", "")
        out.append(
            {
                "reference": op.reference,
                # None — nothing to tick: in the books already, or written
                "ticked": (id(row) in taken) if not written and row.state in CHOICES else None,
                "date": op.day,
                "name": shown_name(op),
                "fullName": op.name,
                "tin": op.tin,
                "in": money if op.direction == IN else "",
                "out": "" if op.direction == IN else money,
                "becomes": _becomes(row, names),
                "account": ", ".join(dict.fromkeys(n for n in _accounts(row, names) if n)),
                # its decision on the page: the counterparty's money one way (D290)
                "party": way_key(op) if not written and row.state in (POSTED, DRAFT) else None,
                "state": state(row, written),
                "tone": _tone(row, written),
                "number": numbers.get(row.document_id) if row.document_id else None,
                # the company's own account a transfer came from (went to), not made yet:
                # its IBAN — the line offers to make it (2026-12-10)
                "ownIban": (iban := _missing_own(row) if not written else ""),
                "ownCurrency": currency_of_iban(iban),  # "" — not said by the IBAN
            }
        )
        if deposit:
            out[-1].update(_deposit(row))
    return out


def _accounts(row: ImportRow, names: Mapping[int, str]) -> list[str]:
    """The account of each line by its name; "" — none yet. A row that keeps no accounts
    (a conversion's side) says the code it has."""
    ids = row.accounts
    return [
        names.get(ids[n] or 0, "") if n < len(ids) else code
        for n, (code, _invoice, _amount) in enumerate(row.lines)
    ]


def _becomes(row: ImportRow, names: Mapping[int, str]) -> str:
    """«Поставщики · MT260411000001 540.00; …» — the account by its name, the e-qaimə the
    money closes, the amount when there is more than one line."""
    parts = []
    lines = zip(_accounts(row, names), row.lines, strict=True)
    for name, (_code, invoice, amount) in lines:
        text = " · ".join(x for x in (name or tr("счёт не выбран"), invoice) if x)
        if len(row.lines) > 1 and amount:
            text += f" {format_minor(amount)}"
        parts.append(text)
    return "; ".join(parts)


def _missing_own(row: ImportRow) -> str:
    op = row.op
    if row.state != DRAFT or op.kind != TRANSFER or getattr(op, "target", 0) is not None:
        return ""
    return str(getattr(getattr(op, "line", None), "iban", "") or "")


def shown_name(op: ImportedOperation) -> str:
    """Whose money it is, short; a payment to the budget — which tax (D282): every one
    goes to the same budget."""
    return getattr(op, "tax_name", "") or short_name(op.name)


def kind_of(row: ImportRow) -> str | None:
    """The kind as the page says it: a nature, «#12» — the company's own."""
    return f"{OWN}{row.type_id}" if row.type_id else row.kind or None


def _deposit(row: ImportRow) -> dict[str, Any]:
    """A deposit's line apart: its kind and the e-qaimə the money closes."""
    several = len(row.lines) > 1
    invoices = [
        f"{invoice} {format_minor(amount)}" if several else invoice
        for _code, invoice, amount in row.lines
        if invoice
    ]
    return {
        "kind": kind_of(row),
        "nature": row.kind or None,
        "invoices": ", ".join(invoices),
    }
