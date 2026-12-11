"""What a person checks before operations from outside — the tax portal, a bank's file — go
into the books (D290): not five hundred lines but the counterparties — each one's money
one way is one decision, the kind and the account — and of them only the few the program is
not sure of. What the books
already have — this counterparty, this way, this kind — is a decision made before: it
passes by itself."""

from __future__ import annotations

from collections.abc import Callable, Iterable, Mapping, Sequence
from dataclasses import dataclass

from modern_gl.application.bank.import_commands import party_key, way_key
from modern_gl.application.bank.imported import DRAFT, POSTED, ImportedOperation, ImportRow
from modern_gl.application.bank.operations import CUSTOMER, IN, OUT, SUPPLIER, TRANSFER
from modern_gl.i18n import fold, tr
from modern_gl.infrastructure.db import Connection

PAYMENT = {IN: CUSTOMER, OUT: SUPPLIER}  # what money one way is, when not a refund
OTHER = {IN: OUT, OUT: IN}
Key = Callable[[ImportedOperation], str]


@dataclass(frozen=True)
class Grouping:
    """How a load is put into decisions: `key` — the decision an operation is of (it ends
    with «|» and the way of the money); `party` — whose money it is, as the books know it
    ("" — nobody's: a fee, a tax, a transfer — nothing is asked of a counterparty)."""

    key: Key = way_key
    party: Key = party_key


BY_PARTY = Grouping()


@dataclass(frozen=True)
class Doubts:
    """The questions of an account, in its own words (the ƏDV deposit's — `deposit_doubts`):
    `both_roles` — a firm that both pays the company and is paid by it, by the way asked;
    `unusual` — money going against its kind (a refund, or the kind is wrong), by
    (kind, way)."""

    both_roles: Mapping[str, str]
    unusual: Mapping[tuple[str, str], str]


@dataclass(frozen=True)
class Known:
    """What the books knew before the load."""

    ways: frozenset[tuple[str, str, str]]  # (the party, the way, the kind) posted before
    parties: frozenset[str]
    started: bool  # the account was loaded before: a new counterparty is news


@dataclass(frozen=True)
class ReviewGroup:
    """A counterparty's new operations going one way: one decision."""

    key: str  # `way_key`
    direction: str
    rows: tuple[ImportRow, ...]
    doubt: str  # why a person should look; "" — nothing to look at

    @property
    def amount(self) -> int:
        return sum(r.op.amount for r in self.rows)

    @property
    def without_invoice(self) -> int:
        """Operations with a supplier or a customer that name no e-qaimə: advances."""
        return sum(
            1
            for r in self.rows
            if r.kind in (SUPPLIER, CUSTOMER) and not any(line[1] for line in r.lines)
        )


def known_before(conn: Connection, company_id: int, started: bool) -> Known:
    """`started` — the account was loaded from outside before."""
    ways: set[tuple[str, str, str]] = set()
    for r in conn.execute(
        "SELECT DISTINCT o.direction, o.kind, o.tax_code, v.tax_id, v.name "
        "FROM bank_operations o "
        "JOIN documents d ON d.company_id = o.company_id AND d.id = o.document_id "
        "LEFT JOIN subconto_values v ON v.company_id = o.company_id AND v.id = o.counterparty_id "
        "WHERE o.company_id = ? AND d.status = 'posted'",
        (company_id,),
    ):
        tax = f"tax:{r['tax_code']}" if r["tax_code"] else ""
        party = tax or r["tax_id"] or fold(r["name"] or "")
        if party:
            ways.add((party, r["direction"], r["kind"]))
    return Known(frozenset(ways), frozenset(w[0] for w in ways), started)


def review(
    rows: Sequence[ImportRow], known: Known, doubts: Doubts, by: Grouping = BY_PARTY
) -> list[ReviewGroup]:
    """The new operations by counterparty and way: the doubtful first, then by amount."""
    ways: dict[str, list[ImportRow]] = {}
    for row in rows:
        if row.state in (POSTED, DRAFT):
            ways.setdefault(by.key(row.op), []).append(row)
    asked = _both_roles(ways, known, by.party)
    groups = [
        ReviewGroup(
            key,
            mine[0].op.direction,
            tuple(mine),
            _doubt(mine, known, doubts, key in asked, by.party(mine[0].op)),
        )
        for key, mine in ways.items()
    ]
    return sorted(groups, key=lambda g: (not g.doubt, -g.amount))


def _both_roles(ways: dict[str, list[ImportRow]], known: Known, party_of: Key) -> set[str]:
    """The ways to ask of a firm in both roles — a customer's payment in, a supplier's
    out: the way the books have not seen while they have the other; both new — the one
    of less money (the likelier refund)."""

    def new_payment(key: str) -> bool:
        rows = ways.get(key, [])
        way = rows[0].op.direction if rows else ""
        return (
            bool(rows)
            and all(r.kind == PAYMENT.get(way) for r in rows)
            and bool(party_of(rows[0].op))
            and (party_of(rows[0].op), way, PAYMENT[way]) not in known.ways
        )

    asked: set[str] = set()
    for key, rows in ways.items():
        if not new_payment(key):
            continue
        party, way = party_of(rows[0].op), rows[0].op.direction
        other = f"{key.rpartition('|')[0]}|{OTHER[way]}"
        if (party, OTHER[way], PAYMENT[OTHER[way]]) in known.ways:
            asked.add(key)
        elif new_payment(other):
            mine, theirs = (sum(r.op.amount for r in ways[k]) for k in (key, other))
            if mine < theirs or (mine == theirs and way == IN):
                asked.add(key)
    return asked


def sure(groups: Iterable[ReviewGroup], confirmed: Iterable[str]) -> list[ImportRow]:
    """The operations a person need not check again: no doubt of them, or the doubt was
    answered (`confirmed` — the groups' keys)."""
    answered = set(confirmed)
    return [r for g in groups if not g.doubt or g.key in answered for r in g.rows]


def waiting(groups: Iterable[ReviewGroup], confirmed: Iterable[str]) -> dict[str, str]:
    """What a person looked at and did not answer (D292): the group's key → its doubt.
    Such operations are not posted on a guess — they wait as drafts, each saying why."""
    answered = set(confirmed)
    return {
        g.key: g.doubt
        for g in groups
        if g.doubt and g.key not in answered and any(r.state == POSTED for r in g.rows)
    }


def _doubt(
    rows: Sequence[ImportRow], known: Known, doubts: Doubts, both_roles: bool, party: str
) -> str:
    waiting = [r for r in rows if r.state == DRAFT]
    if waiting:
        why = "; ".join(dict.fromkeys(r.reason for r in waiting if r.reason))
        return tr("Станет черновиком: {why}", why=why) if why else ""
    noted = list(dict.fromkeys(r.reason for r in rows if r.reason))
    if noted:  # posted, yet not where it belongs (the unidentified, D184)
        text = "; ".join(noted)
        return text[:1].upper() + text[1:]
    way = rows[0].op.direction
    kinds = list(dict.fromkeys(r.kind for r in rows if r.kind))
    if len(kinds) > 1:
        return tr("У операций разные виды — выберите один или раскройте и проверьте")
    if not party or not kinds or (party, way, kinds[0]) in known.ways:
        return ""
    if both_roles:
        return tr(doubts.both_roles[way])
    if (kinds[0], way) in doubts.unusual:
        return tr(doubts.unusual[kinds[0], way])
    if known.started and party not in known.parties and kinds[0] != TRANSFER:
        return tr("Новый контрагент — проверьте вид")
    return ""
