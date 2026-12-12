"""The bank's block of «Коды привязки счетов» (D294; before — «Настройки банка», D62,
D78, D184, D282): the account of each kind of operation, of a tax by its budget code, of
the company's own kinds — shown by name (D276). The rules are `application.bank.settings`
and `account_rules`; here only JSON. A row's key: `kind:supplier`, `role:bank_fee`,
`tax:4121211`, `own:7`, `group:31:supplier` (a folder of counterparties, D297),
`iban:AZ…` (an account the bank calls the company's own and it is none, D303),
`text:interest payment` (the words of a purpose, D305)."""

from __future__ import annotations

from collections.abc import Sequence
from typing import Any

from modern_gl.application.bank import KIND_NAMES
from modern_gl.application.bank.iban_rules import IbanRule
from modern_gl.application.bank.operations import TAX
from modern_gl.application.bank.settings import ROLES, bank_settings
from modern_gl.application.bank.text_rules import TextRule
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


SET, AUTO, ASK = "set", "auto", "ask"  # a row: said by the company, the program's, asked


def _row(key: str, label: str, account: object, nothing: str, hint: str = "", ask: bool = False):
    """A rule: `account` — the company's; without it `nothing` says what happens — the
    account the program takes (`AUTO`), or that a load will ask (`ask`)."""
    state = SET if account else ASK if ask else AUTO
    return {
        "key": key,
        "label": label,
        "hint": hint,
        "nothing": nothing,
        "account": account,
        "state": state,
        "without": ASK if ask else AUTO,
    }


def _offer(misfits: int) -> dict[str, str] | None:
    """What is loaded already and stands elsewhere: offered to be moved (D298)."""
    if not misfits:
        return None
    return {
        "text": tr(
            "Уже загруженные операции открытого периода стоят не там, где говорят правила: {n}.",
            n=misfits,
        ),
        "button": tr("Перенести на счета правил"),
        "action": "move",
    }


def _ibans(cat: Catalog, rules: Sequence[IbanRule]) -> dict[str, Any]:
    """The accounts the bank calls the company's own and the books have none for (D303)."""
    return {
        "title": tr("Счета, которые банк называет вашими"),
        "hint": tr(
            "Кредит, депозит: выписки такого счёта нет — строки идут на счёт учёта. "
            "Ждущие строки переносятся из выписки: причина «перевод на свой счёт»."
        ),
        "rows": [
            _row(
                f"iban:{r.iban}",
                r.iban,
                _account(cat, r.account_id),
                tr("— ждёт выписки этого счёта —"),
                tr("строк ждёт: {n}", n=r.waiting) if r.waiting else "",
                ask=True,  # nobody answered: its lines wait
            )
            for r in rules
        ],
    }


def _texts(cat: Catalog, rules: Sequence[TextRule]) -> dict[str, Any]:
    """What a line is by the words of its purpose (D305); a rule is made over the lines
    that wait in a statement, here it is changed or — the account cleared — taken away."""
    return {
        "title": tr("По словам назначения"),
        "hint": tr(
            "Строка без VÖEN, о которой больше ничего не известно: слова в назначении "
            "говорят счёт. Новое правило — в выписке, над строками «счёт не выбран»."
        ),
        "rows": [
            _row(
                f"text:{r.folded}",
                f"«{r.text}»",
                _account(cat, r.account_id),
                tr("— правило убрано —"),
                r.value_name,  # the subconto the rule names (D306)
                ask=True,
            )
            for r in rules
        ],
    }


def read(ledger: Ledger, company_id: int) -> dict[str, Any]:
    """The block as it is. A kind without a rule shows, as what an empty cell means, the
    account the program takes by itself; a role the chart's only account of its type
    plays (D35) is the program's choice too, not the company's."""
    found = bank_settings(ledger, company_id)
    cat = Catalog(ledger.conn, company_id)
    by_kind: list[dict[str, Any]] = []
    for k in found.kinds:
        guess = _account(cat, k.guess)
        hint = tr("Налог, код бюджета которого ничего не говорит") if k.kind == TAX else ""
        by_kind.append(
            _row(
                f"kind:{k.kind}",
                tr(KIND_NAMES[k.kind]),
                _account(cat, k.account_id),
                guess["label"] if guess else tr(ASKED),
                hint,
                ask=guess is None,
            )
        )
    for role in ROLES:
        label, nothing, hint = (tr(word) for word in WORDS[role])
        played = _account(cat, found.roles[role])
        said = played if role in found.chosen_roles else None
        by_kind.append(
            _row(
                f"role:{role}",
                label,
                said,
                played["label"] if played else nothing,
                hint,
                ask=role == BANK_FEE and played is None,
            )
        )
    taxes = [
        _row(f"tax:{t.code}", t.code, _account(cat, t.account_id), tr(ASKED), t.name, ask=True)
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
        _ibans(cat, found.ibans),
        _texts(cat, found.texts),
    ]
    return {"title": tr("Банк и касса"), "groups": groups, "offer": _offer(found.misfits)}


def save(ledger: Ledger, company_id: int, data: dict[str, Any]) -> dict[str, Any]:
    """`{rows: {key: account}, action}` — the rows changed, saved in one `Ledger`
    scenario; `action` "move" — what is loaded already goes where the rules say (D298).
    `offer` — the operations that still stand elsewhere, to be moved."""
    sent = data.get("rows") or {}
    if not isinstance(sent, dict):
        raise ValueError(tr("Неверные данные формы"))
    said: dict[str, dict[str, int | None]] = {
        "kind": {},
        "role": {},
        "tax": {},
        "own": {},
        "iban": {},
        "text": {},
    }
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
        kind_accounts=said["kind"],
        tax_accounts=said["tax"],
        group_accounts=folders,
        named_accounts={(w, n): a for w in ("iban", "text") for n, a in said[w].items()},
        move=data.get("action") == "move",
    )
    message = tr("Сохранено")
    if moved:
        message = tr("Операций перенесено: {n}", n=moved)
    return {
        "done": True,
        "message": message,
        "offer": _offer(bank_settings(ledger, company_id).misfits),
    }
