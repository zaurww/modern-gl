"""«Настройки банка» in the browser (D62, D78, D184, D282): the accounts the bank's lines
go to by themselves and the account of each kind of the company's own — shown by name
(D276), saved at once. The rules are `application.bank.settings`; here only JSON."""

from __future__ import annotations

from collections.abc import Mapping
from typing import Any

from modern_gl.application.bank import KIND_NAMES
from modern_gl.application.bank.settings import ROLES, bank_settings
from modern_gl.application.catalog import Catalog
from modern_gl.application.ledger import Ledger
from modern_gl.domain.accounts import ADVANCE_PAID, ADVANCE_RECEIVED, BANK_FEE, UNIDENTIFIED
from modern_gl.i18n import N_, tr
from modern_gl.web.bank.line import form_id

# a role: its caption, what an empty cell means, what it is for
WORDS = {
    BANK_FEE: (
        N_("Счёт комиссии банка"),
        "— не указан —",
        N_("Комиссии банка из выписки и комиссия конвертации идут сюда"),
    ),
    ADVANCE_PAID: (
        N_("Авансы выданные"),
        N_("— на счёте поставщика —"),
        N_("Оплата поставщику больше долга — аванс"),
    ),
    ADVANCE_RECEIVED: (
        N_("Авансы полученные"),
        N_("— на счёте покупателя —"),
        N_("Оплата покупателя больше долга — аванс"),
    ),
    UNIDENTIFIED: (
        N_("Невыясненные поступления и списания"),
        N_("— создать при загрузке —"),
        N_("Строка, о которой неизвестно, что это, — потом её переносят на свой счёт"),
    ),
}


def _account(cat: Catalog, account_id: int | None) -> dict[str, Any] | None:
    info = cat.accounts.get(account_id) if account_id is not None else None
    return None if info is None else {"id": info.id, "label": info.name}


def page(ledger: Ledger, company_id: int) -> dict[str, Any]:
    """The settings as they are; `feesElsewhere` — fees of the open period that are not
    on the fee account (saving offers to move them)."""
    found = bank_settings(ledger, company_id)
    cat = Catalog(ledger.conn, company_id)
    return {
        "roles": [
            {
                "role": role,
                "label": tr(WORDS[role][0]),
                "nothing": tr(WORDS[role][1]),
                "hint": tr(WORDS[role][2]),
                "account": _account(cat, found.roles[role]),
            }
            for role in ROLES
        ],
        "kinds": [
            {
                "id": t.id,
                "label": f"{tr(KIND_NAMES[t.nature])} · {t.name}",
                "account": _account(cat, t.account_id),
            }
            for t in found.types
        ],
        "feesElsewhere": found.fees_elsewhere,
    }


def _ids(sent: object, names: bool) -> dict[Any, int | None]:
    if not isinstance(sent, dict):
        raise ValueError(tr("Неверные данные формы"))
    out: dict[Any, int | None] = {}
    for key, value in sent.items():  # pyright: ignore[reportUnknownVariableType]
        if not names and not str(key).isdecimal():  # pyright: ignore[reportUnknownArgumentType]
            raise ValueError(tr("Неверные данные формы"))
        out[str(key) if names else int(str(key))] = form_id(value)  # pyright: ignore[reportUnknownArgumentType]
    return out


def save(ledger: Ledger, company_id: int, data: Mapping[str, Any]) -> dict[str, Any]:
    """`{roles: {role: account}, kinds: {id: account}, moveFees}` saved (one `Ledger`
    scenario); `feesElsewhere` — the fees still on other accounts, to offer the move."""
    moved = ledger.bank.set_bank_settings(
        company_id,
        _ids(data.get("roles") or {}, names=True),
        _ids(data.get("kinds") or {}, names=False),
        move_fees=data.get("moveFees") is True,
    )
    said = tr("Настройки банка сохранены")
    if moved:
        said += ". " + tr("Комиссий перенесено: {n}", n=moved)
    left = bank_settings(ledger, company_id).fees_elsewhere
    return {"done": True, "message": said, "feesElsewhere": left}
