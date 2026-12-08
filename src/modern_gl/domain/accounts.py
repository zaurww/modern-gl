"""Account classes and types, and the normal side of a balance."""

from __future__ import annotations

from modern_gl.i18n import N_

ACCOUNT_CLASSES = ("asset", "liability", "equity", "revenue", "expense")
DEBIT_NORMAL = {"asset", "expense"}  # liability, equity, revenue: credit-normal
# Accounts that automatic postings use, chosen per company (table account_roles)
INPUT_VAT = "input_vat"  # ƏDV к возмещению: a warehouse receipt debits it
OPENING_BALANCE = "opening_balance"  # technical counter-account for opening balances
# Currency conversion (D37): money in transit (57), the exchange difference, the bank fee
FX_TRANSIT = "fx_transit"
FX_GAIN = "fx_gain"
FX_LOSS = "fx_loss"
BANK_FEE = "bank_fee"
# A sale: the revenue, the cost of the goods sold, the VAT to pay, and the account the VAT
# is charged from (none: straight from the customer's account)
SALES_REVENUE = "sales_revenue"
COST_OF_SALES = "cost_of_sales"
OUTPUT_VAT = "output_vat"
SALES_VAT = "sales_vat"
# ƏDV is owed by the receipt of money (D142): where a sale's ƏDV waits until then; none —
# the sale credits OUTPUT_VAT at once
DEFERRED_OUTPUT_VAT = "deferred_output_vat"
# A purchase whose expense belongs to an earlier month (D65): the accrual is credited here
ACCRUED_EXPENSES = "accrued_expenses"
# A sale whose income belongs to an earlier month (D65 for sales): the accrual is debited here
ACCRUED_INCOME = "accrued_income"
# A payment beyond what is owed (D78): an advance paid to a supplier (60.2), received from
# a customer (62.2); without such an account it stays on the settlement account itself.
# Not taken by type: «none» is a choice (the templates of 1C 7.7 name 60.2 and 62.2).
ADVANCE_PAID = "advance_paid"
ADVANCE_RECEIVED = "advance_received"
# «Mədaxil» without a purchase (D91): the account credited for each reason. A surplus and
# a gift without one of their own go to the other income (FX_GAIN's account)
INCOMING_SURPLUS = "incoming_surplus"
INCOMING_CONTRIBUTION = "incoming_contribution"
INCOMING_PRODUCTION = "incoming_production"
INCOMING_GIFT = "incoming_gift"
# what a batch's expenses wait on until they are in the cost of goods (15, D212)
BATCH_EXPENSES_ACCOUNT = "batch_expenses_account"
# What nobody knows yet (D184): a line of a bank's statement whose account
# the program cannot tell is posted here, so the bank's balance meets the books; it is moved
# to its account later. A company without one gets it on first need (76.9).
UNIDENTIFIED = "unidentified"
# Money given to an employee to spend for the company (71): issued from the cash desk,
# accounted for by an advance report (D218)
ACCOUNTABLE = "accountable"
ACCOUNT_ROLES = (
    INPUT_VAT,
    OPENING_BALANCE,
    FX_TRANSIT,
    FX_GAIN,
    FX_LOSS,
    BANK_FEE,
    SALES_REVENUE,
    COST_OF_SALES,
    OUTPUT_VAT,
    SALES_VAT,
    DEFERRED_OUTPUT_VAT,
    ACCRUED_EXPENSES,
    ACCRUED_INCOME,
    ADVANCE_PAID,
    ADVANCE_RECEIVED,
    INCOMING_SURPLUS,
    INCOMING_CONTRIBUTION,
    INCOMING_PRODUCTION,
    INCOMING_GIFT,
    BATCH_EXPENSES_ACCOUNT,
    UNIDENTIFIED,
    ACCOUNTABLE,
)
# Without an account chosen for a role, the only account of this type plays it (D35).
ROLE_TYPES = {
    INPUT_VAT: "input_vat",
    FX_TRANSIT: "transit",
    FX_GAIN: "other_income",
    FX_LOSS: "other_expense",
    BANK_FEE: "other_expense",
    SALES_REVENUE: "sales",
    COST_OF_SALES: "cost_of_sales",
    ACCRUED_EXPENSES: "accrued_expenses",
    ACCRUED_INCOME: "accrued_income",
    INCOMING_SURPLUS: "other_income",
    INCOMING_CONTRIBUTION: "share_capital",
    INCOMING_GIFT: "other_income",
}

# Account types: what an account means, whatever its code (D35). The list is fixed by the
# program so that reports and automatic postings understand any company's chart; the
# class follows from the type. (type, class, Russian name — a translation key).
ACCOUNT_TYPES = (
    ("cash", "asset", N_("Касса")),
    ("bank", "asset", N_("Банковские счета")),
    ("transit", "asset", N_("Переводы в пути")),
    # ƏDV depozit hesabı: money that may only pay ƏDV, so not free cash like "bank" (D41)
    ("vat_deposit", "asset", N_("Депозитный счёт НДС")),
    ("receivable", "asset", N_("Покупатели и заказчики")),
    ("advance_paid", "asset", N_("Авансы выданные")),
    ("other_receivable", "asset", N_("Прочая дебиторская задолженность")),
    # not a settlement by e-qaimə: Dt 62 / Kt 76G is no payment of the invoice (D65, sales)
    ("accrued_income", "asset", N_("Начисленные доходы")),
    ("input_vat", "asset", N_("НДС к возмещению")),
    ("inventory", "asset", N_("Запасы")),
    # the first types of a class are current (within a year), NONCURRENT_TYPES follow (D89);
    # "investment", "other_asset", "other_liability" kept their codes when the long-term
    # ones came, so charts in CSV files still load
    ("investment", "asset", N_("Краткосрочные финансовые вложения")),
    ("other_asset", "asset", N_("Прочие оборотные активы")),
    ("fixed_asset", "asset", N_("Основные средства")),
    ("intangible", "asset", N_("Нематериальные активы")),
    ("long_term_investment", "asset", N_("Долгосрочные финансовые вложения")),
    ("other_noncurrent_asset", "asset", N_("Прочие внеоборотные активы")),
    ("deferred_tax_asset", "asset", N_("Отложенные налоговые активы")),  # D128
    ("payable", "liability", N_("Поставщики и подрядчики")),
    ("advance_received", "liability", N_("Авансы полученные")),
    # not a settlement by e-qaimə: Dt 76H / Kt 60 is no payment of the invoice (D65)
    ("accrued_expenses", "liability", N_("Начисленные расходы")),
    ("tax_payable", "liability", N_("Налоги и обязательные платежи")),
    ("payroll", "liability", N_("Оплата труда")),
    ("short_term_loan", "liability", N_("Краткосрочные кредиты")),
    ("other_liability", "liability", N_("Прочие краткосрочные обязательства")),
    ("long_term_loan", "liability", N_("Долгосрочные кредиты")),
    ("other_long_term_liability", "liability", N_("Прочие долгосрочные обязательства")),
    ("deferred_tax_liability", "liability", N_("Отложенные налоговые обязательства")),
    ("share_capital", "equity", N_("Уставный капитал")),
    ("retained_earnings", "equity", N_("Нераспределённая прибыль")),
    ("profit_loss", "equity", N_("Финансовый результат")),
    ("other_equity", "equity", N_("Прочий капитал")),
    ("sales", "revenue", N_("Выручка")),
    ("other_income", "revenue", N_("Прочие доходы")),
    # IFRS 18 (D128): interest and dividends received — investing; interest on borrowings
    # — financing
    ("finance_income", "revenue", N_("Финансовые доходы")),
    ("cost_of_sales", "expense", N_("Себестоимость продаж")),
    ("operating_expense", "expense", N_("Операционные расходы")),
    ("other_expense", "expense", N_("Прочие расходы")),
    ("finance_expense", "expense", N_("Финансовые расходы")),
    ("income_tax", "expense", N_("Налог на прибыль")),
)
# Lines on these accounts may name the e-qaimə they belong to: settlements with partners
# (an account without a type counts if it has the counterparty directory) and ƏDV (a
# sale's ƏDV line 46 / 68.2 has no partner account; 19 has one, but it is ƏDV).
SETTLEMENT_TYPES = frozenset(
    {
        "receivable",
        "payable",
        "advance_paid",
        "advance_received",
        "other_receivable",
        "other_liability",
        "other_long_term_liability",
    }
)
# Money in the statements (D100): cash, bank, the ƏDV deposit and money in transit — a
# posting between two of them is no flow; an exchange difference on one is investing
MONEY_TYPES = frozenset({"cash", "bank", "vat_deposit", "transit"})
# Assets and liabilities of these types are long-term (non-current: beyond a year), the
# other assets and liabilities current; equity, revenue and expense are neither (D89).
NONCURRENT_TYPES = frozenset(
    {
        "fixed_asset",
        "intangible",
        "long_term_investment",
        "other_noncurrent_asset",
        "long_term_loan",
        "other_long_term_liability",
        "deferred_tax_asset",
        "deferred_tax_liability",
    }
)
DEFERRED_TAX_TYPES = frozenset({"deferred_tax_asset", "deferred_tax_liability"})
VAT_TYPES = frozenset({"input_vat", "tax_payable"})
TYPE_CLASS = {t: cls for t, cls, _ in ACCOUNT_TYPES}
TYPE_NAMES = {t: name for t, _, name in ACCOUNT_TYPES}


def is_current(account_type: str | None) -> bool | None:
    """True for a current asset or liability, False for a long-term one, None for another
    class or no type: the balance sheet splits by it (D89)."""
    if TYPE_CLASS.get(account_type or "") not in ("asset", "liability"):
        return None
    return account_type not in NONCURRENT_TYPES


def normal_side(account_class: str | None, contra: bool = False) -> str | None:
    """'debit' or 'credit'; a contra account sits on the opposite side. None if unknown."""
    if account_class is None:
        return None
    debit = account_class in DEBIT_NORMAL
    return "debit" if debit != contra else "credit"


def wrong_side(account_class: str | None, contra: bool, two_sided: bool, net: int) -> bool:
    """True if a net balance (Dt - Ct) sits on the side the account should not have.

    Two-sided accounts (settlements with counterparties, taxes…) are never flagged.
    """
    if two_sided or net == 0:
        return False
    side = normal_side(account_class, contra)
    if side is None:
        return False
    return (net > 0) != (side == "debit")
