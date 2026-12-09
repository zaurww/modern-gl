"""«Журнал»: the documents of the period, by a search."""

from __future__ import annotations

from modern_gl.reporting import answers
from modern_gl.web.answer import page
from modern_gl.web.view import View


def journal(view: View) -> str:
    found = answers.documents(view.conn, view.company_id, view.date_from, view.date_to, view.search)
    return page(view, documents=found["documents"], left_out=found["left_out"])
