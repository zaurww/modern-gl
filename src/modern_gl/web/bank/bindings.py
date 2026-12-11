"""The bank's block of «Коды привязки счетов» (D294; before — «Настройки банка», D62,
D78, D184, D282): the account of each kind of operation, of a tax by its budget code, of
the company's own kinds — shown by name (D276). The rules are `application.bank.settings`
and `account_rules`; here only JSON. A row's key: `kind:supplier`, `role:bank_fee`,
`tax:4121211`, `own:7`, `group:31:supplier` (a folder of counterparties, D297)."""

from __future__ import annotations

from typing import Any

from modern_gl.application.bank import KIND_NAMES
from modern_gl.application.bank.operations import TAX
from modern_gl.application.bank.settings import ROLES, bank_settings
from modern_gl.application.catalog import Catalog
from modern_gl.application.ledger import Ledger
from modern_gl.domain.accounts import ADVANCE_PAID, ADVANCE_RECEIVED, BANK_FEE, UNIDENTIFIED
from modern_gl.i18n import N_, tr
from modern_gl.web.bank.line import form_id

# a role: its caption, what an empty cell means, what it is for
WORDS = {
    BANK_FEE: (
        N_("Комиссия банка"),
        N_("— не указан —"),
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
ASKED = N_("— спросить при загрузке —")


def _account(cat: Catalog, account_id: int | None) -> dict[str, Any] | None:
    info = cat.accounts.get(account_id) if account_id is not None else None
    return None if info is None else {"id": info.id, "label": info.name}


def _row(key: str, label: str, account: object, nothing: str, hint: str = "") -> dict[str, Any]:
    return {"key": key, "label": label, "hint": hint, "nothing": nothing, "account": account}


def read(ledger: Ledger, company_id: int) -> dict[str, Any]:
    """The block as it is. A kind without a rule shows, as what an empty cell means, the
    account the program takes by itself."""
    found = bank_settings(ledger, company_id)
    cat = Catalog(ledger.conn, company_id)
    by_kind: list[dict[str, Any]] = []
    for k in found.kinds:
        guess = _account(cat, k.guess)
        nothing = guess["label"] if guess else tr(ASKED)
        hint = tr("Налог, код бюджета которого ничего не говорит") if k.kind == TAX else ""
        by_kind.append(
            _row(
                f"kind:{k.kind}", tr(KIND_NAMES[k.kind]), _account(cat, k.account_id), nothing, hint
            )
        )
    for role in ROLES:
        label, nothing, hint = (tr(word) for word in WORDS[role])
        by_kind.append(_row(f"role:{role}", label, _account(cat, found.roles[role]), nothing, hint))
    taxes = [
        _row(f"tax:{t.code}", t.code, _account(cat, t.account_id), tr(ASKED), t.name)
        for t in found.taxes
    ]
    own = [
        _row(
            f"own:{t.id}",
            f"{tr(KIND_NAMES[t.nature])} · {t.name}",
            _account(cat, t.account_id),
            tr("— как у вида —"),
        )
        for t in found.types
    ]
    folders = [
        _row(
            f"group:{g.group_id}:{g.kind}",
            f"{tr(KIND_NAMES[g.kind])} · {g.name}",
            _account(cat, g.account_id),
            tr("— как у вида —"),
        )
        for g in found.groups
    ]
    groups = [
        {"title": tr("По виду операции"), "hint": "", "rows": by_kind},
        {
            "title": tr("По группе контрагентов"),
            "hint": tr("Когда долга нет: аванс новому контрагенту идёт на счёт его группы."),
            "rows": folders,
        },
        {
            "title": tr("Налоги — по коду бюджета"),
            "hint": tr("Новый код спрашивается при первой оплате и остаётся здесь."),
            "rows": taxes,
        },
        {"title": tr("Свои виды операций"), "hint": "", "rows": own},
    ]
    return {"title": tr("Банк и касса"), "groups": groups}


def save(ledger: Ledger, company_id: int, data: dict[str, Any]) -> dict[str, Any]:
    """`{rows: {key: account}, action}` saved — one `Ledger` scenario; `action`
    "moveFees" — the fees loaded before go to the fee account. `offer` — the fees still
    on other accounts, to be moved."""
    sent = data.get("rows") or {}
    if not isinstance(sent, dict):
        raise ValueError(tr("Неверные данные формы"))
    said: dict[str, dict[str, int | None]] = {"kind": {}, "role": {}, "tax": {}, "own": {}}
    folders: dict[tuple[int, str], int | None] = {}
    for key, value in sent.items():  # pyright: ignore[reportUnknownVariableType]
        what, _, name = str(key).partition(":")  # pyright: ignore[reportUnknownArgumentType]
        group, _, kind = name.partition(":")
        if what == "group" and group.isdecimal() and kind:
            folders[int(group), kind] = form_id(value)
            continue
        if what not in said or not name or (what == "own" and not name.isdecimal()):
            raise ValueError(tr("Неверные данные формы"))
        said[what][name] = form_id(value)
    moved = ledger.bank.set_bank_settings(
        company_id,
        said["role"],
        {int(name): account for name, account in said["own"].items()},
        move_fees=data.get("action") == "moveFees",
        kind_accounts=said["kind"],
        tax_accounts=said["tax"],
        group_accounts=folders,
    )
    message = tr("Сохранено")
    if moved:
        message += ". " + tr("Комиссий перенесено: {n}", n=moved)
    left = bank_settings(ledger, company_id).fees_elsewhere
    offer = (
        {
            "text": tr("Комиссии, загруженные раньше, стоят на другом счёте: {n}.", n=left),
            "button": tr("Перенести на счёт комиссии"),
            "action": "moveFees",
        }
        if left
        else None
    )
    return {"done": True, "message": message, "offer": offer}
