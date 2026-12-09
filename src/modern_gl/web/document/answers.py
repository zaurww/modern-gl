"""A document of the journal: as it was posted, or the form that edits it (D259, D266)."""

from __future__ import annotations

from datetime import date

from modern_gl.application.catalog import Catalog
from modern_gl.reporting import answers
from modern_gl.web.answer import page
from modern_gl.web.document import entry
from modern_gl.web.view import View


def document(view: View, number: int) -> str:
    doc = answers.document(view.conn, view.company_id, number)
    cat = Catalog(view.conn, view.company_id)
    form = entry.draft_form(cat, number) if view.writable else None
    none = {"copy": False, "unpost": False, "delete": False}
    actions = entry.actions(cat, entry.load(cat, number)) if view.writable else none
    return page(view, document=doc, form=form, actions=actions)


def new_document(view: View, query: dict[str, str]) -> str:
    """The form of a new document of the journal: today, one empty line — or (`?copy=<n>`)
    the lines of document №n."""
    copy = query.get("copy", "")
    if copy.isdecimal():
        return page(view, form=entry.copy_form(Catalog(view.conn, view.company_id), int(copy)))
    return page(
        view, form={"number": None, "date": date.today().isoformat(), "memo": "", "lines": []}
    )
