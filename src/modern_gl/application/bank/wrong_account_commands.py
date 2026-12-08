"""Lines loaded into the wrong bank account (D-new): «səhvən paşabank çıxarışını kapitalbank
hesabına yüklədim». They were never this account's money: they go without the red trace of
a deleted line of the bank (D243) — the operations, the removed lines already crossed out,
the bank's balance their file wrote on a day nothing else of a file is left on, and the
account's IBAN once no line of a file is left on it (the wrong file gave it, D246). The
journal of actions keeps a full copy (D19); «Undo» right after writes it all back."""

from __future__ import annotations

from collections.abc import Sequence
from dataclasses import dataclass, field

from modern_gl.application.bank.operations import BankOperation, load_bank_operations
from modern_gl.application.bank.removal_commands import BankRemovalCommands, _as_input
from modern_gl.domain.errors import LedgerError, NotFoundError
from modern_gl.i18n import tr
from modern_gl.infrastructure.db import transaction

PlaceDay = tuple[int, int | None, str]  # GL account, element, day


@dataclass
class NotThisAccount:
    """What went: the operations as they were, the removed lines' rows, and the bank's
    balances cleared — (statement id, the balance it had)."""

    operations: list[BankOperation] = field(default_factory=list)
    removals: list[dict[str, object]] = field(default_factory=list)
    closings: list[tuple[int, int]] = field(default_factory=list)
    ibans: list[tuple[int, str]] = field(default_factory=list)  # (details id, the IBAN)


class BankWrongAccountCommands(BankRemovalCommands):
    def remove_not_this_account(
        self, company_id: int, operation_ids: Sequence[int], removal_ids: Sequence[int] = ()
    ) -> NotThisAccount:
        """The marked lines of a bank's file gone from the account with no trace in the
        statement: all of them or none — a line typed by hand or of the closed period keeps
        them all, and the message names its number."""
        done = NotThisAccount()
        days: set[PlaceDay] = set()
        with transaction(self.conn):
            operations = load_bank_operations(self.conn, company_id, operation_ids)
            for operation_id in dict.fromkeys(operation_ids):
                op = operations.get(operation_id)
                if op is None:
                    raise NotFoundError(tr("документ {id} не найден", id=operation_id))
                if op.bank_amount is None or op.account_id is None:
                    raise LedgerError(
                        tr(
                            "№{n} введена вручную, не из файла банка — её удаляют "
                            "обычным «Удалить»",
                            n=op.number,
                        )
                    )
                self.delete_bank_operation(company_id, operation_id)
                self._audit(
                    company_id,
                    "bank_operation",
                    operation_id,
                    "delete",
                    {"not_this_account": True, "reference": op.reference},
                )
                done.operations.append(op)
                days.add((op.account_id, next(iter(op.subconto), None), op.doc_date))
            for removal_id in dict.fromkeys(removal_ids):
                found = self._removal(company_id, removal_id)
                row: dict[str, object] = dict(found)
                self.conn.execute(
                    "DELETE FROM bank_operation_removals WHERE company_id = ? AND id = ?",
                    (company_id, removal_id),
                )
                self._audit(
                    company_id, "bank_removal", removal_id, "delete", {"not_this_account": row}
                )
                done.removals.append(row)
                days.add((found["account_id"], found["value_id"], found["doc_date"]))
            for day in sorted(days, key=str):
                done.closings += self._clear_file_closing(company_id, day)
            for account_id, value_id in sorted({d[:2] for d in days}, key=str):
                done.ibans += self._clear_file_iban(company_id, account_id, value_id)
        return done

    def undo_not_this_account(self, company_id: int, done: NotThisAccount) -> list[int]:
        """«Undo»: the operations written again as they were, the crossed-out lines and the
        bank's balances back. The operations written (their numbers are new)."""
        with transaction(self.conn):
            saved = [
                self.save_bank_operation(
                    company_id, _as_input(op), post=op.status == "posted", checked=op.checked
                )
                for op in done.operations
            ]
            for row in done.removals:
                columns = [c for c in row if c != "id"]
                self.conn.execute(
                    f"INSERT INTO bank_operation_removals ({', '.join(columns)}) "
                    f"VALUES ({', '.join('?' for _ in columns)})",
                    [row[c] for c in columns],
                )
            for statement_id, amount in done.closings:
                self._set_closing(company_id, statement_id, amount)
            for details_id, iban in done.ibans:
                self._set_iban(company_id, details_id, iban)
        return saved

    def _clear_file_closing(self, company_id: int, day: PlaceDay) -> list[tuple[int, int]]:
        """The bank's balance at the end of the day off the account's statement, when no
        line of a file is left on it that day — it was the wrong file's."""
        account_id, value_id, iso = day
        if self._file_lines_left(company_id, account_id, value_id, iso):
            return []
        rows = self.conn.execute(
            "SELECT id, bank_closing FROM bank_statements WHERE company_id = ? "
            "AND account_id = ? AND COALESCE(value_id, 0) = ? AND date_to = ? "
            "AND bank_closing IS NOT NULL",
            (company_id, account_id, value_id or 0, iso),
        ).fetchall()
        for row in rows:
            self._set_closing(company_id, row["id"], None)
        return [(row["id"], row["bank_closing"]) for row in rows]

    def _clear_file_iban(
        self, company_id: int, account_id: int, value_id: int | None
    ) -> list[tuple[int, str]]:
        """The account's IBAN off, when no line of a file is left on it."""
        if self._file_lines_left(company_id, account_id, value_id):
            return []
        row = self.conn.execute(
            "SELECT id, iban FROM bank_account_details WHERE company_id = ? AND account_id = ? "
            "AND COALESCE(value_id, 0) = ? AND iban <> ''",
            (company_id, account_id, value_id or 0),
        ).fetchone()
        if row is None:
            return []
        self._set_iban(company_id, row["id"], "")
        return [(row["id"], row["iban"])]

    def _file_lines_left(
        self, company_id: int, account_id: int, value_id: int | None, day: str = ""
    ) -> bool:
        """Is any line of a bank's file on the account (that day, when given) — an
        operation or a removed line?"""
        on_day = " AND d.doc_date = :d" if day else ""
        removed_on_day = " AND doc_date = :d" if day else ""
        row = self.conn.execute(
            "SELECT 1 FROM bank_operations o JOIN documents d "
            "ON d.company_id = o.company_id AND d.id = o.document_id "
            "WHERE o.company_id = :c AND o.account_id = :a AND COALESCE(o.sc1, 0) = :v "
            f"AND o.reference <> ''{on_day} "
            "UNION ALL SELECT 1 FROM bank_operation_removals WHERE company_id = :c "
            f"AND account_id = :a AND COALESCE(value_id, 0) = :v{removed_on_day}",
            {"c": company_id, "a": account_id, "v": value_id or 0, "d": day},
        ).fetchone()
        return row is not None

    def _set_iban(self, company_id: int, details_id: int, iban: str) -> None:
        self.conn.execute(
            "UPDATE bank_account_details SET iban = ? WHERE company_id = ? AND id = ?",
            (iban, company_id, details_id),
        )
        self._audit(company_id, "bank_account", details_id, "update", {"iban": iban})

    def _set_closing(self, company_id: int, statement_id: int, amount: int | None) -> None:
        self.conn.execute(
            "UPDATE bank_statements SET bank_closing = ? WHERE company_id = ? AND id = ?",
            (amount, company_id, statement_id),
        )
        self._audit(company_id, "bank_statement", statement_id, "update", {"bank_closing": amount})
