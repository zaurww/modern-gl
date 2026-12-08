"""Documents: drafts, posting and corrections."""

from __future__ import annotations

from collections.abc import Callable, Sequence
from datetime import date

from modern_gl.application.common import now, with_reason
from modern_gl.application.ledger.inputs import PostingInput
from modern_gl.application.ledger.posting_record import INSERT_POSTING, PostingRecord
from modern_gl.application.ledger.validation import PostingChecks
from modern_gl.application.queries import DocumentOwner, document_owner, journal_drafts
from modern_gl.domain.dates import iso_date
from modern_gl.domain.errors import (
    LedgerError,
    NotFoundError,
    ValidationError,
)
from modern_gl.i18n import tr, trd
from modern_gl.infrastructure.db import (
    IntegrityError,
    Row,
    insert,
    is_reference_error,
    transaction,
)

# What a module tells the user when the journal refuses one of its GL documents:
# (role, the GL document's number, the module document's number or None) -> text. A module
# adds its own words on import (explain_owner); the refusal itself comes from the
# document_owners view and never depends on them.
OwnerText = Callable[[str, int, int | None], str]
OWNER_TEXTS: dict[str, OwnerText] = {}


def explain_owner(module: str, text: OwnerText) -> None:
    """Register a module's words for a refusal to change its GL document (see OWNER_TEXTS);
    the module calls it on import."""
    OWNER_TEXTS[module] = text


def _owner_text(role: str, number: int, owner: DocumentOwner) -> str:
    text = OWNER_TEXTS.get(owner.module)
    if text is not None:
        return text(role, number, owner.number)
    if role == "uses":
        return tr(
            "документ №{n} используется в другом разделе: сначала уберите его оттуда", n=number
        )
    return tr(
        "проводки документа №{n} созданы в другом разделе программы; исправьте их там", n=number
    )


class DocumentCommands(PostingChecks):
    """Use cases of GL documents: drafts, posting, unposting, deleting and storno (D5, D19,
    D32). Each is one transaction; a document a module owns is refused here."""

    def create_draft(
        self,
        company_id: int,
        doc_date: date | str,
        postings: Sequence[PostingInput],
        memo: str = "",
        layer: str = "common",
    ) -> int:
        """A new draft with its postings (amounts in manat, see PostingInput); returns its id.
        A malformed amount is a ValidationError naming the line; the accounting checks run
        when it is posted. Audited."""
        with transaction(self.conn):
            doc_id = self._insert_document(company_id, doc_date, memo, layer)
            self._insert_postings(company_id, doc_id, postings)
            self._show_books_for(company_id, layer)
            self._audit(company_id, "document", doc_id, "create_draft", {})
        return doc_id

    def update_draft(
        self,
        company_id: int,
        doc_id: int,
        doc_date: date | str,
        postings: Sequence[PostingInput],
        memo: str = "",
        layer: str = "common",
    ) -> None:
        """Replace a draft's date, memo, layer and postings. ValidationError for a posted
        document or one a module made. Audited."""
        with transaction(self.conn):
            doc = self._document(company_id, doc_id)
            self._require_not_module_document(company_id, doc)
            self._require_draft(doc)
            self.conn.execute(
                "UPDATE documents SET doc_date = ?, memo = ?, layer_id = ? "
                "WHERE company_id = ? AND id = ?",
                (iso_date(doc_date), memo, self._layer_id(company_id, layer), company_id, doc_id),
            )
            self.conn.execute(
                "DELETE FROM postings WHERE company_id = ? AND document_id = ?",
                (company_id, doc_id),
            )
            self._insert_postings(company_id, doc_id, postings)
            self._show_books_for(company_id, layer)
            self._audit(company_id, "document", doc_id, "update_draft", {})

    def delete_draft(self, company_id: int, doc_id: int) -> None:
        """Delete a draft (a posted document must be unposted first: ValidationError)."""
        with transaction(self.conn):
            self._require_draft(self._document(company_id, doc_id))
            self.delete_document(company_id, doc_id)

    def unpost(self, company_id: int, doc_id: int, reason: str = "") -> None:
        """Turn a posted document back into an editable draft (open period only).

        The audit trail keeps the full posted content and why it was done (`reason`).
        A red-storno document cannot be unposted — delete it instead; a reversed document
        needs its storno deleted first.
        """
        with transaction(self.conn):
            doc = self._document(company_id, doc_id)
            self._require_not_module_document(company_id, doc)
            if doc["status"] != "posted":
                raise ValidationError(tr("документ №{n} не проведён", n=doc["number"]))
            if doc["reversal_of"] is not None:
                raise ValidationError(
                    tr("сторно №{n} нельзя распровести, его можно только удалить", n=doc["number"])
                )
            self._require_changeable(company_id, doc)
            snapshot = self._snapshot(doc)
            self._to_draft(company_id, doc_id)
            self._audit(company_id, "document", doc_id, "unpost", with_reason(snapshot, reason))

    def unpost_documents(self, company_id: int, doc_ids: list[int], reason: str = "") -> None:
        """Several posted documents back to drafts in one scenario («Отменить» of «Провести
        все»): one refused — none is unposted."""
        with transaction(self.conn):
            for doc_id in doc_ids:
                self.unpost(company_id, doc_id, reason)

    def repost(
        self,
        company_id: int,
        doc_id: int,
        doc_date: date | str,
        postings: Sequence[PostingInput],
        memo: str = "",
        layer: str = "common",
        reason: str = "",
    ) -> None:
        """Edit a posted document in place, as in 1C: the new content is posted atomically
        and keeps the number; the audit trail keeps the old content and why it was changed
        (`reason`, when told)."""
        with transaction(self.conn):
            doc = self._document(company_id, doc_id)
            self._require_not_module_document(company_id, doc)
            if doc["status"] != "posted":
                raise ValidationError(tr("документ №{n} не проведён", n=doc["number"]))
            if doc["reversal_of"] is not None:
                raise ValidationError(
                    tr("сторно №{n} нельзя изменить, его можно только удалить", n=doc["number"])
                )
            self._require_changeable(company_id, doc)
            snapshot = self._snapshot(doc)
            self._rewrite(company_id, doc_id, doc_date, postings, memo, layer)
            self._show_books_for(company_id, layer)
            self._audit(company_id, "document", doc_id, "repost", with_reason(snapshot, reason))

    def rewrite_linked(
        self,
        company_id: int,
        doc_id: int,
        doc_date: date | str,
        postings: Sequence[PostingInput],
        memo: str = "",
    ) -> None:
        """Replace the postings of a document a module (the warehouse) created, keeping its
        number. Only the module calls this; the journal refuses to touch such documents."""
        with transaction(self.conn):
            doc = self._document(company_id, doc_id)
            if doc["status"] == "posted" and self._same_content(doc, doc_date, postings, memo):
                return  # a recalculation that changed nothing leaves no trace
            self._require_changeable(company_id, doc)
            snapshot = self._snapshot(doc)
            self._rewrite(company_id, doc_id, doc_date, postings, memo, doc["layer"])
            self._audit(company_id, "document", doc_id, "repost", snapshot)

    def _same_content(
        self,
        doc: Row,
        doc_date: date | str,
        postings: Sequence[PostingInput],
        memo: str,
    ) -> bool:
        if doc["doc_date"] != iso_date(doc_date) or doc["memo"] != memo:
            return False
        stored = [
            PostingRecord.from_row(p) for p in self._posting_rows(doc["company_id"], doc["id"])
        ]
        try:
            wanted = [PostingRecord.from_input(p, n) for n, p in enumerate(postings, start=1)]
        except (TypeError, ValueError, ValidationError):
            return False
        return stored == wanted

    def _posting_rows(self, company_id: int, doc_id: int) -> list[Row]:
        return self.conn.execute(
            "SELECT * FROM postings WHERE company_id = ? AND document_id = ? ORDER BY line_no",
            (company_id, doc_id),
        ).fetchall()

    def _rewrite(
        self,
        company_id: int,
        doc_id: int,
        doc_date: date | str,
        postings: Sequence[PostingInput],
        memo: str,
        layer: str,
    ) -> None:
        # immutability triggers let a posted document change only by becoming a draft first
        self._to_draft(company_id, doc_id)
        self.conn.execute(
            "UPDATE documents SET doc_date = ?, memo = ?, layer_id = ? "
            "WHERE company_id = ? AND id = ?",
            (iso_date(doc_date), memo, self._layer_id(company_id, layer), company_id, doc_id),
        )
        self.conn.execute(
            "DELETE FROM postings WHERE company_id = ? AND document_id = ?", (company_id, doc_id)
        )
        self._insert_postings(company_id, doc_id, postings)
        self._post(company_id, doc_id)

    def delete_document(self, company_id: int, doc_id: int, reason: str = "") -> None:
        """Delete a draft, or a posted document in an open period. Audited with its content
        and why it was done (`reason`).

        Deleting a storno brings the reversed document back to normal.
        """
        with transaction(self.conn):
            doc = self._document(company_id, doc_id)
            self._require_not_module_document(company_id, doc)
            if doc["status"] == "posted":
                self._require_changeable(company_id, doc)
            snapshot = self._snapshot(doc)
            if doc["status"] == "posted":  # immutability triggers allow only this path
                self._to_draft(company_id, doc_id)
            self.conn.execute(
                "DELETE FROM documents WHERE company_id = ? AND id = ?", (company_id, doc_id)
            )
            self._audit(company_id, "document", doc_id, "delete", with_reason(snapshot, reason))

    def require_changeable(self, company_id: int, doc_id: int) -> None:
        """Refuse, with the user's words, what deleting or unposting this document would
        refuse: a module asks before it changes the rows it built the document from (the
        file refuses those rows of a closed period too, in words for nobody — 0053)."""
        doc = self._document(company_id, doc_id)
        if doc["status"] == "posted":
            self._require_changeable(company_id, doc)

    def _require_changeable(self, company_id: int, doc: Row) -> None:
        self._require_open_period(
            company_id, doc, ". " + tr("Исправьте его сторно в открытом периоде.")
        )
        user = document_owner(self.conn, company_id, doc["id"], "uses")
        if user is not None:
            raise ValidationError(_owner_text("uses", doc["number"], user))
        storno = self.conn.execute(
            "SELECT number FROM documents WHERE company_id = ? AND reversal_of = ?",
            (company_id, doc["id"]),
        ).fetchone()
        if storno is not None:
            raise ValidationError(
                tr(
                    "документ №{n} сторнирован документом №{m}: сначала удалите сторно",
                    n=doc["number"],
                    m=storno["number"],
                )
            )

    def _require_not_module_document(self, company_id: int, doc: Row) -> None:
        """Postings a module made (warehouse, currency conversion, bank) are corrected there."""
        owner = document_owner(self.conn, company_id, doc["id"])
        if owner is not None:
            raise ValidationError(_owner_text("made", doc["number"], owner))

    def _snapshot(self, doc: Row) -> dict[str, object]:
        """Everything needed to see later what a removed / unposted document contained."""
        postings = [
            {"line_no": p["line_no"], **PostingRecord.from_row(p).as_dict()}
            for p in self._posting_rows(doc["company_id"], doc["id"])
        ]
        header = {
            k: doc[k]
            for k in ("number", "doc_date", "memo", "status", "layer", "reversal_of", "posted_at")
        }
        return {**header, "postings": postings}

    def post(self, company_id: int, doc_id: int) -> None:
        """Post a draft: its postings are checked (balanced accounts, subconto, currency) and
        the period must be open — ValidationError / PeriodClosedError otherwise; a draft
        a module made is posted there. Audited."""
        with transaction(self.conn):
            self._require_not_module_document(company_id, self._document(company_id, doc_id))
            self._post(company_id, doc_id)

    def update_and_post(
        self,
        company_id: int,
        doc_id: int,
        doc_date: date | str,
        postings: Sequence[PostingInput],
        memo: str = "",
        layer: str = "common",
    ) -> None:
        """A draft saved with its edits and posted at once: all or nothing (a draft
        that does not post keeps what it had)."""
        with transaction(self.conn):
            self.update_draft(company_id, doc_id, doc_date, postings, memo, layer)
            self._post(company_id, doc_id)

    def post_drafts(
        self, company_id: int, day: date | str
    ) -> tuple[list[int], list[tuple[int, str]]]:
        """«Провести все» (D86): the journal's drafts dated up to the day, each in its own
        transaction; one that does not post stays a draft. Returns the ids posted, and
        (number, why) of those left."""
        posted: list[int] = []
        left: list[tuple[int, str]] = []
        for doc_id in journal_drafts(self.conn, company_id, day):
            try:
                self.post(company_id, doc_id)
            except LedgerError as e:
                left.append((self._document(company_id, doc_id)["number"], str(e)))
            else:
                posted.append(doc_id)
        return posted, left

    def posting_problem(self, company_id: int, doc_id: int) -> str | None:
        """Why the draft would not post — the checks of posting, nothing written; None: it
        would. For whoever prepares drafts for a person to post (the assistant, D84)."""
        doc = self._document(company_id, doc_id)
        try:
            self._require_draft(doc)
            self._validate_for_posting(company_id, doc)
        except LedgerError as e:
            return str(e)
        return None

    def post_new(
        self,
        company_id: int,
        doc_date: date | str,
        postings: Sequence[PostingInput],
        memo: str = "",
        layer: str = "common",
    ) -> int:
        """Create and post a document in one atomic step."""
        with transaction(self.conn):
            doc_id = self._insert_document(company_id, doc_date, memo, layer)
            self._insert_postings(company_id, doc_id, postings)
            self._show_books_for(company_id, layer)
            self._post(company_id, doc_id)
        return doc_id

    def reverse(
        self, company_id: int, doc_id: int, doc_date: date | str, memo: str | None = None
    ) -> int:
        """Red storno: a new posted document with the same postings and negated amounts."""
        with transaction(self.conn):
            orig = self._document(company_id, doc_id)
            self._require_not_module_document(company_id, orig)
            if orig["status"] != "posted":
                raise ValidationError(tr("документ №{n} не проведён", n=orig["number"]))
            if orig["reversal_of"] is not None:
                raise ValidationError(tr("документ №{n} сам является сторно", n=orig["number"]))
            if self.conn.execute(
                "SELECT 1 FROM documents WHERE company_id = ? AND reversal_of = ?",
                (company_id, doc_id),
            ).fetchone():
                raise ValidationError(tr("документ №{n} уже сторнирован", n=orig["number"]))
            new_id = self._insert_document(
                company_id,
                doc_date,
                memo if memo is not None else trd("Сторно документа №{n}", n=orig["number"]),
                orig["layer"],
                reversal_of=doc_id,
            )
            self._insert_records(
                company_id,
                new_id,
                [
                    PostingRecord.from_row(p).negated()
                    for p in self._posting_rows(company_id, doc_id)
                ],
            )
            self._post(company_id, new_id)
        return new_id

    def _insert_document(
        self,
        company_id: int,
        doc_date: date | str,
        memo: str,
        layer: str,
        reversal_of: int | None = None,
    ) -> int:
        self._company(company_id)
        number = self.conn.execute(  # a counter, so numbers are never reused after deletion
            "UPDATE companies SET last_number = last_number + 1 WHERE id = ? RETURNING last_number",
            (company_id,),
        ).fetchone()[0]
        return insert(
            self.conn,
            "INSERT INTO documents (company_id, number, doc_date, memo, status, layer_id, "
            "reversal_of, created_at) VALUES (?, ?, ?, ?, 'draft', ?, ?, ?)",
            (
                company_id,
                number,
                iso_date(doc_date),
                memo,
                self._layer_id(company_id, layer),
                reversal_of,
                now(),
            ),
        )

    def _insert_postings(
        self, company_id: int, doc_id: int, postings: Sequence[PostingInput]
    ) -> None:
        self._insert_records(
            company_id,
            doc_id,
            [PostingRecord.from_input(p, line_no) for line_no, p in enumerate(postings, start=1)],
        )

    def _insert_records(
        self, company_id: int, doc_id: int, records: Sequence[PostingRecord]
    ) -> None:
        if not records:  # a draft without postings (a file of an older schema has no new columns)
            return
        try:
            self.conn.executemany(
                INSERT_POSTING,
                [
                    (company_id, doc_id, line_no, *record.params())
                    for line_no, record in enumerate(records, start=1)
                ],
            )
        except IntegrityError as e:
            if not is_reference_error(e):  # a check or a trigger says what it is itself
                raise
            raise ValidationError(
                tr("счёт, субконто или валюта не существует или принадлежит другой компании")
            ) from e

    def _post(self, company_id: int, doc_id: int) -> None:
        doc = self._document(company_id, doc_id)
        self._require_draft(doc)
        self._validate_for_posting(company_id, doc)
        self.conn.execute(
            "UPDATE documents SET status = 'posted', posted_at = ? WHERE company_id = ? AND id = ?",
            (now(), company_id, doc_id),
        )
        action = "reverse" if doc["reversal_of"] is not None else "post"
        self._audit(
            company_id,
            "document",
            doc_id,
            action,
            {"number": doc["number"], "reversal_of": doc["reversal_of"]},
        )

    def _require_draft(self, doc: Row) -> None:
        if doc["status"] != "draft":
            raise ValidationError(tr("документ №{n} уже проведён и не изменяется", n=doc["number"]))

    def _document(self, company_id: int, doc_id: int) -> Row:
        row = self.conn.execute(
            "SELECT d.*, l.code AS layer FROM documents d JOIN layers l ON l.id = d.layer_id "
            "WHERE d.company_id = ? AND d.id = ?",
            (company_id, doc_id),
        ).fetchone()
        if row is None:
            raise NotFoundError(tr("документ {id} не найден", id=doc_id))
        return row

    def _layer_id(self, company_id: int, code: str) -> int:
        row = self.conn.execute(
            "SELECT id FROM layers WHERE company_id = ? AND code = ?", (company_id, code)
        ).fetchone()
        if row is None:
            raise NotFoundError(tr("слой {code} не найден", code=code))
        return row["id"]

    def _show_books_for(self, company_id: int, layer: str) -> None:
        """A document entered in an adjustment layer turns the parallel books on (D63):
        the scenario that creates or changes such a document says so, nothing else does."""
        if layer != "common":
            self.conn.execute("UPDATE companies SET parallel_books = 1 WHERE id = ?", (company_id,))
