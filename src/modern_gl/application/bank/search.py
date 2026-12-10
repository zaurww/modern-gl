"""The search of the bank's lines (D256), the same in the program and in the browser: what
a line is found by — a name, a VÖEN, the purpose of payment, an amount; several words at
once («azersun 1500»), «-AA» without AA (`i18n.word_filter`). What was read is filtered,
not read again; what it found is summed."""

from __future__ import annotations

from collections.abc import Sequence

from modern_gl.application.bank.statement import StatementLine
from modern_gl.domain.money import format_minor
from modern_gl.i18n import tr, word_filter


def line_text(line: StatementLine) -> str:
    """What a line is found by: its number, names, VÖEN, purpose, accounts, the amount
    as shown (1 500.00) and as typed (1500, 1500.00, 1500,00)."""
    amount = line.money_in or line.money_out
    shown = format_minor(amount)
    typed = shown.replace(" ", "")
    return " ".join(
        (
            f"№{line.number}",
            line.counterparty,
            line.party,
            line.memo,
            line.corr,
            line.note,
            shown,
            typed,
            typed.replace(".", ","),
        )
    )


def found_lines(lines: Sequence[StatementLine], query: str) -> list[StatementLine]:
    """The lines the query leaves; an empty one — all of them."""
    if not query.strip():
        return list(lines)
    keep = word_filter(query)
    return [line for line in lines if keep(line_text(line))]


def found_summary(lines: Sequence[StatementLine]) -> str:
    """«Найдено: 3 · приход 1 500.00 · расход 200.00» — drafts too: they are what is
    looked for to change."""
    money_in = sum(line.money_in for line in lines if line.removal_id is None)
    money_out = sum(line.money_out for line in lines if line.removal_id is None)
    return tr(
        "Найдено: {n} · приход {money_in} · расход {money_out}",
        n=len(lines),
        money_in=format_minor(money_in),
        money_out=format_minor(money_out),
    )
