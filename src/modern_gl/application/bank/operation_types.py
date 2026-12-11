"""The user's own kinds of bank operations (D282): «Kapital xərclər», «İcarə», «Mənfəət
vergisi»… — each under a built-in nature (a supplier, a customer, a tax, a transfer) that
decides what the operation does: whether it names a counterparty, closes e-qaimə, makes an
advance. As a posting group of Business Central or a vendor group of SAP, the kind is the
bank's (D277, layer 1); the GL account it posts to is the book's rule (layer 3), set once —
none: the account of the nature's role and type, as before."""

from __future__ import annotations

from collections.abc import Sequence
from dataclasses import dataclass

from modern_gl.application.bank.operations import KIND_NAMES
from modern_gl.application.common import batches, write_audit
from modern_gl.application.ledger.module import ModuleBase
from modern_gl.domain.errors import NotFoundError, ValidationError
from modern_gl.i18n import tr
from modern_gl.infrastructure.db import Connection, transaction


@dataclass(frozen=True)
class OperationType:
    id: int
    nature: str  # SUPPLIER, CUSTOMER, TAX, TRANSFER…
    name: str
    account_id: int | None  # the book's rule; None — by the nature's role and type


def operation_types(conn: Connection, company_id: int) -> list[OperationType]:
    """The company's kinds, by nature and name."""
    return [
        OperationType(r["id"], r["nature"], r["name"], r["account_id"])
        for r in conn.execute(
            "SELECT t.id, t.nature, t.name, a.account_id FROM bank_operation_types t "
            "LEFT JOIN bank_operation_type_accounts a ON a.company_id = t.company_id "
            "AND a.type_id = t.id WHERE t.company_id = ? ORDER BY t.nature, t.name",
            (company_id,),
        )
    ]


def operation_type(conn: Connection, company_id: int, type_id: int) -> OperationType:
    found = next((t for t in operation_types(conn, company_id) if t.id == type_id), None)
    if found is None:
        raise NotFoundError(tr("Вид операции не найден"))
    return found


def typed_operations(
    conn: Connection, company_id: int, operation_ids: Sequence[int]
) -> dict[int, int]:
    """The company's own kind each of the operations was given: operation → kind; one of
    a nature alone is not here."""
    found: dict[int, int] = {}
    for part in batches(list(operation_ids)):
        marks = ", ".join("?" * len(part))
        found |= {
            r["operation_id"]: r["type_id"]
            for r in conn.execute(
                "SELECT operation_id, type_id FROM bank_operation_typed "
                f"WHERE company_id = ? AND operation_id IN ({marks})",
                (company_id, *part),
            )
        }
    return found


def typed_documents(
    conn: Connection, company_id: int, document_ids: Sequence[int]
) -> dict[int, int]:
    """The same by the operations' documents: document → kind."""
    found: dict[int, int] = {}
    for part in batches(list(document_ids)):
        marks = ", ".join("?" * len(part))
        found |= {
            r["document_id"]: r["type_id"]
            for r in conn.execute(
                "SELECT o.document_id, t.type_id FROM bank_operation_typed t "
                "JOIN bank_operations o ON o.company_id = t.company_id AND o.id = t.operation_id "
                f"WHERE t.company_id = ? AND o.document_id IN ({marks})",
                (company_id, *part),
            )
        }
    return found


class BankOperationTypeCommands(ModuleBase):
    def add_operation_type(
        self, company_id: int, nature: str, name: str, account_id: int | None = None
    ) -> int:
        """A kind of the company's own under a nature; `account_id` — what it posts to."""
        name = " ".join(name.split())
        if nature not in KIND_NAMES:
            raise ValidationError(tr("Неверный тип операции"))
        if not name:
            raise ValidationError(tr("Впишите название вида"))
        with transaction(self.conn):
            if self.conn.execute(
                "SELECT 1 FROM bank_operation_types WHERE company_id = ? AND nature = ? "
                "AND name = ?",
                (company_id, nature, name),
            ).fetchone():
                raise ValidationError(tr("Такой вид уже есть: {name}", name=name))
            type_id = self.conn.execute(
                "INSERT INTO bank_operation_types (company_id, nature, name) VALUES (?, ?, ?) "
                "RETURNING id",
                (company_id, nature, name),
            ).fetchone()[0]
            self._set_type_account(company_id, type_id, account_id)
            self._note(company_id, type_id, "create", {})
        return type_id

    def set_operation_type_account(
        self, company_id: int, type_id: int, account_id: int | None
    ) -> None:
        """The GL account the kind posts to; None — by the nature's role and type."""
        with transaction(self.conn):
            was = operation_type(self.conn, company_id, type_id)
            self._set_type_account(company_id, type_id, account_id)
            self._note(company_id, type_id, "update", {"account": was.account_id})

    def _note(self, company_id: int, type_id: int, action: str, was: dict) -> None:
        write_audit(
            self.conn, company_id, self.ledger.actor, "bank_operation_type", type_id, action, was
        )

    def _set_type_account(self, company_id: int, type_id: int, account_id: int | None) -> None:
        self.conn.execute(
            "DELETE FROM bank_operation_type_accounts WHERE company_id = ? AND type_id = ?",
            (company_id, type_id),
        )
        if account_id is not None:
            self._account(company_id, account_id)  # the company's own: else NotFoundError
            self.conn.execute(
                "INSERT INTO bank_operation_type_accounts (company_id, type_id, account_id) "
                "VALUES (?, ?, ?)",
                (company_id, type_id, account_id),
            )
