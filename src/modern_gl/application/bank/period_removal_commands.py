"""«Удалить загруженное за период»: a statement loaded wrong is deleted at once and loaded
again — every line of the account in the period that a bank's file or the portal brought
— for good: unlike one line deleted (D243), none stays listed as removed, and the bank's
lines deleted before in the period are no more listed either: the user starts the period
anew, and a statement of red lines only would be noise (2026-12-10). The lines marked as
the bank's duplicates stay marked. Lines typed by hand stay. The portal's loads inside the
period are forgotten too: the next load is not «loaded already». All or none: a line of
the closed period keeps them all, and the message names its number."""

from __future__ import annotations

from dataclasses import dataclass

from modern_gl.application.bank.places import BankPlace
from modern_gl.application.bank.removal_commands import BankRemovalCommands, Removed
from modern_gl.infrastructure.db import transaction


@dataclass(frozen=True)
class PeriodRemoved:
    """What went: the lines (`Removed`), the portal's loads forgotten."""

    removed: Removed
    loads: int


class BankPeriodRemovalCommands(BankRemovalCommands):
    def remove_loaded(
        self, company_id: int, place: BankPlace, date_from: str, date_to: str
    ) -> PeriodRemoved:
        with transaction(self.conn):
            ids = [
                r["id"]
                for r in self.conn.execute(
                    "SELECT o.id FROM bank_operations o "
                    "JOIN documents d ON d.company_id = o.company_id AND d.id = o.document_id "
                    "WHERE o.company_id = ? AND o.account_id = ? "
                    "AND (? IS NULL OR ? IN (o.sc1, o.sc2, o.sc3)) "
                    "AND o.bank_amount IS NOT NULL AND d.doc_date BETWEEN ? AND ? "
                    "ORDER BY d.doc_date, d.number",
                    (
                        company_id,
                        place.account_id,
                        place.value_id,
                        place.value_id,
                        date_from,
                        date_to,
                    ),
                )
            ]
            removed = self.remove_bank_operations(company_id, ids)
            self._forget_removals(company_id, place, date_from, date_to)
            loads = self.conn.execute(
                "DELETE FROM bank_portal_loads WHERE company_id = ? AND account_id = ? "
                "AND COALESCE(value_id, 0) = ? AND date_from >= ? AND date_to <= ?",
                (company_id, place.account_id, place.value_id or 0, date_from, date_to),
            ).rowcount
            if loads:
                self._audit(
                    company_id,
                    "bank_portal_load",
                    place.account_id,
                    "delete",
                    {"value_id": place.value_id, "from": date_from, "to": date_to},
                )
        return PeriodRemoved(removed, loads)

    def _forget_removals(
        self, company_id: int, place: BankPlace, date_from: str, date_to: str
    ) -> None:
        for r in self.conn.execute(
            "DELETE FROM bank_operation_removals WHERE company_id = ? AND account_id = ? "
            "AND COALESCE(value_id, 0) = ? AND doc_date BETWEEN ? AND ? AND is_duplicate = 0 "
            "RETURNING id, number",
            (company_id, place.account_id, place.value_id or 0, date_from, date_to),
        ).fetchall():
            self._audit(company_id, "bank_removal", r["id"], "delete", {"number": r["number"]})
