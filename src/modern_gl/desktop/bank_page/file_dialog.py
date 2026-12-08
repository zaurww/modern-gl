"""«Загрузить выписку из файла» (D146): the bank's statement files read, each matched to
a bank account by its IBAN (an account not known — chosen once, it keeps the IBAN), then
shown with what each line becomes before anything is written: the lines to check first,
with why; «Провести» (or «Создать черновики») writes the lines ticked, the window shows
what became of them, a double click opens a document."""

from __future__ import annotations

from collections.abc import Sequence
from datetime import date, timedelta
from pathlib import Path

from PySide6.QtWidgets import QComboBox, QGridLayout, QLabel, QWidget

from modern_gl.application.bank import BankPlace
from modern_gl.application.bank.file_accounts import NewFileAccount, file_account_offers
from modern_gl.application.bank.file_commands import FileImported
from modern_gl.application.bank.file_fit import file_choices
from modern_gl.application.bank.file_import import FileOperation, account_choices, iban_places
from modern_gl.application.bank.files import BankFile, read_bank_file
from modern_gl.application.bank.imported import DRAFT, KNOWN, POSTED, SKIPPED, ImportRow
from modern_gl.application.bank.statement import place_balance
from modern_gl.application.invoices import eqaime_known
from modern_gl.desktop.bank_page.fee_account import FeeAccountChoice
from modern_gl.desktop.bank_page.file_openings import FileOpeningsOffer
from modern_gl.desktop.bank_page.file_rates import FileRates
from modern_gl.desktop.bank_page.import_rows import ImportRows
from modern_gl.desktop.import_window import ImportWindow, say
from modern_gl.desktop.session import Session
from modern_gl.desktop.widgets import caption
from modern_gl.domain.dates import date_range
from modern_gl.domain.errors import LedgerError
from modern_gl.domain.money import format_minor
from modern_gl.i18n import tr

TITLE = "Выписка из файла"


class BankFileDialog(ImportWindow):
    """Files → accounts → the lines, what each becomes → «Провести» → what became of
    them; `imported` — what the import did, `chosen_document` — the one to open."""

    def __init__(
        self,
        session: Session,
        paths: Sequence[str | Path],
        place: BankPlace | None = None,
        parent: QWidget | None = None,
    ) -> None:
        super().__init__(parent, tr(TITLE), session.company_name)
        self.s = session
        self.imported: FileImported | None = None
        self.seen: FileImported | None = None  # the last preview
        self.chosen_document: int | None = None
        self.files: list[BankFile] = []
        errors = []
        for path in paths:
            try:
                self.files.append(read_bank_file(path))
            except LedgerError as e:
                errors.append(str(e))
        self.resize(1080, 700)
        self.accounts: dict[str, QComboBox] = {}
        self._build_files(place)
        self.add_notes()
        self.errors = self.warning  # the files not read
        say(self.errors, "\n".join(errors), "warning")
        self.rates_note = QLabel()
        self.rates_note.setWordWrap(True)
        self.rates_note.hide()
        self.root.addWidget(self.rates_note)
        self.eqaime_note = QLabel()
        self.eqaime_note.setWordWrap(True)
        self.eqaime_note.hide()
        self.root.addWidget(self.eqaime_note)
        self.fee_account = FeeAccountChoice(session, self.preview)
        self.root.addWidget(self.fee_account)
        self.rows = ImportRows()
        self.rows.itemChanged.connect(lambda *_: self._show_balances())
        self.rows.document_chosen.connect(self._open_document)
        self.root.addWidget(self.rows, 1)
        self.balances = QLabel()
        self.balances.setWordWrap(True)
        self.root.addWidget(self.balances)
        self.openings_note = QLabel()
        self.openings_note.setWordWrap(True)
        self.openings_note.hide()
        self.root.addWidget(self.openings_note)
        self.rates = FileRates(
            session,
            self.files,
            self.rates_note,
            self.quiet(tr("Загрузить курсы ЦБА"), lambda: None),
            self.preview,
            self,
        )
        self.drafts_button = self.quiet(
            tr("Создать черновики"), lambda: self.write(post=False), right=True
        )
        self.post_button = self.primary(tr("Провести"), lambda: self.write(post=True))
        self.openings = FileOpeningsOffer(
            session,
            self.openings_note,
            self.quiet(tr("Взять начальные остатки"), lambda: None),
            self._show_balances,
        )
        self.add_footer()
        self.preview()

    def _build_files(self, place: BankPlace | None) -> None:
        """A row per file: what it is, and the account it goes to — one known by its IBAN,
        or a new one the file brings, chosen when no account of its currency is free."""
        grid = QGridLayout()
        grid.setHorizontalSpacing(16)
        known = iban_places(self.s.conn, self.s.company_id)
        offers = file_account_offers(self.s.ledger, self.s.company_id, self.files)
        for n, file in enumerate(self.files):
            text = " · ".join(
                (file.bank, file.iban, file.currency, date_range(file.date_from, file.date_to, "–"))
            )
            about = caption(text)  # one line a file: the whole bank fits; its name on hover
            about.setToolTip(file.file_name)
            grid.addWidget(about, n, 0)
            box = QComboBox()
            choices = file_choices(
                self.s.conn,
                self.s.company_id,
                file,
                account_choices(self.s.conn, self.s.company_id, file.currency),
            )
            if choices:
                box.addItem(tr("— выберите счёт —"), None)
            else:  # an account of another IBAN or bank is not offered: add one, or its IBAN
                box.addItem(tr("— нет счёта с IBAN {iban} —", iban=file.iban), None)
            for choice in choices:
                box.addItem(f"{choice.account_code}  {choice.name}", choice)
            offer = offers.get(file.iban)
            if offer is not None:
                box.addItem(tr("+ новый счёт: {name}", name=offer.name), offer)
            fits = known.get(file.iban)
            if fits is None and place is not None and place in choices:
                fits = place  # opened from that account: the file is likely its
            free = [c for c in choices if not c.is_cash and c not in known.values()]
            if fits is not None and fits in choices:
                box.setCurrentIndex(choices.index(fits) + 1)
            elif offer is not None and not free:  # nothing to choose from: the new one
                box.setCurrentIndex(box.count() - 1)
            box.currentIndexChanged.connect(lambda *_: self.preview())
            grid.addWidget(box, n, 1)
            self.accounts[file.iban] = box
        grid.setColumnStretch(0, 1)
        self.root.addLayout(grid)

    def places(self) -> dict[str, BankPlace | NewFileAccount]:
        """IBAN -> the account chosen for its file, or the new one to make."""
        chosen = {}
        for iban, box in self.accounts.items():
            place = box.currentData()
            if place is not None:
                chosen[iban] = place
        return chosen

    def preview(self) -> None:
        """What the import would do, nothing written: the lines to check first."""
        self.rates.show()
        places = self.places()
        waiting = [f.file_name for f in self.files if f.iban not in places]
        try:
            seen = self.s.ledger.bank.preview_bank_files(self.s.company_id, self.files, places)
        except LedgerError as e:
            self.seen = None
            self._show_rows([], text=str(e))
            return
        self.seen = seen
        say(self.eqaime_note, self._eqaime_advice(seen), "warning")
        text = preview_summary(seen)
        if waiting:
            text = tr("Выберите счёт для: {files}.", files=", ".join(waiting)) + " " + text
        self._show_rows(drafts_first(seen.rows), text)

    def _eqaime_advice(self, seen: FileImported) -> str:
        """Senders the directory lacks and no e-qaimə of the file's months known: the
        names and the unpaid come from the portal — better loaded first (D205, D206)."""
        if not seen.unknown_parties or not self.files:
            return ""
        first = min(f.date_from for f in self.files)
        last = max(f.date_to for f in self.files)
        if eqaime_known(self.s.conn, self.s.company_id, first[:8] + "01", last):
            return ""
        return tr(
            "За {period} e-qaimə не загружены: контрагентов и неоплаченные программа берёт "
            "из них. Лучше сначала загрузить e-qaimə с портала, потом выписку.",
            period=date_range(first, last, "–"),
        )

    def _show_rows(self, rows: list[ImportRow], text: str) -> None:
        self.rows.blockSignals(True)
        self.rows.show_rows(rows, written=False)
        self.rows.blockSignals(False)
        self.fee_account.show_for(rows)
        self.status.setText(text)
        can = any(row.state != KNOWN for row in rows)
        self.post_button.setEnabled(can)
        self.drafts_button.setEnabled(can)
        self._show_balances()

    def write(self, post: bool) -> None:
        """The lines ticked into the books: posted when sure, or all of them drafts."""
        try:
            done = self.s.ledger.bank.import_bank_files(
                self.s.company_id, self.files, self.places(), take=self.rows.taken(), post=post
            )
        except LedgerError as e:
            self.status.setText(str(e))
            return
        self.imported = done
        if done.made:
            self.s.catalog.reload()  # the accounts the files brought
        self.rows.show_rows(drafts_first(done.rows), written=True)
        text = summary(done)
        if any(row.document_id is not None for row in done.rows):
            text += ". " + tr("Двойной щелчок по строке — открыть документ.")
        self.status.setText(text)
        for box in self.accounts.values():
            box.setEnabled(False)
        self.fee_account.setEnabled(False)
        self.rates.button.setVisible(False)
        self.post_button.setVisible(False)
        self.drafts_button.setVisible(False)
        self.close_button.setText(tr("Готово"))
        self._show_balances()
        self.openings.show(self.files, done.accounts)  # a start of the books to take

    def _show_balances(self) -> None:
        """Each account: the bank's balance at the file's end beside the books' — before
        writing, as they will be once the lines ticked are posted. A difference the drafts
        to check make is no alarm: it goes once they are posted."""
        done = self.imported or self.seen
        places = done.accounts if done is not None else {}
        texts, differs = [], False
        ticked = self.rows.rows(ticked_only=True)

        def net(state: str, place: BankPlace) -> int:
            return sum(
                r.op.net
                for r in ticked
                if r.state == state and isinstance(r.op, FileOperation) and r.op.place == place
            )

        for file in self.files:
            place = places.get(file.iban)
            if place is None:
                continue
            books = place_balance(self.s.conn, self.s.company_id, place, file.date_to)
            if self.imported is None:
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
                text += tr(" — разница {diff}", diff=format_minor(file.closing - books))
                text += self._why_differs(file, place)
            elif drafts:
                text += tr(
                    " — сойдётся, когда будут проведены черновики ({drafts})",
                    drafts=format_minor(drafts),
                )
            texts.append(text)
        text = ".\n".join(texts) + ("." if texts else "")
        say(self.balances, text, "warning" if differs else "secondary")

    def _why_differs(self, file: BankFile, place: BankPlace) -> str:
        """What a difference is made of, as far as the window knows: the books did not
        agree with the bank before the file's first day (an earlier statement is not
        loaded, the opening balance is not entered); lines of the file left out."""
        before = (date.fromisoformat(file.date_from) - timedelta(days=1)).isoformat()
        opening = place_balance(self.s.conn, self.s.company_id, place, before)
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
        ticked = self.rows.rows(ticked_only=True)
        left = [
            r
            for r in self.rows.rows()
            if isinstance(r.op, FileOperation)
            and r.op.place == place
            and (r.state == SKIPPED or (self.imported is None and r not in ticked))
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

    def _open_document(self, document_id: int) -> None:
        self.chosen_document = document_id
        self.accept()


def drafts_first(rows: list[ImportRow]) -> list[ImportRow]:
    """The lines to check above, the rest in the order of the files."""
    return sorted(rows, key=lambda row: row.state != DRAFT and not row.reason)


def preview_summary(seen: FileImported) -> str:
    if not (seen.posted or seen.drafts):
        return tr("Новых строк нет — запишутся только остатки дней по выписке.")
    text = tr(
        "Будет проведено {posted}, на проверку черновиками {drafts} (причина — в строке)",
        posted=seen.posted,
        drafts=seen.drafts,
    )
    if seen.known:
        text += tr(", уже есть {n}", n=seen.known)
    if seen.differ:
        text += tr(", сумма не как в банке: {n} (красные строки)", n=seen.differ)
    if seen.unknown_parties:
        text += tr(", контрагентов нет в справочнике: {n}", n=seen.unknown_parties)
    if seen.made:
        text += ", " + tr("новых счетов: {n}", n=seen.made)
    return text + ". " + tr("Снимите галочку с того, что загружать не нужно.")


def summary(done: FileImported) -> str:
    text = tr(
        "Из выписки: проведено {posted}, на проверку {drafts}",
        posted=done.posted,
        drafts=done.drafts,
    )
    if done.known:
        text += tr(", уже есть {n}", n=done.known)
    if done.differ:
        text += tr(", сумма не как в банке: {n} (красные строки)", n=done.differ)
    if done.skipped:
        text += tr(", не загружено {n} (строки сверху, причина — в строке)", n=done.skipped)
    if done.linked:
        text += tr(", введённых вручную связано {n}", n=done.linked)
    if done.unknown_parties:
        text += tr(", контрагентов нет в справочнике: {n}", n=done.unknown_parties)
    if done.made:
        text += ", " + tr("новых счетов: {n}", n=done.made)
    if not (done.posted or done.drafts or done.linked):
        text += tr(" — новых строк нет")
    return tr("Строк в файлах: {n}. ", n=len(done.rows)) + text
