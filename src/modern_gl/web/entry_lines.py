"""The lines of the browser's form (D259) as the ledger's input: account and element ids,
the amount as typed; what is wrong is said at its line and cell (D262)."""

from __future__ import annotations

from typing import Any

from modern_gl.application.ledger import PostingInput
from modern_gl.domain.errors import ValidationError
from modern_gl.domain.money import to_minor
from modern_gl.i18n import tr

POSITIONS = 3


def postings_of(body: dict[str, Any]) -> list[PostingInput]:
    """The lines the form sent: account and element ids, the amount as text ("1200.50")."""
    lines = body.get("lines")
    if not isinstance(lines, list) or not lines:
        raise ValidationError(tr("нет проводок"))
    return [_posting(i, line) for i, line in enumerate(lines, start=1)]


def _posting(i: int, line: object) -> PostingInput:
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
    return PostingInput(
        debit,
        credit,
        _amount(i, line.get("amount")),
        _values(i, line.get("debit_subconto")),
        _values(i, line.get("credit_subconto")),
        str(line.get("memo") or ""),
    )


def _amount(i: int, typed: object) -> str:
    """The amount as typed ("1 200,50"), said wrong at its own cell."""
    text = str(typed or "").replace(" ", "").replace(",", ".")
    if not text:
        raise ValidationError(tr("строка {line}: не указана сумма", line=i), line=i, cell="amount")
    try:
        to_minor(text)
    except ValueError as e:
        raise ValidationError(
            tr("строка {line}: {error}", line=i, error=e), line=i, cell="amount"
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
