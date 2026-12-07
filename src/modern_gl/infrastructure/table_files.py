"""Rows of cells from a spreadsheet file (.xlsx) or a text table (.csv / .txt / .tsv);
an internet bank's «.xls» that is a web page inside — the rows of its tables.

Every cell comes back as text the way a person reads it: dates as DD.MM.YYYY, whole
numbers without ".0", so the import treats a file and pasted Excel cells the same way.
"""

from __future__ import annotations

import csv
from datetime import date, datetime
from decimal import Decimal
from html.parser import HTMLParser
from pathlib import Path

from modern_gl.domain.errors import LedgerError
from modern_gl.i18n import tr

TEXT_SUFFIXES = {".csv", ".txt", ".tsv"}
ENCODINGS = ("utf-8-sig", "cp1251")  # Excel "CSV UTF-8", or old Windows Cyrillic


class TableFileError(LedgerError):
    """A table file that cannot be read; the message is for the user."""


def from_clipboard(text: str) -> list[list[str]]:
    """Cells copied from Excel: tab-separated, one row per line."""
    lines = text.replace("\r\n", "\n").replace("\r", "\n").split("\n")
    while lines and not lines[-1].strip():
        lines.pop()
    return [line.split("\t") for line in lines]


def read_rows(path: str | Path) -> list[list[str]]:
    """The cells of an Excel (.xlsx) or CSV/text file as text, row by row;
    TableFileError for another kind of file."""
    path = Path(path)
    suffix = path.suffix.lower()
    if suffix in (".xlsx", ".xlsm"):
        return _xlsx(path)
    if suffix in TEXT_SUFFIXES:
        return _text(path)
    if suffix == ".xls":
        return _xls(path)
    raise TableFileError(tr("файл {file}: нужен Excel (.xlsx) или CSV", file=path.name))


def cell_text(value: object) -> str:
    """A cell of an Excel or CSV file as text: dates as DD.MM.YYYY, numbers without float noise."""
    if value is None:
        return ""
    if isinstance(value, datetime):
        return f"{value:%d.%m.%Y}"
    if isinstance(value, date):
        return f"{value:%d.%m.%Y}"
    if isinstance(value, float):  # Excel keeps numbers as floats: show them plainly
        text = format(Decimal(repr(value)), "f")
        return text[:-2] if text.endswith(".0") else text
    return str(value).strip()


def _xlsx(path: Path) -> list[list[str]]:
    from openpyxl import load_workbook  # only needed for Excel files

    try:
        book = load_workbook(path, read_only=True, data_only=True)
    except Exception as e:  # openpyxl raises many kinds for a broken or foreign file
        raise TableFileError(
            tr("не удалось прочитать {file}: {error}", file=path.name, error=e)
        ) from e
    try:
        sheet = book.worksheets[0]
        rows = [[cell_text(v) for v in row] for row in sheet.iter_rows(values_only=True)]
    finally:
        book.close()
    while rows and not any(rows[-1]):
        rows.pop()
    return rows


class _Tables(HTMLParser):
    """The rows of every table of a web page, one after another; a cell is its text."""

    def __init__(self) -> None:
        super().__init__()
        self.rows: list[list[str]] = []
        self.row: list[str] | None = None
        self.cell: list[str] | None = None

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        if tag == "tr":
            self.row = []
        elif tag in ("td", "th") and self.row is not None:
            self.cell = []
        elif tag == "br" and self.cell is not None:
            self.cell.append(" ")

    def handle_endtag(self, tag: str) -> None:
        if tag in ("td", "th") and self.cell is not None and self.row is not None:
            self.row.append(" ".join("".join(self.cell).split()))
            self.cell = None
        elif tag == "tr" and self.row is not None:
            self.rows.append(self.row)
            self.row = None

    def handle_data(self, data: str) -> None:
        if self.cell is not None:
            self.cell.append(data)


def _xls(path: Path) -> list[list[str]]:
    """An internet bank's «.xls» is a web page with tables (Excel opens it with a
    warning); a real Excel 97–2003 file is not read — it is saved as .xlsx first."""
    raw = path.read_bytes()
    if not raw.lstrip(b"\xef\xbb\xbf \t\r\n").startswith(b"<"):
        raise TableFileError(
            tr(
                "файл {file}: старый формат Excel (.xls) — откройте его в Excel и "
                "сохраните как .xlsx",
                file=path.name,
            )
        )
    tables = _Tables()
    tables.feed(_decoded(raw, path))
    tables.close()
    rows = tables.rows
    while rows and not any(rows[-1]):
        rows.pop()
    return rows


def _decoded(raw: bytes, path: Path) -> str:
    for encoding in ENCODINGS:
        try:
            return raw.decode(encoding)
        except UnicodeDecodeError:
            continue
    raise TableFileError(tr("не удалось прочитать {file}: неизвестная кодировка", file=path.name))


def _text(path: Path) -> list[list[str]]:
    text = _decoded(path.read_bytes(), path)
    sample = text[:4096]
    delimiter = max(("\t", ";", ","), key=sample.count)
    rows = [row for row in csv.reader(text.splitlines(), delimiter=delimiter)]
    while rows and not any(c.strip() for c in rows[-1]):
        rows.pop()
    return rows
