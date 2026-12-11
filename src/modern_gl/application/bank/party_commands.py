"""A payment's lines over what it pays, and the counterparty of a bank file's line: a
sender with a VÖEN the directory lacks is added under the bank's spelling, marked a guess
the tax portal's name replaces (whichever is loaded first, the same directory). A line
without a VÖEN whose sender the directory lacked finds the counterparty once it is there —
a person added it — and is spread over its unpaid e-qaimə as the import would have done.
It stays a draft: a person checks it."""

from __future__ import annotations

from dataclasses import dataclass, fields, replace

from modern_gl.application.bank.advances import payment_lines
from modern_gl.application.bank.deposit_import import invoices_in
from modern_gl.application.bank.file_import import Payment, payment_check
from modern_gl.application.bank.import_commands import BankImportCommands
from modern_gl.application.bank.operations import (
    CUSTOMER,
    OUT,
    SUPPLIER,
    BankLine,
    BankOperation,
    BankOperationInput,
    last_lines,
    load_bank_operations,
)
from modern_gl.application.bank.parties import statement_party
from modern_gl.application.bank.party_groups import settlement_account
from modern_gl.application.bank.waiting import waiting_for_invoices
from modern_gl.application.invoices import PartyNumbers
from modern_gl.application.invoices.counterparties import short_name
from modern_gl.domain.accounts import ADVANCE_PAID, ADVANCE_RECEIVED
from modern_gl.domain.errors import LedgerError
from modern_gl.i18n import tr
from modern_gl.infrastructure.db import transaction


@dataclass(frozen=True)
class WaitingPayment:
    """A draft loaded from a file, as the file's line was: what `payment_check` reads."""

    op: BankOperation

    @property
    def day(self) -> str:
        return self.op.doc_date

    @property
    def direction(self) -> str:
        return self.op.direction

    @property
    def amount(self) -> int:
        return self.op.total

    @property
    def kind(self) -> str:
        return self.op.kind

    @property
    def pays_vat(self) -> bool:
        return any(line.pays_vat for line in self.op.lines)

    @property
    def invoices(self) -> tuple[tuple[str, int | None], ...]:
        return tuple((number, None) for number in invoices_in(self.op.memo))


@dataclass(frozen=True)
class Rechecked:
    posted: int  # the drafts the books now answer: posted
    waiting: int  # the drafts that still name an e-qaimə the books lack


class BankPartyCommands(BankImportCommands):
    # the counterparties' numbers, read once while a statement is loaded (`_import_files`)
    _known_numbers: PartyNumbers | None = None

    def adopt_parties(self, company_id: int) -> int:
        """The drafts loaded from a file and not touched by a person since: one that waits
        for a counterparty gets the one found now by the sender's VÖEN or name; one that
        has it is spread again over what is unpaid now (the e-qaimə came after the bank).
        How many got a counterparty."""
        with transaction(self.conn):
            return self._adopt_parties(company_id)

    def recheck_waiting(self, company_id: int) -> Rechecked:
        """The e-qaimə came after the bank (D300): the drafts are spread again, and one
        that has nothing to ask any more — every number it names is unpaid and not
        exceeded — is posted, as the import would have posted it: nobody saw it, the
        statement marks it. Then the rest are spread over what is still unpaid."""
        before = self._draft_notes(company_id)
        with transaction(self.conn):
            self._adopt_parties(company_id)
        now = self._draft_notes(company_id)
        answered = [i for i, note in before.items() if note and now.get(i) == ""]
        posted = 0
        for op in load_bank_operations(self.conn, company_id, answered).values():
            data = BankOperationInput(
                **{f.name: getattr(op, f.name) for f in fields(BankOperationInput)}
            )
            try:
                with transaction(self.conn):
                    self.save_bank_operation(company_id, data, op.id, post=True)
            except LedgerError as e:  # a closed period, no rate: it stays, and says why
                self._set_note(company_id, op.id, str(e))
                continue
            posted += 1
        if posted:
            with transaction(self.conn):
                self._adopt_parties(company_id)
        return Rechecked(posted, waiting_for_invoices(self.conn, company_id))

    def _draft_notes(self, company_id: int) -> dict[int, str]:
        """The import's note of every draft payment a file brought, oldest first."""
        return {
            r["id"]: r["note"] or ""
            for r in self.conn.execute(
                "SELECT o.id, o.note FROM bank_operations o "
                "JOIN documents d ON d.company_id = o.company_id AND d.id = o.document_id "
                "WHERE o.company_id = ? AND d.status = 'draft' AND o.kind IN (?, ?) "
                "AND (o.party_tin <> '' OR o.party_name <> '') "
                "ORDER BY d.doc_date, d.number",
                (company_id, SUPPLIER, CUSTOMER),
            )
        }

    def _adopt_parties(self, company_id: int) -> int:
        notes = {
            r["id"]: r["note"]
            for r in self.conn.execute(
                "SELECT o.id, o.note FROM bank_operations o "
                "JOIN documents d ON d.company_id = o.company_id AND d.id = o.document_id "
                "WHERE o.company_id = ? AND d.status = 'draft' "
                "AND o.kind IN (?, ?) AND o.note <> '' "
                "AND (o.party_tin <> '' OR o.party_name <> '') "
                "ORDER BY d.doc_date, d.number",
                (company_id, SUPPLIER, CUSTOMER),
            )
        }
        ids = list(notes)
        waiting = load_bank_operations(self.conn, company_id, ids)
        found: dict[tuple[str, str], int | None] = {}
        adopted = 0
        for operation_id in ids:
            op = waiting[operation_id]
            party = op.counterparty_id
            if party is None:
                sender = (op.party_tin, op.party_name)
                if sender not in found:
                    found[sender] = self._bank_party(company_id, *sender)
                party = found[sender]
                if party is None:
                    continue
                adopted += 1
            lines, why = self._payment_lines(company_id, WaitingPayment(op), party)
            same = party == op.counterparty_id and tuple(lines) == op.lines
            if same and why == notes[operation_id]:
                continue  # nothing new since the import
            data = BankOperationInput(
                **{f.name: getattr(op, f.name) for f in fields(BankOperationInput)}
            )
            data = replace(data, counterparty_id=party, lines=tuple(lines))
            self.save_bank_operation(company_id, data, operation_id, post=False)
            self._set_note(company_id, operation_id, why)
        return adopted

    def _bank_party(self, company_id: int, tin: str, name: str) -> int | None:
        """The counterparty of a bank file's sender; one with a VÖEN the directory lacks
        is added with the bank's name as a guess (`add_provisional_counterparty`)."""
        found = statement_party(self.conn, company_id, tin, name)
        if found is None and tin:
            found = self.ledger.add_provisional_counterparty(company_id, tin, short_name(name))
        return found

    def _payment_lines(
        self,
        company_id: int,
        op: Payment,
        counterparty: int | None,
        waits: str = "",
        said: int | None = None,
    ) -> tuple[list[BankLine], str]:
        """A supplier's (customer's) payment over the e-qaimə it pays (D78): the account
        its debt lies on (D295), else of last time, else the kind's (the rule, 60, 62);
        `waits` — why it is not posted whatever it pays; `said` — the account a person
        chose, over those. Without a counterparty — the account alone: nobody else's
        subconto."""
        invoices, why = payment_check(
            self.conn, company_id, op, counterparty, waits, self._known_numbers
        )
        before = (
            last_lines(self.conn, company_id, op.direction, counterparty)
            if counterparty is not None
            else []
        )
        owed = None
        if said is None and counterparty is not None:  # of the debt (D295), of its folder (D297)
            numbers = [number for number, _ in invoices]
            owed = settlement_account(
                self.conn, company_id, counterparty, op.kind, op.direction, op.day, numbers
            )
        said = said or owed
        if said is not None and (not before or before[0].account_id != said):
            before = []  # last time's contract is another account's
        account = said or (
            before[0].account_id if before else self._account_of_kind(company_id, op.kind)
        )
        if account is None:
            return [BankLine(None, op.amount)], tr("не найден счёт расчётов")
        role = ADVANCE_PAID if op.direction == OUT else ADVANCE_RECEIVED
        lines = payment_lines(
            self.conn,
            company_id,
            account_id=account,
            account_type=self._account(company_id, account)["account_type"],
            subconto=before[0].subconto if before else (),
            counterparty_id=counterparty,
            amount=op.amount,
            direction=op.direction,
            day=op.day,
            invoices=invoices,
            # the ƏDV paid ahead stays on the settlement account (D145)
            advance_account=None if op.pays_vat else self.ledger.account_role(company_id, role),
        )
        if op.pays_vat:
            lines = [replace(line, pays_vat=True) for line in lines]
        return lines, why
