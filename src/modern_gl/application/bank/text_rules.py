"""What a statement's line is by the words of its purpose (D305): a line without a VÖEN
and without an account of the books — a loan's interest, a card's purchase — says what it
is only in its text. The company answers once: «the purpose has these words — the account
is that»; the lines that waited go there and are posted, the next statement's lines go
there by themselves — with the subconto the rule names (D306: an expense's item), else
as the rule's last line had it. Words are compared as a search does (`i18n.fold`); of several rules
that fit, the longest words win. The rule is the book's (D277)."""

from __future__ import annotations

from dataclasses import dataclass, fields, replace

from modern_gl.application.bank.bulk_commands import BankBulkCommands
from modern_gl.application.bank.iban_rules import Answered
from modern_gl.application.bank.operations import (
    CUSTOMER,
    OTHER,
    SUPPLIER,
    BankLine,
    BankOperation,
    BankOperationInput,
    load_bank_operations,
)
from modern_gl.application.common import account_kinds
from modern_gl.domain.accounts import UNIDENTIFIED
from modern_gl.domain.errors import LedgerError, ValidationError
from modern_gl.i18n import fold, tr
from modern_gl.infrastructure.db import Connection, transaction

SHORTEST = 3  # letters: shorter words are in every purpose


@dataclass(frozen=True)
class TextRule:
    folded: str  # the words as searched — the rule's key
    text: str  # as typed
    account_id: int
    value_id: int | None = None  # the subconto the rule names (D306); None — as last time
    value_name: str = ""


def folded_words(text: str) -> str:
    """The words of a rule as they are searched: no case, one space between."""
    return " ".join(fold(text).split())


def text_rules(conn: Connection, company_id: int) -> list[TextRule]:
    """The rules, the longest words first — the first that fits is the one."""
    rows = conn.execute(
        "SELECT r.folded, r.text, r.account_id, r.value_id, COALESCE(v.name, '') AS name "
        "FROM bank_operation_text_accounts r LEFT JOIN subconto_values v "
        "ON v.company_id = r.company_id AND v.id = r.value_id "
        "WHERE r.company_id = ? ORDER BY LENGTH(r.folded) DESC, r.folded",
        (company_id,),
    )
    return [
        TextRule(r["folded"], r["text"], r["account_id"], r["value_id"], r["name"]) for r in rows
    ]


class TextRules:
    """The rules of a company read once — a load asks of every line."""

    def __init__(self, conn: Connection, company_id: int) -> None:
        self.conn, self.company_id = conn, company_id
        self.rules = text_rules(conn, company_id)
        self._before: dict[str, tuple[int | None, tuple[int | None, ...]]] = {}

    def of(self, memo: str) -> TextRule | None:
        if not self.rules:
            return None
        words = folded_words(memo)
        return next((rule for rule in self.rules if rule.folded in words), None)

    def of_line(self, kind: str, tin: str, counterparty: int | None, memo: str) -> TextRule | None:
        """The rule of a line a load brings: only of one nothing else says what it is —
        «что это», or a payment that names no VÖEN and nobody the directory knows."""
        nobody = kind in (SUPPLIER, CUSTOMER) and not tin and counterparty is None
        return self.of(memo) if kind == OTHER or nobody else None

    def subconto(self, rule: TextRule) -> tuple[int | None, tuple[int | None, ...]]:
        """Whom and what a line of the rule names: as last time, and the rule's own
        value at the place of its directory on the account (D306)."""
        party, subconto = self.last_time(rule)
        if rule.value_id is None:
            return party, subconto
        row = self.conn.execute(
            "SELECT a.sc1_kind_id, a.sc2_kind_id, a.sc3_kind_id, v.kind_id FROM accounts a "
            "JOIN subconto_values v ON v.company_id = a.company_id AND v.id = ? "
            "WHERE a.company_id = ? AND a.id = ?",
            (rule.value_id, self.company_id, rule.account_id),
        ).fetchone()
        kinds = account_kinds(row)
        before = (*subconto, None, None, None)[:3]
        named = tuple(
            rule.value_id if kind == row["kind_id"] else v
            for kind, v in zip(kinds, before, strict=True)
        )
        return party, named

    def last_time(self, rule: TextRule) -> tuple[int | None, tuple[int | None, ...]]:
        """Whom and what the latest posted line of the rule named: the counterparty and
        the subconto (an expense's item, the bank that lent). Nothing posted yet — none:
        the first line a person completes."""
        if rule.folded in self._before:
            return self._before[rule.folded]
        rows = self.conn.execute(
            "SELECT o.counterparty_id, l.sc1, l.sc2, l.sc3, d.memo FROM bank_operations o "
            "JOIN documents d ON d.company_id = o.company_id AND d.id = o.document_id "
            "JOIN bank_operation_lines l ON l.company_id = o.company_id "
            "AND l.operation_id = o.id "
            "WHERE o.company_id = ? AND l.account_id = ? AND d.status = 'posted' "
            "ORDER BY d.doc_date DESC, d.number DESC, l.line_no LIMIT 300",
            (self.company_id, rule.account_id),
        )
        for r in rows:
            if rule.folded in folded_words(r["memo"]):
                found = (r["counterparty_id"], (r["sc1"], r["sc2"], r["sc3"]))
                self._before[rule.folded] = found  # a miss is asked again: it may come
                return found
        return None, ()


def waiting_for_text(conn: Connection, company_id: int) -> dict[int, tuple[int, str]]:
    """The operations nobody said what they are, each with its document and purpose: the drafts that
    wait for an account or for a counterparty the bank gave no VÖEN of (in one part), and
    those of the open period a load posted onto the unidentified account (D184)."""
    rows = conn.execute(
        "SELECT o.id, o.document_id, d.memo FROM bank_operations o "
        "JOIN documents d ON d.company_id = o.company_id AND d.id = o.document_id "
        "JOIN companies c ON c.id = o.company_id "
        "WHERE o.company_id = :c AND ("
        " (d.status = 'draft' AND (SELECT COUNT(*) FROM bank_operation_lines l "
        "   WHERE l.company_id = o.company_id AND l.operation_id = o.id) <= 1 "
        "  AND ((o.kind = :other AND NOT EXISTS (SELECT 1 FROM bank_operation_lines l "
        "         WHERE l.company_id = o.company_id AND l.operation_id = o.id "
        "         AND l.account_id IS NOT NULL)) "
        "    OR (o.kind IN (:supplier, :customer) AND o.counterparty_id IS NULL "
        "        AND o.party_tin = ''))) "
        " OR (d.status = 'posted' AND (c.closed_through IS NULL OR d.doc_date > c.closed_through)"
        "  AND EXISTS (SELECT 1 FROM bank_operation_lines l "
        "    JOIN account_roles r ON r.company_id = l.company_id AND r.account_id = l.account_id "
        "    WHERE l.company_id = o.company_id AND l.operation_id = o.id AND r.role = :role))) "
        "ORDER BY d.doc_date, d.number",
        {
            "c": company_id,
            "other": OTHER,
            "supplier": SUPPLIER,
            "customer": CUSTOMER,
            "role": UNIDENTIFIED,
        },
    )
    return {r["id"]: (r["document_id"], r["memo"]) for r in rows}


def lines_with_words(conn: Connection, company_id: int, text: str) -> list[int]:
    """The operations that wait and have the words in their purpose."""
    words = folded_words(text)
    return [
        op
        for op, (_, memo) in waiting_for_text(conn, company_id).items()
        if words in folded_words(memo)
    ]


class BankTextRuleCommands(BankBulkCommands):
    def set_text_account(
        self, company_id: int, text: str, account_id: int | None, value_id: int | None = None
    ) -> None:
        """The GL account of the lines whose purpose has the words; None — no rule.
        `value_id` — the subconto the rule names (D306), of a directory the account
        keeps; None — the one the rule had, while the account still keeps its directory."""
        words = folded_words(text)
        if len(words) < SHORTEST:
            raise ValidationError(
                tr("Слова из назначения — не короче {n} букв", n=SHORTEST),
            )
        with transaction(self.conn):
            row = self.conn.execute(
                "SELECT account_id, value_id FROM bank_operation_text_accounts "
                "WHERE company_id = ? AND folded = ?",
                (company_id, words),
            ).fetchone()
            was = (row["account_id"], row["value_id"]) if row else (None, None)
            if account_id is not None:
                acc = self._account(company_id, account_id)
                if acc["is_group"] or not acc["active"]:
                    raise ValidationError(tr("Нужен активный счёт проводок"))
                kinds = account_kinds(acc)
                if value_id is not None:
                    if self._subconto_value(company_id, value_id)["kind_id"] not in kinds:
                        raise ValidationError(tr("У счёта нет такого справочника"))
                elif was[1] is not None:  # the rule's own value stays while it fits
                    kept = self._subconto_value(company_id, was[1])["kind_id"] in kinds
                    value_id = was[1] if kept else None
            if was == (account_id, value_id if account_id is not None else None):
                return
            self.conn.execute(
                "DELETE FROM bank_operation_text_accounts WHERE company_id = ? AND folded = ?",
                (company_id, words),
            )
            if account_id is not None:
                self.conn.execute(
                    "INSERT INTO bank_operation_text_accounts "
                    "(company_id, folded, text, account_id, value_id) VALUES (?, ?, ?, ?, ?)",
                    (company_id, words, " ".join(text.split()), account_id, value_id),
                )
            self._audit(
                company_id,
                "bank_account_rule",
                0,
                "update",
                {"text": words, "account": was[0], "value": was[1]},
            )

    def answer_text(
        self, company_id: int, text: str, account_id: int, value_id: int | None = None
    ) -> Answered:
        """«В назначении такие слова — это счёт такой-то»: the rule from now on, and the
        lines that waited with these words go to the account and are posted — «Прочее»,
        with the subconto the rule names (`value_id`, D306), else of its last line. A
        person said what they are, nobody looked at each: the statement marks them. One
        that lacks something stays as it was — a draft a draft, with the account — and
        says what it lacks."""
        with transaction(self.conn):
            self.set_text_account(company_id, text, account_id, value_id)
        rules = TextRules(self.conn, company_id)
        rule = next(r for r in rules.rules if r.folded == folded_words(text))
        ids = lines_with_words(self.conn, company_id, text)
        posted = 0
        for op in load_bank_operations(self.conn, company_id, ids).values():
            party, subconto = rules.subconto(rule)
            line = BankLine(account_id, op.bank_amount or op.total, subconto)
            data = replace(_typed(op), kind=OTHER, counterparty_id=party, lines=(line,))
            try:
                with transaction(self.conn):
                    self.save_bank_operation(company_id, data, op.id, post=True)
                    self._set_note(company_id, op.id, "")
            except LedgerError as e:  # a closed period, a subconto the account asks for
                with transaction(self.conn):
                    if op.status == "draft":
                        self.save_bank_operation(company_id, data, op.id, post=False)
                    self._set_note(company_id, op.id, str(e))
                continue
            posted += 1
        return Answered(len(ids), posted)


def _typed(op: BankOperation) -> BankOperationInput:
    return BankOperationInput(**{f.name: getattr(op, f.name) for f in fields(BankOperationInput)})
