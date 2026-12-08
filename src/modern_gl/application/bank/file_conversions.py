"""A conversion between the company's accounts from bank statement files (D37): the money
leaves one account and comes to the other — a line in each account's file, the same
reference in both; the bank's fee of it is a line of the same operation. Both files
loaded — one conversion, posted; one of them — a draft with that side, finished when the
other file comes. The order of the files does not matter: a side loaded before its
account's IBAN was known is a bank operation (a transfer, a fee) — the next load replaces
it by the conversion, a draft or posted by hand alike (the same line of the bank, known by
its reference; the audit trail keeps what was), and the row says what it replaced. Only a
side posted in a closed period keeps the conversion out, and says so.

The bank module makes a conversion of the conversion module here: the one place the bank
writes another module's document."""

from __future__ import annotations

from collections.abc import Collection, Sequence
from dataclasses import replace

from modern_gl.application.bank.file_import import CONVERSION, FileOperation, names_no_account
from modern_gl.application.bank.imported import DRAFT, KNOWN, POSTED, ImportRow
from modern_gl.application.bank.operations import (
    FEE,
    IN,
    OUT,
    BankOperation,
    load_bank_operation,
)
from modern_gl.application.bank.party_commands import BankPartyCommands
from modern_gl.application.bank.places import bank_places
from modern_gl.application.common import pad_subconto
from modern_gl.application.conversion.calc import (
    ConversionFee,
    ConversionInput,
    ConversionSide,
    load_conversion,
)
from modern_gl.domain.errors import LedgerError
from modern_gl.i18n import tr
from modern_gl.infrastructure.db import transaction

# the side of a conversion the books hold that a line coming the other way belongs to:
# money in is the conversion's «to» — the side in the books is its «from»
OTHER_SIDE = {
    IN: "SELECT from_account_id AS account_id, from_sc1 AS sc1 FROM currency_conversions "
    "WHERE company_id = ? AND from_reference = ? AND from_account_id IS NOT NULL "
    "ORDER BY id LIMIT 1",
    OUT: "SELECT to_account_id AS account_id, to_sc1 AS sc1 FROM currency_conversions "
    "WHERE company_id = ? AND to_reference = ? AND to_account_id IS NOT NULL "
    "ORDER BY id LIMIT 1",
}


class FileConversionCommands(BankPartyCommands):
    def _sides_of_conversions(
        self, company_id: int, ops: Sequence[FileOperation]
    ) -> list[FileOperation]:
        """A line whose form names no account on the other side (a card account's), of a
        conversion the books hold under its reference — the other account's file came
        first: the line is the conversion's other side."""
        places = {p.key: p for p in bank_places(self.conn, company_id)}
        found = []
        for op in ops:
            row = None
            if names_no_account(op):
                query = OTHER_SIDE[op.direction]
                row = self.conn.execute(query, (company_id, op.reference)).fetchone()
            target = places.get((row["account_id"], row["sc1"])) if row else None
            if target is not None and target != op.place:
                found.append(replace(op, kind=CONVERSION, target=target))
            else:
                found.append(op)
        return found

    def _redo_conversion_lines(
        self, company_id: int, ops: Sequence[FileOperation]
    ) -> tuple[dict[str, int], dict[str, list[int]], dict[str, list[BankOperation]]]:
        """The bank operations with a conversion's references (its sides, its fees)
        deleted: the conversion takes their place — a draft, or one posted by hand in the
        open period. -> (the references of a side that stays — posted in a closed period
        — to its number; a side's reference -> the numbers of the posted operations the
        conversion replaces, the fees' included; a side's reference -> the operations
        that were its sides: the other account's line, loaded before, is the conversion's
        other side — its file need not be loaded again)."""
        sides = {op.reference for op in ops if op.kind == CONVERSION}
        fees = {f.reference: op.reference for op in ops if op.kind == CONVERSION for f in op.fees}
        if not sides:
            return {}, {}, {}
        marks = ", ".join("?" * len(sides | set(fees)))
        rows = self.conn.execute(
            "SELECT o.id, o.reference, d.status, d.number FROM bank_operations o "
            "JOIN documents d ON d.company_id = o.company_id AND d.id = o.document_id "
            f"WHERE o.company_id = ? AND o.reference IN ({marks}) ORDER BY d.number",
            (company_id, *sorted(sides | set(fees))),
        ).fetchall()
        held: dict[str, int] = {}
        replaced: dict[str, list[int]] = {}
        gone: dict[str, list[BankOperation]] = {}
        for r in rows:
            side = r["reference"] if r["reference"] in sides else fees[r["reference"]]
            if r["status"] == "posted":
                try:
                    doc = self.documents.get(company_id, self._document_id(company_id, r["id"]))
                    self.documents.require_changeable(company_id, doc)
                except LedgerError:
                    if r["reference"] in sides:
                        held[r["reference"]] = r["number"]
                    continue
                replaced.setdefault(side, []).append(r["number"])
            if r["reference"] in sides:
                was = load_bank_operation(self.conn, company_id, r["id"])
                gone.setdefault(side, []).append(was)
            self.delete_bank_operation(company_id, r["id"])
        return held, replaced, gone

    def _document_id(self, company_id: int, operation_id: int) -> int:
        return self.conn.execute(
            "SELECT document_id FROM bank_operations WHERE company_id = ? AND id = ?",
            (company_id, operation_id),
        ).fetchone()["document_id"]

    def _file_conversion(
        self,
        company_id: int,
        op: FileOperation,
        ops: Sequence[FileOperation],
        post: bool,
        taken: Collection[str] = (),
        replaced: Sequence[int] = (),
        gone: Sequence[BankOperation] = (),
    ) -> list[ImportRow]:
        """The conversion of the line `op` (and of the other account's line among `ops`):
        a new one, or the one of an earlier file finished with this side; a fee `taken`
        (posted as a bank operation) stays out; `replaced` — the numbers of the operations
        posted by hand it takes the place of, said on the rows; `gone` — the bank
        operations that were its sides: the side no file of this load has is taken from
        them. -> the rows of both lines and their fees."""
        other = next(
            (
                x
                for x in ops
                if x is not op and x.kind == CONVERSION and x.reference == op.reference
            ),
            None,
        )
        mine = [x for x in (op, other) if x is not None]
        existing = self._conversion_of(company_id, op.reference)
        fees: list[ConversionFee] = []
        sides: dict[str, ConversionSide | None] = {OUT: None, IN: None}
        days: dict[str, str | None] = {OUT: None, IN: None}
        memo = op.memo
        if existing is not None:
            before = load_conversion(self.conn, company_id, existing)
            has = {OUT: before.source is not None, IN: before.target is not None}
            if before.status == "draft":  # made again of the files' sides and fees: the
                loaded = {x.direction for x in mine}  # rates may be there now
                has = {side: has[side] and side not in loaded for side in has}
            mine = [x for x in mine if not has[x.direction]]
            if not mine:
                return [ImportRow(op, KNOWN)]
            sides = {
                OUT: before.source if has[OUT] else None,
                IN: before.target if has[IN] else None,
            }
            days = {
                OUT: before.doc_date if sides[OUT] else None,
                IN: (before.target_date or before.doc_date) if sides[IN] else None,
            }
            fees = [f for f in before.fees if _of_side(f, sides)]
            memo = before.memo
        for x in mine:
            days[x.direction] = x.day
            sides[x.direction] = ConversionSide(
                x.place.account_id, x.amount, x.place.subconto, x.place.currency_id, x.reference
            )
            fees += [
                ConversionFee(x.place.account_id, -f.amount, x.place.subconto, x.place.currency_id)
                for f in x.fees
                if f.reference not in taken
            ]
        for was in gone:  # the other account's line, in the books as a bank operation
            if sides[was.direction] is None and was.account_id is not None and was.total:
                days[was.direction] = was.doc_date
                sides[was.direction] = ConversionSide(
                    was.account_id, was.total, was.subconto, was.currency_id, was.reference
                )
        data = ConversionInput(
            doc_date=days[OUT] or days[IN] or op.day,  # the debit's day is the conversion's
            source=sides[OUT],
            target=sides[IN],
            target_date=days[IN] if days[OUT] and days[IN] and days[IN] != days[OUT] else None,
            fees=tuple(fees),
            memo=memo,
        )
        state, why, document = self._save_file_conversion(company_id, data, existing, post)
        if replaced and not why:
            why = tr(
                "вместо проведённых вручную операций №{numbers}",
                numbers=", ".join(str(n) for n in replaced),
            )
        return [row for x in mine for row in _rows(x, state, why, document)]

    def _held_conversion(
        self, op: FileOperation, ops: Sequence[FileOperation], number: int
    ) -> list[ImportRow]:
        """A conversion one side of which is bank operation `number`, posted in a closed
        period: nothing written, both lines say what to do."""
        why = tr(
            "конвертация: сторона проведена операцией №{n} в закрытом периоде — "
            "исправьте её сторно и загрузите файлы ещё раз",
            n=number,
        )
        mine = [x for x in ops if x.kind == CONVERSION and x.reference == op.reference]
        rows = []
        for x in mine:
            rows.append(ImportRow(x, KNOWN, (), why))
            rows += [ImportRow(FileOperation(f, x.place, FEE), KNOWN, (), why) for f in x.fees]
        return rows

    def _save_file_conversion(
        self, company_id: int, data: ConversionInput, existing: int | None, post: bool
    ) -> tuple[str, str, int]:
        """Saved: posted when both sides are known and `post`, else a draft (and why)."""
        conversions = self.ledger.conversion
        why = ""
        if data.source is None or data.target is None:
            why = tr("вторая сторона — в выписке другого счёта")
        elif post:
            try:
                with transaction(self.conn):  # a savepoint: what did not post is undone
                    saved = conversions.save_conversion(company_id, data, existing, post=True)
                return POSTED, "", self._conversion_document(company_id, saved)
            except LedgerError as e:
                why = str(e)
        saved = conversions.save_conversion(company_id, data, existing, post=False)
        return (
            DRAFT,
            why or tr("загружено черновиком"),
            self._conversion_document(company_id, saved),
        )

    def _conversion_of(self, company_id: int, reference: str) -> int | None:
        row = self.conn.execute(
            "SELECT id FROM currency_conversions WHERE company_id = ? "
            "AND (from_reference = ? OR to_reference = ?) ORDER BY id LIMIT 1",
            (company_id, reference, reference),
        ).fetchone()
        return row["id"] if row else None

    def _conversion_document(self, company_id: int, conversion_id: int) -> int:
        return self.conn.execute(
            "SELECT document_id FROM currency_conversions WHERE company_id = ? AND id = ?",
            (company_id, conversion_id),
        ).fetchone()["document_id"]


def _of_side(fee: ConversionFee, sides: dict[str, ConversionSide | None]) -> bool:
    """The fee was taken on a side kept (not loaded again): the side's account."""
    return any(
        side is not None
        and (side.account_id, pad_subconto(side.subconto))
        == (fee.account_id, pad_subconto(fee.subconto))
        for side in sides.values()
    )


def _rows(op: FileOperation, state: str, why: str, document: int) -> list[ImportRow]:
    """The line's row, and a row for each fee of it."""
    other = op.target.name if op.target else ""
    rows = [
        ImportRow(
            op, state, ((tr("конвертация: {name}", name=other), "", op.amount),), why, document
        )
    ]
    for fee in op.fees:
        part = FileOperation(fee, op.place, FEE)
        rows.append(
            ImportRow(part, state, ((tr("комиссия конвертации"), "", part.amount),), why, document)
        )
    return rows
