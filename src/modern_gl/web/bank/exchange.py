"""A conversion in a statement's line (D307): what the operator sees is the exchange —
«Обмен валюты», the company's other account, how much of what became how much, the bank's
rate — not account 57 the books pass it through (D284). A side whose statement is not
loaded yet is said to be waited for. Here only words; the facts —
`application.conversion.facts`."""

from __future__ import annotations

from collections.abc import Sequence
from decimal import Decimal
from fractions import Fraction
from typing import Any

from modern_gl.application.bank.places import BankPlace
from modern_gl.application.conversion.facts import ExchangeFact, ExchangeSide
from modern_gl.domain.money import format_minor
from modern_gl.i18n import tr

MANAT = "AZN"


def _money(side: ExchangeSide) -> str:
    return f"{format_minor(side.amount)} {side.currency or MANAT}"


def _rate(rate: Fraction) -> str:
    return str((Decimal(rate.numerator) / Decimal(rate.denominator)).quantize(Decimal("0.0001")))


def _is(side: ExchangeSide | None, place: BankPlace) -> bool:
    if side is None or side.account_id != place.account_id:
        return False
    return place.value_id is None or place.value_id in side.subconto


def line(
    fact: ExchangeFact | None, place: BankPlace, places: Sequence[BankPlace]
) -> dict[str, Any]:
    """What a conversion's line says instead of the books' words; {} — not a conversion."""
    if fact is None:
        return {}
    other = fact.target if _is(fact.source, place) else fact.source
    name = next((p.name for p in places if _is(other, p)), "")
    if fact.source is None or fact.target is None:
        mine = fact.source or fact.target
        text = tr("{money} — ждёт выписку второго счёта", money=_money(mine)) if mine else ""
    else:
        text = f"{_money(fact.source)} → {_money(fact.target)}"
        if fact.rate is not None:
            text += " · " + tr("курс {rate}", rate=_rate(fact.rate))
        if fact.fees:
            text += " · " + tr("с комиссией банка")
    said = {"kind": tr("Обмен валюты"), "account": text}
    return said | ({"counterparty": name} if name else {})
