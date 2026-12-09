"""The lines of the browser's form (D259) as the ledger's input: account and element ids,
the amount as typed; what is wrong is said at its line and cell (D262). A currency line
sends the amount in the currency: the manat amount, not typed, is counted here — at the
rate typed or the document day's (`amount_at_rate`); the form shows what was counted."""

from __future__ import annotations

from fractions import Fraction
from typing import Any

from modern_gl.application.catalog import Catalog
from modern_gl.application.currencies import amount_at_rate
from modern_gl.application.ledger import PostingInput
from modern_gl.domain.currency import format_unit_rate
from modern_gl.domain.errors import ValidationError
from modern_gl.domain.money import format_minor, to_minor
from modern_gl.domain.quantity import to_quantity
from modern_gl.i18n import tr
from modern_gl.infrastructure.db import Connection
from modern_gl.web.document import invoices
from modern_gl.web.shared.cells import POSITIONS


def _lines(body: dict[str, Any]) -> list[Any]:
    lines = body.get("lines")
    if not isinstance(lines, list) or not lines:
        raise ValidationError(tr("нет проводок"))
    return lines


def postings_of(
    conn: Connection, company_id: int, day: str, body: dict[str, Any]
) -> list[PostingInput]:
    """The lines the form sent: account and element ids, the amount as text ("1200.50");
    a currency line — its currency, the amount in it, the rate typed or none."""
    lines = _lines(body)
    named = invoices.numbers(Catalog(conn, company_id), lines)[0]
    return [
        _posting(conn, company_id, day, i, line, named[i - 1])
        for i, line in enumerate(lines, start=1)
    ]


def counted(conn: Connection, company_id: int, day: str, body: dict[str, Any]) -> list[Any]:
    """What the server counted for each line of a currency (the form shows it in grey): the
    manat amount when none was typed, and the rate; None — a line in manat, or one not
    counted (what is wrong the check says)."""
    try:
        named, inherited = invoices.numbers(Catalog(conn, company_id), _lines(body))
    except ValidationError:
        named, inherited = [], []
    result: list[Any] = []
    for i, line in enumerate(_lines(body), start=1):
        try:
            found = _counted(conn, company_id, day, i, line)
        except ValidationError:
            found = None
        if i <= len(inherited) and inherited[i - 1]:  # the companions' number, in grey
            found = {"amount": None, "rate": None, **(found or {}), "invoice": named[i - 1]}
        result.append(found)
    return result


def _counted(
    conn: Connection, company_id: int, day: str, i: int, line: object
) -> dict[str, Any] | None:
    if not isinstance(line, dict) or line.get("currency") is None:
        return None
    amount, rate = _at_rate(conn, company_id, day, i, line)
    typed = bool(_text(line.get("amount")))
    return {
        "amount": None if typed else format_minor(amount).replace(" ", ""),
        "rate": format_unit_rate(rate),
    }


def _posting(
    conn: Connection, company_id: int, day: str, i: int, line: object, invoice: str = ""
) -> PostingInput:
    if not isinstance(line, dict):
        raise ValidationError(tr("строка {line}: неверные данные", line=i))
    debit, credit = line.get("debit"), line.get("credit")
    if type(debit) is not int:
        raise ValidationError(
            tr("строка {line}: не указан счёт дебета", line=i), line=i, cell="debit"
        )
    if type(credit) is not int:
        raise ValidationError(
            tr("строка {line}: не указан счёт кредита", line=i), line=i, cell="credit"
        )
    currency, currency_amount = None, None
    if line.get("currency") is None or _text(line.get("amount")):
        amount = _amount(i, line.get("amount"))
    else:
        amount = format_minor(_at_rate(conn, company_id, day, i, line)[0]).replace(" ", "")
    if line.get("currency") is not None:
        currency = _currency(i, line)
        currency_amount = _currency_amount(i, line)
    return PostingInput(
        debit,
        credit,
        amount,
        _values(i, line.get("debit_subconto")),
        _values(i, line.get("credit_subconto")),
        str(line.get("memo") or ""),
        currency,
        currency_amount,
        invoice,
        quantity=_quantity(i, line.get("quantity")),
    )


def _text(typed: object) -> str:
    return str(typed or "").replace(" ", "").replace(",", ".")


def _amount(i: int, typed: object) -> str:
    """The amount as typed ("1 200,50"), said wrong at its own cell."""
    text = _text(typed)
    if not text:
        raise ValidationError(tr("строка {line}: не указана сумма", line=i), line=i, cell="amount")
    try:
        to_minor(text)
    except ValueError as e:
        raise ValidationError(
            tr("строка {line}: {error}", line=i, error=e), line=i, cell="amount"
        ) from e
    return text


def _currency(i: int, line: dict[str, Any]) -> int:
    currency = line.get("currency")
    if type(currency) is not int:
        raise ValidationError(tr("строка {line}: неверные данные", line=i))
    return currency


def _currency_amount(i: int, line: dict[str, Any]) -> str:
    text = _text(line.get("currency_amount"))
    if not text:
        raise ValidationError(
            tr("строка {line}: укажите сумму в валюте", line=i), line=i, cell="currency_amount"
        )
    try:
        to_minor(text)
    except ValueError as e:
        raise ValidationError(
            tr("строка {line}: {error}", line=i, error=e), line=i, cell="currency_amount"
        ) from e
    return text


def _at_rate(
    conn: Connection, company_id: int, day: str, i: int, line: dict[str, Any]
) -> tuple[int, Fraction]:
    """The manat amount of the currency amount and the rate; wrong — said at the rate."""
    currency = _currency(i, line)
    currency_minor = to_minor(_currency_amount(i, line))
    try:
        return amount_at_rate(
            conn, company_id, currency, day, currency_minor, str(line.get("rate") or "")
        )
    except ValueError as e:
        raise ValidationError(
            tr("строка {line}: {error}", line=i, error=e), line=i, cell="rate"
        ) from e


def _quantity(i: int, typed: object) -> str | None:
    """How many (a counted account): as typed, said wrong at its cell; None — not said."""
    text = _text(typed)
    if not text:
        return None
    try:
        to_quantity(text)
    except ValueError as e:
        raise ValidationError(
            tr("строка {line}: {error}", line=i, error=e), line=i, cell="quantity"
        ) from e
    return text


def _values(i: int, values: object) -> list[int | None]:
    if values is None:
        return []
    if not isinstance(values, list) or len(values) > POSITIONS:
        raise ValidationError(tr("строка {line}: неверные данные", line=i))
    if any(v is not None and type(v) is not int for v in values):
        raise ValidationError(tr("строка {line}: неверные данные", line=i))
    return list(values)
