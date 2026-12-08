"""«Оформить возврат»: what is still to return of a purchase (sale) and at what price —
a rule of the books, not of the window that shows it."""

from __future__ import annotations

from dataclasses import dataclass

from modern_gl.application.inventory.posting import PostingCommands
from modern_gl.domain.money import round_ratio


@dataclass(frozen=True)
class ReturnableLine:
    """A line still to return: the quantity left (millionths), its price and ƏDV without
    a lost kopeck, the party of the document and the line it returns."""

    item_id: int
    warehouse_id: int | None
    quantity: int
    amount: int
    vat_amount: int
    offset_account_id: int | None
    offset_subconto: tuple[int | None, int | None, int | None]
    returned_line_id: int


class ReturnFillingCommands(PostingCommands):
    def return_lines(self, company_id: int, document_id: int) -> list[ReturnableLine]:
        """The goods lines of a posted purchase (sale) not yet returned in full: all that
        is left, at what is left of the line's price and ƏDV (3 for 100.00, one returned
        at 33.33 → 2 for 66.67). Services are not returned."""
        result = []
        for line in self.load_document(company_id, document_id).lines:
            if line.item_id is None or not line.quantity:
                continue
            left = self.returnable(company_id, line.id)
            if left <= 0:
                continue
            returned = self.conn.execute(
                """
                SELECT COALESCE(SUM(l.amount), 0) AS amount,
                       COALESCE(SUM(l.vat_amount), 0) AS vat
                FROM inventory_returns r
                JOIN inventory_lines l ON l.company_id = r.company_id AND l.id = r.line_id
                JOIN inventory_documents d ON d.company_id = r.company_id
                 AND d.id = r.document_id AND d.status = 'posted'
                WHERE r.company_id = ? AND r.returned_line_id = ?
                """,
                (company_id, line.id),
            ).fetchone()
            result.append(
                ReturnableLine(
                    line.item_id,
                    line.warehouse_id,
                    left,
                    _rest(line.amount, returned["amount"], left, line.quantity),
                    _rest(line.vat_amount, returned["vat"], left, line.quantity),
                    line.offset_account_id,
                    line.offset_subconto,
                    line.id,
                )
            )
        return result


def _rest(total: int, returned: int, left: int, quantity: int) -> int:
    """What is left of a line's amount for the rest of its quantity: the amount less the
    returns before; its share by quantity when those returns took more than theirs."""
    rest = total - returned
    return rest if rest > 0 else round_ratio(total * left, quantity)
