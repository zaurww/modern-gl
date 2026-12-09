"""«As the last time» (D262): a side chosen brings the other side of the latest posting
that had it. History newest first, as `past_postings` gives it."""

import pytest

from modern_gl.application.queries import PastPosting
from modern_gl.application.quick_entry.last_time import last_time as found_last_time


def last_time(history, side, account, values) -> PastPosting:
    found = found_last_time(history, side, account, values)
    assert found is not None
    return found


def nothing(history, side, account, values) -> bool:
    return found_last_time(history, side, account, values) is None


BANK, SUPPLIERS, GOODS = 221, 531, 201
A, B, CONTRACT = 1, 2, 9

HISTORY = [  # newest first
    PastPosting(GOODS, (None, None, None), SUPPLIERS, (B, None, None), 50000, "Товар B"),
    PastPosting(SUPPLIERS, (A, CONTRACT, None), BANK, (None, None, None), 100000, "Оплата A"),
    PastPosting(SUPPLIERS, (A, None, None), BANK, (None, None, None), 70000, "Аванс A"),
]


def test_the_newest_posting_with_this_side_is_taken():
    found = last_time(HISTORY, "debit", SUPPLIERS, [A, None, None])
    assert (found.credit, found.memo) == (BANK, "Оплата A")  # a position not chosen: any


def test_every_chosen_element_must_match():
    assert last_time(HISTORY, "debit", SUPPLIERS, [A, CONTRACT]).memo == "Оплата A"
    assert nothing(HISTORY, "debit", SUPPLIERS, [A, 10, None])  # another contract


def test_the_credit_side_too():
    assert last_time(HISTORY, "credit", SUPPLIERS, [B]).debit == GOODS
    assert nothing(HISTORY, "credit", SUPPLIERS, [A])  # A was never credited here


def test_an_account_alone_brings_nothing():
    assert nothing(HISTORY, "debit", SUPPLIERS, [None, None, None])
    assert nothing(HISTORY, "debit", BANK, [])


def test_a_wrong_side_is_refused():
    with pytest.raises(ValueError, match="both"):
        found_last_time(HISTORY, "both", SUPPLIERS, [A])
