"""Bank statement files into the bank module: one scenario, one transaction — the lines the
books do not have become bank operations (posted when sure, else drafts that say why), a
conversion between the company's accounts — one conversion of both files' lines, every
day of a file gets the bank's balance. Loading a file again adds nothing: a line is known
by its reference. A file adds no counterparty: a sender the directory lacks waits as a
draft with the bank's VÖEN and name (`parties`, `party_commands`)."""

from __future__ import annotations

from collections.abc import Collection, Mapping, Sequence
from dataclasses import dataclass, field, replace

from modern_gl.application.bank.account_rules import tax_account
from modern_gl.application.bank.deposit_import import previous_lines
from modern_gl.application.bank.file_accounts import NewFileAccount
from modern_gl.application.bank.file_fit import check_files_fit
from modern_gl.application.bank.file_import import (
    CONVERSION,
    FileOperation,
    asks_only,
    book_key,
    budget_code,
    file_operations,
    iban_places,
    lines_in_books,
    tax_lines_before,
)
from modern_gl.application.bank.file_links import FileLinkCommands
from modern_gl.application.bank.file_review import (
    FileSaid,
    FileSaidCommands,
    file_known,
    file_review,
)
from modern_gl.application.bank.files import BankFile, BankFileError
from modern_gl.application.bank.iban_rules import iban_rule, lines_last_time
from modern_gl.application.bank.import_commands import party_key
from modern_gl.application.bank.import_review import waiting
from modern_gl.application.bank.imported import (
    DRAFT,
    KNOWN,
    LINKED,
    POSTED,
    SKIPPED,
    ImportRow,
)
from modern_gl.application.bank.operations import (
    CUSTOMER,
    FEE,
    KIND_TYPES,
    OTHER,
    SALARY,
    SUPPLIER,
    TAX,
    TRANSFER,
    BankLine,
    BankOperation,
    BankOperationInput,
    default_memo,
    kind_of_account,
    load_bank_operation,
)
from modern_gl.application.bank.parties import unknown_party_text
from modern_gl.application.bank.places import BankPlace
from modern_gl.application.bank.split import BankSplitCommands, Part
from modern_gl.application.bank.split_offer import offered_parts
from modern_gl.application.catalog import Catalog
from modern_gl.application.common import account_kinds
from modern_gl.application.invoices import PartyNumbers
from modern_gl.domain.accounts import BANK_FEE
from modern_gl.i18n import tr, trd
from modern_gl.infrastructure.db import Row, dry_run, transaction


@dataclass
class FileImported:
    """What the import did (would do), for the window."""

    posted: int = 0
    drafts: int = 0
    known: int = 0  # loaded before
    linked: int = 0  # typed by hand, got the reference
    unknown_parties: int = 0  # senders the directory lacks: their lines wait
    closings: int = 0  # days whose balance by the bank was written
    skipped: int = 0  # lines of the files left out of the books (why — in the rows)
    differ: int = 0  # in the books with another amount than the bank's (which — in the rows)
    accounts: dict[str, BankPlace] = field(default_factory=dict)  # IBAN -> the file's account
    made: int = 0  # bank accounts made for files (D245)
    rows: list[ImportRow] = field(default_factory=list)  # in the order of the files
    # the operation of each new line, by reference (a preview: to split it, D283)
    operations: dict[str, BankOperation] = field(default_factory=dict)
    # the split offered: several unpaid e-qaimə come to the line's amount (D283)
    offers: dict[str, tuple[Part, ...]] = field(default_factory=dict)

    def count(self, rows: list[ImportRow]) -> None:
        self.rows = rows
        self.skipped = sum(1 for row in rows if row.state == SKIPPED)
        self.known = sum(1 for row in rows if row.state == KNOWN)
        # a known line carries its document only when the books differ from the bank
        self.differ = sum(1 for row in rows if row.state == KNOWN and row.document_id is not None)
        self.linked = sum(1 for row in rows if row.state == LINKED)
        self.posted = sum(1 for row in rows if row.state == POSTED)
        self.drafts = sum(1 for row in rows if row.state == DRAFT)


def _left_out(
    ops: Sequence[FileOperation], rows: Sequence[ImportRow], chosen: bool
) -> list[ImportRow]:
    """A row for every line of the files the import said nothing of: no line of a
    statement goes unsaid — it is in the books, or the window says why it is not (the
    fee of a conversion in the books already is in it)."""
    said = {(row.op.reference, getattr(row.op, "place", None)): row.state for row in rows}
    why = tr("галочка снята") if chosen else tr("программа не узнала строку")
    found = []
    for op in ops:
        if (op.reference, op.place) not in said:
            found.append(ImportRow(op, SKIPPED, (), why))
        known = said.get((op.reference, op.place)) == KNOWN
        found += [
            ImportRow(FileOperation(fee, op.place, FEE), KNOWN)
            if known
            else ImportRow(FileOperation(fee, op.place, FEE), SKIPPED, (), why)
            for fee in op.fees
            if (fee.reference, op.place) not in said
        ]
    return found


def _own_account_unknown(op: FileOperation) -> str:
    """Why a transfer between the company's accounts waits: its other account is none of
    the bank accounts, or the bank's form does not name it (a card account's)."""
    if not op.line.iban:
        return tr("перевод между своими счетами: банк не назвал счёт — выберите")
    return tr(
        "свой счёт {iban} не заведён — загрузите его выписку вместе с этой", iban=op.line.iban
    )


def _as_input(op: BankOperationInput) -> BankOperationInput:
    """The operation as typed (a loaded one written again)."""
    names = BankOperationInput.__dataclass_fields__
    return BankOperationInput(**{name: getattr(op, name) for name in names})


class BankFileCommands(FileLinkCommands, BankSplitCommands, FileSaidCommands):
    def import_bank_files(
        self,
        company_id: int,
        files: Sequence[BankFile],
        places: Mapping[str, BankPlace | NewFileAccount],
        *,
        take: Collection[str] | None = None,
        post: bool = True,
        splits: Mapping[str, Sequence[Part]] | None = None,
        said: FileSaid | None = None,
    ) -> FileImported:
        """Load the files into the bank accounts `places` gives them (IBAN -> account; an
        account without an IBAN keeps the file's; a `NewFileAccount` is made); `take` — the
        references to load (None — all), `post` False — the new ones become drafts;
        `splits` — the lines the user split into parts, by reference (D283); `said` — a
        person looked through the load by counterparty (D293) and said this: the kinds and
        accounts are taken, what is sure is marked checked, a doubt not answered is not
        posted on a guess — its lines wait as drafts (D292); None — nobody looked."""
        sure: set[str] = set()
        if said is not None and post:
            said, sure = self._file_looked(company_id, files, places, splits, said)
        with transaction(self.conn):
            done = self._import_with_accounts(company_id, files, places, take, post, said)
            if splits:
                rows = self.split_imported(company_id, done.rows, splits, post=post, strict=True)
                done.count(rows)
            if said is not None:
                self._mark_file_sure(company_id, done.rows, sure)
            return done

    def preview_bank_files(
        self,
        company_id: int,
        files: Sequence[BankFile],
        places: Mapping[str, BankPlace | NewFileAccount],
        splits: Mapping[str, Sequence[Part]] | None = None,
        said: FileSaid | None = None,
    ) -> FileImported:
        """What the import would do, nothing written: the import itself, rolled back; the
        operation each new line becomes — to split it (D283). `said` — as the import takes
        it: a doubt not answered is shown waiting."""
        if said is not None:
            said, _ = self._file_looked(company_id, files, places, splits, said)
        with dry_run(self.conn):
            done = self._import_with_accounts(company_id, files, places, None, True, said)
            if splits:
                rows = self.split_imported(company_id, done.rows, splits, post=True, strict=False)
                done.count(rows)
            done.operations = self.imported_operations(company_id, done.rows)
            cat = Catalog(self.conn, company_id)
            done.offers = {
                reference: parts
                for reference, op in done.operations.items()
                if reference not in (splits or {}) and (parts := offered_parts(cat, op))
            }
        done.rows = [replace(row, document_id=None) for row in done.rows]
        return done

    def _file_looked(
        self,
        company_id: int,
        files: Sequence[BankFile],
        places: Mapping[str, BankPlace | NewFileAccount],
        splits: Mapping[str, Sequence[Part]] | None,
        said: FileSaid,
    ) -> tuple[FileSaid, set[str]]:
        """A person looked through the load: `said` with the doubts nobody answered
        (`hold` — their lines wait as drafts, D292), and the decisions that are sure — no
        doubt of them, or it was answered. The load itself, rolled back, says both."""
        with dry_run(self.conn):
            done = self._import_with_accounts(company_id, files, places, None, True, said)
            if splits:
                done.rows = self.split_imported(
                    company_id, done.rows, splits, post=True, strict=False
                )
        groups = file_review(done.rows, file_known(self.conn, company_id))
        sure = {g.key for g in groups if not g.doubt or g.key in said.confirmed}
        return replace(said, hold=waiting(groups, said.confirmed)), sure

    def _import_with_accounts(
        self,
        company_id: int,
        files: Sequence[BankFile],
        wanted: Mapping[str, BankPlace | NewFileAccount],
        take: Collection[str] | None,
        post: bool,
        said: FileSaid | None = None,
    ) -> FileImported:
        """The accounts the files bring made first, then the files loaded into them."""
        places = {
            iban: place
            if isinstance(place, BankPlace)
            else self.add_file_account(company_id, place)
            for iban, place in wanted.items()
        }
        self._known_numbers = PartyNumbers(self.conn, company_id)  # the import writes payments
        self._file_said = said or FileSaid()
        try:
            done = self._import_files(company_id, files, places, take, post)
        finally:
            self._known_numbers = None
            self._file_said, self._file_types = FileSaid(), {}
        done.accounts = places
        done.made = sum(1 for place in wanted.values() if not isinstance(place, BankPlace))
        return done

    def _import_files(
        self,
        company_id: int,
        files: Sequence[BankFile],
        places: Mapping[str, BankPlace],
        take: Collection[str] | None,
        post: bool,
    ) -> FileImported:
        self._bind_files(company_id, files, places)
        own_tin = self._own_tin(company_id, files)
        # every account known by its IBAN: the other side of a transfer or a conversion
        # is found when one file is loaded alone
        ops = file_operations(files, places, own_tin, iban_places(self.conn, company_id))
        ops = self._sides_of_conversions(company_id, ops)
        ops, self._file_types = self._file_kinds_said(company_id, ops, self._file_said.kinds)
        redo = [op for op in ops if take is None or op.reference in take]
        held, replaced, gone = self._redo_conversion_lines(company_id, redo)
        known = lines_in_books(self.conn, company_id)
        facts = self._known_facts(company_id)
        references = {key[0] for key in known}
        unknown_yet = [op for op in ops if book_key(op) not in known]
        elsewhere = self._other_bank_sides(company_id, unknown_yet, ops)  # the other bank's file
        new = [
            op
            for op in unknown_yet
            if id(op) not in elsewhere and (take is None or op.reference in take)
        ]
        links = self._hand_links(company_id, new)
        self._adopt_parties(company_id)  # the drafts of earlier files: found meanwhile?
        parties, unknown = self._file_parties(company_id, links.to_import(new))
        done = FileImported(unknown_parties=len(unknown))
        written: set[str] = set()  # this import's: a transfer is in both files
        handled: set[int] = set()  # the other side of a conversion, done with its first
        rows = []
        for op in ops:
            if id(op) in handled:
                continue
            in_books = book_key(op) in known and op.kind != CONVERSION
            twin = op.same_as or op.reference  # the other bank's line of the same transfer
            if {op.reference, twin} & written or in_books or id(op) in elsewhere:
                mine = in_books and op.reference not in written
                key = book_key(op)
                rows.append(
                    self._known_row(company_id, op, key, facts) if mine else ImportRow(op, KNOWN)
                )
                continue
            if take is not None and op.reference not in take:
                continue
            if op.kind == CONVERSION and op.reference in held:
                found = self._held_conversion(op, ops, held[op.reference])
            elif op.kind == CONVERSION:
                found = self._file_conversion(
                    company_id,
                    op,
                    ops,
                    post,
                    references,
                    replaced.get(op.reference, ()),
                    gone.get(op.reference, ()),
                )
            elif op.kind == TRANSFER and (other := self._transfer_of(company_id, op)):
                found = [self._file_other_side(company_id, op, other, post)]  # its other line
            else:
                party = parties.get(party_key(op))
                linked, hold = self._link_hand_typed(company_id, op, links)
                found = [linked or self._file_new(company_id, op, party, post, hold)]
            handled.update(id(row.op) for row in found)
            written.add(op.reference)
            rows += found
        new = (POSTED, DRAFT, LINKED)
        self._forget_removed(
            company_id,
            [book_key(r.op) for r in rows if r.state in new and isinstance(r.op, FileOperation)],
        )
        done.count(rows + _left_out(ops, rows, take is not None))
        for file in files:
            if file.iban in places:
                done.closings += self._file_closings(company_id, places[file.iban], file)
        return done

    def _transfer_of(self, company_id: int, op: FileOperation) -> Row | None:
        """The transfer of the line's reference another account of the company holds (the
        same bank numbers both accounts' lines of it alike), as (id, number); None — none:
        a payment of the same number is another account's line, not this one's."""
        return self.conn.execute(
            "SELECT o.id, d.number FROM bank_operations o "
            "JOIN documents d ON d.company_id = o.company_id AND d.id = o.document_id "
            "WHERE o.company_id = ? AND o.reference = ? AND o.kind = ? ORDER BY d.number LIMIT 1",
            (company_id, op.reference, TRANSFER),
        ).fetchone()

    def _file_other_side(
        self, company_id: int, op: FileOperation, row: Row, post: bool
    ) -> ImportRow:
        """A transfer between the company's accounts whose other account's line is in the
        books already — as an operation that does not come to this account (loaded while
        this account was not known; posted by hand onto 57): this account's line is not
        there yet. The other one waits for its account — it gets this one; it went
        elsewhere — this line goes to the same account (57 closes), a draft that says so."""
        other = load_bank_operation(self.conn, company_id, row["id"])
        waits = len(other.lines) == 1 and other.lines[0].account_id is None
        if waits and other.status == "draft" and other.direction != op.direction:
            line = replace(
                other.lines[0], account_id=op.place.account_id, subconto=op.place.subconto
            )
            data = _as_input(replace(other, kind=TRANSFER, lines=(line,)))
            self.delete_bank_operation(company_id, other.id)
            state, why, document = self._post_or_draft(company_id, data, post)
            return self._made_row(company_id, op, data, state, why, document)
        data, _ = self._file_operation(company_id, op, None)
        lines = tuple(replace(x, amount=op.amount) for x in other.lines[:1])
        data = replace(data, lines=lines)
        why = tr(
            "другая сторона перевода — операция №{n}: проверьте счёт и проведите", n=row["number"]
        )
        state, why, document = self._post_or_draft(company_id, data, False, why)
        return self._made_row(company_id, op, data, state, why, document)

    def _file_parties(
        self, company_id: int, ops: Sequence[FileOperation]
    ) -> tuple[dict[str, int], set[str]]:
        """`party_key` -> the counterparty of the suppliers and customers found (by the
        VÖEN, the name, as last time; one with a VÖEN the directory lacks is added, its
        name a guess the portal's replaces), and the keys of those without a VÖEN the
        directory lacks: the file adds none of them — a name alone is no firm."""
        found: dict[str, int] = {}
        unknown: set[str] = set()
        for op in ops:
            key = party_key(op)
            if op.kind not in (SUPPLIER, CUSTOMER) or not key or key in found or key in unknown:
                continue
            party = self._bank_party(company_id, op.tin, op.name)
            if party is None:
                unknown.add(key)
            else:
                found[key] = party
        return found, unknown

    def _own_tin(self, company_id: int, files: Sequence[BankFile]) -> str:
        """The company's VÖEN; a file of another firm's account is not loaded (D113)."""
        mine = self._company(company_id)["tax_id"] or ""
        for file in files:
            if mine and file.owner_tin and file.owner_tin != mine:
                raise BankFileError(
                    tr(
                        "{file}: выписка счёта другой фирмы (VÖEN {theirs}, у компании {mine})",
                        file=file.file_name,
                        theirs=file.owner_tin,
                        mine=mine,
                    )
                )
        return mine or next((f.owner_tin for f in files if f.owner_tin), "")

    def _bind_files(
        self, company_id: int, files: Sequence[BankFile], places: Mapping[str, BankPlace]
    ) -> None:
        """Each file only to its own account (else nothing is loaded); the account keeps
        the file's IBAN."""
        check_files_fit(self.conn, company_id, files, places)
        for file in files:
            if file.iban in places:
                self._remember_iban(company_id, places[file.iban], file.iban)

    def _remember_iban(self, company_id: int, place: BankPlace, iban: str) -> None:
        """The account chosen for a file keeps its IBAN: the next file finds it itself."""
        row = self.conn.execute(
            "SELECT * FROM bank_account_details WHERE company_id = ? AND account_id = ? "
            "AND COALESCE(value_id, 0) = ?",
            (company_id, place.account_id, place.value_id or 0),
        ).fetchone()
        if (row is not None and row["iban"]) or place.is_cash:  # a cash desk has no details
            return
        from modern_gl.application.bank.accounts import default_kind

        self.set_bank_account(
            company_id,
            place.account_id,
            place.value_id,
            kind=row["kind"] if row else default_kind(place),
            card_digits=row["card_digits"] if row else "",
            holder_id=row["holder_id"] if row else None,
            iban=iban,
            closed=bool(row["closed"]) if row else False,
        )

    def _file_new(
        self,
        company_id: int,
        op: FileOperation,
        counterparty: int | None,
        post: bool,
        hold: str = "",
    ) -> ImportRow:
        """`hold` — why the line waits as a draft whatever it is (a double?). What a person
        said of its decision (D293) is taken: the account; «all right» posts what only
        asked to be looked at; a doubt nobody answered — a draft, not the unidentified."""
        said = self._file_choice(company_id, op)
        data, why = self._file_operation(company_id, op, counterparty, said.account)
        if said.confirmed and asks_only(why):
            why = ""
        why = hold or why
        # an own account not known is a setting to make, not money nobody knows
        # a tax is known for what it is: it waits for its account, not among the unknown
        sure_kind = op.kind not in (TRANSFER, TAX) and not hold and not said.held
        unknown = self._to_unidentified(company_id, data) if post and sure_kind else None
        if unknown is not None:  # posted all the same: the bank's balance meets the books
            state, reason, document = self._post_or_draft(company_id, unknown, post)
            if state == POSTED:
                reason = tr("на невыясненных: {why}", why=why)
                self._note_by_document(company_id, document, reason)
            row = self._made_row(company_id, op, unknown, state, reason, document)
            return self._typed_row(company_id, row, unknown.kind, said.type_id)
        state, reason, document = self._post_or_draft(company_id, data, post, why or said.held)
        if data.kind == TAX:
            self._tax_noted(company_id, document, budget_code(op.memo), said.account)
        if op.kind == TRANSFER and op.target is None and op.line.iban:
            self.conn.execute(  # the account it waits for, or went by the rule of (D303)
                "UPDATE bank_operations SET party_iban = ? WHERE company_id = ? "
                "AND document_id = ?",
                (op.line.iban, company_id, document),
            )
        row = self._made_row(company_id, op, data, state, reason, document)
        return self._typed_row(company_id, row, data.kind, said.type_id)

    def _file_operation(
        self,
        company_id: int,
        op: FileOperation,
        counterparty: int | None,
        account: int | None = None,
    ) -> tuple[BankOperationInput, str]:
        """The operation as the line typed in the statement would be, and why it waits
        for the user ("" — it can be posted). A payment keeps whom the bank names.
        `account` — the one a person chose: a payment to another account than a
        supplier's or a customer's is what that account says (60 — a supplier, 70 — the
        payroll, else «Прочее»)."""
        named = op.kind == TRANSFER and op.target is None and bool(op.line.iban)
        rule = iban_rule(self.conn, company_id, op.line.iban) if named else None
        if rule is not None:  # an «own» account that is none: what the company said (D303)
            party, subconto = lines_last_time(self.conn, company_id, op.line.iban, account or rule)
            lines = [BankLine(account or rule, op.amount, subconto)]
            return self._file_input(replace(op, kind=OTHER), party, lines), ""
        if account is not None and op.kind in (SUPPLIER, CUSTOMER, OTHER):
            kind = kind_of_account(self._account(company_id, account)["account_type"])
            op = replace(op, kind=OTHER if kind == TRANSFER else kind)
        payment = op.kind in (SUPPLIER, CUSTOMER)
        if account is not None and not payment:
            lines, why = [BankLine(account, op.amount)], ""
            counterparty = self._said_party(company_id, op, account)
        else:
            lines, why = self._file_lines(company_id, op, counterparty, account)
        said = account is not None and not payment  # its account keeps the counterparty
        return self._file_input(op, counterparty if payment or said else None, lines), why

    def _file_input(
        self, op: FileOperation, counterparty: int | None, lines: Sequence[BankLine]
    ) -> BankOperationInput:
        payment = op.kind in (SUPPLIER, CUSTOMER)
        name = op.name if counterparty is not None else ""
        return BankOperationInput(
            doc_date=op.day,
            direction=op.direction,
            account_id=op.place.account_id,
            subconto=op.place.subconto,
            currency_id=op.place.currency_id,
            kind=op.kind,
            counterparty_id=counterparty,
            lines=tuple(lines),
            memo=op.memo or default_memo(op.direction, op.kind, name),
            reference=op.reference,
            bank_amount=op.amount,
            party_tin=op.tin if payment else "",
            party_name=op.name if payment else "",
        )

    def _said_party(self, company_id: int, op: FileOperation, account: int) -> int | None:
        """Whom the bank names on a line whose account a person chose, when that account
        keeps a counterparty (a loan on 66 — the bank that gave it): found or added as a
        payment's; None — the account keeps none, or the line names nobody known."""
        kind = self.ledger.subconto_kind_id(company_id, "counterparty")
        if kind not in account_kinds(self._account(company_id, account)):
            return None
        return self._bank_party(company_id, op.tin, op.name)

    def _file_lines(
        self,
        company_id: int,
        op: FileOperation,
        counterparty: int | None,
        account: int | None = None,
    ) -> tuple[list[BankLine], str]:
        unknown = [BankLine(None, op.amount)]
        if op.kind in (SUPPLIER, CUSTOMER):
            waits = "" if counterparty is not None else unknown_party_text(op.tin, op.name)
            return self._payment_lines(company_id, op, counterparty, waits, account)
        if op.kind == FEE:  # the settings' account (else as the last fee), «Комиссия банка»
            before = previous_lines(self.conn, company_id, op.place, op, None)
            fee = self.ledger.account_role(company_id, BANK_FEE)
            if fee is None and before:
                fee = before[0].account_id
            if fee is None:
                return unknown, tr("не задан счёт комиссий банка")
            same = before and before[0].account_id == fee
            subconto = before[0].subconto if same else ()
            if not any(subconto):
                subconto = self.named_subconto(company_id, fee, trd("Комиссия банка"))
            return [BankLine(fee, op.amount, subconto)], ""
        if op.kind == TRANSFER:
            if op.target is None:
                return unknown, _own_account_unknown(op)
            return [BankLine(op.target.account_id, op.amount, op.target.subconto)], ""
        if op.kind == SALARY:
            before = previous_lines(self.conn, company_id, op.place, op, None)
            account = before[0].account_id if before else self._account_of_kind(company_id, SALARY)
            if account is None:
                return unknown, tr("не найден счёт зарплаты")
            return [BankLine(account, op.amount, before[0].subconto if before else ())], ""
        if op.kind == TAX:
            return self._tax_lines(company_id, op)
        return unknown, tr("что это — выберите счёт")

    def _tax_lines(self, company_id: int, op: FileOperation) -> tuple[list[BankLine], str]:
        """A payment to the budget: the company's rule for its budget code (D294), else
        as last time, else the user says which tax."""
        code = budget_code(op.memo)
        before = tax_lines_before(self.conn, company_id, code)
        rule = tax_account(self.conn, company_id, code)
        if rule is not None:  # the company's rule (D294) is before «as last time»
            same = before and before[0].account_id == rule
            return [BankLine(rule, op.amount, before[0].subconto if same else ())], ""
        if before:
            return [replace(before[0], amount=op.amount)], ""
        # which tax (68.1, 68.2, 69…) — only the user knows: no guess to post by mistake
        account = self._only_account_of_type(company_id, KIND_TYPES[TAX])
        why = (
            tr("налог: выберите счёт (код бюджета {code})", code=code)
            if code
            else tr("налог без кода бюджета — выберите счёт")
        )
        return [BankLine(account, op.amount)], why

    def _file_closings(self, company_id: int, place: BankPlace, file: BankFile) -> int:
        """The bank's balance at the end of every day the file has lines on."""
        closings = {line.day: line.balance for line in file.lines}
        return sum(
            self._import_closing(company_id, place, day, amount, "file")
            for day, amount in sorted(closings.items())
        )
