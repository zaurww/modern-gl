"""Bank accounts and statements of the module «Банк» (D78): what kind an account is (a card
with its last digits and holder), and the statements — a period and the balance at its
end by the bank. Neither changes a posting: lines are read from postings."""

from __future__ import annotations

from collections.abc import Collection
from decimal import Decimal
from typing import TYPE_CHECKING

from modern_gl.application.bank.accounts import CARD, CHOSEN_KINDS, default_kind
from modern_gl.application.bank.file_openings import (
    FileOpening,
    FileOpenings,
    opening_of,
    posting_input,
)
from modern_gl.application.bank.files import card_digits
from modern_gl.application.bank.places import BankPlace, bank_places
from modern_gl.application.currencies import no_rate_text, rate_on
from modern_gl.application.ledger.base import account_label
from modern_gl.application.ledger.inputs import PostingInput
from modern_gl.application.ledger.module import ModuleBase
from modern_gl.application.ledger.opening import opening_posting
from modern_gl.application.queries import (
    OpeningBalanceDocument,
    load_document,
    opening_document,
)
from modern_gl.domain.currency import to_base
from modern_gl.domain.dates import iso_date, ru_date
from modern_gl.domain.errors import ValidationError
from modern_gl.i18n import tr, trd
from modern_gl.infrastructure.db import insert, transaction

if TYPE_CHECKING:
    from modern_gl.application.bank.file_accounts import NewFileAccount

KIND_CODES = {kind for kind, _ in CHOSEN_KINDS}


class BankStatementCommands(ModuleBase):
    def add_bank_account(
        self,
        company_id: int,
        name: str,
        account: int | str,
        kind: str,
        *,
        currency_id: int | None = None,
        card_digits: str = "",
        holder_id: int | None = None,
        iban: str = "",
    ) -> int:
        """A new bank account or card: an element of the bank account directory under the
        GL account (55 for a card), with its details; returns the element's id."""
        with transaction(self.conn):
            account_id = self._account(company_id, account)["id"]
            directory = self.ledger.subconto_kind_id(company_id, "bank_account")
            value_id = self.ledger.add_subconto_value(company_id, directory, name)
            if currency_id is not None:
                self.ledger.set_subconto_value_currency(company_id, value_id, currency_id)
            self.set_bank_account(
                company_id,
                account_id,
                value_id,
                kind=kind,
                card_digits=card_digits,
                holder_id=holder_id,
                iban=iban,
            )
        return value_id

    def add_file_account(self, company_id: int, new: NewFileAccount) -> BankPlace:
        """The account a statement file brings, made with its IBAN (a card's statement
        without one — with the card's digits); a currency the company lacks is added with it."""
        with transaction(self.conn):
            currency_id = None
            if new.currency:
                found = self.conn.execute(
                    "SELECT id FROM currencies WHERE company_id = ? AND code = ?",
                    (company_id, new.currency),
                ).fetchone()
                currency_id = (
                    found["id"] if found else self.ledger.add_currency(company_id, new.currency)
                )
            value_id = self.add_bank_account(
                company_id,
                new.name,
                new.account_id,
                new.kind,
                currency_id=currency_id,
                card_digits=new.card_digits,
                iban=new.iban,
            )
        key = (new.account_id, value_id)
        return next(p for p in bank_places(self.conn, company_id) if p.key == key)

    def take_file_openings(self, company_id: int, openings: FileOpenings) -> int:
        """The statements' balances into the opening balances (D247): each
        account's line «Дт account / Кт 00» (a debt the other way) replaces the one it had;
        a currency at the rate of the day before the start. A new document is posted — the
        bank's balances are facts; a draft stays a draft. -> the document."""
        day = openings.day_before
        with transaction(self.conn):
            control = self.ledger.opening_account(company_id)
            marker = opening_document(self.conn, company_id)
            taken = {line.place.key for line in openings.lines}
            kept = [] if marker is None else self._openings_but(company_id, marker, control, taken)
            lines = [self._opening_line(company_id, line, control, day) for line in openings.lines]
            return self.ledger.save_opening_balances(
                company_id,
                openings.start,
                kept + lines,
                post=marker is None or marker.status == "posted",
                memo=trd("Начальные остатки на {date}", date=ru_date(openings.start)),
            )

    def _openings_but(
        self,
        company_id: int,
        marker: OpeningBalanceDocument,
        control: int,
        places: Collection[tuple[int, int | None]],
    ) -> list[PostingInput]:
        """The lines of the opening balances of other accounts than these `places`."""
        kept = []
        for p in load_document(self.conn, company_id, marker.document_id).postings:
            on_credit = p.debit_account_id == control
            own = p.credit_subconto if on_credit else p.debit_subconto
            side = p.credit_account_id if on_credit else p.debit_account_id
            if (side, own[0]) not in places:
                kept.append(posting_input(p))
        return kept

    def remove_opening(self, company_id: int, place: BankPlace) -> None:
        """The account's opening balance taken back (D290): its line only — the document
        holds the other accounts' balances too; the last line — the document goes."""
        with transaction(self.conn):
            marker = opening_document(self.conn, company_id)
            if marker is None or not opening_of(self.conn, company_id, place):
                raise ValidationError(tr("Начального остатка на этом счёте нет"))
            control = self.ledger.opening_account(company_id)
            kept = self._openings_but(company_id, marker, control, {place.key})
            if not kept:
                self.ledger.delete_document(company_id, marker.document_id)
                return
            self.ledger.save_opening_balances(
                company_id,
                marker.effective_date,
                kept,
                post=False,
                memo=load_document(self.conn, company_id, marker.document_id).memo,
            )

    def _opening_line(
        self, company_id: int, line: FileOpening, control: int, day: str
    ) -> PostingInput:
        place, amount = line.place, abs(line.amount)
        manat, currency_amount = amount, None
        if place.currency_id is not None:
            rate = rate_on(self.conn, company_id, place.currency_id, day)
            if rate is None or rate.rate_date != day:
                raise ValidationError(no_rate_text(place.currency, day))
            manat, currency_amount = to_base(amount, rate.per_unit), Decimal(amount).scaleb(-2)
        typed = PostingInput(
            place.account_id,
            control,
            Decimal(manat).scaleb(-2),
            place.subconto,
            currency_id=place.currency_id,
            currency_amount=currency_amount,
        )
        return opening_posting(typed, on_credit=line.amount < 0)

    def set_bank_account(  # noqa: PLR0913 the bank account form's fields, keyword-only
        self,
        company_id: int,
        account_id: int,
        value_id: int | None,
        *,
        kind: str,
        card_digits: str = "",
        holder_id: int | None = None,
        iban: str = "",
        closed: bool = False,
        name: str | None = None,
    ) -> None:
        """The details of a bank account: its kind (the group of the list), the card's
        last 4 digits and holder, the IBAN, closed; `name` — its element renamed, in the
        same transaction."""
        card_digits, iban = card_digits.strip(), iban.replace(" ", "").upper()
        if kind not in KIND_CODES:
            raise ValidationError(tr("неизвестный вид банковского счёта: {kind}", kind=kind))
        if card_digits and not (len(card_digits) == 4 and card_digits.isdigit()):
            raise ValidationError(tr("последние цифры карты — это 4 цифры"))
        with transaction(self.conn):
            self._account(company_id, account_id)
            if name is not None and value_id is not None:
                current = self._subconto_value(company_id, value_id)["name"]
                if name.strip() != current:
                    self.ledger.update_subconto_value(company_id, value_id, name)
            details = (kind, card_digits, holder_id, iban, int(closed))
            found = self._details_id(company_id, account_id, value_id)
            if found is None:
                insert(
                    self.conn,
                    "INSERT INTO bank_account_details (company_id, account_id, value_id, kind, "
                    "card_digits, holder_id, iban, closed) VALUES (?, ?, ?, ?, ?, ?, ?, ?)",
                    (company_id, account_id, value_id, *details),
                )
            else:
                self.conn.execute(
                    "UPDATE bank_account_details SET kind = ?, card_digits = ?, holder_id = ?, "
                    "iban = ?, closed = ? WHERE company_id = ? AND id = ?",
                    (*details, company_id, found),
                )
            self._audit(
                company_id,
                "bank_account",
                value_id or account_id,
                "update",
                {"kind": kind, "card_digits": card_digits, "closed": closed},
            )

    def change_bank_details(
        self,
        company_id: int,
        account_id: int,
        value_id: int | None,
        *,
        name: str,
        iban: str,
        card_digits: str,
        closed: bool,
    ) -> None:
        """What a person corrects of an account they have: its name, IBAN, the card's
        digits, closed or not. Its kind and the card's holder stay as they are."""
        if not name.strip():
            raise ValidationError(tr("Впишите название счёта"))
        with transaction(self.conn):
            row = self.conn.execute(
                "SELECT kind, holder_id FROM bank_account_details WHERE company_id = ? "
                "AND account_id = ? AND COALESCE(value_id, 0) = ?",
                (company_id, account_id, value_id or 0),
            ).fetchone()
            kind = row["kind"] if row else self._default_kind(company_id, account_id, value_id)
            self.set_bank_account(
                company_id,
                account_id,
                value_id,
                kind=kind,
                card_digits=card_digits if kind == CARD else "",
                holder_id=row["holder_id"] if row else None,
                iban=iban,
                closed=closed,
                name=name,
            )

    def _remember_iban(self, company_id: int, place: BankPlace, iban: str) -> None:
        """The account chosen for a file keeps its IBAN: the next file finds it itself. A
        card's statement without an IBAN names the card's digits: the account is that card."""
        row = self.conn.execute(
            "SELECT * FROM bank_account_details WHERE company_id = ? AND account_id = ? "
            "AND COALESCE(value_id, 0) = ?",
            (company_id, place.account_id, place.value_id or 0),
        ).fetchone()
        digits = card_digits(iban)
        has = row is not None and (row["card_digits"] if digits else row["iban"])
        if has or place.is_cash:  # a cash desk has no details
            return
        kind = row["kind"] if row else default_kind(place)
        self.set_bank_account(
            company_id,
            place.account_id,
            place.value_id,
            kind=CARD if digits else kind,
            card_digits=digits or (row["card_digits"] if row else ""),
            holder_id=row["holder_id"] if row else None,
            iban=(row["iban"] if row else "") if digits else iban,
            closed=bool(row["closed"]) if row else False,
        )

    def _default_kind(self, company_id: int, account_id: int, value_id: int | None) -> str:
        place = next(
            (p for p in bank_places(self.conn, company_id) if p.key == (account_id, value_id)),
            None,
        )
        if place is None or place.is_cash:
            raise ValidationError(tr("у кассы нет реквизитов банка"))
        return default_kind(place)

    def _details_id(self, company_id: int, account_id: int, value_id: int | None) -> int | None:
        row = self.conn.execute(
            "SELECT id FROM bank_account_details WHERE company_id = ? AND account_id = ? "
            "AND COALESCE(value_id, 0) = ?",
            (company_id, account_id, value_id or 0),
        ).fetchone()
        return row["id"] if row else None

    def add_bank_statement(
        self, company_id: int, account_id: int, value_id: int | None, date_from: str, date_to: str
    ) -> int:
        """A statement of the bank account for a day or a period; periods do not overlap."""
        date_from, date_to = iso_date(date_from), iso_date(date_to)
        if date_to < date_from:
            raise ValidationError(tr("конец периода выписки раньше его начала"))
        with transaction(self.conn):
            label = account_label(self._account(company_id, account_id))
            overlap = self.conn.execute(
                "SELECT date_from, date_to FROM bank_statements WHERE company_id = ? "
                "AND account_id = ? AND COALESCE(value_id, 0) = ? "
                "AND date_from <= ? AND date_to >= ?",
                (company_id, account_id, value_id or 0, date_to, date_from),
            ).fetchone()
            if overlap:
                raise ValidationError(
                    tr(
                        "счёт {code}: на эти дни уже есть выписка {start} — {end}",
                        code=label,
                        start=overlap["date_from"],
                        end=overlap["date_to"],
                    )
                )
            statement_id = insert(
                self.conn,
                "INSERT INTO bank_statements (company_id, account_id, value_id, date_from, "
                "date_to) VALUES (?, ?, ?, ?, ?)",
                (company_id, account_id, value_id, date_from, date_to),
            )
            self._audit(
                company_id,
                "bank_statement",
                statement_id,
                "create",
                {"from": date_from, "to": date_to},
            )
        return statement_id

    def set_bank_closing(
        self,
        company_id: int,
        account_id: int,
        value_id: int | None,
        date_from: str,
        date_to: str,
        amount: int | None,
    ) -> int:
        """The balance at the end of the statement by the bank (None: not entered). A day
        nothing was entered for becomes a statement. Returns the statement's id."""
        date_from, date_to = iso_date(date_from), iso_date(date_to)
        with transaction(self.conn):
            row = self.conn.execute(
                "SELECT id FROM bank_statements WHERE company_id = ? AND account_id = ? "
                "AND COALESCE(value_id, 0) = ? AND date_from = ? AND date_to = ?",
                (company_id, account_id, value_id or 0, date_from, date_to),
            ).fetchone()
            statement_id = (
                row["id"]
                if row
                else self.add_bank_statement(company_id, account_id, value_id, date_from, date_to)
            )
            self.conn.execute(
                "UPDATE bank_statements SET bank_closing = ? WHERE company_id = ? AND id = ?",
                (amount, company_id, statement_id),
            )
            self._audit(
                company_id, "bank_statement", statement_id, "update", {"bank_closing": amount}
            )
        return statement_id
