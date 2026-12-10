"""«Удалить загруженное за период»: a statement loaded wrong is deleted at once and loaded
again — every line of the account in the period that a bank's file or the portal brought
— for good: unlike one line deleted (D243), none stays listed as removed, and the bank's
lines deleted before in the period are no more listed either: the user starts the period
anew, and a statement of red lines only would be noise (2026-12-10). The lines marked as
the bank's duplicates stay marked. Lines typed by hand stay. The bank's balances of the
statements left with no line go too: a day of a balance and no lines is a «difference»
(2026-12-10); the next load writes them again. The portal's loads inside the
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
            self._forget_empty_statements(company_id, place, date_from, date_to)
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

    def _forget_empty_statements(
        self, company_id: int, place: BankPlace, date_from: str, date_to: str
    ) -> None:
        """The statements inside the period that no operation is left on."""
        for r in self.conn.execute(
            "DELETE FROM bank_statements WHERE company_id = ? AND account_id = ? "
            "AND COALESCE(value_id, 0) = ? AND date_from >= ? AND date_to <= ? "
            "AND NOT EXISTS (SELECT 1 FROM bank_operations o JOIN documents d "
            "ON d.company_id = o.company_id AND d.id = o.document_id "
            "WHERE o.company_id = bank_statements.company_id "
            "AND o.account_id = bank_statements.account_id "
            "AND (? IS NULL OR ? IN (o.sc1, o.sc2, o.sc3)) "
            "AND d.doc_date BETWEEN bank_statements.date_from AND bank_statements.date_to) "
            "RETURNING id, date_from, date_to",
            (
                company_id,
                place.account_id,
                place.value_id or 0,
                date_from,
                date_to,
                place.value_id,
                place.value_id,
            ),
        ).fetchall():
            self._audit(
                company_id,
                "bank_statement",
                r["id"],
                "delete",
                {"from": r["date_from"], "to": r["date_to"]},
            )
