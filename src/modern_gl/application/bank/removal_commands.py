"""Deleting a line of a statement (D243): a line of the bank stays listed as removed —
its operation and GL document go, a row keeps the bank's amount and the operation as it
was entered — and is restored as it was; a line typed by hand goes for good, and the
«Undo» right after writes it again. All of the marked lines or none."""

from __future__ import annotations

import json
from collections.abc import Sequence
from dataclasses import asdict, dataclass, field, fields, replace

from modern_gl.application.bank.commands import BankCommands
from modern_gl.application.bank.operations import (
    BankLine,
    BankOperation,
    BankOperationInput,
    load_bank_operations,
)
from modern_gl.application.common import now
from modern_gl.domain.errors import LedgerError, NotFoundError
from modern_gl.i18n import tr
from modern_gl.infrastructure.db import Row, transaction


@dataclass
class Removed:
    """What a deletion did: `kept` — the bank's lines, listed in the statement as removed
    (ids of the removals); `gone` — the lines typed by hand, as they were."""

    kept: list[int] = field(default_factory=list)
    gone: list[BankOperation] = field(default_factory=list)


def _as_input(op: BankOperationInput) -> BankOperationInput:
    return BankOperationInput(**{f.name: getattr(op, f.name) for f in fields(BankOperationInput)})


def _from_payload(text: str) -> tuple[BankOperationInput, bool, str]:
    """The operation as it was entered, whether a person had checked it, the import's note."""
    stored = json.loads(text)
    lines = tuple(
        BankLine(**{**line, "subconto": tuple(line["subconto"])}) for line in stored.pop("lines")
    )
    checked, note = stored.pop("checked"), stored.pop("note")
    data = BankOperationInput(**{**stored, "subconto": tuple(stored["subconto"]), "lines": lines})
    return data, checked, note


class BankRemovalCommands(BankCommands):
    def remove_bank_operations(
        self, company_id: int, operation_ids: Sequence[int], duplicate: bool = False
    ) -> Removed:
        """Delete the operations: one of the closed period keeps them all, and the message
        names its number. `duplicate` — the bank's lines were loaded twice or by mistake:
        they stay listed among the removed, but as duplicates — no money missing."""
        done = Removed()
        with transaction(self.conn):
            operations = load_bank_operations(self.conn, company_id, operation_ids)
            for operation_id in dict.fromkeys(operation_ids):
                op = operations.get(operation_id)
                if op is None:
                    raise NotFoundError(tr("документ {id} не найден", id=operation_id))
                if op.bank_amount is not None and op.account_id is not None:
                    done.kept.append(self._keep_removed(company_id, op, duplicate))
                else:
                    done.gone.append(op)
                self.delete_bank_operation(company_id, operation_id)
        return done

    def restore_bank_operations(self, company_id: int, removal_ids: Sequence[int]) -> list[int]:
        """The removed lines back among the operations, each as it was: posted with its
        parts, or a draft — a draft too when it cannot be posted any more, and it says why.
        The operations written (their numbers are new)."""
        with transaction(self.conn):
            return [self._restore(company_id, self._removal(company_id, i)) for i in removal_ids]

    def mark_removed_duplicates(
        self, company_id: int, removal_ids: Sequence[int], duplicate: bool
    ) -> None:
        """A removed line the bank's file had twice: not money missing from the books."""
        with transaction(self.conn):
            for removal_id in removal_ids:
                self._removal(company_id, removal_id)
                self.conn.execute(
                    "UPDATE bank_operation_removals SET is_duplicate = ? "
                    "WHERE company_id = ? AND id = ?",
                    (int(duplicate), company_id, removal_id),
                )
                self._audit(
                    company_id, "bank_removal", removal_id, "update", {"duplicate": duplicate}
                )

    def undo_removal(self, company_id: int, removed: Removed) -> list[int]:
        """«Undo» of a deletion: the bank's lines restored, the hand-typed written again."""
        with transaction(self.conn):
            saved = self.restore_bank_operations(company_id, removed.kept)
            for op in removed.gone:
                posted = op.status == "posted"
                saved.append(
                    self.save_bank_operation(
                        company_id, _as_input(op), post=posted, checked=op.checked
                    )
                )
        return saved

    def _keep_removed(self, company_id: int, op: BankOperation, duplicate: bool) -> int:
        party = op.party_name
        if op.counterparty_id is not None:
            party = self._subconto_value(company_id, op.counterparty_id)["name"]
        note = self._bank_row(company_id, op.id)["note"]
        payload = {**asdict(_as_input(op)), "checked": op.checked, "note": note}
        removal_id: int = self.conn.execute(
            "INSERT INTO bank_operation_removals (company_id, account_id, value_id, doc_date, "
            "number, direction, amount, reference, kind, party, memo, is_posted, payload, "
            "removed_at, is_duplicate) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?) "
            "RETURNING id",
            (
                company_id,
                op.account_id,
                next(iter(op.subconto), None),
                op.doc_date,
                op.number,
                op.direction,
                op.bank_amount,
                op.reference,
                op.kind,
                party,
                op.memo,
                int(op.status == "posted"),
                json.dumps(payload, ensure_ascii=False),
                now(),
                int(duplicate),
            ),
        ).fetchone()[0]
        self._audit(
            company_id,
            "bank_removal",
            removal_id,
            "create",
            {"number": op.number, "duplicate": duplicate},
        )
        return removal_id

    def _removal(self, company_id: int, removal_id: int) -> Row:
        row = self.conn.execute(
            "SELECT * FROM bank_operation_removals WHERE company_id = ? AND id = ?",
            (company_id, removal_id),
        ).fetchone()
        if row is None:
            raise NotFoundError(tr("удалённая строка банка не найдена"))
        return row

    def _restore(self, company_id: int, row: Row) -> int:
        data, checked, note = _from_payload(row["payload"])
        self.conn.execute(
            "DELETE FROM bank_operation_removals WHERE company_id = ? AND id = ?",
            (company_id, row["id"]),
        )
        self._audit(company_id, "bank_removal", row["id"], "delete", {"number": row["number"]})
        bare = replace(
            data, counterparty_id=None, lines=(BankLine(None, row["amount"]),), kind="other"
        )
        attempts = [(data, bool(row["is_posted"])), (data, False), (bare, False)]
        why = ""
        for attempt, post in attempts:
            try:
                with transaction(self.conn):  # a savepoint: what did not save is undone
                    saved = self.save_bank_operation(
                        company_id, attempt, post=post, checked=checked if post else None
                    )
            except LedgerError as e:
                why = why or str(e)
                continue
            if why:
                note = tr("восстановлена черновиком: {why}", why=why)
            self._set_note(company_id, saved, note)
            return saved
        raise LedgerError(tr("строка №{n} не восстановлена: {why}", n=row["number"], why=why))
