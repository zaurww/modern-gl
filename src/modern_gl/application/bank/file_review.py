"""A bank's statement file looked through before it is loaded (D290, D293): not line by
line but by decision. Whose money it is — by the VÖEN (the bank's spelling of a name is
often wrong; the VÖEN is not); without one — by the name. What needs no counterparty — the
bank's fee, salary, a transfer between the company's accounts, a conversion, a tax by its
budget code — is one decision a kind. An account in a currency is apart: its money is not
added to manat.

What a person says of a decision — the kind, the account, «all right» — the import takes
(`FileSaid`); a question nobody answered is not posted on a guess: it waits as a draft
(D292)."""

from __future__ import annotations

from collections.abc import Collection, Mapping, Sequence
from dataclasses import dataclass, field, replace

from modern_gl.application.bank.check_commands import BankCheckCommands
from modern_gl.application.bank.file_import import (
    CONVERSION,
    FileOperation,
    budget_code,
    lines_in_books,
)
from modern_gl.application.bank.import_commands import BankImportCommands
from modern_gl.application.bank.import_review import (
    Doubts,
    Grouping,
    Known,
    ReviewGroup,
    known_before,
    review,
)
from modern_gl.application.bank.imported import POSTED, ImportedOperation, ImportRow
from modern_gl.application.bank.operation_types import OperationType, operation_type
from modern_gl.application.bank.operations import (
    CUSTOMER,
    FEE,
    IN,
    KIND_NAMES,
    OTHER,
    OUT,
    SALARY,
    SUPPLIER,
    TAX,
    TRANSFER,
)
from modern_gl.domain.errors import ValidationError
from modern_gl.i18n import N_, fold, tr
from modern_gl.infrastructure.db import Connection

# what is nobody's money: one decision a kind, nothing asked of a counterparty
NO_PARTY = (FEE, SALARY, TRANSFER, CONVERSION, TAX)
FIXED = (TRANSFER, CONVERSION)  # what a person cannot call another kind: the accounts say it
# what a line of a statement may be said to be, by the way of its money
KIND_WORDS = {
    IN: (
        (CUSTOMER, N_("Оплата покупателя")),
        (SUPPLIER, N_("Возврат от поставщика")),
        (OTHER, N_("Прочее")),
    ),
    OUT: (
        (SUPPLIER, N_("Оплата поставщику")),
        (CUSTOMER, N_("Возврат покупателю")),
        (TAX, N_("Налоги")),
        (SALARY, N_("Зарплата")),
        (FEE, N_("Комиссия банка")),
        (OTHER, N_("Прочее")),
    ),
}
FILE_KINDS = (SUPPLIER, CUSTOMER, TAX, SALARY, FEE, OTHER)
FILE_DOUBTS = Doubts(
    both_roles={
        IN: N_(
            "Этой фирме вы и платите: приход считаем оплатой покупателя. "
            "Если это возврат от поставщика — смените вид"
        ),
        OUT: N_(
            "Эта фирма и сама платит вам: расход считаем оплатой поставщику. "
            "Если это возврат покупателю — смените вид"
        ),
    },
    unusual={
        (SUPPLIER, IN): N_("Поставщик вернул деньги? Если это платит покупатель — смените вид"),
        (CUSTOMER, OUT): N_("Возврат покупателю? Если это оплата поставщику — смените вид"),
    },
)


def file_kinds(direction: str) -> list[tuple[str, str]]:
    """The kinds a line of a statement may be, each with its words."""
    return [(kind, tr(words)) for kind, words in KIND_WORDS[direction]]


def _found(op: ImportedOperation) -> str:
    """What the file itself says the line is — before a person said another kind."""
    return getattr(op, "found", "") or op.kind


def file_party(op: ImportedOperation) -> str:
    """Whose money the line is, as the books know a counterparty; "" — nobody's."""
    if _found(op) in NO_PARTY:
        return ""
    return op.tin or fold(" ".join(op.name.split()))


def file_key(op: ImportedOperation) -> str:
    """The decision a line is of: its counterparty (the kind, when it has none; a tax —
    its budget code), the currency of a currency account before it, the way after."""
    kind = _found(op)
    if kind == TAX:
        code = budget_code(op.memo)
        who = f"tax:{code}" if code else f"kind:{TAX}"
    else:
        who = file_party(op) or f"kind:{kind}"
    currency = getattr(getattr(op, "place", None), "currency", "")
    return f"{currency}/{who}|{op.direction}" if currency else f"{who}|{op.direction}"


def group_title(op: ImportedOperation) -> str:
    """How a decision without a counterparty is called: its kind (a tax — with the budget
    code); "" — by the counterparty's name. A currency account's — with the currency."""
    kind = _found(op)
    title = ""
    if kind == CONVERSION:
        title = tr("Конвертация валюты")
    elif kind == TAX:
        code = budget_code(op.memo)
        title = f"{tr(KIND_NAMES[TAX])} · {code}" if code else tr(KIND_NAMES[TAX])
    elif kind in NO_PARTY:
        title = tr(KIND_NAMES[kind])
    return title


def is_fixed(op: ImportedOperation) -> bool:
    """A transfer or a conversion: the company's accounts say what it is, not a person."""
    return _found(op) in FIXED


BY_FILE = Grouping(file_key, file_party)


def file_known(conn: Connection, company_id: int) -> Known:
    """What the books knew before the files: a statement was loaded before — a new
    counterparty is news."""
    return known_before(conn, company_id, bool(lines_in_books(conn, company_id)))


def file_review(rows: Sequence[ImportRow], known: Known) -> list[ReviewGroup]:
    """The files' new lines by decision, the doubtful first (D290)."""
    return review(rows, known, FILE_DOUBTS, BY_FILE)


@dataclass(frozen=True)
class FileSaid:
    """What a person said of the load, by decision (`file_key`): the GL account, the kind
    (a nature, or the id of the company's own kind, D282), the doubts answered —
    `confirmed` — and those nobody answered — `hold`: the key → why its lines wait."""

    accounts: Mapping[str, int] = field(default_factory=dict[str, int])
    kinds: Mapping[str, str | int] = field(default_factory=dict[str, "str | int"])
    confirmed: Collection[str] = ()
    hold: Mapping[str, str] = field(default_factory=dict[str, str])


@dataclass(frozen=True)
class FileChoice:
    """What was said of one line."""

    account: int | None = None  # the GL account, over the one the import finds
    type_id: int | None = None  # the company's own kind
    held: str = ""  # the doubt nobody answered: the line waits as a draft (D292)
    confirmed: bool = False  # «all right»: what only asked to be looked at is posted


class FileSaidCommands(BankImportCommands, BankCheckCommands):
    _file_said: FileSaid = FileSaid()
    _file_types: Mapping[str, OperationType] = {}

    def _file_kinds_said(
        self, company_id: int, ops: Sequence[FileOperation], kinds: Mapping[str, str | int]
    ) -> tuple[list[FileOperation], dict[str, OperationType]]:
        """The lines with the kind a person said of their decision — what the file found
        is kept (`found`): the decision stays the same one — and the company's own kinds
        said, by decision."""
        natures: dict[str, str] = {}
        own: dict[str, OperationType] = {}
        for key, kind in kinds.items():
            if isinstance(kind, int):
                own[key] = operation_type(self.conn, company_id, kind)
                natures[key] = own[key].nature
            else:
                natures[key] = kind
        if any(nature not in FILE_KINDS for nature in natures.values()):
            raise ValidationError(tr("Неверный тип операции"))
        out = []
        for op in ops:
            nature = natures.get(file_key(op))
            if nature is None or nature == op.kind or op.kind in FIXED:
                out.append(op)
            else:
                out.append(replace(op, kind=nature, found=op.kind))
        return out, own

    def _file_choice(self, company_id: int, op: FileOperation) -> FileChoice:
        said, key = self._file_said, file_key(op)
        own = self._file_types.get(key)
        account = said.accounts.get(key)
        if account is None and own is not None:
            account = own.account_id
        if account is not None:
            self._account(company_id, account)  # the company's own: else NotFoundError
        return FileChoice(
            account, own.id if own else None, said.hold.get(key, ""), key in said.confirmed
        )

    def _typed_row(
        self, company_id: int, row: ImportRow, kind: str, type_id: int | None
    ) -> ImportRow:
        """The row with what its operation is in the books; the company's own kind kept."""
        if type_id is not None and row.document_id is not None:
            self.conn.execute(
                "INSERT INTO bank_operation_typed (company_id, operation_id, type_id) "
                "SELECT company_id, id, ? FROM bank_operations "
                "WHERE company_id = ? AND document_id = ?",
                (type_id, company_id, row.document_id),
            )
        return replace(row, kind=kind, type_id=type_id)

    def _mark_file_sure(
        self, company_id: int, rows: Sequence[ImportRow], keys: Collection[str]
    ) -> None:
        """A person looked through the load: what there was no doubt of, or the doubt was
        answered, is marked checked (D180)."""
        documents = {r.document_id for r in rows if r.state == POSTED and file_key(r.op) in keys}
        operations = self.conn.execute(
            "SELECT id, document_id FROM bank_operations WHERE company_id = ?", (company_id,)
        ).fetchall()
        self.mark_checked(
            company_id, [r["id"] for r in operations if r["document_id"] in documents], True
        )
