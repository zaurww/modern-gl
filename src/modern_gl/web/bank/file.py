"""«Выписка из файла» in the browser (D146, D269): the files come in the request
(base64, the browser keeps them between the steps), the server reads them, says which
account each goes to and what each line becomes — nothing written — and then loads the
lines ticked. `application.bank` decides everything; here it is only said as JSON."""

from __future__ import annotations

import base64
import binascii
from collections.abc import Iterable, Mapping, Sequence
from pathlib import Path
from tempfile import TemporaryDirectory
from typing import Any

from modern_gl.application.bank.file_accounts import NewFileAccount
from modern_gl.application.bank.file_balances import file_balances
from modern_gl.application.bank.file_commands import FileImported
from modern_gl.application.bank.file_places import FilePlaces, file_places
from modern_gl.application.bank.file_review import (
    FILE_KINDS,
    FileSaid,
    file_kinds,
    file_known,
    file_review,
    group_title,
    is_fixed,
)
from modern_gl.application.bank.file_words import (
    CHOICES,
    drafts_first,
    preview_summary,
    rates_text,
    summary,
)
from modern_gl.application.bank.files import BankFile, card_digits, read_bank_file
from modern_gl.application.bank.imported import KNOWN, ImportedOperation, ImportRow
from modern_gl.application.bank.places import BankPlace, bank_places
from modern_gl.application.catalog import Catalog
from modern_gl.application.currencies import days_without_rate
from modern_gl.application.ledger import Ledger
from modern_gl.application.queries import document_numbers
from modern_gl.domain.dates import date_range
from modern_gl.domain.errors import LedgerError
from modern_gl.i18n import tr
from modern_gl.web.bank import new, split, types
from modern_gl.web.bank.folders import folder_of, folders_json
from modern_gl.web.bank.line import NO_PLACE
from modern_gl.web.bank.places import account_names, key_of, place_of
from modern_gl.web.bank.review import (
    groups_json,
    kinds,
    said_accounts,
    said_confirmed,
    said_kinds,
)
from modern_gl.web.bank.rows import rows_json

NEW = "new"  # the key of the account the file brings (D245)
SUFFIXES = {".xlsx", ".xlsm", ".xls", ".csv", ".txt", ".tsv"}


def read_files(sent: object) -> tuple[list[BankFile], list[str]]:
    """The files of the request — [{name, data: base64}] — read as statements; the
    words of each one not read."""
    if not isinstance(sent, list) or not sent:
        raise ValueError(tr("Нет файлов выписки"))
    files, errors = [], []
    with TemporaryDirectory(prefix="modern-gl-") as folder:
        for n, item in enumerate(sent):
            name = Path(str(item.get("name") or "") if isinstance(item, dict) else "").name
            if Path(name).suffix.lower() not in SUFFIXES:
                errors.append(tr("файл {file}: нужен Excel (.xlsx) или CSV", file=name or "?"))
                continue
            try:
                data = base64.b64decode(str(item.get("data") or ""), validate=True)
            except (binascii.Error, ValueError):
                errors.append(tr("файл {file}: не удалось прочитать", file=name))
                continue
            path = Path(folder) / str(n) / name  # two files of one name do not meet
            path.parent.mkdir()
            path.write_bytes(data)
            try:
                files.append(read_bank_file(path))
            except LedgerError as e:
                errors.append(str(e))
    return files, errors


def _no_account(file: BankFile) -> str:
    """What the list of accounts says when the file may go to none."""
    if card_digits(file.iban):
        return tr("— нет счёта с картой {card} —", card=file.iban)
    return tr("— нет счёта с IBAN {iban} —", iban=file.iban)


def _key(choice: BankPlace | NewFileAccount) -> str:
    return NEW if isinstance(choice, NewFileAccount) else key_of(choice)


def _chosen(
    found: Sequence[FilePlaces], sent: Mapping[str, Any] | None
) -> dict[str, BankPlace | NewFileAccount]:
    """IBAN -> the account of each file: the request's (`places`, by key; "" — none
    yet), or the program's own choice when the request has none."""
    places: dict[str, BankPlace | NewFileAccount] = {}
    for f in found:
        if sent is None:
            choice = f.chosen
        else:
            key = str(sent.get(f.file.iban) or "")
            options = [*f.choices, *([f.offer] if f.offer else [])]
            choice = next((c for c in options if _key(c) == key), None)
        if choice is not None:
            places[f.file.iban] = choice
    return places


def _sent_places(data: Mapping[str, Any]) -> Mapping[str, Any] | None:
    sent = data.get("places")
    return sent if isinstance(sent, dict) else None  # pyright: ignore[reportUnknownVariableType]


def _files(
    found: Sequence[FilePlaces], places: Mapping[str, BankPlace | NewFileAccount]
) -> list[dict[str, Any]]:
    out = []
    for f in found:
        file = f.file
        options = [{"key": key_of(c), "label": c.name} for c in f.choices]
        if f.offer is not None:
            options.append({"key": NEW, "label": tr("+ новый счёт: {name}", name=f.offer.name)})
        chosen = places.get(file.iban)
        out.append(
            {
                "iban": file.iban,
                "name": file.file_name,
                "about": " · ".join(
                    (
                        file.bank,
                        file.iban,
                        file.currency,
                        date_range(file.date_from, file.date_to, "–"),
                    )
                ),
                "choices": options,
                "none": "" if f.choices else _no_account(file),
                "chosen": None if chosen is None else _key(chosen),
            }
        )
    return out


def check(ledger: Ledger, company_id: int, data: Mapping[str, Any]) -> dict[str, Any]:
    """What loading the files would do, nothing written; `take` — the references ticked
    (None — all): the balances are said as they will be."""
    files, errors = read_files(data.get("files"))
    account = str(data.get("account") or "")  # the page was opened from it
    place = place_of(ledger.conn, company_id, account) if account else None
    found = file_places(ledger, company_id, files, place)
    places = _chosen(found, _sent_places(data))
    answer: dict[str, Any] = {"files": _files(found, places), "errors": errors}
    needs = [(f.currency, line.day) for f in files for line in f.lines]
    no_rate = days_without_rate(ledger.conn, company_id, needs)
    notes = [rates_text(no_rate)]
    # the days to ask the Central Bank for, right where they are missed
    answer["rateDays"] = sorted({day for days in no_rate.values() for day in days})
    if not files:
        return {**answer, "rows": [], "summary": "", "notes": [], "canWrite": False}
    try:
        splits = split.sent_splits(data.get("splits"))
        seen = ledger.bank.preview_bank_files(company_id, files, places, splits, _said(data))
    except LedgerError as e:
        return {**answer, "rows": [], "summary": str(e), "notes": notes, "canWrite": False}
    rows = drafts_first(seen.rows)
    names = account_names(ledger.conn, company_id)
    take = data.get("take")
    ticked = [r for r in rows if r.state not in CHOICES or take is None or r.op.reference in take]
    waiting = [f.file_name for f in files if f.iban not in places]
    text = preview_summary(seen)
    if waiting:
        text = tr("Выберите счёт для: {files}.", files=", ".join(waiting)) + " " + text
    groups = file_review(seen.rows, file_known(ledger.conn, company_id))
    own = types.company_types(ledger, company_id)
    return {
        **answer,
        # the new lines by counterparty, the doubtful first (D293)
        "groups": groups_json(groups, names, _titled, folder_of(ledger.conn, company_id)),
        "folders": folders_json(ledger.conn, company_id),
        "kinds": kinds(own, file_kinds, FILE_KINDS),
        "listKey": _list_key(ledger, company_id, places.values()),
        **_balances(ledger, company_id, files, seen, rows, ticked, written=False),
        "rows": _with_parts(
            ledger, company_id, rows, rows_json(rows, ticked, False, {}, names), seen, splits
        ),
        "newAccount": new.form(ledger.conn, company_id),  # the own account a line lacks
        "summary": text,
        "notes": [n for n in notes if n],
        # an account the file brings is made even when the file has no line (D245)
        "canWrite": any(r.state != KNOWN for r in rows) or bool(seen.made),
    }


def load(ledger: Ledger, company_id: int, data: Mapping[str, Any]) -> dict[str, Any]:
    """The lines ticked into the books: posted when sure (`post`), or all drafts."""
    files, errors = read_files(data.get("files"))
    if errors:
        raise ValueError("\n".join(errors))
    found = file_places(ledger, company_id, files)
    places = _chosen(found, _sent_places(data))
    take = data.get("take")
    done = ledger.bank.import_bank_files(
        company_id,
        files,
        places,
        take=None if take is None else {str(t) for t in take},
        post=bool(data.get("post", True)),
        splits=split.sent_splits(data.get("splits")),
        said=_said(data),
    )
    rows = drafts_first(done.rows)
    numbers = document_numbers(
        ledger.conn, company_id, (r.document_id for r in rows if r.document_id)
    )
    return {
        "files": _files(found, places),
        "errors": [],
        **_balances(ledger, company_id, files, done, rows, rows, written=True),
        "rows": rows_json(rows, rows, True, numbers, account_names(ledger.conn, company_id)),
        # where «Готово» goes on: the account loaded, when the files are of one
        "account": _one_key(places.values()),
        "summary": summary(done),
        "notes": [],
        "canWrite": False,
        "written": True,
    }


def _list_key(ledger: Ledger, company_id: int, chosen: Iterable[BankPlace | NewFileAccount]) -> str:
    """A bank account the page asks the list of GL accounts by: one of the files', else
    any of the company's; it has none yet — `NO_PLACE`: the accounts without a bank's."""
    mine = [p for p in chosen if isinstance(p, BankPlace)]
    places = mine or bank_places(ledger.conn, company_id)
    return key_of(places[0]) if places else NO_PLACE


def _said(data: Mapping[str, Any]) -> FileSaid | None:
    """What the person said of the load by counterparty (D293); None — the page did not
    show it so (nobody looked: the load is as the program finds it)."""
    if "confirmed" not in data:
        return None
    return FileSaid(said_accounts(data), said_kinds(data), said_confirmed(data))


def _titled(op: ImportedOperation) -> tuple[str, str, bool]:
    """A group that is no counterparty's by its kind; a currency account's — with the
    currency: its money is not manat."""
    currency = getattr(getattr(op, "place", None), "currency", "")
    return group_title(op), f" · {currency}" if currency else "", is_fixed(op)


def _one_key(places: Iterable[BankPlace | NewFileAccount]) -> str | None:
    """The key of the one bank account the files went to; None — several, or a new one."""
    keys = {key_of(p) if isinstance(p, BankPlace) else NEW for p in places}
    return keys.pop() if len(keys) == 1 and NEW not in keys else None


def _with_parts(
    ledger: Ledger,
    company_id: int,
    rows: Sequence[ImportRow],
    shown: list[dict[str, Any]],
    seen: FileImported,
    splits: Mapping[str, Any],
) -> list[dict[str, Any]]:
    """Each new line with what it is split by (D283): its bank account, its operation's
    parts (`split`), whether the user split it, and the split offered (`offer`)."""
    cat = Catalog(ledger.conn, company_id)
    for row, out in zip(rows, shown, strict=True):
        op = seen.operations.get(row.op.reference)
        place = getattr(row.op, "place", None)
        if op is None or not isinstance(place, BankPlace):
            continue
        try:
            parts = split.operation_parts(cat, op)
            offered = seen.offers.get(row.op.reference)
            offer = split.offer_json(cat, offered) if offered else None
        except KeyError:  # a counterparty the preview made and rolled back: a draft first
            continue
        out["split"] = {"key": key_of(place), **parts}
        out["splitBy"] = row.op.reference in splits
        if offer:
            out["offer"] = offer
    return shown


def _balances(
    ledger: Ledger,
    company_id: int,
    files: Sequence[BankFile],
    done: FileImported,
    rows: Sequence[ImportRow],
    ticked: Sequence[ImportRow],
    written: bool,
) -> dict[str, Any]:
    text, differs = file_balances(
        ledger.conn, company_id, files, done.accounts, rows, ticked, written
    )
    return {"balances": text, "differs": differs}
