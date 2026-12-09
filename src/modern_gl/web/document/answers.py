"""A document of the journal: as it was posted, or the form that edits it (D259, D266);
what the form sends — saved, checked (F7), pasted from Excel, unposted, deleted."""

from __future__ import annotations

from datetime import date

from modern_gl.application.catalog import Catalog
from modern_gl.reporting import answers
from modern_gl.web.document import entry
from modern_gl.web.sections import Answer, Asked, Sent


def document(asked: Asked) -> Answer:
    view, number = asked.view, int(asked.params["number"])
    doc = answers.document(view.conn, view.company_id, number)
    cat = Catalog(view.conn, view.company_id)
    form = entry.draft_form(cat, number) if view.writable else None
    none = {"copy": False, "unpost": False, "delete": False}
    actions = entry.actions(cat, entry.load(cat, number)) if view.writable else none
    return {"document": doc, "form": form, "actions": actions}


def new_document(asked: Asked) -> Answer:
    """The form of a new document of the journal: today, one empty line — or (`?copy=<n>`)
    the lines of document №n."""
    view, copy = asked.view, asked.query.get("copy", "")
    if copy.isdecimal():
        return {"form": entry.copy_form(Catalog(view.conn, view.company_id), int(copy))}
    return {"form": {"number": None, "date": date.today().isoformat(), "memo": "", "lines": []}}


def save(sent: Sent) -> Answer:
    """The form saved: kept as a draft or posted; the document's number."""
    with sent.ledger() as (ledger, company_id):
        return {"number": entry.save(ledger, company_id, sent.data)}


def check(sent: Sent) -> Answer:
    """Would the form post, and what (nothing written)."""
    with sent.ledger() as (ledger, company_id):
        return entry.check(ledger, company_id, sent.data)


def paste(sent: Sent) -> Answer:
    """Lines pasted from Excel — read from the snapshot the lists come from."""
    conn, company_id = sent.snapshot()
    return entry.pasted(Catalog(conn, company_id), str(sent.data.get("text") or ""))


def unpost(sent: Sent) -> Answer:
    return _change(sent, "unpost")


def delete(sent: Sent) -> Answer:
    return _change(sent, "delete")


def _change(sent: Sent, what: str) -> Answer:
    with sent.ledger() as (ledger, company_id):
        entry.change(ledger, company_id, what, sent.data)
    return {"done": True}
