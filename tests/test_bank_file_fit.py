"""A statement file goes only to its own bank account (its IBAN), never to another bank's.
The user: «səhvən paşabank çıxarışını kapitalbank hesabına yüklədim, bunu necəsə
limitləmək mümkündür?» — a PAŞA file was loaded into the Kapital account."""

from __future__ import annotations

import pytest

from modern_gl.application.bank.file_fit import file_choices
from modern_gl.application.bank.file_import import account_choices, iban_places
from modern_gl.application.bank.files import BankFileError, read_bank_file
from modern_gl.application.bank.places import bank_places
from modern_gl.application.workspace.chart_csv import apply_chart_template
from tests.helpers.kapital import AZN_IBAN, OWN_TIN
from tests.helpers.pasha import HC_IBAN, pasha_file

LINES = [  # a supplier paid, and the bank's fee
    (
        "2026-09-02",
        "AZ86AIIB40060019440295085102\rSAFI KARE MMC",
        "Ödəniş",
        "002XOBC0002",
        "1400698021",
        "-100",
    ),
    ("2026-09-02", "Pasha Bank", "Charge for Outgoing XOHKS Payment", "002XOBC0002", "", "-2"),
]


@pytest.fixture
def pasha(tmp_path):
    return read_bank_file(pasha_file(tmp_path / "hc.xlsx", HC_IBAN, "AZN", "1000", LINES))


def company(ledger, *accounts: tuple[str, str]) -> int:
    """A company with bank accounts in manat: (name, IBAN)."""
    cid = ledger.create_company("ООО Два банка")
    ledger.set_company_tax_id(cid, OWN_TIN)
    apply_chart_template(ledger, cid, "1c77", "ru")
    bank = ledger.account_id(cid, "51")
    for name, iban in accounts:
        ledger.bank.add_bank_account(cid, name, bank, "current", iban=iban)
    return cid


def place(ledger, cid, name):
    return next(p for p in bank_places(ledger.conn, cid) if p.name == name)


def operations(ledger, cid) -> int:
    return ledger.conn.execute(
        "SELECT COUNT(*) FROM bank_operations WHERE company_id = ?", (cid,)
    ).fetchone()[0]


def choices(ledger, cid, file) -> list[str]:
    found = account_choices(ledger.conn, cid, file.currency)
    return [p.name for p in file_choices(ledger.conn, cid, file, found)]


def test_a_file_does_not_go_to_an_account_with_another_iban(ledger, pasha):
    cid = company(ledger, ("Kapital AZN", AZN_IBAN))
    kapital = place(ledger, cid, "Kapital AZN")
    with pytest.raises(BankFileError, match=f"IBAN {AZN_IBAN}"):
        ledger.bank.import_bank_files(cid, [pasha], {HC_IBAN: kapital})
    with pytest.raises(BankFileError):
        ledger.bank.preview_bank_files(cid, [pasha], {HC_IBAN: kapital})
    assert operations(ledger, cid) == 0
    assert iban_places(ledger.conn, cid) == {AZN_IBAN: kapital}  # its IBAN kept
    assert choices(ledger, cid, pasha) == []


def test_an_account_without_iban_named_for_another_bank_is_not_offered(ledger, pasha):
    """No IBAN yet: the name says the bank — «Kapitalbank» takes no PAŞA file."""
    cid = company(ledger, ("Kapitalbank AZN", ""), ("Paşa bank AZN", ""), ("Əsas hesab", ""))
    assert sorted(choices(ledger, cid, pasha)) == ["Paşa bank AZN", "Əsas hesab"]
    with pytest.raises(BankFileError, match="другого банка"):
        ledger.bank.import_bank_files(
            cid, [pasha], {HC_IBAN: place(ledger, cid, "Kapitalbank AZN")}
        )
    assert iban_places(ledger.conn, cid) == {}  # the Kapital account got no PAŞA IBAN


def test_an_iban_another_account_has_goes_only_there(ledger, pasha):
    cid = company(ledger, ("PAŞA AZN", HC_IBAN), ("Əsas hesab", ""))
    assert choices(ledger, cid, pasha) == ["PAŞA AZN"]
    with pytest.raises(BankFileError, match="у другого счёта"):
        ledger.bank.import_bank_files(cid, [pasha], {HC_IBAN: place(ledger, cid, "Əsas hesab")})


def test_an_account_without_iban_takes_the_file_and_keeps_its_iban(ledger, pasha):
    cid = company(ledger, ("Əsas hesab", ""))
    main = place(ledger, cid, "Əsas hesab")
    ledger.bank.import_bank_files(cid, [pasha], {HC_IBAN: main})
    assert operations(ledger, cid) == len(pasha.lines)
    assert iban_places(ledger.conn, cid) == {HC_IBAN: main}
