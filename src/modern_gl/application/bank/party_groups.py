"""The settlement account of a group of counterparties (D297): a folder of the directory
(«Xarici təchizatçılar» → 531.2) says where a payment goes when no debt says it — an
advance to a new supplier. The folder is the core's (D60): one for a counterparty, so one
rule; a folder inside a folder takes the nearest rule above it. The rule is the book's
(D277, layer 3)."""

from __future__ import annotations

from collections.abc import Collection, Sequence
from dataclasses import dataclass

from modern_gl.application.bank.account_rules import debt_account
from modern_gl.application.bank.operations import CUSTOMER, SUPPLIER
from modern_gl.application.bank.parties import statement_party
from modern_gl.application.common import write_audit
from modern_gl.application.invoices.counterparties import short_name
from modern_gl.application.ledger.module import ModuleBase
from modern_gl.domain.errors import ValidationError
from modern_gl.i18n import fold, tr
from modern_gl.infrastructure.db import Connection, transaction

GROUP_KINDS = (SUPPLIER, CUSTOMER)


@dataclass(frozen=True)
class GroupRule:
    group_id: int
    name: str
    kind: str
    account_id: int | None  # None — no rule for the kind


def party_groups(conn: Connection, company_id: int) -> list[tuple[int, str]]:
    """The folders of the counterparties' directory, by name."""
    rows = conn.execute(
        "SELECT v.id, v.name FROM subconto_values v JOIN subconto_kinds k ON k.id = v.kind_id "
        "WHERE v.company_id = ? AND k.code = 'counterparty' AND v.is_group = 1 AND v.active = 1",
        (company_id,),
    ).fetchall()
    return sorted(((r["id"], r["name"]) for r in rows), key=lambda g: fold(g[1]))


def group_of(conn: Connection, company_id: int, counterparty_id: int) -> tuple[int, str] | None:
    """The folder a counterparty is in."""
    row = conn.execute(
        "SELECT g.id, g.name FROM subconto_values v "
        "JOIN subconto_values g ON g.company_id = v.company_id AND g.id = v.parent_id "
        "WHERE v.company_id = ? AND v.id = ?",
        (company_id, counterparty_id),
    ).fetchone()
    return (row["id"], row["name"]) if row else None


def group_account(conn: Connection, company_id: int, counterparty_id: int, kind: str) -> int | None:
    """The account of the counterparty's folder for the kind: of the nearest folder above
    it that has a rule. None — no folder, or none says."""
    if kind not in GROUP_KINDS:
        return None
    rules = {
        r["group_id"]: r["account_id"]
        for r in conn.execute(
            "SELECT group_id, account_id FROM bank_operation_group_accounts "
            "WHERE company_id = ? AND kind = ?",
            (company_id, kind),
        )
    }
    seen: set[int] = set()
    at: int | None = counterparty_id
    while rules and at is not None and at not in seen:
        seen.add(at)
        row = conn.execute(
            "SELECT parent_id FROM subconto_values WHERE company_id = ? AND id = ?",
            (company_id, at),
        ).fetchone()
        at = row["parent_id"] if row else None
        if at in rules:
            return rules[at]
    return None


def settlement_account(
    conn: Connection,
    company_id: int,
    counterparty_id: int,
    kind: str,
    direction: str,
    day: str,
    invoices: Collection[str] = (),
) -> int | None:
    """Where a counterparty's payment goes before «as last time» and the kind's rule: the
    account its debt lies on (D295), else its folder's (D297)."""
    owed = debt_account(conn, company_id, counterparty_id, kind, direction, day, invoices)
    return owed or group_account(conn, company_id, counterparty_id, kind)


def group_rules(conn: Connection, company_id: int) -> list[GroupRule]:
    """Every folder of the counterparties with its rule for a supplier and a customer."""
    rules = {
        (r["group_id"], r["kind"]): r["account_id"]
        for r in conn.execute(
            "SELECT group_id, kind, account_id FROM bank_operation_group_accounts "
            "WHERE company_id = ?",
            (company_id,),
        )
    }
    return [
        GroupRule(group_id, name, kind, rules.get((group_id, kind)))
        for group_id, name in party_groups(conn, company_id)
        for kind in GROUP_KINDS
    ]


class BankPartyGroupCommands(ModuleBase):
    def set_group_account(
        self, company_id: int, group_id: int, kind: str, account_id: int | None
    ) -> None:
        """The settlement account of a folder's counterparties as suppliers (customers);
        None — no rule."""
        if kind not in GROUP_KINDS:
            raise ValidationError(tr("Неверный тип операции"))
        with transaction(self.conn):
            if group_id not in {g for g, _ in party_groups(self.conn, company_id)}:
                raise ValidationError(tr("Группа контрагентов не найдена"))
            was = self.conn.execute(
                "SELECT account_id FROM bank_operation_group_accounts "
                "WHERE company_id = ? AND group_id = ? AND kind = ?",
                (company_id, group_id, kind),
            ).fetchone()
            if (was["account_id"] if was else None) == account_id:
                return
            self.conn.execute(
                "DELETE FROM bank_operation_group_accounts "
                "WHERE company_id = ? AND group_id = ? AND kind = ?",
                (company_id, group_id, kind),
            )
            if account_id is not None:
                acc = self._account(company_id, account_id)  # the company's own
                if acc["is_group"] or not acc["active"]:
                    raise ValidationError(tr("Нужен активный счёт проводок"))
                self.conn.execute(
                    "INSERT INTO bank_operation_group_accounts "
                    "(company_id, group_id, kind, account_id) VALUES (?, ?, ?, ?)",
                    (company_id, group_id, kind, account_id),
                )
            write_audit(
                self.conn,
                company_id,
                self.ledger.actor,
                "bank_account_rule",
                group_id,
                "update",
                {"kind": kind, "account": was["account_id"] if was else None},
            )

    def set_party_group(
        self, company_id: int, parties: Sequence[tuple[str, str]], group: int | str | None
    ) -> int:
        """The counterparties a load names — (VÖEN, name as the bank says it) — put into a
        folder: an id, or a name (made when the directory has none so called); None — out
        of any. One not in the directory yet is entered by its VÖEN (D280); one without a
        VÖEN that the directory lacks is left. How many are in the folder now."""
        with transaction(self.conn):
            kind_id = self.ledger.subconto_kind_id(company_id, "counterparty")
            if isinstance(group, str):
                name = " ".join(group.split())
                if not name:
                    raise ValidationError(tr("название не может быть пустым"))
                same = [g for g, n in party_groups(self.conn, company_id) if fold(n) == fold(name)]
                group = (
                    same[0] if same else self.ledger.add_subconto_group(company_id, kind_id, name)
                )
            moved = 0
            for tin, name in dict.fromkeys(parties):
                found = statement_party(self.conn, company_id, tin, name)
                if found is None and tin:
                    found = self.ledger.add_provisional_counterparty(
                        company_id, tin, short_name(name)
                    )
                if found is None:
                    continue
                self.ledger.set_subconto_value_parent(company_id, found, group)
                moved += 1
            return moved
