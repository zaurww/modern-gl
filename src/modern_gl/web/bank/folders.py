"""The folder of the counterparties a load names (D297): «Xarici», «Yerli» — set for the
marked ones in the load's check; the folder's settlement account is a rule of «Коды
привязки счетов». The rules are `application.bank.party_groups`; here only JSON."""

from __future__ import annotations

from collections.abc import Callable, Mapping
from typing import Any

from modern_gl.application.bank.parties import statement_party
from modern_gl.application.bank.party_groups import group_of, party_groups
from modern_gl.application.ledger import Ledger
from modern_gl.i18n import tr
from modern_gl.infrastructure.db import Connection


def folders_json(conn: Connection, company_id: int) -> list[dict[str, Any]]:
    """The folders a counterparty may be put into."""
    return [{"id": g, "name": name} for g, name in party_groups(conn, company_id)]


def folder_of(conn: Connection, company_id: int) -> Callable[[str, str], str]:
    """(VÖEN, name as the source says it) → the name of the counterparty's folder ("")."""

    def of(tin: str, name: str) -> str:
        found = statement_party(conn, company_id, tin, name)
        group = group_of(conn, company_id, found) if found is not None else None
        return group[1] if group else ""

    return of


def take(ledger: Ledger, company_id: int, data: Mapping[str, Any]) -> dict[str, Any]:
    """`{parties: [{tin, name}], group}` — the counterparties put into the folder: its id,
    a new folder's name, null — out of any."""
    sent = data.get("parties")
    group = data.get("group")
    if not isinstance(sent, list) or isinstance(group, bool):
        raise ValueError(tr("Неверные данные формы"))
    if not (group is None or isinstance(group, (int, str))):
        raise ValueError(tr("Неверные данные формы"))
    parties: list[tuple[str, str]] = []
    for party in sent:  # pyright: ignore[reportUnknownVariableType]
        if not isinstance(party, dict):
            raise ValueError(tr("Неверные данные формы"))
        tin, name = party.get("tin"), party.get("name")  # pyright: ignore[reportUnknownMemberType, reportUnknownVariableType]
        parties.append((str(tin or ""), str(name or "")))  # pyright: ignore[reportUnknownArgumentType]
    moved = ledger.bank.set_party_group(company_id, parties, group)
    message = tr("Контрагентов в группе: {n}", n=moved)
    if moved < len(set(parties)):
        message += ". " + tr(
            "Без VÖEN и не в справочнике — пропущены: {n}", n=len(set(parties)) - moved
        )
    return {
        "done": True,
        "message": message,
        "moved": moved,
        "folders": folders_json(ledger.conn, company_id),
    }
