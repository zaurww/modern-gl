"""PAŞA Bank's statements of September 2026 the tests of the bank files share: the lines of
the current, the dollar and the card account (`tests/test_bank_pasha.py` tells their
story), and what the books have of them."""

from __future__ import annotations

from modern_gl.application.conversion.calc import load_conversion
from tests.helpers.kapital import OWN_TIN
from tests.helpers.pasha import CARD, CARD_IBAN, HC_IBAN, OWN, USD_IBAN

BANK = "Pasha Bank"
TRANSFER_REF, TO_HC, TO_CARD = "002INT10003", "002CNV0001", "002CNV0005"
NOT_NAMED = "перевод между своими счетами: банк не назвал счёт — выберите"
HC_LINES = [
    (
        "2026-09-02",
        f"{USD_IBAN}\r{OWN}\rBAKU\rAZERBAIJAN",
        "Currency exchange (SPOT) AZN/USD 1.6975 HESABIN MOHKEMLENDIRILMESI",
        TO_HC,
        "",
        "1697.5",
    ),
    (
        "2026-09-02",
        "AZ86AIIB40060019440295085102\rSAFI KARE MMC",
        "Outgoing XOHKS payment  23.02.2026 TARIXLI MUQAVILE VE MT260211804811 QAIMEYE ESASEN",
        "002XOBC0002",
        "1400698021",
        "-1475.1",
    ),
    ("2026-09-02", BANK, "Charge for Outgoing XOHKS Payment", "002XOBC0002", "", "-2.95"),
    (
        "2026-09-03",
        f"/{CARD_IBAN}\r{OWN}",
        "Internal payment  HESABIN MOHKEMLENDIRILMESI",
        TRANSFER_REF,
        OWN_TIN,
        "-200",
    ),
    (
        "2026-09-12",
        BANK,
        "Interest Payment of the Loan DCL90000001-22 17.00%",
        "002ZTRF0004",
        "",
        "-51.99",
    ),
]
EXCHANGE = "Currency exchange (SPOT) AZN/USD 1.6975 HESABIN MOHKEMLENDIRILMESI"
VIALTO = (
    "AZ53PAHA15025USDBF\r/KZ0383201D0200622002\rVIALTO PARTNERS KAZAKHSTAN LLP\r"
    "77/7,NP 8A,AL-FARABI AVENUE"
)
USD_LINES = [
    ("2026-09-02", f"/{HC_IBAN}\r{OWN}\rBAKU", EXCHANGE, TO_HC, "", "-1000"),
    ("2026-09-03", f"/{CARD_IBAN}\r{OWN}\rBAKU", EXCHANGE, TO_CARD, "", "-50"),
    ("2026-09-09", BANK, "CHARGE FOR VISA B2B PAYMENT", "002VS020006", "", "-30"),
    (
        "2026-09-09",
        "/GB66NWBK60730128017560\rPrimeGlobal EMEA Limited\rSUITE 21 HILTON HALL",
        "ANNUAL MEMBERSHIP FEE INV NO INV 27142",
        "002VS020006",
        "",
        "-350",
    ),
    (
        "2026-09-28",
        VIALTO,
        "Incoming SWIFT payment  INVOICE V007/2026",
        "000SWI10007",
        "0200622002",
        "1700",
    ),
]
TOP_UP = "HESABIN MOHKEMLENDIRILMESI"
FROM_KAPITAL = "000AZI10012"
CARD_LINES = [
    ("2026-09-03", TOP_UP, "-", TRANSFER_REF, "200"),
    ("2026-09-03", TOP_UP, "-", TO_CARD, "84.88"),
    (
        "2026-09-03",
        "03.09.2026 00:00:00 FRGN_V Purchase ANTHROPIC* CLAUDE SUB 23,60 USD",
        CARD,
        "005EXFV0008",
        "-40.12",
    ),
    ("2026-09-03", "03.09.2026 00:00:00 Conversion fee 0,20 AZN", CARD, "005EXD10009", "-0.2"),
    ("2026-09-04", "02.09.2026 23:01:10 Purchase fee 0,30 AZN", CARD, "005EXD10010", "-0.3"),
    (
        "2026-09-04",
        "02.09.2026 23:01:10 CBAR Purchase Pulz*government 20,00 AZN",
        CARD,
        "005EXDK0011",
        "-20",
    ),
    ("2026-09-09", "Diger bank hesabinin mohkemlen dirilmesi", "-", FROM_KAPITAL, "40"),
    ("2026-09-15", "Interest liquidation", "-", "002ZTRF0013", "-4.25"),
]
KAPITAL_LINE = (
    "2026-09-09",
    "3100 / 900",
    f"{CARD_IBAN} / {OWN} / {OWN_TIN}",
    "-40",
    "-40",
    "DIGER BANK HESABININ MOHKEMLENDIRILMESI",
)


def operations(ledger, cid, kind) -> list[tuple[str, str, int]]:
    """(reference, the document's status, the amount) of the bank operations of a kind."""
    rows = ledger.conn.execute(
        "SELECT o.reference, d.status, (SELECT SUM(l.amount) FROM bank_operation_lines l "
        "WHERE l.operation_id = o.id) AS amount FROM bank_operations o "
        "JOIN documents d ON d.id = o.document_id "
        "WHERE o.company_id = ? AND o.kind = ? ORDER BY o.reference",
        (cid, kind),
    )
    return [(r["reference"], r["status"], r["amount"]) for r in rows]


def conversions(ledger, cid) -> list[tuple[str, int, int]]:
    """(status, the dollars out, the manat in) of every conversion, by its day."""
    ids = [r[0] for r in ledger.conn.execute("SELECT id FROM currency_conversions ORDER BY id")]
    found = [load_conversion(ledger.conn, cid, i) for i in ids]
    return sorted(
        (c.status, c.source.amount if c.source else 0, c.target.amount if c.target else 0)
        for c in found
    )


BOTH = [("posted", 5000, 8488), ("posted", 100000, 169750)]
