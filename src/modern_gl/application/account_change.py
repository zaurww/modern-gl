"""«Сменить счёт у отмеченных» in the journal (D225): the marked
documents' lines on one account go to another, each document corrected where it was made
— the journal's own in the ledger, a purchase in the warehouse, a bank operation in the
bank — in one transaction: all of them or none."""

from __future__ import annotations

from collections.abc import Sequence
from dataclasses import dataclass
from typing import Protocol, runtime_checkable

from modern_gl.application import modules
from modern_gl.application.common import batches
from modern_gl.application.ledger import Ledger
from modern_gl.infrastructure.db import Connection, transaction


@dataclass(frozen=True)
class AccountChange:
    changed: int  # documents whose lines went to the new account
    left: int  # marked documents left as they were: no such line a person may change


def accounts_used(conn: Connection, company_id: int, doc_ids: Sequence[int]) -> list[int]:
    """The accounts of these documents' postings, the most used first."""
    used: dict[int, int] = {}
    for part in batches(list(doc_ids)):
        marks = ", ".join("?" for _ in part)
        for side in ("debit_account_id", "credit_account_id"):
            for account_id, n in conn.execute(
                f"SELECT {side}, COUNT(*) FROM postings WHERE company_id = ? "
                f"AND document_id IN ({marks}) GROUP BY {side}",
                (company_id, *part),
            ):
                used[account_id] = used.get(account_id, 0) + n
    return sorted(used, key=lambda account_id: (-used[account_id], account_id))


def change_account(
    ledger: Ledger, company_id: int, doc_ids: Sequence[int], old_id: int, new_id: int
) -> AccountChange:
    """The lines of the GL documents `doc_ids` on `old_id` go to `new_id`. A document a
    module made is changed by the module (its lines a person chose: a purchase's expense
    lines, a bank operation's lines); what a module works out itself — the goods' account,
    the VAT — stays, and so does a document of a module without such lines."""
    own: list[int] = []
    owned: dict[str, list[int]] = {}
    for part in batches(list(doc_ids)):
        marks = ", ".join("?" for _ in part)
        owners = {
            row["document_id"]: (row["module"], row["owner_id"])
            for row in ledger.conn.execute(
                "SELECT document_id, module, owner_id FROM document_owners "
                f"WHERE company_id = ? AND role = 'made' AND document_id IN ({marks})",
                (company_id, *part),
            )
        }
        for doc_id in part:
            if doc_id in owners:
                module, owner_id = owners[doc_id]
                owned.setdefault(module, []).append(owner_id)
            else:
                own.append(doc_id)
    asked = len(own)
    with transaction(ledger.conn):
        changed = ledger.change_posting_account(company_id, own, old_id, new_id)
        for name, owner_ids in owned.items():
            module = modules.find(ledger, name)
            if isinstance(module, LineAccounts):
                owner_ids = list(dict.fromkeys(owner_ids))  # noqa: PLW2901 one document once
                changed += module.change_line_account(company_id, owner_ids, old_id, new_id)
            asked += len(owner_ids)
    return AccountChange(changed, asked - changed)


@runtime_checkable
class LineAccounts(Protocol):
    """A module whose documents have lines a person chose the account of (a purchase's
    expense lines, a bank operation's lines)."""

    def change_line_account(
        self, company_id: int, owner_ids: list[int], old_id: int, new_id: int
    ) -> int: ...
