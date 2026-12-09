"""Lines pasted from Excel into a document's form (D-new2): accounts by code or name, the
elements by name, the amount as Excel writes it. With a header line the columns go by their
names (as the journal import reads them, `importing.header`); without one — in the form's
order: Дт, its subconto, Кт, its subconto, Сумма, Содержание. Nothing is written: what is
not found stays empty, with why, and the form's check marks the cell."""

from __future__ import annotations

from collections.abc import Sequence
from dataclasses import dataclass, field

from modern_gl.application.catalog import AccountInfo, Catalog
from modern_gl.application.journal.importing import CT, DT, header
from modern_gl.application.table_text import plain_number
from modern_gl.domain.money import to_minor
from modern_gl.i18n import tr

POSITIONS = 3
Columns = dict[int, tuple[str, int]]  # cell index -> (field, subconto position or 0)


@dataclass
class PastedLine:
    debit: AccountInfo | None = None
    debit_sc: list[int | None] = field(default_factory=lambda: [None] * POSITIONS)
    credit: AccountInfo | None = None
    credit_sc: list[int | None] = field(default_factory=lambda: [None] * POSITIONS)
    amount: str = ""  # as the form keeps it: "1234.50"
    memo: str = ""
    errors: list[str] = field(default_factory=list)


def read_pasted(catalog: Catalog, text: str) -> list[PastedLine]:
    """The lines of a pasted table, one each (empty ones skipped)."""
    rows = [line.split("\t") for line in text.replace("\r\n", "\n").replace("\r", "\n").split("\n")]
    rows = [r for r in rows if any(c.strip() for c in r)]
    if not rows:
        return []
    columns = header(rows[0])
    known = {f for f, pos in columns.values() if pos == 0}
    if len(known) >= 2 and known & {DT, CT, "amount"}:
        return [_by_header(catalog, row, columns) for row in rows[1:]]
    return [_in_order(catalog, row) for row in rows]


def _by_header(catalog: Catalog, row: Sequence[str], columns: Columns) -> PastedLine:
    values = {key: (row[i].strip() if i < len(row) else "") for i, key in columns.items()}
    line = PastedLine(memo=values.get(("memo", 0), ""))
    for side in (DT, CT):
        names = [values.get((side, pos), "") for pos in range(1, POSITIONS + 1)]
        _side(catalog, line, side, values.get((side, 0), ""), names)
    _amount(line, values.get(("amount", 0), ""))
    return line


def _in_order(catalog: Catalog, row: Sequence[str]) -> PastedLine:
    """Cells in the form's order; an account takes as many cells after it as it has
    subconto (D, its elements, K, its elements, amount, memo)."""
    cells = [c.strip() for c in row]
    line = PastedLine()
    at = 0
    for side in (DT, CT):
        account_text = cells[at] if at < len(cells) else ""
        at += 1
        width = _width(catalog, account_text)
        names = [*cells[at : at + width], *[""] * POSITIONS][:POSITIONS]
        at += width
        _side(catalog, line, side, account_text, names)
    _amount(line, cells[at] if at < len(cells) else "")
    line.memo = cells[at + 1] if at + 1 < len(cells) else ""
    extra = [c for c in cells[at + 2 :] if c]
    if extra:
        line.errors.append(tr("лишнее значение «{text}»", text=extra[0]))
    return line


def _width(catalog: Catalog, text: str) -> int:
    try:
        account = catalog.resolve_account(text)
    except LookupError:
        return 0
    return sum(kind is not None for kind in account.sc_kinds)


def _side(catalog: Catalog, line: PastedLine, side: str, text: str, names: list[str]) -> None:
    if not text:
        return
    try:
        account = catalog.resolve_account(text)
    except LookupError as e:
        line.errors.append(str(e).strip("'\""))
        return
    values = line.debit_sc if side == DT else line.credit_sc
    if side == DT:
        line.debit = account
    else:
        line.credit = account
    # the names go to the account's subconto positions in order
    positions = [(pos, kind) for pos, kind in enumerate(account.sc_kinds) if kind is not None]
    for (pos, kind), name in zip(positions, names, strict=False):
        if not name:
            continue
        owner = catalog.owner_in(account, values, pos)
        try:
            found = catalog.resolve_value(kind, name, owner)
        except LookupError as e:
            line.errors.append(str(e).strip("'\""))
            continue
        if found is None:
            line.errors.append(
                tr("«{text}» нет в справочнике «{kind}»", text=name, kind=catalog.kinds[kind])
            )
        values[pos] = found


def _amount(line: PastedLine, text: str) -> None:
    line.amount = plain_number(text) if text else ""
    if not line.amount:
        return
    try:
        to_minor(line.amount)
    except ValueError:
        line.errors.append(tr("{what}: не число «{text}»", what=tr("сумма"), text=text))
