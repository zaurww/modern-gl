"""«Журнал»: the documents of the period, by a search."""

from __future__ import annotations

from modern_gl.reporting import answers
from modern_gl.web.sections import Answer, Asked


def journal(asked: Asked) -> Answer:
    view = asked.view
    found = answers.documents(view.conn, view.company_id, view.date_from, view.date_to, view.search)
    return {"documents": found["documents"], "left_out": found["left_out"]}
