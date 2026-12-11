"""The firm and the bank file of `test_bank_parties`, shared with the browser's test of the
same story (`test_web_bank_recheck`): Kapital AZN on 51 with 5 000.00, three lines of
03–05.08, and Beta's purchases as the e-qaimə import brings them."""

from __future__ import annotations

from modern_gl.application.bank.file_import import iban_places
from modern_gl.application.eqaime.counterparties import NewCounterparty, add_counterparties
from modern_gl.application.ledger.inputs import PostingInput
from modern_gl.application.workspace.chart_csv import apply_chart_template
from tests.helpers.kapital import AZN_IBAN, OWN_TIN, VIAL

BETA_TIN = "2200000002"
BETA = f"AZ44AIIB00000000000000000002 / BETA MMC / {BETA_TIN}"
ABROAD = f"BY35PJCB30120763801000000978 / {VIAL}"
LINES = [
    ("2026-08-03", "1003 / 502", BETA, "-300", "-300", "muqavileye esasen avans"),
    ("2026-08-03", "1004 / 503", BETA, "-118", "-118", "MT260800000007 e-qaimeye esasen"),
    ("2026-08-05", "1007 / 506", ABROAD, "500", "500", "PAYMENT FOR ETIKET CONTRACT 2407"),
]
LATER = [
    ("2026-08-05", "1101 / 601", BETA, "-50", "-50", "muqavileye esasen"),
    ("2026-08-05", "1102 / 602", ABROAD, "200", "200", "PAYMENT FOR ETIKET CONTRACT 2407"),
]


def firm_of(ledger, name="ООО Стороны выписки"):
    cid = ledger.create_company(name)
    ledger.set_company_tax_id(cid, OWN_TIN)
    apply_chart_template(ledger, cid, "1c77", "ru")
    acc = {c: ledger.account_id(cid, c) for c in ("26", "51", "60.1", "62.1", "80")}
    bank = ledger.bank.add_bank_account(cid, "Kapital AZN", acc["51"], "current", iban=AZN_IBAN)
    kind = ledger.subconto_kind_id(cid, "counterparty")
    owner = ledger.add_subconto_value(cid, kind, "Учредитель")
    cost = ledger.add_subconto_value(cid, ledger.subconto_kind_id(cid, "cost_item"), "Аренда")
    ledger.post_new(
        cid, "2026-08-01", [PostingInput(acc["51"], acc["80"], "5000", [bank], [owner])]
    )
    places = iban_places(ledger.conn, cid)
    return {"cid": cid, "acc": acc, "kind": kind, "cost": cost, "places": places}


BETA_OFFICIAL = '"BETA TREYD" MƏHDUD MƏSULİYYƏTLİ CƏMİYYƏTİ'


def from_the_portal(ledger, cid, tin: str, official: str, name: str) -> int:
    """The counterparty as the e-qaimə import adds it — or takes it, the bank's file
    having added it first."""
    party = NewCounterparty(tin, official, name)
    return add_counterparties(ledger, cid, [party])[party.key]


def purchases_of_beta(ledger, firm) -> int:
    """Beta as the e-qaimə import brings it — the portal's name, the VÖEN — and its two
    purchases of 02.08: 118.00 and 200.00."""
    cid, acc = firm["cid"], firm["acc"]
    beta = from_the_portal(ledger, cid, BETA_TIN, BETA_OFFICIAL, "BETA TREYD MMC")
    ledger.post_new(
        cid,
        "2026-08-02",
        [
            PostingInput(
                acc["26"], acc["60.1"], "118", [firm["cost"]], [beta], invoice="MT260800000007"
            ),
            PostingInput(
                acc["26"], acc["60.1"], "200", [firm["cost"]], [beta], invoice="MT260800000009"
            ),
        ],
    )
    return beta
