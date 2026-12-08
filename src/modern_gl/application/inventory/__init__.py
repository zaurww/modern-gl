"""Quantitative/value inventory use cases and landed-cost allocation.

Quantities live in a separate immutable movement register. Every posted inventory
document creates an ordinary GL document in the same SQLite transaction.
"""

from __future__ import annotations

from modern_gl.application import modules
from modern_gl.application.inventory.account_change import LineAccountCommands
from modern_gl.application.inventory.amounts import (
    allocate_charges,
    allocate_minor,
    format_quantity,
    line_amount,
    split_charges,
    to_quantity,
    unit_price,
    vat_of,
)
from modern_gl.application.inventory.awaiting import AwaitingCommands
from modern_gl.application.inventory.defaults import default_vat_rate, line_vat
from modern_gl.application.inventory.model import (
    ACCRUED_CODE,
    ALLOCATION_METHODS,
    INCOMING_REASONS,
    INCOMING_TYPES,
    PURCHASE_RETURN,
    QUANTITY_FACTOR,
    QUANTITY_SCALE,
    RETURN_TYPES,
    SALE_ACCOUNT_ROLES,
    SALE_RETURN,
    SALE_ROLE_NAMES,
    STANDARD_VAT_RATE,
    USUAL_UNITS,
    VAT_DOCUMENTS,
    VAT_RATE_SCALE,
    AccrualData,
    InventoryDocumentData,
    InventoryLineData,
    IssueLine,
    LandedCostCharge,
    LandedCostChargeData,
    LandedCostTarget,
    NewItem,
    ReceiptHeader,
    ReceiptLine,
    ReturnLine,
    SaleLine,
    TransferLine,
    UsualUnit,
)
from modern_gl.application.inventory.return_filling import ReturnableLine, ReturnFillingCommands
from modern_gl.application.inventory.sale_accounts import SaleAccountCommands
from modern_gl.application.inventory.stock import StockShortageError
from modern_gl.application.inventory.stock_count import (
    CountedLine,
    StockCountCommands,
    StockCountResult,
    count_difference_value,
)
from modern_gl.application.inventory.verification import stock_against_accounts

__all__ = [
    "ACCRUED_CODE",
    "ALLOCATION_METHODS",
    "INCOMING_REASONS",
    "INCOMING_TYPES",
    "PURCHASE_RETURN",
    "QUANTITY_FACTOR",
    "QUANTITY_SCALE",
    "RETURN_TYPES",
    "SALE_ACCOUNT_ROLES",
    "SALE_RETURN",
    "SALE_ROLE_NAMES",
    "STANDARD_VAT_RATE",
    "USUAL_UNITS",
    "VAT_DOCUMENTS",
    "VAT_RATE_SCALE",
    "AccrualData",
    "CountedLine",
    "Inventory",
    "InventoryDocumentData",
    "InventoryLineData",
    "IssueLine",
    "LandedCostCharge",
    "LandedCostChargeData",
    "LandedCostTarget",
    "NewItem",
    "ReceiptHeader",
    "ReceiptLine",
    "ReturnLine",
    "ReturnableLine",
    "SaleLine",
    "StockCountResult",
    "StockShortageError",
    "TransferLine",
    "UsualUnit",
    "allocate_charges",
    "allocate_minor",
    "count_difference_value",
    "default_vat_rate",
    "format_quantity",
    "line_amount",
    "line_vat",
    "split_charges",
    "to_quantity",
    "unit_price",
    "vat_of",
]


class Inventory(
    StockCountCommands,
    AwaitingCommands,
    SaleAccountCommands,
    LineAccountCommands,
    ReturnFillingCommands,
):
    """Write-side API for inventory catalogs, movements and landed cost; each group
    lives in its own module."""


modules.register(
    modules.Module(
        "inventory",
        lambda ledger: Inventory(ledger.conn, ledger.actor, ledger=ledger),
        checks=(stock_against_accounts,),
    )
)
