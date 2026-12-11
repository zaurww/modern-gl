"""The ƏDV deposit account's statement from the tax portal (D112): one scenario, one
transaction — the operations the books do not have become bank operations (posted when
everything is known, else drafts: «не разнесены»), those entered by hand get their
reference, every day gets the balance by the portal."""

from __future__ import annotations

from collections.abc import Collection, Mapping, Sequence
from dataclasses import dataclass, field, replace

from modern_gl.application.bank.account_rules import tax_rule
from modern_gl.application.bank.advances import payment_lines
from modern_gl.application.bank.check_commands import BankCheckCommands
from modern_gl.application.bank.deposit_doubts import DEPOSIT_DOUBTS
from modern_gl.application.bank.deposit_import import (
    DepositOperation,
    day_closings,
    plan_deposit_import,
    portal_loads,
    previous_lines,
)
from modern_gl.application.bank.deposit_reconciliation import (
    DepositReconciliation,
    books_figures,
)
from modern_gl.application.bank.import_commands import (
    BankImportCommands,
    party_key,
    said_of,
    way_key,
)
from modern_gl.application.bank.import_review import (
    Known,
    ReviewGroup,
    known_before,
    review,
    sure,
    waiting,
)
from modern_gl.application.bank.imported import KNOWN, LINKED, POSTED, ImportRow
from modern_gl.application.bank.operation_types import OperationType, operation_type
from modern_gl.application.bank.operations import (
    CUSTOMER,
    SUPPLIER,
    TAX,
    TRANSFER,
    VAT_DEPOSIT_KINDS,
    BankLine,
    BankOperationInput,
    default_memo,
    kind_of_account,
)
from modern_gl.application.bank.party_groups import settlement_account
from modern_gl.application.bank.places import BankPlace
from modern_gl.application.common import now
from modern_gl.domain.accounts import OUTPUT_VAT
from modern_gl.domain.errors import ValidationError
from modern_gl.i18n import tr
from modern_gl.infrastructure.db import Connection, dry_run, transaction

Said = OperationType | str  # the company's own kind the user chose, or a nature


@dataclass
class DepositImported:
    """What the import did, for the message after it."""

    posted: int = 0
    drafts: list[tuple[DepositOperation, str]] = field(default_factory=list)  # and why
    linked: int = 0  # entered by hand, now marked as the portal's
    known: int = 0  # loaded before
    counterparties: int = 0  # added to the directory by VÖEN
    closings: int = 0  # days whose balance by the portal was written
    rows: list[ImportRow] = field(default_factory=list)  # in the order of the portal


def deposit_known(conn: Connection, company_id: int, place: BankPlace) -> Known:
    """What the books knew before a load of the deposit (`import_review.known_before`)."""
    return known_before(conn, company_id, bool(portal_loads(conn, company_id, place)))


def deposit_review(rows: Sequence[ImportRow], known: Known) -> list[ReviewGroup]:
    """The load by counterparty, the doubts in the deposit's words (D290)."""
    return review(rows, known, DEPOSIT_DOUBTS)


@dataclass(frozen=True)
class Chosen:
    """What a person chose for an operation of the load."""

    account: int | None = None  # the GL account, over the one guessed
    said: Said | None = None  # the kind, over what the portal suggests
    why: str = ""  # the doubt nobody answered: the operation waits as a draft (D292)


class VatDepositCommands(BankImportCommands, BankCheckCommands):
    def import_vat_deposit(  # noqa: PLR0913 the load and what the user chose
        self,
        company_id: int,
        place: BankPlace,
        operations: Sequence[DepositOperation],
        balance: int,
        period: tuple[str, str] | None = None,
        *,
        take: Collection[str] | None = None,
        post: bool = True,
        accounts: Mapping[str, int] | None = None,
        kinds: Mapping[str, str | int] | None = None,
        confirmed: Collection[str] | None = None,
    ) -> DepositImported:
        """Load the portal's operations into the deposit account: `operations` — from a day
        up to now, `balance` — the account's balance by the portal now; `period` — the
        days to load (the later operations only count the balance back), remembered as
        loaded (D115) unless `take` (the references to load; None — all) left one out;
        `post` False — the new ones become drafts; `accounts` — the account the user chose
        for a counterparty (`party_key` → the GL account), over the one guessed; `kinds` —
        what the user said its operations are (`party_key` → a nature: SUPPLIER, CUSTOMER,
        TAX, TRANSFER, or the id of the company's own kind, D282), over what the portal
        suggests; `confirmed` — a person looked through the load by counterparty (D290) and
        answered these doubts (`way_key`): what is sure is marked checked, a doubt not
        answered is not posted on a guess — its operations wait as drafts that say why
        (D292); None — nobody looked. Loading again adds nothing."""
        hold: Mapping[str, str] = {}
        if confirmed is not None and post:
            seen = self.preview_vat_deposit(
                company_id, place, operations, balance, period, accounts, kinds
            )
            hold = waiting(
                deposit_review(seen.rows, deposit_known(self.conn, company_id, place)), confirmed
            )
        with transaction(self.conn):
            before = deposit_known(self.conn, company_id, place)
            done = self._import_deposit(
                company_id, place, operations, balance, period, take, post, accounts, kinds, hold
            )
            if confirmed is not None:
                self._mark_sure(company_id, sure(deposit_review(done.rows, before), confirmed))
            return done

    def preview_vat_deposit(
        self,
        company_id: int,
        place: BankPlace,
        operations: Sequence[DepositOperation],
        balance: int,
        period: tuple[str, str] | None = None,
        accounts: Mapping[str, int] | None = None,
        kinds: Mapping[str, str | int] | None = None,
    ) -> DepositImported:
        """What the import would do, nothing written: the import itself, rolled back — the
        preview and the import cannot differ."""
        with dry_run(self.conn):
            done = self._import_deposit(
                company_id, place, operations, balance, period, accounts=accounts, kinds=kinds
            )
        done.rows = [replace(row, document_id=None) for row in done.rows]
        return done

    def _import_deposit(  # noqa: PLR0913 the load and what the user chose
        self,
        company_id: int,
        place: BankPlace,
        operations: Sequence[DepositOperation],
        balance: int,
        period: tuple[str, str] | None,
        take: Collection[str] | None = None,
        post: bool = True,
        accounts: Mapping[str, int] | None = None,
        kinds: Mapping[str, str | int] | None = None,
        hold: Mapping[str, str] | None = None,
    ) -> DepositImported:
        done = DepositImported()
        waits = hold or {}
        chosen = accounts or {}
        operations, said = self._kinds_said(company_id, operations, kinds or {})
        closings = day_closings(operations, balance)
        if period is not None:
            first, last = period
            operations = [op for op in operations if first <= op.day <= last]
            closings = {day: n for day, n in closings.items() if first <= day <= last}
        plan = plan_deposit_import(self.conn, company_id, place, operations)
        done.known = len(plan.known)
        rows = [ImportRow(op, KNOWN) for op in plan.known]
        taken = [x for x in plan.linked if take is None or x[0].reference in take]
        for op, operation_id in taken:
            document = self._link_reference(company_id, operation_id, op.reference, op.amount)
            rows.append(ImportRow(op, LINKED, document_id=document))
            done.linked += 1
        new = [op for op in plan.new if take is None or op.reference in take]
        parties, added = self._import_parties(company_id, new)
        done.counterparties = len(added)
        rows += [
            self._deposit_new(
                company_id,
                place,
                x,
                parties.get(party_key(x)),
                post,
                done,
                Chosen(said_of(x, chosen), said_of(x, said), waits.get(way_key(x), "")),
            )
            for x in new
        ]
        self._forget_removed(
            company_id,
            [
                (x.reference, place.account_id, place.value_id)
                for x in (*new, *(t[0] for t in taken))
            ],
        )
        for day, amount in sorted(closings.items()):
            done.closings += self._import_closing(company_id, place, day, amount, "api")
        if period is not None and len(taken) + len(new) == len(plan.linked) + len(plan.new):
            self._remember_load(company_id, place, period, operations)
        moments = {id(op): op.moment for op in operations}
        done.rows = sorted(rows, key=lambda row: moments[id(row.op)])
        return done

    def _mark_sure(self, company_id: int, rows: Sequence[ImportRow]) -> None:
        documents = {r.document_id for r in rows if r.state == POSTED}
        operations = self.conn.execute(
            "SELECT id, document_id FROM bank_operations WHERE company_id = ?", (company_id,)
        ).fetchall()
        ids = [r["id"] for r in operations if r["document_id"] in documents]
        self.mark_checked(company_id, ids, True)

    def _deposit_new(
        self,
        company_id: int,
        place: BankPlace,
        op: DepositOperation,
        counterparty: int | None,
        post: bool,
        done: DepositImported,
        chosen: Chosen,
    ) -> ImportRow:
        """A new operation posted (a draft, when posting fails — and why); `chosen` — what
        the person chose for it, and the doubt nobody answered: a draft that says it."""
        data, type_id = self._deposit_operation(
            company_id, place, op, counterparty, chosen.account, chosen.said
        )
        state, reason, document = self._post_or_draft(company_id, data, post, chosen.why)
        # which tax: «as last time» of the next one goes by it; the account chosen — the rule
        self._tax_noted(
            company_id, document, op.tax_code, chosen.account if data.kind == TAX else None
        )
        if type_id is not None:
            self.conn.execute(
                "INSERT INTO bank_operation_typed (company_id, operation_id, type_id) "
                "SELECT company_id, id, ? FROM bank_operations "
                "WHERE company_id = ? AND document_id = ?",
                (type_id, company_id, document),
            )
        if state == POSTED:
            done.posted += 1
        else:
            done.drafts.append((op, reason))
        return ImportRow(
            op,
            state,
            self._line_codes(company_id, data),
            reason,
            document,
            kind=data.kind,
            type_id=type_id,
            accounts=tuple(x.account_id for x in data.lines),
        )

    def mark_deposit_reconciled(
        self, company_id: int, place: BankPlace, seen: DepositReconciliation
    ) -> None:
        """The period reconciled with the portal (D118): the portal's figures as seen, the
        books' as they are now; marked again — the new ones."""
        first, last = seen.date_from, seen.date_to
        if last < first:
            raise ValidationError(tr("начало периода позже конца"))
        books = books_figures(self.conn, company_id, place, first, last)
        key = (company_id, place.account_id, place.value_id or 0, first, last)
        with transaction(self.conn):
            self.conn.execute(
                "DELETE FROM bank_portal_reconciled WHERE company_id = ? AND account_id = ? "
                "AND COALESCE(value_id, 0) = ? AND date_from = ? AND date_to = ?",
                key,
            )
            self.conn.execute(
                "INSERT INTO bank_portal_reconciled (company_id, account_id, value_id, "
                "date_from, date_to, reconciled_at, portal_opening, portal_in, portal_out, "
                "books_opening, books_in, books_out) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
                (
                    company_id,
                    place.account_id,
                    place.value_id,
                    first,
                    last,
                    now(),
                    seen.portal.opening,
                    seen.portal.money_in,
                    seen.portal.money_out,
                    books.opening,
                    books.money_in,
                    books.money_out,
                ),
            )

    def _remember_load(
        self,
        company_id: int,
        place: BankPlace,
        period: tuple[str, str],
        operations: Sequence[DepositOperation],
    ) -> None:
        first, last = period
        if last < first:
            raise ValidationError(tr("начало периода позже конца"))
        self.conn.execute(
            "INSERT INTO bank_portal_loads (company_id, account_id, value_id, date_from, "
            "date_to, loaded_at, operations) VALUES (?, ?, ?, ?, ?, ?, ?)",
            (
                company_id,
                place.account_id,
                place.value_id,
                first,
                last,
                now(),
                sum(1 for op in operations if op.done),
            ),
        )

    def _party_kind(
        self, company_id: int, counterparty: int, direction: str
    ) -> tuple[str, int | None] | None:
        """What the counterparty was the last time its money went this way: a supplier or a
        customer, and the company's own kind it was given (D282). The other way says
        nothing: a firm both sells to the company and buys from it."""
        row = self.conn.execute(
            "SELECT o.kind, t.type_id FROM bank_operations o "
            "JOIN documents d ON d.id = o.document_id "
            "LEFT JOIN bank_operation_typed t ON t.company_id = o.company_id "
            "AND t.operation_id = o.id "
            "WHERE o.company_id = ? AND o.counterparty_id = ? AND o.direction = ? "
            "AND o.kind IN (?, ?) "
            "ORDER BY d.doc_date DESC, d.number DESC LIMIT 1",
            (company_id, counterparty, direction, SUPPLIER, CUSTOMER),
        ).fetchone()
        return (row["kind"], row["type_id"]) if row else None

    def _tax_last(
        self, company_id: int, place: BankPlace, code: str
    ) -> tuple[list[BankLine], int | None]:
        """The lines of the last payment of the tax (its budget code) from the account, and
        the company's own kind it was given."""
        row = self.conn.execute(
            "SELECT o.id, t.type_id FROM bank_operations o "
            "JOIN documents d ON d.id = o.document_id "
            "LEFT JOIN bank_operation_typed t ON t.company_id = o.company_id "
            "AND t.operation_id = o.id "
            "WHERE o.company_id = ? AND o.account_id = ? AND o.kind = ? AND o.tax_code = ? "
            "ORDER BY d.doc_date DESC, d.number DESC LIMIT 1",
            (company_id, place.account_id, TAX, code),
        ).fetchone()
        if row is None:
            return [], None
        lines = [
            BankLine(r["account_id"], 0, (r["sc1"], r["sc2"], r["sc3"]))
            for r in self.conn.execute(
                "SELECT account_id, sc1, sc2, sc3 FROM bank_operation_lines WHERE company_id = ? "
                "AND operation_id = ? AND account_id IS NOT NULL ORDER BY line_no",
                (company_id, row["id"]),
            )
        ]
        return lines, row["type_id"]

    def _kinds_said(
        self,
        company_id: int,
        operations: Sequence[DepositOperation],
        kinds: Mapping[str, str | int],
    ) -> tuple[list[DepositOperation], dict[str, Said]]:
        """The operations with the kind the user said for their counterparty (`party_key`,
        or `way_key` — of its money one way → a nature, or the id of the company's own
        kind), and what was said."""
        said: dict[str, Said] = {}
        natures: dict[str, str] = {}
        for party, kind in kinds.items():
            own = operation_type(self.conn, company_id, kind) if isinstance(kind, int) else None
            natures[party] = own.nature if own else str(kind)
            said[party] = own or natures[party]
        if any(nature not in VAT_DEPOSIT_KINDS for nature in natures.values()):
            raise ValidationError(tr("Неверный тип операции"))
        out = [replace(op, kind=said_of(op, natures) or op.kind) for op in operations]
        return out, said

    def _deposit_operation(
        self,
        company_id: int,
        place: BankPlace,
        op: DepositOperation,
        counterparty: int | None,
        chosen: int | None = None,
        said: Said | None = None,
    ) -> tuple[BankOperationInput, int | None]:
        """The operation as the line typed in the statement would be: the account the user
        chose, else the account of last time (else 68.2 ƏDV by its role, the first account
        of the kind's type: 60, 62 — not the codes: the company's chart may have others),
        the ƏDV over the e-qaimə named, oldest first. A transfer from the company's bank:
        which bank — the user says (a draft). The kind: the one the user `said` (last
        time's account only when of that kind), else the counterparty's last time the
        money went this way, else the portal's: in — a customer, out — a supplier. The
        company's
        own kind (`own`, or the counterparty's last time) posts to its account, when the
        book's rule names one. -> the operation, its own kind."""
        kind, before = op.kind, previous_lines(self.conn, company_id, place, op, counterparty)
        own = said if isinstance(said, OperationType) else None
        type_id = own.id if own else None
        if kind == TAX and op.tax_code:  # the same tax last time: another one's account is not its
            before, last_type = self._tax_last(company_id, place, op.tax_code)
            type_id = type_id if said else last_type
        if said and before and before[0].account_id is not None:
            was = kind_of_account(self._account(company_id, before[0].account_id)["account_type"])
            before = before if was == kind else []
        elif not said and counterparty is not None and kind in (SUPPLIER, CUSTOMER):
            last = self._party_kind(company_id, counterparty, op.direction)
            kind, type_id = last if last else (kind, None)
        account, subconto = (before[0].account_id, before[0].subconto) if before else (None, ())
        if counterparty is not None and chosen is None:  # of the debt (D295), of the folder (D297)
            numbers = [number for number, _ in op.invoices]
            owed = settlement_account(
                self.conn, company_id, counterparty, kind, op.direction, op.day, numbers
            )
            if owed is not None and owed != account:
                account, subconto = owed, ()
        if own and own.account_id is not None:
            account, subconto = own.account_id, ()
        rule = tax_rule(self.conn, company_id, op.tax_code) if kind == TAX else None
        if rule is not None and not (own and own.account_id) and rule != account:
            account, subconto = rule, ()  # the company's rule for the budget code (D294)
        if chosen is not None and chosen != account:
            self._account(company_id, chosen)  # the company's own: else NotFoundError
            account, subconto = chosen, ()
        if account is None and kind == TAX:  # the deposit pays the budget only ƏDV
            account = self.ledger.account_role(company_id, OUTPUT_VAT)
        if account is None and kind != TRANSFER:
            account = self._account_of_kind(company_id, kind)
        if account is None:
            number = op.invoices[0][0] if len(op.invoices) == 1 else ""
            lines = [BankLine(None, op.amount, (), number)]
        else:
            lines = payment_lines(
                self.conn,
                company_id,
                account_id=account,
                account_type=self._account(company_id, account)["account_type"],
                subconto=subconto,
                counterparty_id=counterparty,
                amount=op.amount,
                direction=op.direction,
                day=op.day,
                invoices=op.invoices,
            )
        name = op.name if counterparty is not None else ""
        return BankOperationInput(
            doc_date=op.day,
            direction=op.direction,
            account_id=place.account_id,
            subconto=place.subconto,
            kind=kind,
            counterparty_id=counterparty,
            lines=tuple(lines),
            memo=op.memo or default_memo(op.direction, kind, name),
            reference=op.reference,
            bank_amount=op.amount,
        ), type_id
