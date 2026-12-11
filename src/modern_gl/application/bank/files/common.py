"""What the banks' forms share: a day «05.08.2026», the row of the table's headers, the
labels over the table and their values, the bank's code in an IBAN, where an error is."""

from __future__ import annotations

import re
from collections.abc import Mapping, Sequence

from modern_gl.application.bank.files import BankFileError
from modern_gl.i18n import tr

DATE = re.compile(r"(\d{1,2})[./-](\d{1,2})[./-](\d{4})")
TIN = re.compile(r"\d{10}")


def iso(day: Sequence[str]) -> str:
    """(day, month, year) of `DATE` -> ISO."""
    d, m, y = day
    return f"{y}-{int(m):02d}-{int(d):02d}"


def names_bank(head: Sequence[str], code: str) -> bool:
    """A cell of the header is an IBAN of the bank's `code`: AZ85AIIB4004… — «AIIB»."""
    return any(c.replace(" ", "")[4:8] == code for c in head if c.startswith("AZ"))


def header_row(
    rows: Sequence[Sequence[str]],
    file_name: str,
    headers: Mapping[str, str],
    others: Mapping[str, str] | None = None,
) -> tuple[int, dict[str, int]]:
    """The row after the table's headers and the column of each header: the first row
    with every one of `headers`; `others` — the ones a table may have."""
    known = {**headers, **(others or {})}
    for n, row in enumerate(rows):
        columns = {known[c.strip()]: i for i, c in enumerate(row) if c.strip() in known}
        if all(key in columns for key in headers.values()):
            return n + 1, columns
    raise BankFileError(tr("{file}: не найдена строка заголовков таблицы", file=file_name))


def label_values(
    rows: Sequence[Sequence[str]],
    labels: Mapping[str, str],
    *,
    prefix: bool = False,
    first_cell: bool = False,
    skip_empty: bool = False,
) -> dict[str, str]:
    """The header's values: a label is followed by its value in the next cell; the first
    one found of each. `prefix` — the cell begins with the label; `first_cell` — a label
    is only the row's first cell; `skip_empty` — the value is the next cell that is not
    empty (a merged label takes several cells)."""
    found: dict[str, str] = {}
    for row in rows:
        cells = row[:1] if first_cell else row[:-1]
        for i, cell in enumerate(cells):
            if i + 1 >= len(row):
                continue
            text = cell if prefix else cell.strip()
            for label, key in labels.items():
                if (text.startswith(label) if prefix else text == label) and key not in found:
                    after = next((c for c in row[i + 1 :] if c.strip()), "")
                    value = after if skip_empty else row[i + 1]
                    found[key] = value if prefix else value.strip()
    return found


def where(file_name: str, n: int, error: str) -> str:
    """The error of the file's row `n` (0 — of the file's header)."""
    if n:
        return tr("{file}, строка {n}: {error}", file=file_name, n=n, error=error)
    return tr("{file}: {error}", file=file_name, error=error)
