"""Bank operations (D47): money in or out of one bank account, a document that builds its
own GL postings.

Məxaric (out): Dt the line's account [its subconto] / Ct the bank account — per line;
mədaxil (in): Dt the bank account / Ct the line's account. The purpose of payment is the
memo, the line's e-qaimə goes into its posting (it closes the e-qaimə in the report,
D38). An operation in a currency: each line at the Central Bank's rate of the day, the
amount in the currency kept on the posting.
"""

from __future__ import annotations

from collections.abc import Sequence
from dataclasses import fields, replace
from datetime import date

from modern_gl.application.bank.account_rules import account_of_kind, first_account_of_type
from modern_gl.application.bank.facts import require_bank_fact
from modern_gl.application.bank.operations import (
    CASH_KINDS,
    FEE,
    IN,
    KIND_NAMES,
    OUT,
    VAT_DEPOSIT_KINDS,
    BankLine,
    BankOperation,
    BankOperationInput,
    load_bank_operation,
    load_bank_operations,
)
from modern_gl.application.common import account_kinds, fill_subconto, pad_subconto, with_reason
from modern_gl.application.currencies import no_rate_text, rate_on
from modern_gl.application.ledger.documents import explain_owner
from modern_gl.application.ledger.inputs import PostingInput
from modern_gl.application.ledger.invoice_change import require_lines
from modern_gl.application.ledger.module import ModuleBase
from modern_gl.domain.currency import to_base
from modern_gl.domain.dates import iso_date
from modern_gl.domain.errors import NotFoundError, ValidationError
from modern_gl.domain.invoice import CUSTOMS, normalize_invoice
from modern_gl.domain.money import from_minor
from modern_gl.i18n import tr, trd
from modern_gl.infrastructure.db import Row, transaction

explain_owner(
    "bank",
    lambda _role, _n, _m: tr(
        "проводки созданы банковской операцией; исправьте её в разделе «Банк»"
    ),
)


class BankCommands(ModuleBase):
    def save_bank_payment(
        self,
        company_id: int,
        data: BankOperationInput,
        deposit: BankOperationInput | None,
        *,
        post: bool,
        checked: bool | None = None,
    ) -> list[int]:
        """A new payment and its ƏDV part on the ƏDV deposit account (D69): two
        operations, each on its own account, saved both or neither."""
        with transaction(self.conn):
            saved = [self.save_bank_operation(company_id, data, post=post, checked=checked)]
            if deposit is not None:
                saved.append(
                    self.save_bank_operation(company_id, deposit, post=post, checked=checked)
                )
        return saved

    def save_bank_operation(
        self,
        company_id: int,
        data: BankOperationInput,
        operation_id: int | None = None,
        *,
        post: bool,
        checked: bool | None = None,
    ) -> int:
        """Create or change a bank operation; `post` builds and posts its GL document.

        A posted operation is changed in place (D32): its document keeps the number.
        A draft keeps only what was entered — its GL document has no postings yet.
        `checked` — a person saved it (the form, the statement's line); None keeps it.
        """
        self._check_bank_input(company_id, data)
        with transaction(self.conn):
            if operation_id is None:
                require_bank_fact(None, data, post)
                doc_id = self.documents.new(company_id, data.doc_date, data.memo)
                saved: int = self.conn.execute(
                    "INSERT INTO bank_operations (company_id, document_id, direction) "
                    "VALUES (?, ?, ?) RETURNING id",
                    (company_id, doc_id, data.direction),
                ).fetchone()[0]
                action = "create"
            else:
                saved = operation_id
                row = self._bank_row(company_id, saved)
                require_bank_fact(row, data, post)
                doc = self.documents.get(company_id, row["document_id"])
                if doc["status"] == "posted":
                    if not post:
                        raise ValidationError(
                            tr(
                                "документ №{n} проведён: чтобы сохранить его черновиком, "
                                "сначала отмените проведение",
                                n=doc["number"],
                            )
                        )
                    self.documents.require_changeable(company_id, doc)
                doc_id = row["document_id"]
                action = "update"
            self._store_bank(company_id, saved, data)
            if checked is not None:
                self._set_checked(company_id, saved, checked and post)
            if checked:  # a person saved it: the import's note is read
                self._set_note(company_id, saved, "")
            if post:
                postings = self._bank_postings(company_id, data)
                self.documents.write(company_id, doc_id, data.doc_date, postings, data.memo)
                action = "post"
            else:
                self.documents.set_header(company_id, doc_id, data.doc_date, data.memo)
            self._audit(company_id, "bank_operation", saved, action, {})
        return saved

    def unpost_bank_operation(self, company_id: int, operation_id: int, reason: str = "") -> None:
        """Back to a draft: its postings go (the audit trail keeps them, and why it was
        done — `reason`, when told)."""
        with transaction(self.conn):
            row = self._bank_row(company_id, operation_id)
            doc = self.documents.get(company_id, row["document_id"])
            self.documents.unpost(company_id, doc, reason)
            self._set_checked(company_id, operation_id, False)
            self._audit(company_id, "bank_operation", operation_id, "unpost", {})

    def delete_bank_operation(self, company_id: int, operation_id: int) -> None:
        with transaction(self.conn):
            row = self._bank_row(company_id, operation_id)
            doc = self.documents.get(company_id, row["document_id"])
            if doc["status"] == "posted":
                self.documents.require_changeable(company_id, doc)
            self.conn.execute(  # the kind it was given (D282) goes with it
                "DELETE FROM bank_operation_typed WHERE company_id = ? AND operation_id = ?",
                (company_id, operation_id),
            )
            self.conn.execute(
                "DELETE FROM bank_operations WHERE company_id = ? AND id = ?",
                (
                    company_id,
                    operation_id,
                ),
            )
            self.documents.remove(company_id, doc)
            self._audit(company_id, "bank_operation", operation_id, "delete", {})

    def delete_bank_operations(self, company_id: int, operation_ids: list[int]) -> None:
        """The marked lines of a statement deleted at once: all of them or none — one in
        the closed period keeps them all, and the message names its number."""
        with transaction(self.conn):
            for operation_id in operation_ids:
                self.delete_bank_operation(company_id, operation_id)

    def rebuild_postings(self, company_id: int, since: date | str) -> list[int]:
        """Build the GL documents of posted operations from `since` on (not in the closed
        period) again from the operations (D101); the GL documents that changed."""
        return self.documents.rebuild_each(
            company_id,
            since,
            "bank_operations",
            lambda ids: load_bank_operations(self.conn, company_id, ids),
            lambda op: self._rebuild_bank_operation(company_id, op),
            lambda n, day, error: tr(
                "банковская операция №{n} от {date}: {error}", n=n, date=day, error=error
            ),
        )

    def _rebuild_bank_operation(self, company_id: int, op: BankOperation) -> list[int]:
        postings = self._bank_postings(company_id, op)
        changed = self.documents.rebuild(company_id, op.document_id, op.doc_date, postings, op.memo)
        return [op.document_id] if changed else []

    def move_bank_operations(
        self,
        company_id: int,
        operation_ids: list[int],
        account_id: int,
        subconto: tuple[int | None, ...],
    ) -> None:
        """Operations entered on the wrong bank account go to another one of the same
        currency (D78): each keeps its number and its status, a posted one is posted again.
        A transfer does not go onto the account it transfers to."""
        target = pad_subconto(subconto)
        with transaction(self.conn):
            currency = self._place_currency(company_id, target)
            operations = load_bank_operations(self.conn, company_id, operation_ids)
            for operation_id in operation_ids:
                op = operations.get(operation_id)
                if op is None:
                    raise NotFoundError(tr("документ {id} не найден", id=operation_id))
                if currency != op.currency_id:
                    raise ValidationError(
                        tr(
                            "№{n}: другая валюта счёта — деньги между валютами переводит "
                            "«Конвертация валюты»",
                            n=op.number,
                        )
                    )
                for line in op.lines:
                    if line.account_id == account_id and pad_subconto(line.subconto) == target:
                        raise ValidationError(
                            tr("№{n}: перевод не переносится сам на себя", n=op.number)
                        )
                moved = replace(op, account_id=account_id, subconto=target)
                data = BankOperationInput(
                    **{f.name: getattr(moved, f.name) for f in fields(BankOperationInput)}
                )
                self.save_bank_operation(company_id, data, operation_id, post=op.status == "posted")

    def change_line_account(
        self, company_id: int, operation_ids: list[int], old_id: int, new_id: int
    ) -> int:
        """The lines on one account go to another (a fee loaded before the bank's settings
        said 26): each operation keeps its number and status, a posted one is posted
        again — all of them or none. A subconto of the same kind stays; a fee without one
        gets the item «Комиссия банка». How many operations changed."""
        old, new = self._account(company_id, old_id), self._account(company_id, new_id)
        changed = 0
        with transaction(self.conn):
            operations = load_bank_operations(self.conn, company_id, operation_ids)
            for operation_id in operation_ids:
                op = operations.get(operation_id)
                if op is None:
                    raise NotFoundError(tr("документ {id} не найден", id=operation_id))
                if not any(line.account_id == old_id for line in op.lines):
                    continue
                lines = tuple(
                    replace(
                        line,
                        account_id=new_id,
                        subconto=self._moved_subconto(company_id, op, line.subconto, old, new),
                    )
                    if line.account_id == old_id
                    else line
                    for line in op.lines
                )
                data = BankOperationInput(
                    **{f.name: getattr(op, f.name) for f in fields(BankOperationInput)}
                )
                data = replace(data, lines=lines)
                self.save_bank_operation(company_id, data, operation_id, post=op.status == "posted")
                changed += 1
        return changed

    def change_line_invoice(
        self, company_id: int, operation_id: int, old: str, new: str, reason: str = ""
    ) -> int:
        """The lines of the operation that pay the e-qaimə `old` pay `new` instead (an
        empty `old` — the only line without a number); nothing else changes, a posted
        operation is posted again. How many lines changed."""
        was, now = normalize_invoice(old), normalize_invoice(new)
        with transaction(self.conn):
            op = load_bank_operation(self.conn, company_id, operation_id)
            found = [line for line in op.lines if normalize_invoice(line.invoice) == was]
            require_lines(op.number, was, now, len(found))
            lines = tuple(
                replace(line, invoice=now or "") if line in found else line for line in op.lines
            )
            data = BankOperationInput(
                **{f.name: getattr(op, f.name) for f in fields(BankOperationInput)}
            )
            data = replace(data, lines=lines)
            self.save_bank_operation(company_id, data, operation_id, post=op.status == "posted")
            details = with_reason({"e_qaime": [was or "", now or ""]}, reason)
            self._audit(company_id, "bank_operation", operation_id, "update", details)
        return len(found)

    def _moved_subconto(
        self,
        company_id: int,
        op: BankOperation,
        subconto: Sequence[int | None],
        old: Row,
        new: Row,
    ) -> tuple[int | None, ...]:
        by_kind = {
            kind: value
            for kind, value in zip(account_kinds(old), pad_subconto(subconto), strict=True)
            if kind is not None and value is not None
        }
        moved = fill_subconto(new, by_kind)
        if op.kind == FEE and not any(moved):
            return self.named_subconto(company_id, new["id"], trd("Комиссия банка"))
        return moved

    def _first_account_of_type(self, company_id: int, account_type: str) -> int | None:
        """The first active posting account of a type in the chart's order (60.1, 62.1)."""
        return first_account_of_type(self.conn, company_id, account_type)

    def _account_of_kind(self, company_id: int, kind: str) -> int | None:
        """The company's rule for the kind (D294), else the first account of its type."""
        return account_of_kind(self.conn, company_id, kind)

    def _only_account_of_type(self, company_id: int, account_type: str) -> int | None:
        """The posting account of a type when the chart has one; several (68.1, 68.2, 69…)
        — none: which one is the user's to say, not a guess."""
        rows = self.conn.execute(
            "SELECT id FROM accounts WHERE company_id = ? AND account_type = ? "
            "AND is_group = 0 AND active = 1 ORDER BY id LIMIT 2",
            (company_id, account_type),
        ).fetchall()
        return rows[0]["id"] if len(rows) == 1 else None

    def _place_currency(self, company_id: int, subconto: tuple[int | None, ...]) -> int | None:
        """The currency of a bank account: of its element of the directory (D47)."""
        for value_id in subconto:
            if value_id is not None:
                return self._subconto_value(company_id, value_id)["currency_id"]
        return None

    # ---- internals --------------------------------------------------------------------

    def _check_bank_input(self, company_id: int, data: BankOperationInput) -> None:
        """What a draft must already be: real accounts, elements and a known kind."""
        iso_date(data.doc_date)
        if data.direction not in (IN, OUT):
            raise ValidationError(tr("неизвестное направление операции: {d}", d=data.direction))
        if data.kind not in KIND_NAMES:
            raise ValidationError(tr("неизвестный вид операции: {kind}", kind=data.kind))
        if data.account_id is not None:
            self._account(company_id, data.account_id)
        pad_subconto(data.subconto)
        if data.currency_id is not None:
            self._currency(company_id, data.currency_id)
        if data.counterparty_id is not None:
            self._subconto_value(company_id, data.counterparty_id)
        self._require_accounts(company_id, [x.account_id for x in data.lines])
        for line_no, line in enumerate(data.lines, start=1):
            if line.amount < 0:
                raise ValidationError(
                    tr("строка {line}: сумма должна быть больше нуля", line=line_no)
                )
            pad_subconto(line.subconto, line_no)
            try:
                normalize_invoice(line.invoice)
            except ValidationError as e:
                raise ValidationError(tr("строка {line}: {error}", line=line_no, error=e)) from e
            if line.pays_vat and data.direction != OUT:
                raise ValidationError(
                    tr("строка {line}: ƏDV на депозит поставщика — только расход", line=line_no)
                )

    def _require_accounts(self, company_id: int, account_ids: Sequence[int | None]) -> None:
        """Every account of the lines is the company's: one query, not one a line."""
        wanted = {a for a in account_ids if a is not None}
        if not wanted:
            return
        marks = ", ".join("?" * len(wanted))
        known = {
            r["id"]
            for r in self.conn.execute(
                f"SELECT id FROM accounts WHERE company_id = ? AND id IN ({marks})",
                (company_id, *wanted),
            )
        }
        if wanted - known:
            raise NotFoundError(tr("счёт не найден"))

    def _set_checked(self, company_id: int, operation_id: int, checked: bool) -> None:
        self.conn.execute(
            "UPDATE bank_operations SET is_checked = ? WHERE company_id = ? AND id = ?",
            (int(checked), company_id, operation_id),
        )

    def _set_note(self, company_id: int, operation_id: int, note: str) -> None:
        """The import's note on the operation (why a draft, why unidentified, what it
        replaced), shown in the statement next to the line."""
        self.conn.execute(
            "UPDATE bank_operations SET note = ? WHERE company_id = ? AND id = ?",
            (note, company_id, operation_id),
        )

    def _store_bank(self, company_id: int, operation_id: int, data: BankOperationInput) -> None:
        self.conn.execute(
            "UPDATE bank_operations SET direction = ?, kind = ?, account_id = ?, "
            "sc1 = ?, sc2 = ?, sc3 = ?, currency_id = ?, counterparty_id = ?, "
            # a line of the bank keeps its reference and amount: the form sends neither
            "reference = CASE WHEN bank_amount IS NULL THEN ? ELSE reference END, "
            "bank_amount = COALESCE(?, bank_amount) WHERE company_id = ? AND id = ?",
            (
                data.direction,
                data.kind,
                data.account_id,
                *pad_subconto(data.subconto),
                data.currency_id,
                data.counterparty_id,
                data.reference.strip(),
                data.bank_amount,
                company_id,
                operation_id,
            ),
        )
        if data.party_tin or data.party_name:  # the statement's facts: kept when not given
            self.conn.execute(
                "UPDATE bank_operations SET party_tin = ?, party_name = ? "
                "WHERE company_id = ? AND id = ?",
                (data.party_tin.strip(), data.party_name.strip(), company_id, operation_id),
            )
        self.conn.execute(
            "DELETE FROM bank_operation_lines WHERE company_id = ? AND operation_id = ?",
            (company_id, operation_id),
        )
        self.conn.executemany(
            "INSERT INTO bank_operation_lines (company_id, operation_id, line_no, account_id, "
            "sc1, sc2, sc3, amount, invoice, pays_vat, memo) "
            "VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
            [
                (
                    company_id,
                    operation_id,
                    line_no,
                    line.account_id,
                    *self._line_subconto(company_id, line, data.counterparty_id),
                    line.amount,
                    normalize_invoice(line.invoice) or "",
                    int(line.pays_vat),
                    line.memo.strip(),
                )
                for line_no, line in enumerate(data.lines, start=1)
            ],
        )

    def _line_subconto(
        self, company_id: int, line: BankLine, counterparty_id: int | None
    ) -> tuple[int | None, int | None, int | None]:
        """The line's subconto with the operation's counterparty in the account's
        counterparty position, when the line leaves it empty."""
        if counterparty_id is None or line.account_id is None:
            return pad_subconto(line.subconto)
        kind_id = self._subconto_value(company_id, counterparty_id)["kind_id"]
        account = self._account(company_id, line.account_id)
        return fill_subconto(account, {kind_id: counterparty_id}, keep=line.subconto)

    def _bank_postings(self, company_id: int, data: BankOperationInput) -> list[PostingInput]:
        if data.account_id is None:
            raise ValidationError(tr("не указан банковский счёт"))
        bank = self._account(company_id, data.account_id)
        if bank["account_type"] == "vat_deposit" and data.kind not in VAT_DEPOSIT_KINDS:
            raise ValidationError(
                tr(
                    "с депозитного счёта ƏDV платится только ƏDV: поставщику, от покупателя, "
                    "в бюджет или перевод между своими счетами"
                )
            )
        if bank["account_type"] == "cash" and data.kind not in CASH_KINDS:
            raise ValidationError(tr("в кассе нет комиссии банка"))
        lines = [line for line in data.lines if line.account_id is not None or line.amount]
        if not lines:
            raise ValidationError(tr("в операции нет строк"))
        rate = None
        if data.currency_id is not None:
            found = rate_on(self.conn, company_id, data.currency_id, data.doc_date)
            if found is None:
                raise ValidationError(
                    no_rate_text(
                        self._currency(company_id, data.currency_id)["code"], data.doc_date
                    )
                )
            rate = found.per_unit
        bank_sc = pad_subconto(data.subconto)
        postings = []
        for line_no, line in enumerate(lines, start=1):
            if line.account_id is None:
                raise ValidationError(tr("строка {line}: не указан счёт", line=line_no))
            if not line.amount:
                raise ValidationError(tr("строка {line}: нулевая сумма", line=line_no))
            sc = self._line_subconto(company_id, line, data.counterparty_id)
            if line.account_id == data.account_id and sc == bank_sc:
                raise ValidationError(
                    tr("строка {line}: деньги переводятся на тот же счёт", line=line_no)
                )
            value = line.amount if rate is None else to_base(line.amount, rate)
            dt, ct = (
                (line.account_id, data.account_id)
                if data.direction == OUT
                else (
                    data.account_id,
                    line.account_id,
                )
            )
            dt_sc, ct_sc = (sc, bank_sc) if data.direction == OUT else (bank_sc, sc)
            postings.append(
                PostingInput(
                    dt,
                    ct,
                    from_minor(value),
                    dt_sc,
                    ct_sc,
                    line.memo.strip() or data.memo,
                    data.currency_id,
                    None if data.currency_id is None else from_minor(line.amount),
                    line.invoice,
                    invoice_kind=self._kind_of_number(company_id, line.invoice),
                    pays_vat=line.pays_vat,
                )
            )
        return postings

    def _kind_of_number(self, company_id: int, number: str) -> str:
        """A customs declaration is paid under its own kind: the number is one of the books
        already, an e-qaimə of the same digits would be another (D212)."""
        found = (
            normalize_invoice(number)
            and self.conn.execute(
                "SELECT 1 FROM postings WHERE company_id = ? AND invoice = ? "
                "AND invoice_kind = ? LIMIT 1",
                (company_id, normalize_invoice(number), CUSTOMS),
            ).fetchone()
        )
        return CUSTOMS if found else ""

    def _bank_row(self, company_id: int, operation_id: int) -> Row:
        row = self.conn.execute(
            "SELECT * FROM bank_operations WHERE company_id = ? AND id = ?",
            (company_id, operation_id),
        ).fetchone()
        if row is None:
            raise NotFoundError(tr("документ {id} не найден", id=operation_id))
        return row
