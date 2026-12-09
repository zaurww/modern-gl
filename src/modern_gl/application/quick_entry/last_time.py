"""«As the last time» in a form (D-new2): a side chosen — an account with a counterparty, an
item… — brings the other side and the memo of the latest posting that had this side."""

from __future__ import annotations

from collections.abc import Sequence

from modern_gl.application.queries import PastPosting

SIDES = ("debit", "credit")


def last_time(
    history: Sequence[PastPosting], side: str, account: int, values: Sequence[int | None]
) -> PastPosting | None:
    """The newest posting of `history` whose `side` is this account with these elements
    (an empty position — any); None without an element chosen: an account alone says too
    little (221 goes against anything)."""
    if side not in SIDES:
        raise ValueError(side)
    if not any(v is not None for v in values):
        return None
    for past in history:
        if side == "debit":
            same, had = past.debit == account, past.debit_sc
        else:
            same, had = past.credit == account, past.credit_sc
        if same and all(v is None or v == h for v, h in zip(values, had, strict=False)):
            return past
    return None
