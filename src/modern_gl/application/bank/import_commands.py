"""What every import into a bank account does the same way — the tax portal's ƏDV deposit
(D112), a bank's statement file: counterparties found (or added) by VÖEN, an operation
posted when it can be (a draft when posting fails — and why), the bank's balance at the
end of a day written on the day's statement."""

from __future__ import annotations

from collections.abc import Iterable, Mapping
from dataclasses import dataclass, field, replace

from modern_gl.application.bank.account_commands import BankStatementCommands
from modern_gl.application.bank.account_rules import BankAccountRuleCommands
from modern_gl.application.bank.advance_commands import BankAdvanceCommands
from modern_gl.application.bank.imported import (
    DRAFT,
    KNOWN,
    POSTED,
    ImportedOperation,
    ImportRow,
)
from modern_gl.application.bank.operations import (
    CUSTOMER,
    OTHER,
    SUPPLIER,
    BankOperationInput,
)
from modern_gl.application.bank.places import BankPlace
from modern_gl.application.invoices.counterparties import known_counterparty, short_name
from modern_gl.domain.accounts import UNIDENTIFIED
from modern_gl.domain.errors import LedgerError
from modern_gl.domain.money import format_minor
from modern_gl.i18n import fold, tr, trd
from modern_gl.infrastructure.db import transaction


def party_key(op: ImportedOperation) -> str:
    """How the import knows the other side: its VÖEN, else (abroad) its name; a payment to
    the budget — the tax's budget code (D282: every tax goes to the same budget)."""
    code = getattr(op, "tax_code", "")
    return f"tax:{code}" if code else op.tin or fold(" ".join(op.name.split()))


def way_key(op: ImportedOperation) -> str:
    """A counterparty's money one way (D290): what the user says of a kind or an account
    holds for this way — money may go to a supplier and come from it as a customer."""
    return f"{party_key(op)}|{op.direction}"


def said_of[T](op: ImportedOperation, said: Mapping[str, T]) -> T | None:
    """What the user said of the operation: of its way (`way_key`), else of its
    counterparty (`party_key`)."""
    return said.get(way_key(op), said.get(party_key(op)))


# a line of a statement in the books: (its reference, the GL account, the bank account)
FactKey = tuple[str, int, int | None]


@dataclass
class KnownFacts:
    """What the books hold of the lines loaded before, by `FactKey`: the operations —
    (id, GL document, number, the amount by the bank, the sum of the lines) — and the
    lines the user deleted as duplicates (the others a file brings anew)."""

    held: dict[FactKey, tuple[int, int, int, int | None, int]] = field(default_factory=dict)
    removed: set[FactKey] = field(default_factory=set)


class BankImportCommands(BankAdvanceCommands, BankStatementCommands, BankAccountRuleCommands):
    def _known_facts(self, company_id: int) -> KnownFacts:
        facts = KnownFacts()
        for r in self.conn.execute(
            "SELECT o.id, o.document_id, d.number, o.reference, o.account_id, o.sc1, "
            "o.bank_amount, COALESCE((SELECT SUM(l.amount) FROM bank_operation_lines l "
            "WHERE l.company_id = o.company_id AND l.operation_id = o.id), 0) AS total "
            "FROM bank_operations o "
            "JOIN documents d ON d.company_id = o.company_id AND d.id = o.document_id "
            "WHERE o.company_id = ? AND o.reference <> '' AND o.account_id IS NOT NULL",
            (company_id,),
        ):
            key = (r["reference"], r["account_id"], r["sc1"])
            facts.held[key] = (r["id"], r["document_id"], r["number"], r["bank_amount"], r["total"])
        for r in self.conn.execute(
            "SELECT reference, account_id, value_id FROM bank_operation_removals "
            "WHERE company_id = ? AND reference <> '' AND is_duplicate = 1",
            (company_id,),
        ):
            facts.removed.add((r["reference"], r["account_id"], r["value_id"]))
        return facts

    def _forget_removed(self, company_id: int, keys: Iterable[FactKey]) -> None:
        """The lines an import wrote anew are removed lines no more: a statement loaded
        wrong and deleted is loaded again, and nothing of the first load is left."""
        self.conn.executemany(
            "DELETE FROM bank_operation_removals WHERE company_id = ? AND reference = ? "
            "AND account_id = ? AND COALESCE(value_id, 0) = ? AND is_duplicate = 0",
            [(company_id, ref, account, value or 0) for ref, account, value in keys],
        )

    def _known_row(
        self, company_id: int, op: ImportedOperation, key: FactKey, facts: KnownFacts
    ) -> ImportRow:
        """A line the books have already — and what is wrong with it there: deleted by the
        user, or its amount is not the bank's (the bank's amount is written: a line loaded
        before the amount was kept learns it from the file)."""
        if key in facts.removed:
            return ImportRow(op, KNOWN, reason=tr("удалена как дубль"))
        held = facts.held.get(key)
        if held is None:
            return ImportRow(op, KNOWN)
        operation_id, document_id, number, bank_amount, total = held
        if bank_amount != op.amount:
            self.conn.execute(
                "UPDATE bank_operations SET bank_amount = ? WHERE company_id = ? AND id = ?",
                (op.amount, company_id, operation_id),
            )
            self._audit(
                company_id, "bank_operation", operation_id, "update", {"bank_amount": bank_amount}
            )
        if total == op.amount:
            return ImportRow(op, KNOWN)
        why = tr(
            "по банку {bank}, в книгах {books} — исправьте операцию №{n}",
            bank=format_minor(op.amount),
            books=format_minor(total),
            n=number,
        )
        return ImportRow(op, KNOWN, reason=why, document_id=document_id)

    def _import_parties(
        self, company_id: int, operations: Iterable[ImportedOperation]
    ) -> tuple[dict[str, int], set[int]]:
        """`party_key` -> counterparty of the suppliers and customers, and the ones added:
        one the company does not have is added with a shorter name (as the e-qaimə import
        suggests it) and the full name as the legal one."""
        found: dict[str, int] = {}
        added: set[int] = set()
        kind = None
        for op in operations:
            key = party_key(op)
            if op.kind not in (SUPPLIER, CUSTOMER) or not key or key in found:
                continue
            existing = known_counterparty(self.conn, company_id, op.tin, op.name)
            if existing is None:
                kind = kind or self.ledger.subconto_kind_id(company_id, "counterparty")
                existing = self.ledger.add_subconto_value(company_id, kind, short_name(op.name))
                if op.tin:
                    self.ledger.set_subconto_value_tax(company_id, existing, op.tin)
                self.ledger.set_subconto_value_legal_name(company_id, existing, op.name)
                added.add(existing)
            elif op.name and self._guessed_name(company_id, existing):
                # a bank's file named it first: the portal's name now
                self.ledger.set_official_name(company_id, existing, op.name, short_name(op.name))
            found[key] = existing
        return found, added

    def _guessed_name(self, company_id: int, value_id: int) -> bool:
        """A counterparty without the portal's name yet: none, or a bank's file's guess."""
        row = self.conn.execute(
            "SELECT legal_name, name_provisional FROM subconto_values "
            "WHERE company_id = ? AND id = ?",
            (company_id, value_id),
        ).fetchone()
        return row is not None and (not row["legal_name"] or bool(row["name_provisional"]))

    def move_fees_to(self, company_id: int, fee_account: int) -> int:
        """The fees of the open period on other accounts go to `fee_account` (loaded before
        the settings named it): each keeps its number and status — all or none. How many."""
        from modern_gl.application.bank.fee_moves import fees_elsewhere

        with transaction(self.conn):
            return sum(
                self.change_line_account(company_id, ids, old, fee_account)
                for old, ids in fees_elsewhere(self.conn, company_id, fee_account).items()
            )

    def unidentified_account(self, company_id: int) -> int:
        """The account of what nobody knows yet (D184): the settings' one; a
        company without it gets «76.9 Невыясненные поступления и списания» — under 76 when
        that is a group, without a code when 76.9 is taken — and keeps it in the settings."""
        found = self.ledger.account_role(company_id, UNIDENTIFIED)
        if found is not None:
            return found
        taken = self.conn.execute(
            "SELECT code, is_group FROM accounts WHERE company_id = ? AND code IN ('76', '76.9')",
            (company_id,),
        ).fetchall()
        codes = {r["code"]: r["is_group"] for r in taken}
        made = self.ledger.add_account(
            company_id,
            None if "76.9" in codes else "76.9",
            trd("Невыясненные поступления и списания"),
            parent="76" if codes.get("76") else None,
            account_type="other_liability",
            two_sided=True,
        )
        self.ledger.set_account_role(company_id, UNIDENTIFIED, made)
        return made

    def _to_unidentified(
        self, company_id: int, data: BankOperationInput
    ) -> BankOperationInput | None:
        """The lines whose account is not known go to the unidentified account; None —
        every line has its account."""
        if all(x.account_id is not None for x in data.lines):
            return None
        account = self.unidentified_account(company_id)
        lines = tuple(
            replace(x, account_id=account, subconto=()) if x.account_id is None else x
            for x in data.lines
        )
        return replace(data, kind=OTHER, lines=lines)

    def _post_or_draft(
        self, company_id: int, data: BankOperationInput, post: bool, why: str = ""
    ) -> tuple[str, str, int]:
        """The operation saved: posted when `post` and nothing `why` not to, else (and
        when posting fails) a draft. -> (POSTED or DRAFT, why a draft, its GL document)."""
        if post and not why:
            try:
                with transaction(self.conn):  # a savepoint: what did not post is undone
                    saved = self.save_bank_operation(company_id, data, post=True)
                return POSTED, "", self._bank_row(company_id, saved)["document_id"]
            except LedgerError as e:
                why = str(e)
        saved = self.save_bank_operation(company_id, data, post=False)
        why = why or tr("загружено черновиком")
        self._set_note(company_id, saved, why)  # the statement says why it waits
        return DRAFT, why, self._bank_row(company_id, saved)["document_id"]

    def _link_reference(
        self, company_id: int, operation_id: int, reference: str, amount: int
    ) -> int:
        """A line of the bank's file is the operation typed by hand (D187): the operation
        gets its reference and the bank's amount, the audit trail keeps that it had none.
        -> its document."""
        self.conn.execute(
            "UPDATE bank_operations SET reference = ?, bank_amount = ? "
            "WHERE company_id = ? AND id = ?",
            (reference, amount, company_id, operation_id),
        )
        self._audit(company_id, "bank_operation", operation_id, "update", {"reference": ""})
        return self._bank_row(company_id, operation_id)["document_id"]

    def _note_by_document(self, company_id: int, document_id: int, note: str) -> None:
        self.conn.execute(
            "UPDATE bank_operations SET note = ? WHERE company_id = ? AND document_id = ?",
            (note, company_id, document_id),
        )

    def _line_codes(
        self, company_id: int, data: BankOperationInput
    ) -> tuple[tuple[str, str, int], ...]:
        """(account's code, e-qaimə, amount) of each line: what the operation becomes."""
        return tuple(
            (
                self._account(company_id, x.account_id)["code"] if x.account_id else "",
                x.invoice,
                x.amount,
            )
            for x in data.lines
        )

    def _made_row(
        self,
        company_id: int,
        op: ImportedOperation,
        data: BankOperationInput,
        state: str,
        why: str,
        document: int | None,
    ) -> ImportRow:
        """The row of an operation made: its lines by code, and the accounts themselves —
        a page says them by name (D276)."""
        accounts = tuple(x.account_id for x in data.lines)
        codes = self._line_codes(company_id, data)
        return ImportRow(op, state, codes, why, document, accounts=accounts)

    def _import_closing(
        self, company_id: int, place: BankPlace, day: str, amount: int, source: str
    ) -> int:
        """The bank's balance at the end of the day, on the day's statement or on the
        period's that ends that day (a period that ends later: nothing to compare); a new
        statement is marked as the `source`'s ('api', 'file')."""
        covering = self.conn.execute(
            "SELECT date_from, date_to FROM bank_statements WHERE company_id = ? "
            "AND account_id = ? AND COALESCE(value_id, 0) = ? AND date_from <= ? "
            "AND date_to >= ?",
            (company_id, place.account_id, place.value_id or 0, day, day),
        ).fetchone()
        start, end = (covering["date_from"], covering["date_to"]) if covering else (day, day)
        if end != day:
            return 0
        statement_id = self.set_bank_closing(
            company_id, place.account_id, place.value_id, start, end, amount
        )
        if covering is None:
            self.conn.execute(
                "UPDATE bank_statements SET source = ? WHERE company_id = ? AND id = ?",
                (source, company_id, statement_id),
            )
        return 1
