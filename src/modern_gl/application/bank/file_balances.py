"""Each account of the statement files: the bank's balance at the file's end beside the
books' (D146) — before writing, as they will be once the lines ticked are posted. A
difference the drafts to check make is no alarm: it goes once they are posted."""

from __future__ import annotations

from collections.abc import Mapping, Sequence
from datetime import date, timedelta

from modern_gl.application.bank.file_import import FileOperation
from modern_gl.application.bank.files import BankFile
from modern_gl.application.bank.imported import DRAFT, POSTED, SKIPPED, ImportRow
from modern_gl.application.bank.places import BankPlace
from modern_gl.application.bank.statement import place_balance
from modern_gl.application.bank.words import gap_text
from modern_gl.domain.money import format_minor
from modern_gl.i18n import tr
from modern_gl.infrastructure.db import Connection


def file_balances(
    conn: Connection,
    company_id: int,
    files: Sequence[BankFile],
    places: Mapping[str, BankPlace],
    rows: Sequence[ImportRow],
    ticked: Sequence[ImportRow],
    written: bool,
) -> tuple[str, bool]:
    """The words, and whether an account differs from its bank; `rows` — all the lines,
    `ticked` — the ones to load, `written` — the import is done."""
    texts, differs = [], False

    def net(state: str, place: BankPlace) -> int:
        return sum(
            r.op.net
            for r in ticked
            if r.state == state and isinstance(r.op, FileOperation) and r.op.place == place
        )

    for file in files:
        place = places.get(file.iban)
        if place is None:
            continue
        books = place_balance(conn, company_id, place, file.date_to)
        if not written:
            books += net(POSTED, place)
        text = tr(
            "{account}: по выписке {bank} {currency}, в программе {books}",
            account=place.name,
            bank=format_minor(file.closing),
            currency=file.currency,
            books=format_minor(books),
        )
        drafts = net(DRAFT, place)
        if books + drafts != file.closing:
            differs = True
            text += " — " + gap_text(file.closing - books)
            text += _why_differs(conn, company_id, file, place, rows, ticked, written)
        elif drafts:
            text += tr(
                " — сойдётся, когда будут проведены черновики ({drafts})",
                drafts=format_minor(drafts),
            )
        texts.append(text)
    return ".\n".join(texts) + ("." if texts else ""), differs


def _why_differs(
    conn: Connection,
    company_id: int,
    file: BankFile,
    place: BankPlace,
    rows: Sequence[ImportRow],
    ticked: Sequence[ImportRow],
    written: bool,
) -> str:
    """What a difference is made of, as far as is known: the books did not agree with
    the bank before the file's first day (an earlier statement is not loaded, the opening
    balance is not entered); lines of the file left out."""
    before = (date.fromisoformat(file.date_from) - timedelta(days=1)).isoformat()
    opening = place_balance(conn, company_id, place, before)
    parts = []
    if opening != file.opening:
        parts.append(
            tr(
                "на начало выписки в банке {bank}, в программе {books} — "
                "загрузите прежние выписки или введите начальный остаток",
                bank=format_minor(file.opening),
                books=format_minor(opening),
            )
        )
    left = [
        r
        for r in rows
        if isinstance(r.op, FileOperation)
        and r.op.place == place
        and (r.state == SKIPPED or (not written and r not in ticked))
    ]
    if left:
        parts.append(
            tr(
                "не загружено строк: {n} на {amount}",
                n=len(left),
                amount=format_minor(sum(r.op.net for r in left)),
            )
        )
    return ": " + "; ".join(parts) if parts else ""
