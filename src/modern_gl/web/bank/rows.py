"""Lines loaded from outside — a bank's statement files (D269), the portal's ƏDV deposit
(D272) — as the browser shows them: what each becomes (became), ticked to load, its tone
as in the program's window, its document once written."""

from __future__ import annotations

from collections.abc import Mapping, Sequence
from typing import Any

from modern_gl.application.bank.file_words import CHOICES, becomes, state
from modern_gl.application.bank.import_commands import party_key
from modern_gl.application.bank.imported import DRAFT, KNOWN, POSTED, SKIPPED, ImportRow
from modern_gl.application.bank.operations import IN
from modern_gl.domain.money import format_minor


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
) -> list[dict[str, Any]]:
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
                "name": op.name,
                "tin": op.tin,
                "in": money if op.direction == IN else "",
                "out": "" if op.direction == IN else money,
                "becomes": becomes(row),
                # whose account the user may choose (the page's `accounts`); None — not now
                "party": party_key(op) if not written and row.state in (POSTED, DRAFT) else None,
                "state": state(row, written),
                "tone": _tone(row, written),
                "number": numbers.get(row.document_id) if row.document_id else None,
            }
        )
    return out
