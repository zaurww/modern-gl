"""The bank (D47, D78): bank accounts and their statements, operations in and out, advances,
the ƏDV deposit account from the portal (D112), bank statement files (`files` — a module
per bank's form). Reading — `accounts`, `operations`, `statement(s)`, `places`,
`advances`, `deposit_*`, `file_import`; writing — `BankModule`, one object over the
ledger's connection (`ledger.bank`), assembled from `commands`, `account_commands`,
`import_commands`, `deposit_commands`, `file_commands`. Amounts are minor units of the
operation's currency (None = manat); the statement is read from postings, so every
document on the account is in it."""

from __future__ import annotations

from modern_gl.application import modules
from modern_gl.application.bank.accounts import (
    ACCOUNT_KINDS,
    CARD,
    CHOSEN_KINDS,
    CURRENCY,
    CURRENT,
    VAT_DEPOSIT,
    BankAccount,
    bank_accounts,
    default_kind,
)
from modern_gl.application.bank.advances import (
    SETTLES,
    AdvanceOffset,
    counterparty_balance,
    payment_lines,
)
from modern_gl.application.bank.batch_commands import BankBatchCommands, BulkPosted
from modern_gl.application.bank.check_commands import BankCheckCommands
from modern_gl.application.bank.customs_payment import CustomsPayment, CustomsPaymentCommands
from modern_gl.application.bank.edit_commands import BankEditCommands
from modern_gl.application.bank.file_commands import BankFileCommands
from modern_gl.application.bank.operation_types import BankOperationTypeCommands
from modern_gl.application.bank.operations import (
    BANK_TYPES,
    CASH_KINDS,
    CUSTOMER,
    FEE,
    IN,
    KIND_NAMES,
    KIND_TYPES,
    KINDS,
    OTHER,
    OUT,
    SALARY,
    SUPPLIER,
    TAX,
    TRANSFER,
    TYPE_KINDS,
    VAT_DEPOSIT_KINDS,
    WITH_COUNTERPARTY,
    BankLine,
    BankOperation,
    BankOperationInput,
    allocate,
    default_memo,
    find_bank_operation,
    kind_of_account,
    last_lines,
    latest_direction,
    load_bank_operation,
    load_bank_operations,
    next_to_check,
    split_by_deposit,
    vat_deposit_part,
)
from modern_gl.application.bank.period_removal_commands import (
    BankPeriodRemovalCommands,
    PeriodRemoved,
)
from modern_gl.application.bank.places import (
    BankPlace,
    bank_places,
    transfer_targets,
)
from modern_gl.application.bank.removal_commands import Removed
from modern_gl.application.bank.settings import BankSettingsCommands
from modern_gl.application.bank.split import BankSplitCommands, Part, operation_of, part_line
from modern_gl.application.bank.statement import (
    Statement,
    StatementLine,
    place_balance,
    statement,
)
from modern_gl.application.bank.statements import (
    DIFF,
    OK,
    OPEN,
    BankStatement,
    bank_statements,
)
from modern_gl.application.bank.verification import statements_against_bank
from modern_gl.application.bank.wrong_account_commands import (
    BankWrongAccountCommands,
    NotThisAccount,
)


class BankModule(
    BankSettingsCommands,
    CustomsPaymentCommands,
    BankOperationTypeCommands,
    BankFileCommands,
    BankCheckCommands,
    BankBatchCommands,
    BankWrongAccountCommands,
    BankPeriodRemovalCommands,
    BankEditCommands,
):
    """The bank's write scenarios (D47, D78, D112, D146): one object per ledger,
    `ledger.bank`."""


__all__ = [
    "ACCOUNT_KINDS",
    "BANK_TYPES",
    "CARD",
    "CASH_KINDS",
    "CHOSEN_KINDS",
    "CURRENCY",
    "CURRENT",
    "CUSTOMER",
    "DIFF",
    "FEE",
    "IN",
    "KINDS",
    "KIND_NAMES",
    "KIND_TYPES",
    "OK",
    "OPEN",
    "OTHER",
    "OUT",
    "SALARY",
    "SETTLES",
    "SUPPLIER",
    "TAX",
    "TRANSFER",
    "TYPE_KINDS",
    "VAT_DEPOSIT",
    "VAT_DEPOSIT_KINDS",
    "WITH_COUNTERPARTY",
    "AdvanceOffset",
    "BankAccount",
    "BankLine",
    "BankModule",
    "BankOperation",
    "BankOperationInput",
    "BankPlace",
    "BankSplitCommands",
    "BankStatement",
    "BulkPosted",
    "CustomsPayment",
    "NotThisAccount",
    "Part",
    "PeriodRemoved",
    "Removed",
    "Statement",
    "StatementLine",
    "allocate",
    "bank_accounts",
    "bank_places",
    "bank_statements",
    "counterparty_balance",
    "default_kind",
    "default_memo",
    "find_bank_operation",
    "kind_of_account",
    "last_lines",
    "latest_direction",
    "load_bank_operation",
    "load_bank_operations",
    "next_to_check",
    "operation_of",
    "part_line",
    "payment_lines",
    "place_balance",
    "split_by_deposit",
    "statement",
    "transfer_targets",
    "vat_deposit_part",
]


modules.register(
    modules.Module(
        "bank",
        lambda ledger: BankModule(ledger.conn, ledger.actor, ledger=ledger),
        checks=(statements_against_bank,),
    )
)
