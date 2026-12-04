"""The marked drafts of a statement posted at once: the payments of a day the import laid
out and left as drafts are looked through in the list and posted together, as the purchase
drafts are (D73). Each draft is its own transaction — one that cannot post (no account, no
rate) stays a draft and the reason is reported; posted this way it is checked by a person.
«Undo» makes them drafts again, each with the import's note it had."""

from __future__ import annotations

from collections.abc import Mapping, Sequence
from dataclasses import dataclass, field, fields

from modern_gl.application.bank.commands import BankCommands
from modern_gl.application.bank.operations import BankOperationInput, load_bank_operations
from modern_gl.domain.errors import LedgerError
from modern_gl.infrastructure.db import transaction


@dataclass
class BulkPosted:
    posted: list[int] = field(default_factory=list)  # operation ids
    failed: list[tuple[int, str]] = field(default_factory=list)  # (number, why)
    # the import's notes of the posted ones (posting clears them): «Undo» puts them back
    notes: dict[int, str] = field(default_factory=dict)


class BankBatchCommands(BankCommands):
    def post_bank_operations(self, company_id: int, operation_ids: Sequence[int]) -> BulkPosted:
        """Post the drafts among `operation_ids` as they are, earliest first."""
        result = BulkPosted()
        found = load_bank_operations(self.conn, company_id, operation_ids)
        drafts = sorted(
            (op for op in found.values() if op.status == "draft"),
            key=lambda op: (op.doc_date, op.number),
        )
        notes = self._notes(company_id, [op.id for op in drafts])
        for op in drafts:
            data = BankOperationInput(
                **{f.name: getattr(op, f.name) for f in fields(BankOperationInput)}
            )
            try:
                with transaction(self.conn):
                    self.save_bank_operation(company_id, data, op.id, post=True, checked=True)
            except LedgerError as e:
                result.failed.append((op.number, str(e)))
                continue
            result.posted.append(op.id)
            if notes.get(op.id):
                result.notes[op.id] = notes[op.id]
        return result

    def unpost_bank_operations(
        self,
        company_id: int,
        operation_ids: Sequence[int],
        notes: Mapping[int, str] | None = None,
    ) -> BulkPosted:
        """The other way («Undo» of the batch): the posted ones among `operation_ids` are
        drafts again, the latest first, with the notes they had; one in a closed period
        stays posted, with the reason. `posted` — those that went back."""
        result = BulkPosted()
        found = load_bank_operations(self.conn, company_id, operation_ids)
        posted = sorted(
            (op for op in found.values() if op.status == "posted"),
            key=lambda op: (op.doc_date, op.number),
            reverse=True,
        )
        for op in posted:
            try:
                with transaction(self.conn):
                    self.unpost_bank_operation(company_id, op.id)
                    if notes and notes.get(op.id):
                        self._set_note(company_id, op.id, notes[op.id])
            except LedgerError as e:
                result.failed.append((op.number, str(e)))
                continue
            result.posted.append(op.id)
        return result

    def _notes(self, company_id: int, operation_ids: Sequence[int]) -> dict[int, str]:
        if not operation_ids:
            return {}
        marks = ", ".join("?" * len(operation_ids))
        return {
            r["id"]: r["note"] or ""
            for r in self.conn.execute(
                f"SELECT id, note FROM bank_operations WHERE company_id = ? AND id IN ({marks})",
                (company_id, *operation_ids),
            )
        }
