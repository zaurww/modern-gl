"""One line of the bank split into parts (D283): 1000 came, 600 pays one
e-qaimə, 400 another — or the debt and an advance, or two things of one payment. The bank's
amount, day and reference stay; the parts must come to the amount to the kopeck. Each part
is a line of the same operation: its account (and the bank of a transfer), its analytics,
its e-qaimə, its amount and what it pays."""

from __future__ import annotations

from collections.abc import Mapping, Sequence
from dataclasses import dataclass, fields, replace

from modern_gl.application.bank.commands import BankCommands
from modern_gl.application.bank.entry_line import Key, line_positions, only_contract
from modern_gl.application.bank.imported import DRAFT, POSTED, ImportRow
from modern_gl.application.bank.operations import (
    BankLine,
    BankOperation,
    BankOperationInput,
    load_bank_operation,
)
from modern_gl.application.catalog import Catalog
from modern_gl.application.common import with_reason
from modern_gl.domain.errors import LedgerError, NotFoundError, ValidationError
from modern_gl.domain.money import format_minor
from modern_gl.i18n import tr
from modern_gl.infrastructure.db import Connection, transaction


@dataclass(frozen=True)
class Part:
    """A part as typed: the account (and the bank of a transfer), the analytics, the
    e-qaimə, the amount, what it pays (empty — the operation's purpose)."""

    account: Key | None
    analytics: int | None
    invoice: str
    amount: int
    memo: str = ""


def operation_of(conn: Connection, company_id: int, number: int) -> int:
    """The bank operation of the document №`number`; NotFoundError — not the bank's."""
    row = conn.execute(
        "SELECT o.id FROM bank_operations o JOIN documents d "
        "ON d.company_id = o.company_id AND d.id = o.document_id "
        "WHERE o.company_id = ? AND d.number = ?",
        (company_id, number),
    ).fetchone()
    if row is None:
        raise NotFoundError(tr("№{n} — не операция банка", n=number))
    return int(row[0])


def document_of(conn: Connection, company_id: int, number: int) -> int | None:
    """The id of the document №`number`; None — none."""
    row = conn.execute(
        "SELECT id FROM documents WHERE company_id = ? AND number = ?", (company_id, number)
    ).fetchone()
    return None if row is None else int(row[0])


def operation_by_document(conn: Connection, company_id: int, document_id: int) -> int:
    """The bank operation of the GL document `document_id`."""
    row = conn.execute(
        "SELECT id FROM bank_operations WHERE company_id = ? AND document_id = ?",
        (company_id, document_id),
    ).fetchone()
    if row is None:
        raise NotFoundError(tr("документ {id} не найден", id=document_id))
    return int(row[0])


def part_line(cat: Catalog, part: Part, counterparty_id: int | None, n: int) -> BankLine:
    """The part as a line of the operation; ValidationError — what to fix in part `n`."""
    info = cat.accounts.get(part.account[0]) if part.account else None
    if info is None or part.account is None:
        raise ValidationError(tr("Часть {n}: выберите счёт", n=n))
    if part.amount <= 0:
        raise ValidationError(tr("Часть {n}: сумма должна быть больше нуля", n=n))
    values: list[int | None] = [None, None, None]
    bank = part.account[1]
    if bank is not None:
        codes = cat.kind_codes
        at = next(i for i, k in enumerate(info.sc_kinds) if codes.get(k or 0) == "bank_account")
        values[at] = bank
    else:
        analytics, contract = line_positions(cat, info)
        if analytics is not None:
            if part.analytics is None and analytics not in info.sc_optional:
                kind = cat.kinds.get(info.sc_kinds[analytics] or 0, "")
                raise ValidationError(tr("Часть {n}: не заполнено «{kind}»", n=n, kind=kind))
            values[analytics] = part.analytics
        if contract is not None:
            values[contract] = only_contract(cat, info, counterparty_id)
    invoice = part.invoice.strip() if cat.takes_invoice(info.id) else ""
    return BankLine(
        account_id=info.id,
        amount=part.amount,
        subconto=tuple(values),
        invoice=invoice,
        memo=part.memo.strip(),
    )


class BankSplitCommands(BankCommands):
    def split_bank_operation(
        self,
        company_id: int,
        operation_id: int,
        parts: Sequence[Part],
        reason: str = "",
        *,
        post: bool = False,
    ) -> bool:
        """The operation's lines become the parts; the total stays the bank's. A posted
        operation is posted again in place (D32), a draft stays a draft — `post`: posted,
        if it can be (else a draft still); the journal of actions keeps the lines before
        and after. Whether it is posted now."""
        return not self._split(company_id, operation_id, parts, reason, post, checked=False)

    def answer_draft(self, company_id: int, operation_id: int, parts: Sequence[Part]) -> str:
        """A person's answer to a draft of a statement — its parts as they said (which
        e-qaimə the money pays) — saved and posted, seen by a person. "" — posted; else
        why it is a draft still: the parts are kept."""
        return self._split(company_id, operation_id, parts, "", post=True, checked=True)

    def _split(
        self,
        company_id: int,
        operation_id: int,
        parts: Sequence[Part],
        reason: str,
        post: bool,
        *,
        checked: bool,
    ) -> str:
        """The parts saved; "" — the operation is posted now, else why it is a draft."""
        if not parts:
            raise ValidationError(tr("Нет ни одной части"))
        with transaction(self.conn):
            op = load_bank_operation(self.conn, company_id, operation_id)
            cat = Catalog(self.conn, company_id)
            lines = tuple(
                part_line(cat, p, op.counterparty_id, n) for n, p in enumerate(parts, start=1)
            )
            total = sum(x.amount for x in lines)
            fact = op.bank_amount if op.bank_amount is not None else op.total
            if total != fact:
                raise ValidationError(
                    tr(
                        "части дают {parts}, а сумма строки — {bank}: разница {diff}",
                        parts=format_minor(total),
                        bank=format_minor(fact),
                        diff=format_minor(abs(fact - total)),
                    )
                )
            data = BankOperationInput(
                **{f.name: getattr(op, f.name) for f in fields(BankOperationInput)}
            )
            data = replace(data, lines=lines)
            why = ""
            if op.status == "posted":
                self.save_bank_operation(company_id, data, operation_id, post=True, checked=True)
            else:
                self.save_bank_operation(company_id, data, operation_id, post=False)
                why = self._posted(company_id, data, operation_id, checked) if post else "draft"
            before, after = [_shown(x) for x in op.lines], [_shown(x) for x in lines]
            if before != after:  # a draft answered as the import laid it out: no change
                details = with_reason({"split": [before, after]}, reason)
                self._audit(company_id, "bank_operation", operation_id, "update", details)
        return why

    def _posted(
        self, company_id: int, data: BankOperationInput, operation_id: int, checked: bool
    ) -> str:
        """The draft posted, if the books let it (a savepoint: refused — nothing done):
        "" — posted, else why not."""
        try:
            # an import's line stays unseen (None keeps it); a person's answer is seen
            self.save_bank_operation(
                company_id, data, operation_id, post=True, checked=checked or None
            )
        except LedgerError as e:
            return str(e)
        return ""

    def split_imported(
        self,
        company_id: int,
        rows: Sequence[ImportRow],
        splits: Mapping[str, Sequence[Part]],
        *,
        post: bool,
        strict: bool,
    ) -> list[ImportRow]:
        """The lines of an import split as the user said (by reference), before anything
        is shown: posted when it can be (`post`). `strict` — a split that does not fit is
        refused (the load); else the line says why and stays as the import made it (the
        preview)."""
        out = []
        for row in rows:
            parts = splits.get(row.op.reference)
            if (
                not parts
                or row.document_id is None
                or row.state not in (POSTED, DRAFT)
                or row.op.reference not in self.imported_operations(company_id, [row])
            ):
                out.append(row)
                continue
            operation = operation_by_document(self.conn, company_id, row.document_id)
            try:
                with transaction(self.conn):
                    posted = self.split_bank_operation(company_id, operation, parts, post=post)
            except LedgerError as e:
                if strict:
                    raise
                out.append(replace(row, reason=str(e)))
                continue
            op = load_bank_operation(self.conn, company_id, operation)
            out.append(
                replace(
                    row,
                    state=POSTED if posted else DRAFT,
                    lines=tuple(
                        (self._code(company_id, x.account_id), x.invoice, x.amount)
                        for x in op.lines
                    ),
                    accounts=tuple(x.account_id for x in op.lines),
                    reason="" if posted else row.reason,
                )
            )
        return out

    def imported_operations(
        self, company_id: int, rows: Sequence[ImportRow]
    ) -> dict[str, BankOperation]:
        """The operation each new line of an import became, by reference."""
        found = {}
        for row in rows:
            if row.document_id is None or row.state not in (POSTED, DRAFT):
                continue
            hit = self.conn.execute(
                "SELECT id FROM bank_operations WHERE company_id = ? AND document_id = ?",
                (company_id, row.document_id),
            ).fetchone()
            if hit is not None:  # a conversion's line is the conversion's
                found[row.op.reference] = load_bank_operation(self.conn, company_id, hit[0])
        return found

    def _code(self, company_id: int, account_id: int | None) -> str:
        return "" if account_id is None else str(self._account(company_id, account_id)["code"])


def _shown(line: BankLine) -> dict[str, object]:
    return {
        "account_id": line.account_id,
        "subconto": list(line.subconto),
        "invoice": line.invoice,
        "amount": line.amount,
        "memo": line.memo,
    }
