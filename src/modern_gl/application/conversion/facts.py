"""What a conversion is, for the line of a statement that shows it (D307): the two sides —
which account gave how much of what, which got — the bank's rate and whether a fee went
with it. Read only: a statement's line names the exchange, not account 57."""

from __future__ import annotations

from collections.abc import Sequence
from dataclasses import dataclass
from fractions import Fraction

from modern_gl.application.conversion.calc import ConversionInput, ConversionSide, bank_rate
from modern_gl.infrastructure.db import Connection, Row


@dataclass(frozen=True)
class ExchangeSide:
    """One account's part of a conversion."""

    account_id: int
    subconto: tuple[int | None, ...]
    amount: int  # minor units of the side's currency
    currency: str  # "" — manat


@dataclass(frozen=True)
class ExchangeFact:
    """A conversion as its two accounts' statements show it."""

    source: ExchangeSide | None  # a draft may lack a side: its statement is not loaded
    target: ExchangeSide | None
    rate: Fraction | None  # the bank's, as it quotes it; None — a side is missing
    fees: int  # how many fees the bank took with it


def _side(r: Row, prefix: str) -> ExchangeSide | None:
    if r[f"{prefix}_account_id"] is None:
        return None
    return ExchangeSide(
        r[f"{prefix}_account_id"],
        (r[f"{prefix}_sc1"], r[f"{prefix}_sc2"], r[f"{prefix}_sc3"]),
        r[f"{prefix}_amount"] or 0,
        r[f"{prefix}_code"] or "",
    )


def exchange_facts(
    conn: Connection, company_id: int, document_ids: Sequence[int]
) -> dict[int, ExchangeFact]:
    """The conversions of the documents (the debit's or the later credit's), by document."""
    if not document_ids:
        return {}
    marks = ", ".join("?" * len(document_ids))
    rows = conn.execute(
        "SELECT c.*, cf.code AS from_code, ct.code AS to_code, "
        "(SELECT COUNT(*) FROM conversion_fees f WHERE f.company_id = c.company_id "
        " AND f.conversion_id = c.id) AS fees "
        "FROM currency_conversions c "
        "LEFT JOIN currencies cf ON cf.company_id = c.company_id AND cf.id = c.from_currency_id "
        "LEFT JOIN currencies ct ON ct.company_id = c.company_id AND ct.id = c.to_currency_id "
        f"WHERE c.company_id = ? AND (c.document_id IN ({marks}) "
        f"OR c.credit_document_id IN ({marks}))",
        (company_id, *document_ids, *document_ids),
    ).fetchall()
    found: dict[int, ExchangeFact] = {}
    for r in rows:
        source, target = _side(r, "from"), _side(r, "to")
        rate = bank_rate(
            ConversionInput(
                "",
                source
                and ConversionSide(source.account_id, source.amount, (), r["from_currency_id"]),
                target
                and ConversionSide(target.account_id, target.amount, (), r["to_currency_id"]),
            )
        )
        fact = ExchangeFact(source, target, rate, r["fees"])
        found[r["document_id"]] = fact
        if r["credit_document_id"] is not None:
            found[r["credit_document_id"]] = fact
    return found
