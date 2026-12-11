"""What the portal's ƏDV operations are before they are loaded, by counterparty (D290) —
`application.bank.deposit_review` groups them and says what to check; here only JSON: one
row a decision, the kinds it may be given, the operations under it by their references."""

from __future__ import annotations

from collections.abc import Mapping, Sequence
from typing import Any

from modern_gl.application.bank.deposit_review import ReviewGroup
from modern_gl.application.bank.imported import ImportRow
from modern_gl.application.bank.operation_types import OperationType
from modern_gl.application.bank.operations import IN, KIND_NAMES, OUT, VAT_DEPOSIT_KINDS
from modern_gl.domain.money import format_minor
from modern_gl.i18n import tr
from modern_gl.web.bank.rows import kind_of, shown_name
from modern_gl.web.bank.types import OWN, options
from modern_gl.web.shared.money import plain


def kinds(own: Sequence[OperationType]) -> dict[str, list[dict[str, str]]]:
    """What a group may be: by the way its money goes; `any` — the marked go both ways."""
    both = [{"kind": k, "label": tr(KIND_NAMES[k])} for k in VAT_DEPOSIT_KINDS]
    both += [
        {"kind": f"{OWN}{t.id}", "label": f"{tr(KIND_NAMES[t.nature])} · {t.name}"} for t in own
    ]
    return {IN: options(IN, own), OUT: options(OUT, own), "any": both}


def groups_json(groups: Sequence[ReviewGroup], names: Mapping[int, str]) -> list[dict[str, Any]]:
    """The groups; `names` — the GL accounts' names."""
    return [_group(g, names) for g in groups]


def _group(g: ReviewGroup, names: Mapping[int, str]) -> dict[str, Any]:
    first = g.rows[0]
    accounts = [names.get(a or 0, "") for r in g.rows for a in r.accounts]
    said = {kind_of(r) for r in g.rows}
    natures = {r.kind for r in g.rows}
    return {
        "key": g.key,
        "name": shown_name(first.op),
        "fullName": first.op.name,
        "tin": first.op.tin,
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
