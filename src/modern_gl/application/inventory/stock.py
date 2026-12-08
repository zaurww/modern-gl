"""The stock register: movements, balances, the average cost and what
issues consumed of receipts."""

from __future__ import annotations

from collections.abc import Sequence
from datetime import date

from modern_gl.application.common import fill_subconto
from modern_gl.application.inventory.amounts import format_quantity, money
from modern_gl.application.inventory.drafts import DraftCommands
from modern_gl.application.inventory.model import QUEUE_SQL, SALE_RETURN, Movement
from modern_gl.application.ledger import PostingInput
from modern_gl.domain.accounts import INPUT_VAT
from modern_gl.domain.dates import iso_date
from modern_gl.domain.errors import ValidationError
from modern_gl.domain.money import round_ratio
from modern_gl.i18n import tr, trd
from modern_gl.infrastructure.db import Row


class StockShortageError(ValidationError):
    """Not enough of an item on a warehouse for what a document takes — the goods came,
    their papers did not (D154): the page offers to bring them in («ждёт e-qaimə»)."""

    def __init__(self, message: str, item_id: int, warehouse_id: int) -> None:
        super().__init__(message)
        self.item_id, self.warehouse_id = item_id, warehouse_id


def require_stock(item: Row, warehouse: Row, requested: int, available: int) -> None:
    if requested > available:
        raise StockShortageError(
            tr(
                "недостаточно товара «{item}» на складе «{warehouse}»: "
                "доступно {available}, требуется {requested}",
                item=item["name"],
                warehouse=warehouse["name"],
                available=format_quantity(available, item["unit_precision"]),
                requested=format_quantity(requested, item["unit_precision"]),
            ),
            item["id"],
            warehouse["id"],
        )


def _take(
    receipts: list[list[int]], quantity: int, taken: dict[int, int], first: int | None
) -> int:
    """Take `quantity` from [receipt line, left] oldest first (`first` before all) into
    `taken`; what could not be taken."""
    remaining = quantity
    for receipt in sorted(receipts, key=lambda r: r[0] != first):
        used = min(remaining, receipt[1])
        if used > 0:
            receipt[1] -= used
            taken[receipt[0]] = taken.get(receipt[0], 0) + used
            remaining -= used
        if remaining == 0:
            break
    receipts[:] = [receipt for receipt in receipts if receipt[1] > 0]
    return remaining


class StockCommands(DraftCommands):
    def _insert_movement(
        self,
        company_id: int,
        document_id: int,
        line_id: int,
        doc_date: date | str,
        movement: Movement,
    ) -> None:
        item_id, warehouse_id = movement.item_id, movement.warehouse_id
        quantity, amount = movement.quantity, movement.amount
        self.conn.execute(
            "INSERT INTO stock_movements (company_id, document_id, line_id, doc_date, item_id, "
            "warehouse_id, movement_type, quantity, amount) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)",
            (
                company_id,
                document_id,
                line_id,
                iso_date(doc_date),
                item_id,
                warehouse_id,
                movement.movement_type,
                quantity,
                amount,
            ),
        )
        kept = self._kept_now(("balance", company_id, item_id, warehouse_id))
        if kept is not None:
            kept[0] += quantity
            kept[1] += amount

    def _kept_now(self, key: tuple) -> list | None:
        """What is kept for the recalculation under `key`, if it was read already."""
        return None if self._kept is None else self._kept.get(key)  # type: ignore[return-value]

    def _balance(
        self, company_id: int, item_id: int, warehouse_id: int, current_document_id: int | None
    ) -> tuple[int, int]:
        """Quantity and value on the warehouse: posted movements and the current
        document's. While documents are recalculated it is read once and then kept in step
        with every movement written (debt 6)."""
        quantity, amount = self._kept_row(
            ("balance", company_id, item_id, warehouse_id),
            lambda: self._read_balance(company_id, item_id, warehouse_id, current_document_id),
        )
        return quantity, amount

    def _read_balance(
        self, company_id: int, item_id: int, warehouse_id: int, current_document_id: int | None
    ) -> list[int]:
        row = self.conn.execute(
            """
            SELECT COALESCE(SUM(m.quantity), 0) AS quantity,
                   COALESCE(SUM(m.amount), 0) AS amount
            FROM stock_movements m
            JOIN inventory_documents d ON d.company_id = m.company_id AND d.id = m.document_id
            WHERE m.company_id = ? AND m.item_id = ? AND m.warehouse_id = ?
              AND (d.status = 'posted' OR d.id = ?)
            """,
            (company_id, item_id, warehouse_id, current_document_id),
        ).fetchone()
        return [row["quantity"], row["amount"]]

    def _cost(
        self,
        company_id: int,
        item: Row,
        warehouse: Row,
        quantity: int,
        document_id: int,
    ) -> int:
        """What `quantity` taken from a warehouse costs: its share of the balance's value
        (moving weighted average); all of it when the whole balance goes."""
        balance_qty, balance_amount = self._balance(
            company_id, item["id"], warehouse["id"], document_id
        )
        require_stock(item, warehouse, quantity, balance_qty)
        if quantity == balance_qty:
            return balance_amount
        return round_ratio(balance_amount * quantity, balance_qty)

    def _consume_receipts(
        self,
        company_id: int,
        document_id: int,
        issue_line_id: int,
        item_id: int,
        warehouse_id: int,
        quantity: int,
        first: int | None = None,
    ) -> None:
        """Take `quantity` from the oldest receipts of the item that still have some on the
        warehouse (`first` — the purchase a return names — before them). Papers posted
        before the queue was kept by warehouse may lack it there: then the item's
        receipts anywhere."""
        receipts = self._kept_row(
            ("receipts", company_id, item_id, warehouse_id),
            lambda: self._read_receipts(company_id, item_id, warehouse_id),
        )
        taken: dict[int, int] = {}
        remaining = _take(receipts, quantity, taken, first)
        if remaining:
            self._forget_item_receipts(company_id, item_id)
            anywhere = self._read_receipts(company_id, item_id, None)
            for receipt in anywhere:
                receipt[1] -= taken.get(receipt[0], 0)
            remaining = _take(anywhere, remaining, taken, first)
        if remaining:
            raise ValidationError(tr("не удалось определить поступления для списания"))
        for receipt_line_id, used in taken.items():
            self.conn.execute(
                "INSERT INTO stock_consumptions "
                "(company_id, document_id, issue_line_id, receipt_line_id, quantity) "
                "VALUES (?, ?, ?, ?, ?)",
                (company_id, document_id, issue_line_id, receipt_line_id, used),
            )

    def _move_receipts(self, company_id: int, document_id: int, line: Row) -> None:
        """A transfer takes the receipts on the sending warehouse; on the receiving one
        they are its receipts now — a later expense of the batch finds the goods there."""
        self._consume_receipts(
            company_id,
            document_id,
            line["id"],
            line["item_id"],
            line["warehouse_id"],
            line["quantity"],
        )
        self._forget_receipt_queue(company_id, line["item_id"], line["to_warehouse_id"])

    def _take_back_receipts(
        self, company_id: int, document_id: int, line: Row, sale_line_id: int
    ) -> None:
        """Goods back from a customer under their sale are the receipts that sale took
        (in the order it took them), less what earlier returns took back: the sale's
        consumption shrinks, the warehouse has them again."""
        rows = self.conn.execute(
            """
            SELECT c.receipt_line_id, c.quantity - COALESCE((
                SELECT SUM(b.quantity) FROM stock_consumptions b
                JOIN inventory_returns r
                  ON r.company_id = b.company_id AND r.line_id = b.issue_line_id
                WHERE b.company_id = c.company_id AND b.receipt_line_id = c.receipt_line_id
                  AND r.returned_line_id = c.issue_line_id), 0) AS sold
            FROM stock_consumptions c
            WHERE c.company_id = ? AND c.issue_line_id = ?
            ORDER BY c.id
            """,
            (company_id, sale_line_id),
        ).fetchall()
        remaining = line["quantity"]
        for row in rows:
            used = min(remaining, row["sold"])
            if used > 0:
                self.conn.execute(
                    "INSERT INTO stock_consumptions "
                    "(company_id, document_id, issue_line_id, receipt_line_id, quantity) "
                    "VALUES (?, ?, ?, ?, ?)",
                    (company_id, document_id, line["id"], row["receipt_line_id"], used),
                )
                remaining -= used
        self._forget_receipt_queue(company_id, line["item_id"], line["warehouse_id"])

    def _forget_receipts(self, company_id: int, lines: Sequence[Row]) -> None:
        """Receipts posted during a recalculation: their warehouses' queues are read again."""
        for line in lines:
            self._forget_receipt_queue(company_id, line["item_id"], line["warehouse_id"])

    def _forget_receipt_queue(self, company_id: int, item_id: int, warehouse_id: int) -> None:
        if self._kept is not None:
            self._kept.pop(("receipts", company_id, item_id, warehouse_id), None)

    def _forget_item_receipts(self, company_id: int, item_id: int) -> None:
        if self._kept is not None:
            for key in [k for k in self._kept if k[:3] == ("receipts", company_id, item_id)]:
                del self._kept[key]

    def _read_receipts(
        self, company_id: int, item_id: int, warehouse_id: int | None
    ) -> list[list[int]]:
        """[receipt line, what is left of it on the warehouse (None: anywhere)], oldest
        first; while documents are recalculated it is read once and then kept in step
        (debt 6). A receipt is a purchase, an opening balance, a mədaxil, or goods back
        from a customer without their sale (with it they are the sale's receipts)."""
        rows = self.conn.execute(
            f"""
            SELECT id, available, here FROM (
                SELECT l.id, d.doc_date, d.id AS document_id, l.line_no,
                       l.quantity + COALESCE(SUM(CASE
                           WHEN cd.doc_type = 'transfer' THEN 0
                           WHEN cd.doc_type = '{SALE_RETURN}' THEN c.quantity
                           ELSE -c.quantity END), 0) AS available,
                       CASE WHEN l.warehouse_id = ? THEN l.quantity ELSE 0 END
                       + COALESCE(SUM(CASE
                           WHEN cl.warehouse_id = ? AND cd.doc_type = '{SALE_RETURN}'
                               THEN c.quantity
                           WHEN cl.warehouse_id = ? THEN -c.quantity
                           WHEN cl.to_warehouse_id = ? AND cd.doc_type = 'transfer'
                               THEN c.quantity
                           ELSE 0 END), 0) AS here
                FROM inventory_lines l
                JOIN inventory_documents d ON d.id = l.document_id AND d.company_id = l.company_id
                LEFT JOIN stock_consumptions c
                  ON c.company_id = l.company_id AND c.receipt_line_id = l.id
                LEFT JOIN inventory_lines cl
                  ON cl.company_id = c.company_id AND cl.id = c.issue_line_id
                LEFT JOIN inventory_documents cd
                  ON cd.company_id = c.company_id AND cd.id = c.document_id
                WHERE l.company_id = ? AND l.item_id = ? AND d.status = 'posted'
                  AND d.doc_type IN {QUEUE_SQL}
                  AND (d.doc_type <> '{SALE_RETURN}' OR NOT EXISTS (
                      SELECT 1 FROM stock_consumptions x
                      WHERE x.company_id = l.company_id AND x.issue_line_id = l.id))
                GROUP BY l.id, l.quantity, l.warehouse_id, d.doc_date, d.id, l.line_no
            ) q
            WHERE available > 0
            ORDER BY doc_date, document_id, line_no
            """,
            (warehouse_id, warehouse_id, warehouse_id, warehouse_id, company_id, item_id),
        ).fetchall()
        if warehouse_id is None:
            return [[row["id"], row["available"]] for row in rows]
        return [[row["id"], min(row["here"], row["available"])] for row in rows if row["here"] > 0]

    def _receipt_remainders(self, company_id: int, receipt_line_id: int) -> list[tuple[int, int]]:
        """Where what is left of a receipt line lies: (warehouse, quantity) — its own
        warehouse, the ones transfers took it to, goods back from customers. Empty for
        papers posted before the queue was kept by warehouse (some warehouse below 0)."""
        rows = self.conn.execute(
            f"""
            SELECT warehouse_id, SUM(quantity) AS quantity FROM (
                SELECT warehouse_id, quantity FROM inventory_lines
                WHERE company_id = ? AND id = ?
                UNION ALL
                SELECT cl.warehouse_id,
                       CASE WHEN cd.doc_type = '{SALE_RETURN}' THEN c.quantity
                            ELSE -c.quantity END
                FROM stock_consumptions c
                JOIN inventory_lines cl ON cl.company_id = c.company_id AND cl.id = c.issue_line_id
                JOIN inventory_documents cd
                  ON cd.company_id = c.company_id AND cd.id = c.document_id
                WHERE c.company_id = ? AND c.receipt_line_id = ? AND cd.status = 'posted'
                UNION ALL
                SELECT cl.to_warehouse_id, c.quantity
                FROM stock_consumptions c
                JOIN inventory_lines cl ON cl.company_id = c.company_id AND cl.id = c.issue_line_id
                JOIN inventory_documents cd
                  ON cd.company_id = c.company_id AND cd.id = c.document_id
                WHERE c.company_id = ? AND c.receipt_line_id = ? AND cd.status = 'posted'
                  AND cd.doc_type = 'transfer'
            ) moved
            GROUP BY warehouse_id
            ORDER BY warehouse_id
            """,
            (company_id, receipt_line_id) * 3,
        ).fetchall()
        if any(row["quantity"] < 0 for row in rows):
            return []
        return [(row["warehouse_id"], row["quantity"]) for row in rows if row["quantity"] > 0]

    def _item_warehouse_quantities(self, company_id: int, item_id: int) -> list[tuple[int, int]]:
        return [
            (row["warehouse_id"], row["quantity"])
            for row in self.conn.execute(
                """
                SELECT m.warehouse_id, SUM(m.quantity) AS quantity
                FROM stock_movements m
                JOIN inventory_documents d ON d.company_id = m.company_id AND d.id = m.document_id
                WHERE m.company_id = ? AND m.item_id = ? AND d.status = 'posted'
                GROUP BY m.warehouse_id HAVING SUM(m.quantity) > 0
                ORDER BY m.warehouse_id
                """,
                (company_id, item_id),
            )
        ]

    def _receipt_consumptions(self, company_id: int, receipt_line_id: int) -> list[Row]:
        """What took a receipt line out of stock for good: issues, sales (less the goods
        their customers brought back) and returns to the supplier — not transfers."""
        return self.conn.execute(
            f"""
            SELECT * FROM (
                SELECT c.issue_line_id, c.quantity - COALESCE((
                           SELECT SUM(b.quantity) FROM stock_consumptions b
                           JOIN inventory_returns r
                             ON r.company_id = b.company_id AND r.line_id = b.issue_line_id
                           JOIN inventory_documents bd ON bd.company_id = b.company_id
                            AND bd.id = b.document_id AND bd.status = 'posted'
                           WHERE b.company_id = c.company_id
                             AND b.receipt_line_id = c.receipt_line_id
                             AND r.returned_line_id = c.issue_line_id), 0) AS quantity,
                       d.doc_type,
                       CASE WHEN d.doc_type = 'sale' THEN l.cost_account_id
                            ELSE l.offset_account_id END AS offset_account_id,
                       CASE WHEN d.doc_type = 'sale' THEN NULL ELSE l.offset_sc1 END AS offset_sc1,
                       CASE WHEN d.doc_type = 'sale' THEN NULL ELSE l.offset_sc2 END AS offset_sc2,
                       CASE WHEN d.doc_type = 'sale' THEN NULL ELSE l.offset_sc3 END AS offset_sc3
                FROM stock_consumptions c
                JOIN inventory_lines l ON l.company_id = c.company_id AND l.id = c.issue_line_id
                JOIN inventory_documents d ON d.company_id = l.company_id AND d.id = l.document_id
                WHERE c.company_id = ? AND c.receipt_line_id = ? AND d.status = 'posted'
                  AND d.doc_type NOT IN ('transfer', '{SALE_RETURN}')
            ) consumed
            WHERE quantity > 0
            ORDER BY issue_line_id
            """,
            (company_id, receipt_line_id),
        ).fetchall()

    def _sale_values(self, company_id: int, line: Row) -> tuple[int | None, ...]:
        """What a sale line's accounts take their subconto from: the customer, the line's
        own values (a sales group), the item and the warehouse."""
        values = [line["offset_sc1"], line["offset_sc2"], line["offset_sc3"]]
        values += [line["cost_sc1"], line["cost_sc2"], line["cost_sc3"]]
        if line["item_id"] is not None:
            values.append(self._item(company_id, line["item_id"])["subconto_value_id"])
        if line["warehouse_id"] is not None:
            values.append(self._warehouse(company_id, line["warehouse_id"])["subconto_value_id"])
        return tuple(values)

    def _vat_postings(
        self,
        company_id: int,
        invoice: tuple[str, str],  # (number, kind) of the receipt's e-qaimə / declaration
        items: Sequence[tuple[int, tuple[int | None, ...], int]],
    ) -> list[PostingInput]:
        """Dr input VAT / Cr the settlement account for (account, subconto, VAT) items: one
        posting per supplier (the same account and subconto). The VAT account takes the
        supplier's subconto by kind."""
        totals: dict[tuple[int, tuple[int | None, ...]], int] = {}
        for account_id, subconto, vat in items:
            if vat:
                key = (account_id, tuple(subconto))
                totals[key] = totals.get(key, 0) + vat
        if not totals:
            return []
        vat_account_id = self.ledger.account_role(company_id, INPUT_VAT)
        if vat_account_id is None:
            raise ValidationError(
                tr("не указан счёт НДС к возмещению — выберите его в настройках склада")
            )
        vat_account = self._account(company_id, vat_account_id)
        result = []
        for (account_id, offset_sc), amount in totals.items():
            by_kind = {
                self._subconto_value(company_id, value_id)["kind_id"]: value_id
                for value_id in offset_sc
                if value_id is not None
            }
            result.append(
                PostingInput(
                    vat_account_id,
                    account_id,
                    money(amount),
                    fill_subconto(vat_account, by_kind),
                    offset_sc,
                    trd("НДС"),
                    invoice=invoice[0],
                    invoice_kind=invoice[1],
                )
            )
        return result
