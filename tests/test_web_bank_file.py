"""«Выписка из файла» in the browser (D269): the files sent with the request, what each
line becomes — nothing written — then the lines ticked loaded. Kapital AZN on 51, opening
5 000.00 (posted), Alfa owes 1 180.00 by e-qaimə MT260800000001. Hand-calculated:
  03.08  −1 000.00  Alfa, «MT2608 00000001»          → posted: 60.1
  03.08      −1.00  the bank's fee                    → posted: 91.2
  03.08    −300.00  Beta, not in the directory        → draft
  bank's closing 5 000 − 1 000 − 1 − 300 = 3 699.00; the books after posting
  5 000 − 1 001 = 3 999.00, the draft −300.00 makes it 3 699.00 — agrees.
"""

from __future__ import annotations

import base64
import json

import pytest

from modern_gl.application.ledger import Ledger
from modern_gl.application.ledger.inputs import PostingInput
from modern_gl.application.workspace import Workspace
from modern_gl.application.workspace.chart_csv import apply_chart_template
from modern_gl.assistant.companies import Companies
from modern_gl.i18n import set_language
from modern_gl.infrastructure.db import connect
from modern_gl.web.bank import MAX_FILES
from modern_gl.web.sections import MAX_BODY
from modern_gl.web.server import body_limit
from modern_gl.web.site import Site
from tests.helpers.kapital import AZN_IBAN, OWN_TIN, kapital_file
from tests.helpers.web import account_names, get

BANK = "KAPITAL / 9900003611"
LINES = [
    (
        "2026-08-03",
        "1001 / 501",
        "AZ33UBAZ00000000000000000001 / ALFA MMC / 1100000001",
        "-1000",
        "-1000",
        "MT2608 00000001 e-qaimeye esasen",
    ),
    (
        "2026-08-03",
        "1002 / 501",
        f"AZ96AIIB00000670130001944290 / {BANK}",
        "-1",
        "-1",
        "501 saylı əməliyyat üzrə xidmət haqqı",
    ),
    (
        "2026-08-03",
        "1003 / 502",
        "AZ44AIIB00000000000000000002 / BETA MMC / 2200000002",
        "-300",
        "-300",
        "muqavileye esasen avans",
    ),
]


@pytest.fixture(autouse=True)
def russian():
    set_language("ru")
    yield
    set_language("az")


@pytest.fixture
def folder(tmp_path):
    data = tmp_path / "data"
    data.mkdir()
    conn = connect(data / "Firm.gl")
    ledger = Ledger(conn)
    cid = ledger.create_company("Firm")
    ledger.set_company_tax_id(cid, OWN_TIN)
    apply_chart_template(ledger, cid, "1c77", "ru")
    acc = {c: ledger.account_id(cid, c) for c in ("26", "51", "60.1", "80")}
    azn = ledger.bank.add_bank_account(cid, "Kapital AZN", acc["51"], "current", iban=AZN_IBAN)
    counterparty = ledger.subconto_kind_id(cid, "counterparty")
    alfa = ledger.add_subconto_value(cid, counterparty, "Альфа")
    ledger.set_subconto_value_tax(cid, alfa, "1100000001")
    owner = ledger.add_subconto_value(cid, counterparty, "Учредитель")
    cost = ledger.add_subconto_value(cid, ledger.subconto_kind_id(cid, "cost_item"), "Аренда")
    ledger.post_new(
        cid,
        "2026-08-01",
        [
            PostingInput(acc["51"], acc["80"], "5000", [azn], [owner]),
            PostingInput(acc["26"], acc["60.1"], "1180", [cost], [alfa], invoice="MT260800000001"),
        ],
    )
    conn.close()
    return data, f"{acc['51']}-{azn}"


@pytest.fixture
def site(folder):
    companies = Companies(Workspace(folder[0]))
    yield Site(companies, writable=True)
    companies.close()


@pytest.fixture
def sent(tmp_path):
    path = kapital_file(tmp_path / "azn.xlsx", AZN_IBAN, "AZN", "5000", LINES)
    return [{"name": "azn.xlsx", "data": base64.b64encode(path.read_bytes()).decode()}]


def post(site, path, body):
    reply = site.save(f"/api/c/Firm/{path}", json.dumps(body).encode())
    return reply.status, json.loads(reply.body)


def documents(folder) -> int:
    conn = connect(folder[0] / "Firm.gl")
    try:
        return conn.execute("SELECT COUNT(*) FROM documents").fetchone()[0]
    finally:
        conn.close()


def by_reference(answer):
    return {row["reference"]: row for row in answer["rows"]}


def test_the_check_says_what_each_line_becomes_and_writes_nothing(site, folder, sent):
    before = documents(folder)
    status, seen = post(site, "bank/file/check", {"files": sent})
    assert status == 200, seen
    [file] = seen["files"]
    assert file["chosen"] == folder[1]  # known by its IBAN
    assert [c["key"] for c in file["choices"]] == [folder[1]]
    rows = by_reference(seen)
    names = account_names(folder[0] / "Firm.gl")  # by name, never by number (D276)
    assert rows["1001"]["becomes"] == f"{names['60.1']} · MT260800000001"
    assert rows["1001"]["state"] == "новая — будет проведена"
    assert (rows["1002"]["becomes"], rows["1002"]["account"]) == (names["91.2"], names["91.2"])
    # a firm by its short name, the bank's own words under the mouse
    assert (rows["1001"]["name"], rows["1001"]["fullName"]) == ("ALFA MMC", "ALFA MMC")
    assert rows["1003"]["state"] == "черновик: в назначении нет e-qaimə и долга нет — аванс?"
    assert (rows["1003"]["tone"], rows["1001"]["tone"]) == ("amber", None)
    assert seen["rows"][0]["reference"] == "1003"  # to check — first
    assert all(r["ticked"] is True for r in seen["rows"])
    assert rows["1001"]["out"] == "1000.00"
    assert seen["summary"].startswith("Будет проведено 2, на проверку черновиками 1")
    assert seen["balances"] == (
        "Kapital AZN: по выписке 3 699.00 AZN, в программе 3 999.00"
        " — сойдётся, когда будут проведены черновики (-300.00)."
    )
    assert (seen["differs"], seen["canWrite"]) == (False, True)
    assert documents(folder) == before


def test_a_line_unticked_is_said_in_the_balance(site, sent):
    _, seen = post(site, "bank/file/check", {"files": sent, "take": ["1001", "1002"]})
    assert by_reference(seen)["1003"]["ticked"] is False
    assert seen["differs"] is True
    assert "не загружено строк: 1 на -300.00" in seen["balances"]


def test_no_account_chosen_leaves_the_file_waiting(site, sent):
    _, seen = post(site, "bank/file/check", {"files": sent, "places": {AZN_IBAN: ""}})
    assert seen["files"][0]["chosen"] is None
    assert seen["summary"].startswith("Выберите счёт для: azn.xlsx.")


def test_the_load_posts_the_lines_ticked_and_again_adds_nothing(site, folder, sent):
    before = documents(folder)
    body = {"files": sent, "places": {AZN_IBAN: folder[1]}, "take": ["1001", "1002"]}
    status, done = post(site, "bank/file", {**body, "post": True})
    assert status == 200, done
    rows = by_reference(done)
    assert rows["1001"]["state"] == "проведена"
    assert isinstance(rows["1001"]["number"], int)
    assert rows["1003"]["state"].startswith("не загружена: галочка снята")
    assert documents(folder) == before + 2
    assert done["written"] is True
    assert done["account"] == folder[1]  # «Готово» opens the account loaded
    _, again = post(site, "bank/file", {**body, "post": True})
    assert {r["state"] for r in again["rows"] if r["reference"] != "1003"} == {"уже есть"}
    assert documents(folder) == before + 2


def test_drafts_only(site, folder, sent):
    _, done = post(site, "bank/file", {"files": sent, "post": False})
    assert {r["reference"]: r["state"] for r in done["rows"]}["1001"].startswith("черновик")


def test_a_file_not_a_statement_is_said(site):
    junk = base64.b64encode(b"a;b\n1;2\n").decode()
    _, seen = post(site, "bank/file/check", {"files": [{"name": "x.csv", "data": junk}]})
    assert seen["rows"] == []
    assert seen["errors"][0].startswith("x.csv: форма выписки не распознана")
    _, seen = post(site, "bank/file/check", {"files": [{"name": "x.exe", "data": junk}]})
    assert seen["errors"] == ["файл x.exe: нужен Excel (.xlsx) или CSV"]


def test_files_may_be_bigger_than_a_document():
    assert body_limit("/api/c/Firm/bank/file/check") == MAX_FILES
    assert body_limit("/api/c/Firm/bank/file") == MAX_FILES
    assert body_limit("/api/c/Firm/doc") == MAX_BODY


def test_nothing_is_loaded_without_writing(folder, sent):
    companies = Companies(Workspace(folder[0]))
    try:
        site = Site(companies)
        assert post(site, "bank/file", {"files": sent})[0] == 403
        assert site.answer("/api/c/Firm/bank/file").status == 404
    finally:
        companies.close()


def test_the_page_is_there_when_writing(site):
    assert get(site, "/api/c/Firm/bank/file")["labels"]["fromFile"] == "Выписка из файла"


OTHER_OWN = "AZ35AIIB401600M8407152234102"  # the company's dollar account, not made yet


def test_the_own_account_a_line_lacks_is_made_from_the_line(site, tmp_path):
    """2026-12-10: a transfer from the company's own account the books do not have waits
    as a draft; the line names the IBAN (dollar by the IBAN: «M840») and the page offers to
    make the account — made, the same file checked again posts the line."""
    line = ("2026-08-03", "3006 / 705", f"{OTHER_OWN} / Firm / {OWN_TIN}", "100", "100", "x")
    path = kapital_file(tmp_path / "own.xlsx", AZN_IBAN, "AZN", "5000", [line])
    files = [{"name": "own.xlsx", "data": base64.b64encode(path.read_bytes()).decode()}]
    status, seen = post(site, "bank/file/check", {"files": files})
    assert status == 200, seen
    [row] = seen["rows"]
    assert (row["ownIban"], row["ownCurrency"]) == (OTHER_OWN, "USD")
    assert {k["kind"] for k in seen["newAccount"]["kinds"]} >= {"current", "currency"}
    body = {"kind": "current", "iban": OTHER_OWN, "currency": "", "name": "", "digits": ""}
    status, made = post(site, "bank/new", body)
    assert status == 200, made
    status, again = post(site, "bank/file/check", {"files": files})
    [row] = again["rows"]
    assert (row["state"], row["ownIban"]) == ("новая — будет проведена", "")


def test_the_currency_an_iban_names():
    from modern_gl.application.bank.new_account import currency_of_iban

    assert currency_of_iban("AZ79AIIB400600M9447152225102") == "AZN"
    assert currency_of_iban("AZ35 AIIB 4016 00M8 4071 5223 4102") == "USD"
    assert currency_of_iban("AZ99AIIB40040000000000000099") == ""  # not said


def test_the_first_statement_offers_the_opening_balance(site, folder, tmp_path):
    """2026-12-10: a new account, its statement of 03.08 loaded (the bank: 3 000.00 at the
    start, −1 000.00 to Alfa, 2 000.00 at the end) — no opening balance, «fərq». The pages
    say why and offer the bank's 3 000.00 = 2 000.00 − (−1 000.00); taken — the statement
    opens with 3 000.00, nothing more is offered."""
    body = {"kind": "current", "iban": OTHER_OWN, "currency": "", "name": "Kapital 2", "digits": ""}
    status, made = post(site, "bank/new", body)
    assert status == 200, made
    path = kapital_file(tmp_path / "new.xlsx", OTHER_OWN, "AZN", "3000", LINES[:1])
    files = [{"name": "new.xlsx", "data": base64.b64encode(path.read_bytes()).decode()}]
    status, done = post(site, "bank/file", {"files": files})
    assert status == 200, done
    page = f"/api/c/Firm/bank/{made['key']}?from=2026-08-01&to=2026-08-31"
    offer = get(site, page)["opening"]
    assert offer["button"] == "Ввести остаток 3\u00a0000.00\u00a0₼"  # one word: no break
    assert "на начало 03.08.2026" in offer["text"]
    status, taken = post(site, f"bank/{made['key']}/opening", {})
    assert status == 200, taken
    after = get(site, page)
    assert after["opening"] is None
    first = next(s for s in after["statements"] if s["from"] == "2026-08-03")
    assert (first["opening"], first["status"]) == ("3000.00", "ok")
    status, again = post(site, f"bank/{made['key']}/opening", {})
    assert status == 400 and "уже введён" in again["error"]


def test_a_new_account_is_made_by_a_file_without_lines(site, tmp_path):
    """2026-12-11: the statement of an account the books lack, no operation in it (a rouble
    account, 0.00): nothing to post, yet the account the file brings is to be made — the
    page lets it be written and says so; written, the next check knows the account."""
    path = kapital_file(tmp_path / "empty.xlsx", OTHER_OWN, "USD", "0", [])
    files = [{"name": "empty.xlsx", "data": base64.b64encode(path.read_bytes()).decode()}]
    status, seen = post(site, "bank/file/check", {"files": files})
    assert status == 200, seen
    [file] = seen["files"]
    assert (file["chosen"], seen["rows"], seen["canWrite"]) == ("new", [], True)
    assert seen["summary"] == "Новых строк нет — будет добавлен счёт, новых счетов: 1."
    status, done = post(site, "bank/file", {"files": files, "places": {OTHER_OWN: "new"}})
    assert status == 200, done
    assert "новых счетов: 1" in done["summary"]
    _, again = post(site, "bank/file/check", {"files": files})
    [file] = again["files"]
    assert len(file["choices"]) == 1 and file["chosen"] == file["choices"][0]["key"]
    assert again["canWrite"] is False  # nothing more to write
    assert again["summary"] == "Новых строк нет — запишутся только остатки дней по выписке."


def test_the_check_groups_the_lines_by_counterparty(site, folder, sent):
    """D293: the page gets the new lines as decisions — Beta's advance to check first, the
    bank's fee one row without a counterparty — and the kinds a line may be said to be."""
    _, seen = post(site, "bank/file/check", {"files": sent})
    groups = {g["key"]: g for g in seen["groups"]}
    assert seen["groups"][0]["key"] == "2200000002|out"
    beta, fee, alfa = groups["2200000002|out"], groups["kind:fee|out"], groups["1100000001|out"]
    assert beta["doubt"] == "Станет черновиком: в назначении нет e-qaimə и долга нет — аванс?"
    assert (beta["out"], beta["operations"], beta["kind"]) == ("300.00", ["1003"], "supplier")
    assert (fee["name"], fee["tin"], fee["doubt"], fee["fixed"]) == (
        "Комиссия банка",
        "",
        "",
        False,
    )
    assert (alfa["name"], alfa["tin"], alfa["out"]) == ("ALFA MMC", "1100000001", "1000.00")
    assert [k["kind"] for k in seen["kinds"]["in"]] == ["customer", "supplier", "other"]
    assert "fee" in [k["kind"] for k in seen["kinds"]["out"]]


def test_all_right_on_the_page_posts_the_advance(site, folder, sent):
    """«Всё верно» of Beta: the check shows its 300.00 as posted — the balance meets the
    bank's 3 699.00 — and the load posts it; nothing said — it waits as a draft."""
    said = {"files": sent, "confirmed": ["2200000002|out"], "kinds": {}, "accounts": {}}
    _, seen = post(site, "bank/file/check", said)
    assert by_reference(seen)["1003"]["state"] == "новая — будет проведена"
    assert seen["balances"] == "Kapital AZN: по выписке 3 699.00 AZN, в программе 3 699.00."
    status, done = post(site, "bank/file", said)
    assert status == 200, done
    assert by_reference(done)["1003"]["state"] == "проведена"
    assert done["differs"] is False


def test_the_marked_counterparties_get_a_folder_and_its_account(site, folder, sent):
    """D297: Beta — new, no debt — is put into «Xarici» from the check; the folder's rule
    for a supplier is named in «Коды привязки счетов»; Beta's advance of 300.00 is then
    shown on that account. A fee names nobody: nothing to put anywhere."""
    _, seen = post(site, "bank/file/check", {"files": sent})
    assert seen["folders"] == [] and seen["groups"][0]["folder"] == ""
    parties = [{"tin": "2200000002", "name": "BETA MMC"}, {"tin": "", "name": ""}]
    status, done = post(site, "bank/folder", {"parties": parties, "group": "Xarici"})
    assert (status, done["moved"]) == (200, 1)
    assert done["message"] == "Контрагентов в группе: 1. Без VÖEN и не в справочнике — пропущены: 1"
    [xarici] = done["folders"]
    assert xarici["name"] == "Xarici"
    bank = next(b for b in get(site, "/api/c/Firm/bindings")["blocks"] if b["section"] == "bank")
    by_group = next(g for g in bank["groups"] if g["title"] == "По группе контрагентов")
    assert [r["label"] for r in by_group["rows"]] == ["Поставщик · Xarici", "Покупатель · Xarici"]
    conn = connect(folder[0] / "Firm.gl")
    tax = conn.execute("SELECT id, name FROM accounts WHERE code = '68.8'").fetchone()
    conn.close()
    key = f"group:{xarici['id']}:supplier"
    assert post(site, "bindings/bank", {"rows": {key: tax["id"]}})[0] == 200
    _, seen = post(site, "bank/file/check", {"files": sent})
    beta = next(g for g in seen["groups"] if g["key"] == "2200000002|out")
    assert (beta["folder"], beta["account"]) == ("Xarici", tax["name"])
    assert post(site, "bank/folder", {"parties": "x", "group": 1})[0] == 400


def test_a_company_without_a_bank_account_still_chooses_the_lines_account(tmp_path):
    """2026-12-11: the first statement of a company — no bank account in the books yet, the
    file brings it («+ новый счёт»). The check must still offer the GL accounts for a line:
    before, the list was asked by a bank account that did not exist and came back empty —
    «Выбрать счёт…» chose nothing."""
    data = tmp_path / "bare"
    data.mkdir()
    conn = connect(data / "Firm.gl")
    ledger = Ledger(conn)
    cid = ledger.create_company("Firm")
    ledger.set_company_tax_id(cid, OWN_TIN)
    apply_chart_template(ledger, cid, "1c77", "ru")
    conn.close()
    path = kapital_file(tmp_path / "first.xlsx", AZN_IBAN, "AZN", "5000", LINES)
    files = [{"name": "first.xlsx", "data": base64.b64encode(path.read_bytes()).decode()}]
    companies = Companies(Workspace(data))
    try:
        site = Site(companies, writable=True)
        status, seen = post(site, "bank/file/check", {"files": files})
        assert status == 200, seen
        assert seen["files"][0]["chosen"] == "new"
        assert seen["listKey"] == "new"
        names = account_names(data / "Firm.gl")
        found = get(site, f"/api/c/Firm/bank/{seen['listKey']}/accounts?q={names['60.1'][:6]}")
        assert names["60.1"] in [a["label"] for a in found["items"]]
        assert all(a["bank"] is None for a in found["items"])  # no bank account to move to
        # only the list of accounts: «new» is no bank account of an address
        assert site.answer("/api/c/Firm/bank/new").status == 404
    finally:
        companies.close()
