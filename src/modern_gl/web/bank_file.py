"""«Выписка из файла» in the browser (D146, D269): the files come in the request
(base64, the browser keeps them between the steps), the server reads them, says which
account each goes to and what each line becomes — nothing written — and then loads the
lines ticked. `application.bank` decides everything; here it is only said as JSON."""

from __future__ import annotations

import base64
import binascii
from collections.abc import Mapping, Sequence
from pathlib import Path
from tempfile import TemporaryDirectory
from typing import Any

from modern_gl.application.bank.file_accounts import NewFileAccount
from modern_gl.application.bank.file_balances import file_balances
from modern_gl.application.bank.file_commands import FileImported
from modern_gl.application.bank.file_places import FilePlaces, file_places
from modern_gl.application.bank.file_words import (
    CHOICES,
    becomes,
    drafts_first,
    eqaime_advice,
    preview_summary,
    rates_text,
    state,
    summary,
)
from modern_gl.application.bank.files import BankFile, read_bank_file
from modern_gl.application.bank.imported import DRAFT, KNOWN, POSTED, SKIPPED, ImportRow
from modern_gl.application.bank.operations import IN
from modern_gl.application.bank.places import BankPlace
from modern_gl.application.currencies import days_without_rate
from modern_gl.application.ledger import Ledger
from modern_gl.application.queries import document_numbers
from modern_gl.domain.dates import date_range
from modern_gl.domain.errors import LedgerError
from modern_gl.domain.money import format_minor
from modern_gl.i18n import tr
from modern_gl.web.bank import key_of, place_of

NEW = "new"  # the key of the account the file brings (D245)
SUFFIXES = {".xlsx", ".xlsm", ".xls", ".csv", ".txt", ".tsv"}


def labels() -> dict[str, str]:
    return {
        "fromFile": tr("Выписка из файла"),
        "loadFile": tr("Загрузить выписку…"),
        "chooseFiles": tr("Выберите файлы выписок банка (Excel, CSV) — или перетащите их сюда"),
        "chooseAccount": tr("— выберите счёт —"),
        "makeDrafts": tr("Создать черновики"),
        "done": tr("Готово"),
        "vat": tr("VÖEN"),
        "becomes": tr("Станет"),
        "state": tr("Состояние"),
        "reading": tr("Читаю файлы…"),
    }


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
        options = [{"key": key_of(c), "label": f"{c.account_code}  {c.name}"} for c in f.choices]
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
                "none": "" if f.choices else tr("— нет счёта с IBAN {iban} —", iban=file.iban),
                "chosen": None if chosen is None else _key(chosen),
            }
        )
    return out


def _tone(row: ImportRow, written: bool) -> str | None:
    """As the program's window: red — not loaded, or not as the bank says; amber — to
    check; muted — nothing to do."""
    if row.state == SKIPPED or (row.state == KNOWN and row.reason):
        return "red"
    if row.state == DRAFT or (row.reason and row.state != KNOWN):
        return "amber"
    if row.state == KNOWN or (written and row.state == POSTED):
        return "muted"
    return None


def _rows(
    rows: Sequence[ImportRow],
    ticked: Sequence[ImportRow],
    written: bool,
    numbers: Mapping[int, int],
) -> list[dict[str, Any]]:
    out, taken = [], {id(r) for r in ticked}
    for row in rows:
        op = row.op
        money = format_minor(op.amount).replace(" ", "")
        out.append(
            {
                "reference": op.reference,
                # None — nothing to tick: in the books already, or written
                "ticked": (id(row) in taken) if not written and row.state in CHOICES else None,
                "date": op.day,
                "name": op.name,
                "tin": op.tin,
                "in": money if op.direction == IN else "",
                "out": "" if op.direction == IN else money,
                "becomes": becomes(row),
                "state": state(row, written),
                "tone": _tone(row, written),
                "number": numbers.get(row.document_id) if row.document_id else None,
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
    notes = [rates_text(days_without_rate(ledger.conn, company_id, needs))]
    if not files:
        return {**answer, "rows": [], "summary": "", "notes": [], "canWrite": False}
    try:
        seen = ledger.bank.preview_bank_files(company_id, files, places)
    except LedgerError as e:
        return {**answer, "rows": [], "summary": str(e), "notes": notes, "canWrite": False}
    rows = drafts_first(seen.rows)
    take = data.get("take")
    ticked = [r for r in rows if r.state not in CHOICES or take is None or r.op.reference in take]
    waiting = [f.file_name for f in files if f.iban not in places]
    text = preview_summary(seen)
    if waiting:
        text = tr("Выберите счёт для: {files}.", files=", ".join(waiting)) + " " + text
    notes.append(eqaime_advice(ledger.conn, company_id, files, seen))
    return {
        **answer,
        **_balances(ledger, company_id, files, seen, rows, ticked, written=False),
        "rows": _rows(rows, ticked, False, {}),
        "summary": text,
        "notes": [n for n in notes if n],
        "canWrite": any(r.state != KNOWN for r in rows),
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
    )
    rows = drafts_first(done.rows)
    numbers = document_numbers(
        ledger.conn, company_id, (r.document_id for r in rows if r.document_id)
    )
    return {
        "files": _files(found, places),
        "errors": [],
        **_balances(ledger, company_id, files, done, rows, rows, written=True),
        "rows": _rows(rows, rows, True, numbers),
        "summary": summary(done),
        "notes": [],
        "canWrite": False,
        "written": True,
    }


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
