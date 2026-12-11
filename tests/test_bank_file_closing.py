"""«Son qalıq» of a statement taken while its last day goes on (2026-12-11, Kapital Bank):
the bank's header gives the balance of the day before, the lines of the last day come
after it. The file is whole — every line shows its balance — and is loaded; the balance
at the end is the last line's."""

from __future__ import annotations

import pytest
from openpyxl import load_workbook

from modern_gl.application.bank.files import BankFileError, read_bank_file
from tests.helpers.excel import active_sheet
from tests.helpers.kapital import AZN_IBAN, kapital_file

OTHER = "AZ10AIIB400600K9447900955115 / ALFA MMC / 1100000001"


def statement(tmp_path, days, closing):
    """5 000.00 at the start, −1 000.00, then +885.00; «Son qalıq» as given (the period of
    the helper's file ends on 05.08.2026)."""
    lines = [
        (days[0], "1001 / 701", OTHER, "-1000", "-1000", "x"),
        (days[1], "1002 / 702", OTHER, "885", "885", "y"),
    ]
    path = kapital_file(tmp_path / "today.xlsx", AZN_IBAN, "AZN", "5000", lines)
    book = load_workbook(path)
    active_sheet(book)["D9"] = f"{closing} AZN"
    book.save(path)
    return path


def test_the_closing_of_the_day_before_the_last_is_taken(tmp_path):
    # 5 000.00 − 1 000.00 = 4 000.00 on 04.08 — the header's; + 885.00 on 05.08 = 4 885.00
    found = read_bank_file(statement(tmp_path, ("2026-08-04", "2026-08-05"), "4000"))
    assert [line.balance for line in found.lines] == [400000, 488500]
    assert found.closing == 488500


def test_another_closing_is_a_file_read_wrong(tmp_path):
    with pytest.raises(BankFileError, match=r"остаток на конец 4 100\.00"):
        read_bank_file(statement(tmp_path, ("2026-08-04", "2026-08-05"), "4100"))


def test_lines_after_the_closing_not_of_the_last_day_are_a_file_read_wrong(tmp_path):
    # the line after the header's balance is of 04.08, the period ends on 05.08
    with pytest.raises(BankFileError, match=r"остаток на конец 4 000\.00"):
        read_bank_file(statement(tmp_path, ("2026-08-03", "2026-08-04"), "4000"))


def test_the_closing_within_the_last_day_is_a_file_read_wrong(tmp_path):
    # both lines of 05.08: 4 000.00 is no end of a day
    with pytest.raises(BankFileError, match=r"остаток на конец 4 000\.00"):
        read_bank_file(statement(tmp_path, ("2026-08-05", "2026-08-05"), "4000"))
