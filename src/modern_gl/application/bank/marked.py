"""The marked lines of a statement, as a page names them (D256, D243): a line of the bank
is known by the number of its document, a deleted one by its removal. Before anything is
changed every marked line is found on the bank account of the page — one that is not an
operation of this account refuses them all. What the marked can be given: the kinds of
the account, the directories of their lines' accounts."""

from __future__ import annotations

from collections import Counter
from collections.abc import Iterable, Sequence

from modern_gl.application.bank.operations import (
    CASH_KINDS,
    KINDS,
    TRANSFER,
    VAT_DEPOSIT_KINDS,
    BankOperation,
    load_bank_operations,
)
from modern_gl.application.bank.places import BankPlace
from modern_gl.application.catalog import Catalog
from modern_gl.application.common import batches
from modern_gl.domain.errors import NotFoundError, ValidationError
from modern_gl.i18n import tr
from modern_gl.infrastructure.db import Connection

# directories a line's element is not changed in at once: the counterparty has its own
# action, the bank account — the line is moved for that
_OWN_ACTIONS = ("counterparty", "bank_account")


def marked_operations(
    conn: Connection, company_id: int, place: BankPlace, numbers: Sequence[int]
) -> list[int]:
    """The bank operations of the documents №`numbers`, in their order. NotFoundError — one
    is not an operation of the bank; ValidationError — one is of another account."""
    numbers = list(dict.fromkeys(numbers))
    ids: dict[int, int] = {}
    for part in batches(numbers):
        marks = ", ".join("?" * len(part))
        for row in conn.execute(
            "SELECT d.number, o.id FROM bank_operations o JOIN documents d "
            "ON d.company_id = o.company_id AND d.id = o.document_id "
            f"WHERE o.company_id = ? AND d.number IN ({marks})",
            (company_id, *part),
        ):
            ids[row["number"]] = row["id"]
    for number in numbers:
        if number not in ids:
            raise NotFoundError(tr("№{n} — не операция банка", n=number))
    found = load_bank_operations(conn, company_id, list(ids.values()))
    for number in numbers:
        op = found[ids[number]]
        if (op.account_id, tuple(op.subconto)) != (place.account_id, tuple(place.subconto)):
            raise ValidationError(tr("№{n} — не этого счёта", n=number))
    return [ids[number] for number in numbers]


def marked_removals(
    conn: Connection, company_id: int, place: BankPlace, removal_ids: Sequence[int]
) -> list[int]:
    """The removed lines of the bank account by id, in their order. NotFoundError — one is
    not removed (restored already); ValidationError — one is of another account."""
    removal_ids = list(dict.fromkeys(removal_ids))
    own: dict[int, bool] = {}
    for part in batches(removal_ids):
        marks = ", ".join("?" * len(part))
        for row in conn.execute(
            "SELECT id, account_id, COALESCE(value_id, 0) AS value_id "
            f"FROM bank_operation_removals WHERE company_id = ? AND id IN ({marks})",
            (company_id, *part),
        ):
            own[row["id"]] = (row["account_id"], row["value_id"]) == (
                place.account_id,
                place.value_id or 0,
            )
    for removal_id in removal_ids:
        if removal_id not in own:
            raise NotFoundError(tr("удалённая строка банка не найдена"))
        if not own[removal_id]:
            raise ValidationError(tr("Удалённая строка — не этого счёта"))
    return removal_ids


def kinds_offered(place: BankPlace) -> list[tuple[str, str]]:
    """The kinds the marked operations of the account can be given (kind, its name): a
    transfer between own accounts never — each has its own account; a cash desk has no
    fee of the bank, the ƏDV deposit pays only ƏDV."""
    allowed: Iterable[str] = [kind for kind, _name in KINDS]
    if place.is_cash:
        allowed = CASH_KINDS
    elif place.account_type == "vat_deposit":
        allowed = VAT_DEPOSIT_KINDS
    return [(kind, name) for kind, name in KINDS if kind in allowed and kind != TRANSFER]


def value_directories(
    cat: Catalog, operations: Iterable[BankOperation]
) -> tuple[list[int], int | None]:
    """The directories the accounts of the marked operations' lines keep (an expense item
    on 26, a contract on 60.1), in the order met, and the one counterparty of them all —
    its contracts are offered; None — several, or none."""
    kinds: dict[int, None] = {}
    parties: set[int | None] = set()
    for op in operations:
        parties.add(op.counterparty_id)
        for line in op.lines:
            account = cat.accounts.get(line.account_id or 0)
            for kind in account.sc_kinds if account else ():
                if kind is not None and cat.kind_codes.get(kind) not in _OWN_ACTIONS:
                    kinds[kind] = None
    return list(kinds), next(iter(parties)) if len(parties) == 1 else None


def line_accounts(operations: Iterable[BankOperation]) -> list[int]:
    """The accounts the marked operations' lines are on, the most used first («Сменить
    счёт у отмеченных»)."""
    used = Counter(
        line.account_id for op in operations for line in op.lines if line.account_id is not None
    )
    return [account_id for account_id, _n in used.most_common()]
