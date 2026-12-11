"""What operations from outside — the portal's ƏDV deposit, a bank's file — are before they
are loaded, by counterparty (D290, D293) — `application.bank.import_review` groups them and
says what to check; here only JSON: one row a decision, the kinds it may be given, the
operations under it by their references; and what the page sent back of them."""

from __future__ import annotations

from collections.abc import Callable, Mapping, Sequence
from typing import Any

from modern_gl.application.bank.file_review import FILE_KINDS, file_kinds
from modern_gl.application.bank.import_review import ReviewGroup
from modern_gl.application.bank.imported import ImportedOperation, ImportRow
from modern_gl.application.bank.operation_types import OperationType
from modern_gl.application.bank.operations import (
    CASH_KINDS,
    IN,
    KIND_NAMES,
    OUT,
    VAT_DEPOSIT_KINDS,
)
from modern_gl.application.bank.places import BankPlace
from modern_gl.domain.money import format_minor
from modern_gl.i18n import tr
from modern_gl.web.bank import types
from modern_gl.web.bank.rows import kind_of, shown_name
from modern_gl.web.bank.types import OWN, Words, options
from modern_gl.web.shared.money import plain


def kinds(
    own: Sequence[OperationType],
    of: Words | None = None,
    natures: Sequence[str] = VAT_DEPOSIT_KINDS,
) -> dict[str, list[dict[str, str]]]:
    """What a group may be: by the way its money goes; `any` — the marked go both ways.
    `of`, `natures` — the kinds of the account loaded (the ƏDV deposit's by default)."""
    mine = [t for t in own if t.nature in natures]
    both = [{"kind": k, "label": tr(KIND_NAMES[k])} for k in natures]
    both += [
        {"kind": f"{OWN}{t.id}", "label": f"{tr(KIND_NAMES[t.nature])} · {t.name}"} for t in mine
    ]
    words = (of,) if of else ()
    return {IN: options(IN, mine, *words), OUT: options(OUT, mine, *words), "any": both}


def statement_kinds(
    own: Sequence[OperationType], place: BankPlace
) -> dict[str, list[dict[str, str]]]:
    """What a line of the account's statement may be — the same kinds, in the same words,
    as when it was loaded: the ƏDV deposit's, a bank statement's; a cash desk has no fee
    of the bank."""
    if place.account_type == "vat_deposit":
        return kinds(own)
    if not place.is_cash:
        return kinds(own, file_kinds, FILE_KINDS)
    natures = tuple(k for k in FILE_KINDS if k in CASH_KINDS)
    return kinds(own, lambda way: [k for k in file_kinds(way) if k[0] in natures], natures)


# a decision's own words: (its title when it is no counterparty's, what follows the name —
# the currency of a currency account, a person cannot give it another kind)
Titled = Callable[[ImportedOperation], tuple[str, str, bool]]


# (VÖEN, name) → the folder of the directory the counterparty is in (D297)
Folder = Callable[[str, str], str]


def groups_json(
    groups: Sequence[ReviewGroup],
    names: Mapping[int, str],
    titled: Titled | None = None,
    folder: Folder | None = None,
) -> list[dict[str, Any]]:
    """The groups; `names` — the GL accounts' names; `titled` — what a group that is not
    a counterparty's is called (a bank file's fees, transfers…); `folder` — the folder
    of a counterparty."""
    return [_group(g, names, titled, folder) for g in groups]


def _group(
    g: ReviewGroup, names: Mapping[int, str], titled: Titled | None, folder: Folder | None
) -> dict[str, Any]:
    first = g.rows[0]
    accounts = [names.get(a or 0, "") for r in g.rows for a in r.accounts]
    said = {kind_of(r) for r in g.rows}
    natures = {r.kind for r in g.rows}
    title, after, fixed = titled(first.op) if titled else ("", "", False)
    return {
        "key": g.key,
        "name": (title or shown_name(first.op)) + after,
        "fullName": "" if title else first.op.name,
        "tin": "" if title else first.op.tin,
        "folder": folder(first.op.tin, first.op.name) if folder and not title else "",
        "fixed": fixed,
        "direction": g.direction,
        "in": plain(g.amount) if g.direction == IN else "",
        "out": "" if g.direction == IN else plain(g.amount),
        "kind": said.pop() if len(said) == 1 else None,
        "nature": natures.pop() if len(natures) == 1 else None,
        "account": ", ".join(dict.fromkeys(a for a in accounts if a)),
        "without": g.without_invoice,
        "doubt": g.doubt,
        "operations": [r.op.reference for r in g.rows],
    }


def totals(rows: Sequence[ImportRow], groups: Sequence[ReviewGroup], known: int) -> str:
    """The new operations in one line over the groups."""
    came = sum(g.amount for g in groups if g.direction == IN)
    went = sum(g.amount for g in groups if g.direction == OUT)
    text = tr(
        "Операций {n}  ·  приход {came} ₼  ·  расход {went} ₼",
        n=sum(len(g.rows) for g in groups),
        came=format_minor(came),
        went=format_minor(went),
    )
    linked = len(rows) - known - sum(len(g.rows) for g in groups)
    if linked:
        text += "  ·  " + tr("введены вручную, будут связаны: {n}", n=linked)
    if known:
        text += "  ·  " + tr("уже есть в программе: {n}", n=known)
    return text


def said_confirmed(data: Mapping[str, Any]) -> list[str]:
    """The doubts the person answered on the page (the groups' keys, D290)."""
    said = data.get("confirmed") or []
    return [str(key) for key in said] if isinstance(said, list) else []


def said_accounts(data: Mapping[str, Any]) -> dict[str, int]:
    """The accounts the user chose on the page: the group's key → the GL account."""
    chosen = data.get("accounts") or {}
    if not isinstance(chosen, dict):
        raise ValueError(tr("Неверный выбор счетов"))
    try:
        return {str(party): int(account) for party, account in chosen.items()}
    except (TypeError, ValueError) as e:
        raise ValueError(tr("Неверный выбор счетов")) from e


def said_kinds(data: Mapping[str, Any]) -> dict[str, str | int]:
    """What the user said a group's operations are: its key → the kind (the core refuses
    one the account has not)."""
    said = data.get("kinds") or {}
    if not isinstance(said, dict):
        raise ValueError(tr("Неверный тип операции"))
    return {str(party): types.said(kind) for party, kind in said.items()}
