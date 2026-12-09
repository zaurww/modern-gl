"""A bank statement's line typed as it is read (D78): what the line offers — the
accounts money goes to (with the company's other bank accounts for a transfer), the
account «as last time», the analytics an account asks for — and the posted bank operation
it becomes: its kind by the account, the amount over the e-qaimə named, the debt, an
advance. The program's line and the browser's type the same."""

from __future__ import annotations

from collections.abc import Sequence
from dataclasses import dataclass, replace
from typing import TYPE_CHECKING

from modern_gl.application.bank.advances import payment_lines
from modern_gl.application.bank.invoice_match import (
    VAT,
    matched_part,
    payment_parts,
    pays_vat_alone,
)
from modern_gl.application.bank.operations import (
    BANK_TYPES,
    FEE,
    IN,
    OUT,
    BankLine,
    BankOperationInput,
    default_memo,
    kind_of_account,
    last_lines,
    latest_direction,
)
from modern_gl.application.bank.places import BankPlace, transfer_targets
from modern_gl.application.catalog import AccountInfo, Catalog
from modern_gl.application.invoices import OpenInvoice
from modern_gl.domain.accounts import ADVANCE_PAID, ADVANCE_RECEIVED, BANK_FEE
from modern_gl.i18n import tr

if TYPE_CHECKING:
    from modern_gl.application.ledger import Ledger

ADVANCE_OF = {"advance_paid": "payable", "advance_received": "receivable"}

Key = tuple[int, int | None]  # the GL account, and the bank of a transfer (None — none)


@dataclass(frozen=True)
class EntryAccount:
    """An account the line offers: `key` — (account, bank account of a transfer)."""

    key: Key
    label: str


def is_bank(cat: Catalog, account: AccountInfo) -> bool:
    """A bank account is chosen with its bank (PAŞA Bank), never alone."""
    codes = cat.kind_codes
    return account.account_type in BANK_TYPES or any(
        k is not None and codes.get(k) == "bank_account" for k in account.sc_kinds
    )


def entry_accounts(cat: Catalog, place: BankPlace | None) -> list[EntryAccount]:
    """The accounts, then the company's other bank accounts of the place's currency."""
    found = [EntryAccount((a.id, None), a.label) for a in cat.leaf_accounts if not is_bank(cat, a)]
    others = (
        []
        if place is None
        else transfer_targets(cat.conn, cat.company_id, place.key, place.currency_id)
    )
    return found + [EntryAccount(o.key, f"{o.account_code}  {o.name}") for o in others]


def guessed_direction(info: AccountInfo | None) -> str:
    """Money in for a customer's account, out for the rest."""
    return IN if info is not None and info.account_type == "receivable" else OUT


def settlement_of(cat: Catalog, account_id: int | None) -> int | None:
    """An advance account's settlement account (60.2 → 60.1, of the same group if there
    is one); any other account is itself."""
    info = cat.accounts.get(account_id) if account_id is not None else None
    settles = ADVANCE_OF.get(info.account_type or "") if info is not None else None
    if info is None or settles is None:
        return account_id
    same = [a for a in cat.leaf_accounts if a.account_type == settles]
    sibling = next((a for a in same if a.parent_id == info.parent_id), None)
    return (sibling or (same[0] if same else info)).id


def as_last_time(cat: Catalog, counterparty_id: int) -> tuple[int, tuple[int | None, ...]] | None:
    """The account (and its subconto) the money of this counterparty went to last time —
    the payment itself, not the advance it left (60.2 → its 60.1); None — nothing yet, or
    an account the line does not offer."""
    direction = latest_direction(cat.conn, cat.company_id, counterparty_id) or OUT
    lines = [
        x
        for x in last_lines(cat.conn, cat.company_id, direction, counterparty_id)
        if x.account_id is not None
    ]
    if not lines:
        return None
    settled = [x for x in lines if settlement_of(cat, x.account_id) == x.account_id]
    line = (settled or lines)[0]
    account_id = settlement_of(cat, line.account_id)
    info = next((a for a in cat.leaf_accounts if a.id == account_id), None)
    if account_id is None or info is None or is_bank(cat, info):
        return None
    return account_id, tuple(line.subconto)


def line_positions(cat: Catalog, info: AccountInfo) -> tuple[int | None, int | None]:
    """(analytics, contract): the first position the counterparty does not fill — a
    cost item, a tax; and the position of a contract of the counterparty."""
    analytics = contract = None
    for i, kind in enumerate(info.sc_kinds):
        if kind is None:
            continue
        code = cat.kind_codes.get(kind)
        if kind in cat.owner_kinds:
            contract = i
        elif code not in ("counterparty", "bank_account") and analytics is None:
            analytics = i
    return analytics, contract


def only_contract(cat: Catalog, info: AccountInfo, counterparty_id: int | None) -> int | None:
    """The counterparty's contract, taken when it has only one."""
    _, position = line_positions(cat, info)
    if position is None or counterparty_id is None:
        return None
    kind = info.sc_kinds[position]
    contracts = cat.values(kind, owner=counterparty_id) if kind else []
    return contracts[0].id if len(contracts) == 1 else None


@dataclass(frozen=True)
class TypedLine:
    """What the line says: the day, who, the account (and the bank of a transfer), the
    analytics, the e-qaimə typed or picked from the unpaid, the amount and its way."""

    day: str
    counterparty_id: int | None
    account: Key | None
    analytics: int | None
    invoice: str  # typed
    invoices: tuple[OpenInvoice, ...]  # picked from the unpaid; () — the typed one, if unpaid
    amount: int
    direction: str
    memo: str


def line_kind(ledger: Ledger, company_id: int, account_id: int, account_type: str | None) -> str:
    fee = ledger.account_role(company_id, BANK_FEE)
    return FEE if account_id == fee else kind_of_account(account_type)


def typed_operation(
    ledger: Ledger,
    cat: Catalog,
    place: BankPlace,
    line: TypedLine,
    unpaid: Sequence[OpenInvoice] = (),
) -> BankOperationInput:
    """The bank operation the line becomes; ValueError — what to fix. `unpaid` — the
    counterparty's unpaid e-qaimə, of which the typed one is paid."""
    info = cat.accounts.get(line.account[0]) if line.account else None
    if info is None or line.account is None:
        raise ValueError(tr("Выберите счёт: куда ушли деньги или откуда пришли"))
    codes = cat.kind_codes
    needs_counterparty = any(
        k is not None and codes.get(k) == "counterparty" and i not in info.sc_optional
        for i, k in enumerate(info.sc_kinds)
    )
    if needs_counterparty and line.counterparty_id is None:
        raise ValueError(tr("Для счёта {code} нужен контрагент", code=info.short))
    analytics, _ = line_positions(cat, info) if line.account[1] is None else (None, None)
    if analytics is not None and line.analytics is None and analytics not in info.sc_optional:
        kind = info.sc_kinds[analytics]
        raise ValueError(tr("Не заполнено «{kind}»", kind=cat.kinds.get(kind or 0, "")))
    if line.amount <= 0:
        raise ValueError(tr("Сумма должна быть больше нуля"))
    kind = line_kind(ledger, cat.company_id, info.id, info.account_type)
    name = cat.value(line.counterparty_id).name if line.counterparty_id else ""
    return BankOperationInput(
        doc_date=line.day,
        direction=line.direction,
        account_id=place.account_id,
        subconto=place.subconto,
        currency_id=place.currency_id,
        kind=kind,
        counterparty_id=line.counterparty_id,
        lines=tuple(line_lines(ledger, cat, place, info, line, unpaid)),
        memo=line.memo.strip() or default_memo(line.direction, kind, name),
    )


def paid_invoices(line: TypedLine, unpaid: Sequence[OpenInvoice]) -> list[OpenInvoice]:
    """The unpaid e-qaimə the line pays: the picked ones, or the one typed."""
    if line.invoices:
        return list(line.invoices)
    typed = line.invoice.strip()
    return [i for i in unpaid if i.invoice == typed]


def line_lines(
    ledger: Ledger,
    cat: Catalog,
    place: BankPlace,
    info: AccountInfo,
    line: TypedLine,
    unpaid: Sequence[OpenInvoice],
) -> list[BankLine]:
    """The amount over the e-qaimə named, the debt, an advance (D78)."""
    cid = cat.company_id
    role = ADVANCE_PAID if line.direction == OUT else ADVANCE_RECEIVED
    advance = ledger.account_role(cid, role)
    chosen = paid_invoices(line, unpaid)
    typed = line.invoice.strip()
    on_deposit = cat.accounts.get(place.account_id)
    deposit = on_deposit is not None and on_deposit.account_type == "vat_deposit"
    # the ƏDV alone, sent to the supplier's deposit: marked, and no advance of it (D145)
    to_deposit = pays_vat_alone(line.amount, chosen, line.direction, deposit)
    invoices: list[tuple[str, int | None]] = [(typed, None)] if typed else []
    if chosen:
        vat_only = matched_part(line.amount, chosen) == VAT
        invoices = [*payment_parts(line.amount, chosen, vat_only)]
    lines = payment_lines(
        cat.conn,
        cid,
        account_id=info.id,
        account_type=info.account_type,
        subconto=line_subconto(cat, info, line),
        counterparty_id=line.counterparty_id,
        amount=line.amount,
        direction=line.direction,
        day=line.day,
        invoices=invoices,
        advance_account=None if to_deposit else advance,
    )
    return [replace(x, pays_vat=True) for x in lines] if to_deposit else lines


def line_subconto(cat: Catalog, info: AccountInfo, line: TypedLine) -> tuple[int | None, ...]:
    """The bank of a transfer, the analytics, the only contract; the counterparty fills
    its own position when the operation is saved."""
    bank = line.account[1] if line.account is not None else None
    values: list[int | None] = [None, None, None]
    if bank is not None:
        codes = cat.kind_codes
        at = next(i for i, k in enumerate(info.sc_kinds) if codes.get(k or 0) == "bank_account")
        values[at] = bank
        return tuple(values)
    analytics, contract = line_positions(cat, info)
    if analytics is not None:
        values[analytics] = line.analytics
    if contract is not None:
        values[contract] = only_contract(cat, info, line.counterparty_id)
    return tuple(values)
