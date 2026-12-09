"""Which e-qaimə each line of a document names (D38): the number typed on it, or — a line
left blank — the one number its companion lines of the same settlement name (the purchase
on Кт 60 «A» and its ƏDV Дт 241 / Кт 60 «A»): one number typed is enough. Two different
numbers there — none is taken. The rule of the program's form and the browser's."""

from __future__ import annotations

from collections.abc import Sequence
from typing import Protocol

from modern_gl.application.catalog import Catalog
from modern_gl.domain.accounts import SETTLEMENT_TYPES

Key = tuple[int, tuple[int | None, ...]]


class InvoiceSource(Protocol):
    """A line of a form: account ids, their elements by position, the number typed."""

    @property
    def debit(self) -> int | None: ...
    @property
    def credit(self) -> int | None: ...
    @property
    def debit_sc(self) -> Sequence[int | None]: ...
    @property
    def credit_sc(self) -> Sequence[int | None]: ...
    @property
    def invoice(self) -> str: ...


def settlement_keys(cat: Catalog, line: InvoiceSource) -> set[Key]:
    """The settlements a line is on: a settlement account (or one with the counterparty
    directory) with all its elements chosen — lines of one invoice meet on them, two
    suppliers in one document do not."""
    keys: set[Key] = set()
    for account_id, values in ((line.debit, line.debit_sc), (line.credit, line.credit_sc)):
        if account_id is None:
            continue
        account = cat.accounts[account_id]
        partner = any(cat.kind_codes.get(k or 0) == "counterparty" for k in account.sc_kinds)
        if account.account_type not in SETTLEMENT_TYPES and not partner:
            continue
        padded = (*values, None, None, None)[:3]
        if any(kind is not None and padded[i] is None for i, kind in enumerate(account.sc_kinds)):
            continue  # not all its elements yet: no settlement to meet on
        keys.add((account_id, tuple(padded)))
    return keys


def invoices_of(cat: Catalog, lines: Sequence[InvoiceSource]) -> list[str]:
    """The number each line names: its own, or its companions' one."""
    keys = [settlement_keys(cat, line) for line in lines]
    result = []
    for i, line in enumerate(lines):
        if line.invoice or not keys[i]:
            result.append(line.invoice)
            continue
        numbers = {
            other.invoice
            for j, other in enumerate(lines)
            if j != i and other.invoice and keys[i] & keys[j]
        }
        result.append(numbers.pop() if len(numbers) == 1 else "")
    return result
