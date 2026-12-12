"""«Настройки банка» (D62, D78, D184, D282): the accounts the bank's lines go to by
themselves — the bank's fee, the advances paid and received, what nobody knows yet — and
the account of each kind of the company's own. Read as they are; saved all at once, and
the fees loaded before the fee account was named moved to it when asked."""

from __future__ import annotations

from collections.abc import Mapping
from dataclasses import dataclass, field

from modern_gl.application.bank.account_rules import KindRule, TaxRule, kind_rules, tax_rules
from modern_gl.application.bank.fee_moves import fees_elsewhere
from modern_gl.application.bank.iban_rules import BankIbanRuleCommands, IbanRule, iban_rules
from modern_gl.application.bank.import_commands import BankImportCommands
from modern_gl.application.bank.operation_types import (
    BankOperationTypeCommands,
    OperationType,
    operation_type,
    operation_types,
)
from modern_gl.application.bank.party_groups import (
    BankPartyGroupCommands,
    GroupRule,
    group_rules,
)
from modern_gl.application.bank.rule_moves import BankRuleMoveCommands, misfit_count, rule_misfits
from modern_gl.application.bank.text_rules import BankTextRuleCommands, TextRule, text_rules
from modern_gl.application.ledger import Ledger
from modern_gl.domain.accounts import ADVANCE_PAID, ADVANCE_RECEIVED, BANK_FEE, UNIDENTIFIED
from modern_gl.domain.errors import ValidationError
from modern_gl.i18n import tr
from modern_gl.infrastructure.db import transaction

ROLES = (BANK_FEE, ADVANCE_PAID, ADVANCE_RECEIVED, UNIDENTIFIED)


@dataclass(frozen=True)
class BankSettings:
    roles: dict[str, int | None]  # the account of each of `ROLES`; None — not chosen
    types: list[OperationType]  # the company's own kinds with their accounts
    fees_elsewhere: int  # fees of the open period that are not on the fee account
    kinds: list[KindRule] = field(default_factory=list[KindRule])  # the built-in kinds (D294)
    taxes: list[TaxRule] = field(default_factory=list[TaxRule])  # the taxes by budget code
    groups: list[GroupRule] = field(default_factory=list[GroupRule])  # the folders (D297)
    misfits: int = 0  # operations of the open period not where the rules say (D298)
    # the roles the company chose itself; another is played by the only account of its type
    chosen_roles: frozenset[str] = frozenset()
    # the accounts the bank calls the company's own and the books have none for (D303)
    ibans: list[IbanRule] = field(default_factory=list[IbanRule])
    # what a line is by the words of its purpose (D305)
    texts: list[TextRule] = field(default_factory=list[TextRule])


def bank_settings(ledger: Ledger, company_id: int) -> BankSettings:
    roles = {role: ledger.account_role(company_id, role) for role in ROLES}
    fee = roles[BANK_FEE]
    elsewhere = {} if fee is None else fees_elsewhere(ledger.conn, company_id, fee)
    return BankSettings(
        roles,
        operation_types(ledger.conn, company_id),
        sum(len(ids) for ids in elsewhere.values()),
        kind_rules(ledger.conn, company_id),
        tax_rules(ledger.conn, company_id),
        group_rules(ledger.conn, company_id),
        misfit_count(rule_misfits(ledger.conn, company_id, fee)),
        frozenset(
            r["role"]
            for r in ledger.conn.execute(
                "SELECT role FROM account_roles WHERE company_id = ?", (company_id,)
            )
        ),
        iban_rules(ledger.conn, company_id),
        text_rules(ledger.conn, company_id),
    )


class BankSettingsCommands(
    BankOperationTypeCommands,
    BankImportCommands,
    BankPartyGroupCommands,
    BankRuleMoveCommands,
    BankIbanRuleCommands,
    BankTextRuleCommands,
):
    def set_bank_settings(
        self,
        company_id: int,
        roles: Mapping[str, int | None],
        type_accounts: Mapping[int, int | None],
        *,
        kind_accounts: Mapping[str, int | None] | None = None,
        tax_accounts: Mapping[str, int | None] | None = None,
        group_accounts: Mapping[tuple[int, str], int | None] | None = None,
        named_accounts: Mapping[tuple[str, str], int | None] | None = None,
        move: bool = False,
    ) -> int:
        """The accounts of the roles and of the company's kinds, what changed of them;
        `named_accounts` — ("iban", the account the bank calls own) (D303) and
        ("text", the words of a purpose) (D305); `kind_accounts`,
        `tax_accounts` — the rules of the kinds and of the budget codes (D294). All or
        nothing; `move` — the loaded operations of the open period go where the rules
        say now (D298). How many operations moved."""
        with transaction(self.conn):
            for role, account in roles.items():
                if role not in ROLES:
                    raise ValidationError(tr("неизвестная роль счёта: {role}", role=role))
                if account != self.ledger.account_role(company_id, role):
                    self.ledger.set_account_role(company_id, role, account)
            for type_id, account in type_accounts.items():
                if operation_type(self.conn, company_id, type_id).account_id != account:
                    self.set_operation_type_account(company_id, type_id, account)
            for kind, account in (kind_accounts or {}).items():
                self.set_kind_account(company_id, kind, account)
            for code, account in (tax_accounts or {}).items():
                self.set_tax_account(company_id, code, account)
            for (group, kind), account in (group_accounts or {}).items():
                self.set_group_account(company_id, group, kind, account)
            for (what, name), account in (named_accounts or {}).items():
                if what == "iban":
                    self.set_iban_account(company_id, name, account)
                else:
                    self.set_text_account(company_id, name, account)
            if move:  # what is loaded goes where the rules say now (D298)
                return self.move_to_rules(company_id)
            return 0
