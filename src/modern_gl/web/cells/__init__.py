"""The cells of a form in the browser (D259): what a cell offers as it is typed in, «as the
last time», a new element of a directory. Any form that enters lines asks these addresses —
the journal's document now, the bank's lines and a purchase later; the shape of a cell is
`web.shared.cells`."""

from __future__ import annotations

from modern_gl.web.cells.answers import choices, last_time, new_value
from modern_gl.web.sections import Read, Section, Write, register

register(
    Section(
        "cells",
        reads=(Read("choices", choices, writable=True), Read("last", last_time, writable=True)),
        writes=(Write("value", new_value),),
        books=False,  # the directories: a stock-only company's forms ask them too
    )
)
