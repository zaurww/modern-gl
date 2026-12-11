"""The marked lines of a statement in the browser: the search, the changes to the marked at
once (D256), a deleted line of the bank restored (D243) — by D285.

Kapital AZN on 51 has 10 000.00 from 01.03 (the founder's money, document №1). Then, by hand:
  A, 02.03, posted: 1 500.00 out, 76.5 «Неопознанные» — the bank's line (reference R-A,
     by the bank 1 500.00), «AZERSUN HOLDING MMC», VÖEN 1700000001
  B, 03.03, draft:    300.00 out, the same — the bank's line R-B
  C, 03.03, posted: 1 500.00 out to 26 «Прочие», «Bina MMC» — typed by hand
The balance: 10 000.00 − 1 500.00 − 1 500.00 = 7 000.00 (a draft does not move it).
«azersun» finds A and B: out 1 500.00 + 300.00 = 1 800.00; «azersun 1500» — A alone.
A and C deleted: 10 000.00 again; A stays in the statement, crossed out; C is gone.
"""

from __future__ import annotations

import json

import pytest

from modern_gl.application.bank import OUT, BankLine, BankOperationInput
from modern_gl.application.ledger import Ledger
from modern_gl.application.ledger.inputs import PostingInput
from modern_gl.application.workspace import Workspace
from modern_gl.application.workspace.chart_csv import apply_chart_template
from modern_gl.assistant.companies import Companies
from modern_gl.i18n import set_language
from modern_gl.infrastructure.db import connect
from modern_gl.web.site import Site
from tests.helpers.web import get

MARCH = "from=2026-03-01&to=2026-03-03"


@pytest.fixture(autouse=True)
def russian():
    set_language("ru")
    yield
    set_language("az")


@pytest.fixture
def firm(tmp_path):
    data = tmp_path / "data"
    data.mkdir()
    conn = connect(data / "Firm.gl")
    ledger = Ledger(conn)
    cid = ledger.create_company("Firm")
    apply_chart_template(ledger, cid, "1c77", "ru")
    acc = {c: ledger.account_id(cid, c) for c in ("26", "51", "76.5", "80")}
    kapital = ledger.bank.add_bank_account(cid, "Kapital AZN", acc["51"], "current")
    other = ledger.bank.add_bank_account(cid, "Paşa AZN", acc["51"], "current")
    parties = ledger.subconto_kind_id(cid, "counterparty")
    costs = ledger.subconto_kind_id(cid, "cost_item")
    ids = {
        "owner": ledger.add_subconto_value(cid, parties, "Учредитель"),
        "unknown": ledger.add_subconto_value(cid, parties, "Неопознанные"),
        "azersun": ledger.add_subconto_value(cid, parties, "Azersun Holding"),
        "misc": ledger.add_subconto_value(cid, costs, "Прочие"),
        "rent": ledger.add_subconto_value(cid, costs, "Аренда"),
        "costs": costs,
        "kapital": f"{acc['51']}-{kapital}",
        "other": f"{acc['51']}-{other}",
    }
    ledger.post_new(
        cid, "2026-03-01", [PostingInput(acc["51"], acc["80"], "10000", [kapital], [ids["owner"]])]
    )

    def out(day, amount, account, party, tin, *, post, bank):
        unknown = account == "76.5"
        data = BankOperationInput(
            doc_date=day,
            direction=OUT,
            account_id=acc["51"],
            subconto=(kapital,),
            lines=(BankLine(acc[account], amount, () if unknown else (ids["misc"],)),),
            counterparty_id=ids["unknown"] if unknown else None,
            memo=f"Ödəniş {party}",
            party_name=party,
            party_tin=tin,
            reference=bank,
            bank_amount=amount if bank else None,
        )
        return ledger.bank.save_bank_operation(cid, data, post=post)

    azersun = ("AZERSUN HOLDING MMC", "1700000001")
    out("2026-03-02", 150_000, "76.5", *azersun, post=True, bank="R-A")
    out("2026-03-03", 30_000, "76.5", *azersun, post=False, bank="R-B")
    out("2026-03-03", 150_000, "26", "Bina MMC", "", post=True, bank="")
    conn.close()
    return data, ids


@pytest.fixture
def site(firm):
    companies = Companies(Workspace(firm[0]))
    yield Site(companies, writable=True)
    companies.close()


A, B, C = 2, 3, 4  # the numbers of the documents


def save(site, firm, what, body, key="kapital"):
    reply = site.save(f"/api/c/Firm/bank/{firm[1][key]}/{what}", json.dumps(body).encode())
    return reply.status, json.loads(reply.body)


def statement(site, firm):
    return get(site, f"/api/c/Firm/bank/{firm[1]['kapital']}/statement?{MARCH}")


def lines(site, firm):
    return {x["number"]: x for x in statement(site, firm)["statement"]["lines"]}


def closing(site, firm):
    return statement(site, firm)["statement"]["closing"]


def test_a_statement_says_which_lines_can_be_marked(site, firm):
    answer = statement(site, firm)
    shown = [(x["number"], x["operation"], x["removal"]) for x in answer["statement"]["lines"]]
    # the founder's money is a journal document: opened, not changed here
    assert shown == [(1, False, None), (A, True, None), (B, True, None), (C, True, None)]
    assert answer["statement"]["closing"] == "7000.00"
    kinds = [k["kind"] for k in answer["marked"]["kinds"]]
    assert "supplier" in kinds and "transfer" not in kinds  # a transfer — one by one


def test_a_reader_is_offered_nothing_to_change(firm):
    companies = Companies(Workspace(firm[0]))
    try:
        reader = Site(companies, writable=False)
        assert "marked" not in statement(reader, firm)
    finally:
        companies.close()


def test_the_search_finds_by_name_and_amount(site, firm):
    key = firm[1]["kapital"]
    found = get(site, f"/api/c/Firm/bank/{key}/found?{MARCH}&q=azersun")
    assert found["numbers"] == [A, B]
    assert found["summary"] == "Найдено: 2 · приход 0.00 · расход 1 800.00"
    assert get(site, f"/api/c/Firm/bank/{key}/found?{MARCH}&q=azersun 1500")["numbers"] == [A]
    assert get(site, f"/api/c/Firm/bank/{key}/found?{MARCH}&q=1500 -azersun")["numbers"] == [C]


def test_another_counterparty_on_the_marked(site, firm):
    body = {"action": "counterparty", "numbers": [A, B], "value": firm[1]["azersun"]}
    assert save(site, firm, "marked", body) == (200, {"message": "Изменено операций: 2"})
    shown = lines(site, firm)
    assert shown[A]["counterparty"] == shown[B]["counterparty"] == "Azersun Holding"
    assert (shown[A]["status"], shown[B]["status"]) == ("posted", "draft")  # each as it was
    assert closing(site, firm) == "7000.00"
    # the same again: nothing to change
    assert save(site, firm, "marked", body)[1] == {"message": "Изменено операций: 0"}


def test_another_kind_on_the_marked(site, firm):
    assert lines(site, firm)[A]["corr"] == "76.5"
    body = {"action": "kind", "numbers": [A, B], "value": "supplier"}
    assert save(site, firm, "marked", body) == (200, {"message": "Изменено операций: 2"})
    assert lines(site, firm)[A]["corr"].startswith("60")  # the kind's account
    assert closing(site, firm) == "7000.00"


def test_an_expense_item_on_the_marked(site, firm):
    key, ids = firm[1]["kapital"], firm[1]
    offered = get(site, f"/api/c/Firm/bank/{key}/directories?numbers={C}")
    assert ids["costs"] in [d["kind"] for d in offered["directories"]]
    body = {"action": "value", "numbers": [C], "value": ids["rent"]}
    assert save(site, firm, "marked", body) == (200, {"message": "Изменено операций: 1"})
    # 26 «Аренда»: C's 1 500.00, «Прочие» has nothing left
    card = "/api/c/Firm/card?account=26&from=2026-03-01&to=2026-03-31&subconto=[{}]"
    assert get(site, card.format(ids["rent"]))["card"]["closing_balance"] == "1500.00"
    assert get(site, card.format(ids["misc"]))["card"]["closing_balance"] == "0.00"


def test_what_is_not_this_accounts_operation_changes_nothing(site, firm):
    ids = firm[1]
    journal = {"action": "counterparty", "numbers": [A, 1], "value": ids["azersun"]}
    status, said = save(site, firm, "marked", journal)
    assert (status, said["error"]) == (404, "№1 — не операция банка")
    status, said = save(site, firm, "marked", {**journal, "numbers": [A]}, key="other")
    assert (status, said["error"]) == (400, f"№{A} — не этого счёта")
    assert save(site, firm, "marked", {"action": "burn", "numbers": [A]})[0] == 400
    assert save(site, firm, "marked", {"action": "remove", "numbers": []})[0] == 400
    assert lines(site, firm)[A]["counterparty"] == "Неопознанные"


def test_the_marked_deleted_and_taken_back(site, firm):
    status, done = save(site, firm, "marked", {"action": "remove", "numbers": [A, C]})
    assert status == 200
    assert done["message"] == "Удалено операций: 2  ·  строк банка 1 — в «Удалённых» выписки"
    left = statement(site, firm)["statement"]
    # the bank's line stays where it was, with no document; the typed one is gone
    removed = [x for x in left["lines"] if x["removal"] is not None]
    assert [(x["number"], x["status"], x["out"], x["balance"]) for x in removed] == [
        (None, "removed", "1500.00", None)
    ]
    assert [x["number"] for x in left["lines"] if x["number"]] == [1, B]
    assert left["closing"] == "10000.00"
    # «Geri al»: both are back — once
    assert save(site, firm, "undo", {"token": done["undo"]}) == (
        200,
        {"message": "Возвращено операций: 2"},
    )
    back = statement(site, firm)["statement"]
    assert [x["status"] for x in back["lines"]] == ["posted", "posted", "draft", "posted"]
    assert back["closing"] == "7000.00"
    assert save(site, firm, "undo", {"token": done["undo"]})[0] == 400


def test_a_deleted_line_of_the_bank_is_restored(site, firm):
    save(site, firm, "marked", {"action": "remove", "numbers": [A]})
    assert closing(site, firm) == "8500.00"  # 10 000.00 − C 1 500.00
    removal = next(
        x["removal"] for x in statement(site, firm)["statement"]["lines"] if x["removal"]
    )
    key = firm[1]["kapital"]
    assert get(site, f"/api/c/Firm/bank/{key}/found?{MARCH}&q=azersun")["removals"] == [removal]
    restore = {"action": "restore", "removals": [removal]}
    assert save(site, firm, "removed", restore, key="other")[0] == 400  # not that account's
    assert save(site, firm, "removed", restore) == (
        200,
        {"message": "Восстановлено операций: 1"},
    )
    back = statement(site, firm)["statement"]
    assert all(x["removal"] is None for x in back["lines"])
    restored = next(x for x in back["lines"] if x["number"] not in (1, B, C))
    # posted as it was, with what it had; its number is new
    assert (restored["status"], restored["out"], restored["counterparty"]) == (
        "posted",
        "1500.00",
        "Неопознанные",
    )
    assert back["closing"] == "7000.00"
    assert save(site, firm, "removed", restore)[0] == 404  # it is no longer removed


def test_a_deleted_line_is_a_duplicate_or_not(site, firm):
    save(site, firm, "marked", {"action": "duplicates", "numbers": [A]})

    def removed():
        return next(x for x in statement(site, firm)["statement"]["lines"] if x["removal"])

    line = removed()
    assert line["duplicate"] is True
    body = {"action": "missing", "removals": [line["removal"]]}
    assert save(site, firm, "removed", body)[0] == 200
    assert removed()["duplicate"] is False
    assert save(site, firm, "removed", {**body, "action": "duplicate"})[0] == 200
    assert removed()["duplicate"] is True


# ---- the rest of «Отмечено»: posting, moving, another account, «not this account» -------


def paşa_closing(site, firm):
    answer = get(site, f"/api/c/Firm/bank/{firm[1]['other']}/statement?{MARCH}")
    return answer["statement"]["closing"]


def test_the_marked_drafts_posted_and_back(site, firm):
    status, done = save(site, firm, "marked", {"action": "post", "numbers": [A, B]})
    assert (status, done["message"]) == (200, "Проведено: 1")  # A is posted already
    assert closing(site, firm) == "6700.00"  # 7 000.00 − B 300.00
    assert save(site, firm, "undo", {"token": done["undo"]})[1] == {
        "message": "Возвращено в черновики: 1"
    }
    assert (lines(site, firm)[B]["status"], closing(site, firm)) == ("draft", "7000.00")
    # nothing to post among the marked: said, nothing done
    status, said = save(site, firm, "marked", {"action": "post", "numbers": [A]})
    assert (status, said["error"]) == (400, "Отметьте черновики банковских операций галочкой")


def test_the_marked_posted_go_back_to_drafts(site, firm):
    status, done = save(site, firm, "marked", {"action": "unpost", "numbers": [A, B]})
    assert (status, done["message"]) == (200, "Возвращено в черновики: 1")
    assert (lines(site, firm)[A]["status"], closing(site, firm)) == ("draft", "8500.00")
    assert save(site, firm, "undo", {"token": done["undo"]})[1] == {"message": "Проведено: 1"}
    assert (lines(site, firm)[A]["status"], closing(site, firm)) == ("posted", "7000.00")


def test_the_marked_moved_to_another_account(site, firm):
    other = firm[1]["other"]
    offered = statement(site, firm)["marked"]["targets"]
    assert offered == [{"key": other, "title": "Paşa AZN"}]
    body = {"action": "move", "numbers": [C], "value": other}
    assert save(site, firm, "marked", body) == (200, {"message": "Перенесено на Paşa AZN: 1"})
    # 10 000.00 − A 1 500.00 here; C's 1 500.00 left Paşa, which had nothing
    assert (closing(site, firm), paşa_closing(site, firm)) == ("8500.00", "-1500.00")
    assert save(site, firm, "marked", {**body, "numbers": [A], "value": "999"})[0] == 404


def test_another_account_on_the_marked_lines(site, firm):
    key, ids = firm[1]["kapital"], firm[1]
    used = get(site, f"/api/c/Firm/bank/{key}/directories?numbers={C}")["accounts"]
    assert [a["label"] for a in used] == ["Общехозяйственные расходы"]  # by name (D276)
    items = get(site, f"/api/c/Firm/bank/{key}/accounts?q=Расходы на продажу")["items"]
    sales = next(a["id"] for a in items if a["label"] == "Расходы на продажу")
    body = {"action": "account", "numbers": [C], "value": [used[0]["id"], sales]}
    assert save(site, firm, "marked", body) == (200, {"message": "Счёт сменён у операций: 1"})
    card = "/api/c/Firm/card?account={}&from=2026-03-01&to=2026-03-31&subconto=[{}]"
    # 44 «Прочие»: C's 1 500.00 — the expense item went with the line; 26 has nothing
    assert get(site, card.format("44", ids["misc"]))["card"]["closing_balance"] == "1500.00"
    assert get(site, card.format("26", ids["misc"]))["card"]["closing_balance"] == "0.00"
    assert save(site, firm, "marked", {**body, "value": [1]})[0] == 400


def test_not_this_account_takes_the_banks_lines_with_no_trace(site, firm):
    # a line typed by hand keeps them all
    assert save(site, firm, "marked", {"action": "not-this", "numbers": [A, C]})[0] == 400
    assert closing(site, firm) == "7000.00"
    status, done = save(site, firm, "marked", {"action": "not-this", "numbers": [A]})
    assert (status, done["message"]) == (200, "Убрано строк банка: 1")
    left = statement(site, firm)["statement"]
    assert [x["number"] for x in left["lines"]] == [1, B, C]  # not even crossed out
    assert left["closing"] == "8500.00"
    assert save(site, firm, "undo", {"token": done["undo"]})[1] == {
        "message": "Возвращено операций: 1"
    }
    assert closing(site, firm) == "7000.00"
    # a crossed-out line goes the same way
    save(site, firm, "marked", {"action": "remove", "numbers": [B]})
    removal = next(
        x["removal"] for x in statement(site, firm)["statement"]["lines"] if x["removal"]
    )
    body = {"action": "not-this", "numbers": [], "removals": [removal]}
    assert save(site, firm, "marked", body)[0] == 200
    assert all(x["removal"] is None for x in statement(site, firm)["statement"]["lines"])


def test_a_draft_line_is_given_its_kind_as_when_loaded(site, firm):
    """The draft B (300.00 out, «Прочее» on 76.5) answers on its own line, with the kinds
    and words of the load (D293); what is posted has nothing to choose."""
    answer = statement(site, firm)
    shown = {x["number"]: (x["choice"], x["kind"]) for x in answer["statement"]["lines"]}
    assert shown == {
        1: (None, ""),
        A: (None, "Прочее"),
        B: ("other", "Прочее"),
        C: (None, "Прочее"),
    }
    out = {k["kind"]: k["label"] for k in answer["kinds"]["out"]}
    assert out["supplier"] == "Оплата поставщику" and "transfer" not in out
    body = {"action": "kind", "numbers": [B], "value": "supplier"}
    assert save(site, firm, "marked", body) == (200, {"message": "Изменено операций: 1"})
    line = lines(site, firm)[B]
    assert (line["choice"], line["kind"], line["status"]) == (
        "supplier",
        "Оплата поставщику",
        "draft",
    )
    assert line["corr"].startswith("60")
    assert closing(site, firm) == "7000.00"  # still a draft: the balance is as it was


def test_a_kind_of_the_companys_own_takes_the_line_to_its_account(site, firm):
    """«Аренда» under «Поставщик» posts to 26: the draft B goes there, and says so."""
    key = firm[1]["kapital"]
    found = get(site, f"/api/c/Firm/bank/{key}/accounts?q=26")["items"]
    costs = next(a["account"] for a in found if a["bank"] is None)
    reply = site.save(
        "/api/c/Firm/bank/types",
        json.dumps({"nature": "supplier", "name": "Аренда", "account": costs}).encode(),
    )
    kind = json.loads(reply.body)["kind"]
    body = {"action": "kind", "numbers": [B], "value": kind}
    assert save(site, firm, "marked", body) == (200, {"message": "Изменено операций: 1"})
    line = lines(site, firm)[B]
    assert (line["choice"], line["kind"], line["corr"]) == (
        kind,
        "Оплата поставщику · Аренда",
        "26",
    )
    assert save(site, firm, "marked", body)[1] == {"message": "Изменено операций: 0"}
    # the nature alone again: the company's kind is taken off, the account of its type stays
    save(site, firm, "marked", {**body, "value": "supplier"})
    assert lines(site, firm)[B]["choice"] == "supplier"
    assert save(site, firm, "marked", {**body, "value": "#999"})[0] == 404


def test_the_account_of_a_draft_chosen_on_its_line(site, firm):
    key = firm[1]["kapital"]
    found = get(site, f"/api/c/Firm/bank/{key}/accounts?q=26")["items"]
    costs = next(a["account"] for a in found if a["bank"] is None)
    body = {"action": "line-account", "numbers": [B], "value": costs}
    assert save(site, firm, "marked", body) == (200, {"message": "Изменено операций: 1"})
    assert lines(site, firm)[B]["corr"] == "26"
    assert save(site, firm, "marked", body)[1] == {"message": "Изменено операций: 0"}
    assert save(site, firm, "marked", {**body, "value": "x"})[0] == 400


def test_a_day_that_differs_only_by_its_draft_waits(site, firm):
    """03.03: the books end with 7 000.00, the bank says 6 700.00 — the draft B, 300.00
    out, is all that keeps them apart: the day waits, it does not differ; the list says
    the drafts once over itself. With 6 650.00 by the bank 50.00 stay apart even so."""
    key = firm[1]["kapital"]
    day = {"from": "2026-03-03", "to": "2026-03-03"}
    assert save(site, firm, "closing", {**day, "amount": "6700"})[0] == 200
    answer = get(site, f"/api/c/Firm/bank/{key}?{MARCH}")
    top = answer["statements"][0]
    assert (top["from"], top["status"], top["difference"], top["drafts"]) == (
        "2026-03-03",
        "waits",
        "-300.00",
        1,
    )
    assert (top["words"], top["tone"]) == ("ждёт черновиков", "amber")
    assert answer["total"]["drafts"] == 1
    assert answer["waiting"] == "Не проведено черновиков: 1. Остаток считается без них."
    save(site, firm, "closing", {**day, "amount": "6650"})
    top = get(site, f"/api/c/Firm/bank/{key}?{MARCH}")["statements"][0]
    assert (top["status"], top["tone"]) == ("diff", "red")
    assert top["words"] == "в банке на 50.00 меньше, чем в программе — и с черновиками"
