"""The company's card: what it is called, its VÖEN, how it is kept, its file."""

from __future__ import annotations

from modern_gl.application import queries
from modern_gl.domain.company import STOCK_ONLY
from modern_gl.i18n import tr
from modern_gl.web.sections import Answer, Asked, Sent


def card(asked: Asked) -> Answer:
    view = asked.view
    stock_only = queries.company_mode(view.conn, view.company_id) == STOCK_ONLY
    return {
        "card": {
            "name": view.company,
            "tin": queries.company_tax_id(view.conn, view.company_id) or "",
            "mode": tr("Только склад (без бухгалтерии)") if stock_only else tr("Полный учёт"),
        }
    }


def save(sent: Sent) -> Answer:
    """The name and the VÖEN as typed; the new name — the company's address changes."""
    name = str(sent.data.get("name") or "")
    tin = str(sent.data.get("tin") or "")
    with sent.ledger() as (ledger, company_id):
        ledger.change_company(company_id, name, tin)
        return {"name": queries.company_name(ledger.conn, company_id)}
