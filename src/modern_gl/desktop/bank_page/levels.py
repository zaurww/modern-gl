"""What the table of the page «Банк» shows on each level (D78): the bank accounts by
group, the statements of one account, the lines of one statement."""

from __future__ import annotations

from dataclasses import dataclass
from datetime import date

from modern_gl.application.bank import (
    ACCOUNT_KINDS,
    KIND_NAMES,
    BankAccount,
    BankStatement,
    Statement,
    StatementLine,
)
from modern_gl.application.bank.words import checks_text, checks_tone, status_text, status_tone
from modern_gl.desktop.reports_page import Column
from modern_gl.desktop.widgets import bank_status_icon, ru_date
from modern_gl.domain.dates import date_range
from modern_gl.domain.money import format_minor
from modern_gl.i18n import N_, tr

WEEKDAYS = (
    N_("понедельник"),
    N_("вторник"),
    N_("среда"),
    N_("четверг"),
    N_("пятница"),
    N_("суббота"),
    N_("воскресенье"),
)


@dataclass(frozen=True)
class GroupRow:
    """A group's caption in the list of accounts: «Бизнес-карты»."""

    title: str


def opens() -> Column:
    """A «›» at the end of a row a click opens: a level down."""
    return Column(
        "",
        lambda r: "" if isinstance(r, GroupRow) else "›",
        right=True,
        tone=lambda r: "tertiary",
    )


def where(account: BankAccount) -> str:
    """The account's currency, «USD»; a manat account — nothing (the code of the chart is
    not shown: it differs from firm to firm)."""
    return account.place.currency or ""


def account_title(account: BankAccount) -> str:
    """ "Kapital USD  ·  USD" — the name, and the currency of a foreign one."""
    return "  ·  ".join(x for x in (account.title, where(account)) if x)


def period_text(s: BankStatement, weekday: bool = True) -> str:
    """ "22.10.2026, чт" or "18.10 — 20.10.2026"; in the list of statements — the date
    alone."""
    if s.date_from == s.date_to and not weekday:
        return ru_date(s.date_from)
    if s.date_from == s.date_to:
        name = WEEKDAYS[date.fromisoformat(s.date_from).weekday()]
        return f"{ru_date(s.date_from)}, {tr(name)}"
    return date_range(s.date_from, s.date_to)


# ---- the accounts ---------------------------------------------------------------------


def account_rows(accounts: list[BankAccount]) -> list[GroupRow | BankAccount]:
    """Each group with its accounts; closed accounts last, in a group of their own."""
    rows: list[GroupRow | BankAccount] = []
    for kind, name in ACCOUNT_KINDS:
        members = [a for a in accounts if a.kind == kind and not a.closed]
        if members:
            rows += [GroupRow(tr(name)), *members]
    closed = [a for a in accounts if a.closed]
    if closed:
        rows += [GroupRow(tr("Закрытые счета")), *closed]
    return rows


def account_columns() -> list[Column]:
    def on_account(get):
        return lambda r: get(r) if isinstance(r, BankAccount) else ""

    return [
        Column(tr("Счёт"), lambda r: account_title(r) if isinstance(r, BankAccount) else r.title),
        Column(
            tr("Последняя выписка"),
            on_account(lambda a: ru_date(a.last_statement) if a.last_statement else ""),
            width=140,
        ),
        Column(
            tr("Сверка с банком"),
            on_account(checks_text),
            tone=lambda r: checks_tone(r) if isinstance(r, BankAccount) else None,
            width=200,
        ),
        Column(
            tr("Остаток"),
            lambda r: r.balance if isinstance(r, BankAccount) else None,
            money=True,
            width=130,
        ),
        opens(),
    ]


# ---- the statements of an account -----------------------------------------------------


def statement_columns(cash: bool = False) -> list[Column]:
    """A bank's statements; a cash desk's days (a sheet of the cash book) — no bank."""
    first = tr("День") if cash else tr("Выписка")
    columns = [
        Column(first, lambda s: period_text(s, weekday=False), width=150),
        Column(tr("На начало"), lambda s: s.opening, money=True, width=120),
        Column(tr("Приход"), lambda s: s.money_in, money=True, width=120),
        Column(tr("Расход"), lambda s: s.money_out, money=True, width=120),
        Column(tr("На конец"), lambda s: s.closing, money=True, width=130),
        Column(tr("Строк"), lambda s: s.lines + s.drafts, right=True, width=70),
        Column(tr("С банком"), status_text, tone=status_tone, width=170),
        opens(),
    ]
    return [c for c in columns if not (cash and c.title == tr("С банком"))]


# ---- the lines of a statement ---------------------------------------------------------


def line_kind(r: StatementLine) -> str:
    if r.status == "removed":
        return tr("Удалена · дубль") if r.duplicate else tr("Удалена")
    if r.status == "draft":
        return tr("Черновик")
    if r.kind == "conversion":
        return tr("Конвертация валюты")
    if r.kind in KIND_NAMES:
        return tr(KIND_NAMES[r.kind])
    return tr("Журнал")


def line_purpose(r: StatementLine) -> str:
    note = r.note
    if r.status == "removed" and not r.duplicate:  # what to do with it, where it is seen
        note = tr("удалена — правый щелчок: восстановить")
    return f"{note} — {r.memo}" if note and r.memo else note or r.memo


def removed_tone(r: object) -> str | None:
    """A bank's line deleted and not a duplicate: red — money the books lack."""
    missing = isinstance(r, StatementLine) and r.status == "removed" and not r.duplicate
    return "red" if missing else None


def line_columns(period: bool) -> list[Column]:
    """A statement of one day needs no date column."""
    columns = [Column(tr("Дата"), lambda r: ru_date(r.doc_date), width=100)] if period else []
    return [
        *columns,
        Column(tr("№"), lambda r: r.number, width=60),
        Column(
            tr("Операция"),
            line_kind,
            width=190,
            # a draft — an amber dot and word; posted by the import — a grey lightning, to
            # check; checked by a person — the check (D73)
            icon=lambda r: (
                None if r.status == "removed" else bank_status_icon(r.status != "draft", r.checked)
            ),
            tone=lambda r: "amber" if r.status == "draft" else None,
        ),
        Column(tr("Контрагент"), lambda r: r.counterparty or r.corr, width=200),
        # the import's note first — why the line waits — then the bank's purpose
        Column(
            tr("Назначение"),
            line_purpose,
            tone=lambda r: "amber" if r.note and r.status != "removed" else None,
        ),
        Column(tr("Приход"), lambda r: r.money_in, money=True, width=120),
        Column(tr("Расход"), lambda r: r.money_out, money=True, width=120),
        Column(tr("Остаток"), lambda r: r.balance, money=True, width=130),
    ]


def period_summary(s: Statement) -> str:
    """Under the account's statements: the period's money at a glance."""
    return tr(
        "На начало {opening}   ·   приход {money_in}   ·   расход {money_out}   ·   "
        "на конец {closing}",
        opening=format_minor(s.opening),
        money_in=format_minor(s.total_in),
        money_out=format_minor(s.total_out),
        closing=format_minor(s.closing),
    )
