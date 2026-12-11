"""A bank's statement file in the bank module: what each line is, which bank account it
is of, what the books know already, and whether it can be posted unseen.

What a line is — by its other side: the company's own account (a transfer, or a
conversion when the currencies differ), the bank itself (its fee, salary to the cards),
the State Treasury (taxes; the ƏDV deposit account — the ƏDV of a supplier's e-qaimə),
anyone else — a supplier (money out) or a customer (money in).

Posted unseen is only what is sure: a fee, a transfer, a payment whose e-qaimə the
counterparty has unpaid and which it does not exceed. Anything else is a draft and says
why — no number, a number not found, more than owed, a sender the directory lacks (the
user agreed: "в любом случае нужен review"). The file adds no counterparty (`parties`)."""

from __future__ import annotations

import re
from collections.abc import Mapping, Sequence
from dataclasses import dataclass, replace
from typing import Protocol

from modern_gl.application.bank.accounts import CARD
from modern_gl.application.bank.deposit_import import invoices_in
from modern_gl.application.bank.files import BankFile, FileLine, card_key
from modern_gl.application.bank.operations import (
    CUSTOMER,
    FEE,
    IN,
    KIND_TYPES,
    OTHER,
    OUT,
    SALARY,
    SUPPLIER,
    TAX,
    TRANSFER,
    BankLine,
    BankOperation,
    net_first,
)
from modern_gl.application.bank.places import BankPlace, bank_places
from modern_gl.application.invoices import OpenInvoice, PartyNumbers, open_invoices
from modern_gl.application.invoices.free_money import free_money, lay_out
from modern_gl.domain.money import format_minor
from modern_gl.i18n import N_, fold, tr
from modern_gl.infrastructure.db import Connection

CONVERSION = "conversion"  # a line's kind: to or from the company's account in another currency
TREASURY = "CTRE"  # the State Treasury's code in an IBAN: the budget
# the ƏDV deposit accounts' account at the Treasury (the IBAN without its check digits)
VAT_DEPOSITS = "CTRE00000000000000014001"
# words of a purpose, folded (`i18n.fold`): the bank's fee, salary to the cards, a POS
FEE_WORDS = ("xidmet haqqi", "abune haqqi", "konvertasiya")
SALARY_WORDS = ("emek haqqi", "amak haqqi")
POS_WORDS = ("pos-terminal", "pos terminal")
# a purpose of money exchanged between the company's own accounts: «Currency exchange (SPOT)»
EXCHANGE_WORDS = ("currency exchange", "konvertasiya", "valyuta mubadilesi")
# why a payment whose purpose names no e-qaimə waits: only to be looked at (D293)
NO_NUMBER_OLD = N_("в назначении нет e-qaimə — разложено по старым")
NO_NUMBER_ADVANCE = N_("в назначении нет e-qaimə и долга нет — аванс?")


def asks_only(why: str) -> bool:
    """The line waits only for a person to look: «all right» posts it as it is laid out."""
    return why in (tr(NO_NUMBER_OLD), tr(NO_NUMBER_ADVANCE))


# «41211112026 IYUL DSMF»: the code, then the year — or the code alone, «4121211DSMF»
BUDGET_CODE = re.compile(r"^(\d{7})(?:\d{4})?(?!\d)")


@dataclass(frozen=True)
class FileOperation:
    """A line of a file and what it is: `kind` (SUPPLIER… or CONVERSION), the company's
    other account of a transfer or a conversion (`target`; None — not known), the ƏDV to
    a supplier's deposit (`pays_vat`), the e-qaimə its purpose names; `fees` — the bank's
    fee lines of a conversion, taken into it; `same_as` — the reference of the other
    bank's line of the same transfer, loaded with this one."""

    line: FileLine
    place: BankPlace
    kind: str
    target: BankPlace | None = None
    pays_vat: bool = False
    fees: tuple[FileLine, ...] = ()
    same_as: str = ""
    found: str = ""  # what the file said it is, when a person said another kind (D293)

    @property
    def day(self) -> str:
        return self.line.day

    @property
    def direction(self) -> str:
        return IN if self.line.amount > 0 else OUT

    @property
    def amount(self) -> int:
        return abs(self.line.amount)

    @property
    def net(self) -> int:
        return self.line.amount

    @property
    def tin(self) -> str:
        return self.line.tin

    @property
    def name(self) -> str:
        return self.line.name

    @property
    def memo(self) -> str:
        return self.line.memo

    @property
    def reference(self) -> str:
        return self.line.reference

    @property
    def invoices(self) -> tuple[tuple[str, int | None], ...]:
        return tuple((number, None) for number in invoices_in(self.line.memo))


class Payment(Protocol):
    """What a payment's check and its lines read of a statement's line."""

    @property
    def day(self) -> str: ...

    @property
    def direction(self) -> str: ...

    @property
    def amount(self) -> int: ...

    @property
    def kind(self) -> str: ...

    @property
    def pays_vat(self) -> bool: ...

    @property
    def invoices(self) -> tuple[tuple[str, int | None], ...]: ...


def iban_places(conn: Connection, company_id: int) -> dict[str, BankPlace]:
    """IBAN -> the company's bank account it is of (as its details say); a card with its
    last digits — by them too («*6273», `card_key`: a card's statement without an IBAN
    names its account so), unless two cards have the same."""
    places = {p.key: p for p in bank_places(conn, company_id)}
    found: dict[str, BankPlace] = {}
    cards: dict[str, list[BankPlace]] = {}
    for r in conn.execute(
        "SELECT account_id, value_id, iban, kind, card_digits FROM bank_account_details "
        "WHERE company_id = ? AND (iban <> '' OR card_digits <> '') ORDER BY id",
        (company_id,),
    ):
        place = places.get((r["account_id"], r["value_id"]))
        if place is None:
            continue
        if r["iban"]:
            found[r["iban"]] = place
        if r["kind"] == CARD and r["card_digits"]:
            cards.setdefault(card_key(r["card_digits"]), []).append(place)
    return {**found, **{key: same[0] for key, same in cards.items() if len(same) == 1}}


def account_choices(conn: Connection, company_id: int, currency: str) -> list[BankPlace]:
    """The bank accounts a file in `currency` can be loaded into: of that currency (a
    manat account has none of its own), not the ƏDV deposit account."""
    base = conn.execute("SELECT base_currency FROM companies WHERE id = ?", (company_id,))
    manat = base.fetchone()["base_currency"]
    return [
        p
        for p in bank_places(conn, company_id)
        if p.account_type != "vat_deposit" and (p.currency or manat) == currency
    ]


def file_operations(
    files: Sequence[BankFile],
    places: Mapping[str, BankPlace],
    own_tin: str,
    others: Mapping[str, BankPlace] | None = None,
) -> list[FileOperation]:
    """The lines of the files that have a bank account (`places`: IBAN -> account), each
    with what it is, in the order of the files; a conversion's fee lines go into it.
    `others` — the company's accounts known by their IBAN beside the files': the other
    side of a transfer or a conversion is found whichever file is loaded. Files of one
    account that overlap give a line once: its reference on the account is the line."""
    found: list[FileOperation] = []
    own = {**(others or {}), **places}
    seen: set[tuple[str, tuple[int, int | None]]] = set()
    for file in files:
        place = places.get(file.iban)
        if place is None:
            continue
        ops = []
        for line in file.lines:
            if (line.reference, place.key) not in seen:
                seen.add((line.reference, place.key))
                ops.append(_operation(line, file, place, own, own_tin))
        groups = {op.line.group for op in ops if op.kind == CONVERSION}
        fees = [op for op in ops if op.kind == FEE and op.line.group in groups]
        for op in ops:
            if op in fees:
                continue
            if op.kind == CONVERSION:
                taken = tuple(f.line for f in fees if f.line.group == op.line.group)
                found.append(FileOperation(op.line, op.place, op.kind, op.target, fees=taken))
            else:
                found.append(op)
    return _one_transfer_two_banks(_named_by_the_other_line(found))


def names_no_account(op: FileOperation) -> bool:
    """The line is money between the company's accounts, or may be, and its form does not
    say which account is on the other side (a card account's statement)."""
    return op.target is None and not op.line.iban and op.kind != FEE


def _named_by_the_other_line(ops: Sequence[FileOperation]) -> list[FileOperation]:
    """A line whose form names no account on the other side is the other account's line of
    the same reference when that one names this account: the same transfer or conversion,
    in whichever order the files come."""
    naming = {(op.reference, op.target.key): op for op in ops if op.target is not None}
    found = []
    for op in ops:
        other = naming.get((op.reference, op.place.key)) if names_no_account(op) else None
        if other is not None and other.place != op.place and other.direction != op.direction:
            found.append(replace(op, kind=other.kind, target=other.place))
        else:
            found.append(op)
    return found


def _operation(
    line: FileLine,
    file: BankFile,
    place: BankPlace,
    places: Mapping[str, BankPlace],
    own_tin: str,
) -> FileOperation:
    words = fold(line.memo)
    out = line.amount < 0
    # money exchanged with an account no file or detail names is the company's own too:
    # a transfer waiting for its account, made a conversion when that account's file comes
    exchanged = bool(line.iban) and not line.tin and any(w in words for w in EXCHANGE_WORDS)
    if line.iban in places or (own_tin and line.tin == own_tin) or exchanged:
        target = places.get(line.iban)
        if target is not None and target.currency_id != place.currency_id:
            return FileOperation(line, place, CONVERSION, target)
        return FileOperation(line, place, TRANSFER, target)
    if line.fee and out:
        return FileOperation(line, place, FEE)
    if file.bank_tin and line.tin == file.bank_tin:
        if out and any(w in words for w in FEE_WORDS):
            return FileOperation(line, place, FEE)
        if out and any(w in words for w in SALARY_WORDS):
            return FileOperation(line, place, SALARY)
        return FileOperation(line, place, OTHER)  # paid through the bank, money from it
    if line.iban[4:] == VAT_DEPOSITS:
        return FileOperation(line, place, SUPPLIER if out else CUSTOMER, pays_vat=True)
    if line.iban[4:8] == TREASURY:
        return FileOperation(line, place, TAX)
    if any(w in words for w in POS_WORDS):
        return FileOperation(line, place, OTHER)  # cards paid: the shop's takings
    return FileOperation(line, place, SUPPLIER if out else CUSTOMER)


def _one_transfer_two_banks(ops: Sequence[FileOperation]) -> list[FileOperation]:
    """A transfer between the company's accounts in two banks is a line in each bank's
    file, each under its bank's own number: the lines of a day and an amount that go
    towards one another — each names the other's account, or one names none — are one
    transfer. Each gets the other's reference (`same_as`): the first is loaded, the
    second is in the books by it. The lines of a number two accounts share are a pair
    already."""
    found = list(ops)
    places: dict[str, set[tuple[int, int | None]]] = {}
    for op in found:
        places.setdefault(op.reference, set()).add(op.place.key)
    free = [
        n for n, op in enumerate(found) if op.kind == TRANSFER and len(places[op.reference]) == 1
    ]
    for n in free:
        other = next((m for m in free if m > n and _towards(found[n], found[m])), None)
        if other is None or found[n].same_as:
            continue
        a, b = found[n], found[other]
        found[n] = replace(a, target=b.place, same_as=b.reference)
        found[other] = replace(b, target=a.place, same_as=a.reference)
    return found


def _towards(a: FileOperation, b: FileOperation) -> bool:
    """Two lines of two accounts that may be one transfer: the day, the amount, one out
    and one in; each names the other's account or no account, not both none."""
    if (a.day, a.amount) != (b.day, b.amount) or a.direction == b.direction:
        return False
    if a.place == b.place or b.same_as or (a.target is None and b.target is None):
        return False
    return all(
        x.target == y.place or (x.target is None and not x.line.iban) for x, y in ((a, b), (b, a))
    )


# a line of a bank's file in the books: (its reference, the GL account, the bank account)
BookKey = tuple[str, int, int | None]


def book_key(op: FileOperation) -> BookKey:
    return (op.reference, op.place.account_id, op.place.value_id)


def lines_in_books(conn: Connection, company_id: int) -> set[BookKey]:
    """The lines of statements the books have, each on its own bank account: a bank
    operation of the account, the account a transfer goes to (one operation is a line in
    both accounts' files), a side of a conversion. The bank gives both sides of a
    transfer one reference — a reference alone does not say the account's line is there."""
    return {
        (r[0], r[1], r[2])
        for r in conn.execute(
            "SELECT reference, account_id, sc1 FROM bank_operations "
            "WHERE company_id = :c AND reference <> '' AND account_id IS NOT NULL "
            "UNION SELECT o.reference, l.account_id, l.sc1 FROM bank_operations o "
            "JOIN bank_operation_lines l "
            "ON l.company_id = o.company_id AND l.operation_id = o.id "
            "WHERE o.company_id = :c AND o.reference <> '' AND l.account_id IS NOT NULL "
            "UNION SELECT from_reference, from_account_id, from_sc1 FROM currency_conversions "
            "WHERE company_id = :c AND from_reference <> '' AND from_account_id IS NOT NULL "
            "UNION SELECT to_reference, to_account_id, to_sc1 FROM currency_conversions "
            "WHERE company_id = :c AND to_reference <> '' AND to_account_id IS NOT NULL "
            # a line deleted as a duplicate is known too; one deleted otherwise is not — the
            # file loaded again brings it anew (a year loaded wrong, deleted, loaded again)
            "UNION SELECT reference, account_id, value_id FROM bank_operation_removals "
            "WHERE company_id = :c AND reference <> '' AND is_duplicate = 1",
            {"c": company_id},
        )
    }


def payment_check(
    conn: Connection,
    company_id: int,
    op: Payment,
    counterparty: int | None,
    waits: str = "",
    known: PartyNumbers | None = None,
) -> tuple[tuple[tuple[str, int | None], ...], str]:
    """The e-qaimə a supplier's (customer's) payment pays, with what each still owes —
    for `payment_lines` — and why it is not posted unseen ("" — it is): the numbers the
    purpose names, all unpaid and not exceeded; no number — the unpaid ones, oldest first,
    as a suggestion. The ƏDV to a deposit is checked against the ƏDV still owed. `waits` —
    why it waits whatever it pays (its sender is not in the directory); `known` — the
    numbers of the counterparties, read once for a whole statement."""
    why = waits
    unpaid = (
        open_invoices(conn, company_id, counterparty, op.direction == OUT, op.day, numbers_of=known)
        if counterparty is not None
        else []
    )
    owed = {i.invoice: (i.vat if op.pays_vat else i.amount) for i in unpaid}
    named = [number for number, _ in op.invoices]
    if named:
        missing = [n for n in named if n not in owed]
        if missing:
            return tuple((n, None) for n in named), why or tr(
                "e-qaimə {n} нет среди неоплаченных у контрагента", n=missing[0]
            )
        invoices = tuple((n, owed[n]) for n in named)
        total = sum(owed[n] for n in named)
        if op.amount > total:
            return invoices, why or tr(
                "сумма больше долга по e-qaimə на {diff}", diff=format_minor(op.amount - total)
            )
        return _without_vat_first(op, invoices, unpaid), why
    # no number: what the money paid without one left unpaid — a number named is a fact
    # and reads the books, a suggestion must not pay again what is paid
    free = (
        free_money(conn, company_id, counterparty, op.direction == OUT, op.day)
        if counterparty is not None
        else (0, 0)
    )
    left = lay_out(unpaid, *free)
    owed = {i.invoice: (i.vat if op.pays_vat else i.amount) for i in left}
    suggested = tuple((n, still) for n, still in owed.items() if still > 0)
    if suggested:
        suggested = _without_vat_first(op, suggested, left)
        return suggested, why or tr(NO_NUMBER_OLD)
    return (), why or tr(NO_NUMBER_ADVANCE)


def _without_vat_first(
    op: Payment, invoices: tuple[tuple[str, int | None], ...], unpaid: Sequence[OpenInvoice]
) -> tuple[tuple[str, int | None], ...]:
    """What each e-qaimə takes of a payment that does not pay them all in full: its
    amount without the ƏDV first (`net_first`) — the ƏDV comes through the deposit
    account. A payment of the ƏDV itself, or one in full, is left as it is."""
    owed = [still or 0 for _, still in invoices]
    if op.pays_vat or op.amount >= sum(owed):
        return invoices
    vat = {i.invoice: i.vat for i in unpaid}
    parts = net_first(
        op.amount, [(still, vat.get(n, 0)) for (n, _), still in zip(invoices, owed, strict=False)]
    )
    return tuple((n, part) for (n, _), part in zip(invoices, parts, strict=True))


def budget_code(memo: str) -> str:
    """The budget classification code a tax payment begins with ("" — none)."""
    found = BUDGET_CODE.match(memo)
    return found.group(1) if found else ""


def tax_lines_before(conn: Connection, company_id: int, code: str) -> list[BankLine]:
    """What a tax with this budget code was paid to last time from the bank: the account
    and subconto of the latest posted tax operation whose purpose begins with the code (a
    draft's account is only a guess)."""
    if not code:
        return []
    row = conn.execute(
        "SELECT l.account_id, l.sc1, l.sc2, l.sc3 FROM bank_operations o "
        "JOIN documents d ON d.id = o.document_id AND d.status = 'posted' "
        "JOIN bank_operation_lines l ON l.operation_id = o.id AND l.account_id IS NOT NULL "
        "WHERE o.company_id = ? AND o.kind = ? AND o.direction = ? AND d.memo LIKE ? "
        "ORDER BY d.doc_date DESC, d.number DESC, l.line_no LIMIT 1",
        (company_id, TAX, OUT, f"{code}%"),
    ).fetchone()
    if row is None:
        return []
    return [BankLine(row["account_id"], 0, (row["sc1"], row["sc2"], row["sc3"]))]


def tax_lines_as_before(
    conn: Connection, company_id: int, op: BankOperation
) -> tuple[BankLine, ...] | None:
    """A tax draft whose account nobody chose — none, or the first tax account older
    imports guessed: its line as the last posted tax with its budget code (drafts loaded
    together learn from the first one posted). None — the draft stays as it is."""
    if op.status != "draft" or op.kind != TAX or op.direction != OUT or len(op.lines) != 1:
        return None
    guess = conn.execute(
        "SELECT id FROM accounts WHERE company_id = ? AND account_type = ? "
        "AND is_group = 0 AND active = 1 ORDER BY code IS NULL, code LIMIT 1",
        (company_id, KIND_TYPES[TAX]),
    ).fetchone()
    line = op.lines[0]
    if line.account_id is not None and (guess is None or line.account_id != guess["id"]):
        return None
    before = tax_lines_before(conn, company_id, budget_code(op.memo))
    if not before or before[0].account_id == line.account_id:
        return None
    return (replace(line, account_id=before[0].account_id, subconto=before[0].subconto),)
