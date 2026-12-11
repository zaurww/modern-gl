"""«ƏDV depozit с портала» in the browser (D272, D273): the server signs in by the program's
portal window (here — a fake), only for the company's VÖEN (D113), the token never said to
the browser; the check writes nothing, the load posts what was ticked. The portal of
tests/helpers/vat_deposit.py (01–03.10.2026, hand-calculated there): Beta's 594.00 →
62.1 by two e-qaimə (Beta added by its VÖEN), Alfa's 12.44 → 60.1, the budget's 940.00 →
68.2, Beta from its bank 90.00 → 62.1 — posted; the company's own 200.00 — a draft (which
account, by hand); the rejected 50.00 is not there. The portal 1 000.00, the books 0.00."""

from __future__ import annotations

import json
from datetime import date

import pytest

from modern_gl.application.bank import BankPlace
from modern_gl.application.ledger import Ledger
from modern_gl.application.ledger.inputs import PostingInput
from modern_gl.application.workspace import Workspace
from modern_gl.application.workspace.chart_csv import apply_chart_template
from modern_gl.assistant.companies import Companies
from modern_gl.i18n import set_language
from modern_gl.infrastructure.db import connect
from modern_gl.infrastructure.etaxes import EtaxesClient
from modern_gl.web.bank import portal
from modern_gl.web.server import alone
from modern_gl.web.shared import portal as signing
from modern_gl.web.site import Site
from tests.helpers.eqaime import fake_token
from tests.helpers.vat_deposit import (
    BETA,
    BETA_NAME,
    OWN_TIN,
    PORTAL,
    FakeDepositPortal,
    as_json,
)
from tests.helpers.web import account_names, get

PERIOD = {"from": "2026-10-01", "to": "2026-10-03"}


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
    acc55 = ledger.account_id(cid, "55")
    ledger.set_account_type(cid, acc55, "vat_deposit")
    deposit = ledger.bank.add_bank_account(cid, "ƏDV depozit", acc55, "vat_deposit")
    alfa = ledger.add_subconto_value(cid, ledger.subconto_kind_id(cid, "counterparty"), "Альфа")
    ledger.set_subconto_value_tax(cid, alfa, "1100000001")
    conn.close()
    return (
        data,
        f"{acc55}-{deposit}",
        BankPlace(acc55, deposit, "ƏDV depozit", "55", None, "", "vat_deposit"),
    )


@pytest.fixture
def token():
    return fake_token(OWN_TIN)


class Window:
    """The program's portal window: the token the user signs in with; None — closed."""

    def __init__(self, token):
        self.token, self.opened = token, []

    def __call__(self, tin):
        self.opened.append(tin)
        return self.token


@pytest.fixture
def window(token, monkeypatch):
    opened = Window(token)
    monkeypatch.setattr(signing, "SIGN_IN", opened)
    monkeypatch.setattr(signing, "_TOKENS", {})
    return opened


@pytest.fixture
def fake(token):
    return FakeDepositPortal(as_json(PORTAL), token=token)


@pytest.fixture
def site(folder, fake, window, monkeypatch):
    monkeypatch.setattr(portal, "EtaxesClient", lambda t: EtaxesClient(t, send=fake))
    monkeypatch.setattr(portal, "_READ", {})  # what was read: of this test only
    companies = Companies(Workspace(folder[0]))
    yield Site(companies, writable=True)
    companies.close()


def post(site, path, body):
    reply = site.save(f"/api/c/Firm/{path}", json.dumps(body).encode())
    return reply.status, json.loads(reply.body)


def signed(site, folder):
    """The page signs in first (D273): a request of its own, the window when needed."""
    status, answer = post(site, f"bank/{folder[1]}/portal/signin", {})
    assert status == 200, answer
    return answer


def documents(folder) -> int:
    conn = connect(folder[0] / "Firm.gl")
    try:
        return conn.execute("SELECT COUNT(*) FROM documents").fetchone()[0]
    finally:
        conn.close()


def by_reference(answer):
    return {row["reference"]: row for row in answer["rows"]}


def test_the_page_says_nothing_was_loaded_yet(site, folder):
    page = get(site, f"/api/c/Firm/bank/{folder[1]}/portal")
    assert page["loaded"] == "С портала в этот счёт ещё ничего не загружалось."
    assert page["again"] is False
    assert page["start"] is False  # opened by itself: the period is the person's to choose
    assert page["period"]["to"] >= page["period"]["from"]


def test_the_page_keeps_the_period_of_the_accounts_page(site, folder):
    """The account's page showed the whole year: the portal page loads that year — up to
    today, the portal has nothing later; its usual periods are the portal's."""
    today = date.today()
    page = get(
        site, f"/api/c/Firm/bank/{folder[1]}/portal?from={today.year}-01-01&to={today.year}-12-31"
    )
    assert page["period"] == {"from": f"{today.year}-01-01", "to": today.isoformat()}
    assert page["start"] is True  # the button was pressed there: not pressed again here
    assert page["presets"][0]["caption"] == "Вчера"
    assert all(p["to"] <= today.isoformat() for p in page["presets"])


def test_the_check_says_what_each_operation_becomes_and_writes_nothing(site, folder, token):
    before = documents(folder)
    signed(site, folder)
    status, seen = post(site, f"bank/{folder[1]}/portal/check", PERIOD)
    assert status == 200, seen
    rows = by_reference(seen)
    names = account_names(folder[0] / "Firm.gl")  # by name, never by number (D276)
    assert rows["2619000000000001"]["becomes"] == (
        f"{names['62.1']} · MT260411000001 540.00; {names['62.1']} · MT260812000002 54.00"
    )
    assert rows["2619000000000002"]["becomes"] == f"{names['60.1']} · MT261011000003"
    assert rows["2619000000000003"]["account"] == names["68.2"]
    beta = rows["2619000000000001"]  # the legal form short, the portal's words under the mouse
    assert (beta["name"], beta["fullName"]) == ("BETA MMC", BETA_NAME)
    assert rows["2619000000000001"]["state"] == "новая — будет проведена"  # Beta by VÖEN
    assert rows["id20261003100000"]["state"] == "новая — будет проведена"
    own = rows["id20261003110000"]  # from the company's own bank: which account — by hand
    assert (own["state"], own["tone"]) == ("черновик: строка 1: не указан счёт", "amber")
    assert own["account"] == ""  # none yet: the page offers «Выбрать счёт…»
    # in words: the portal 1 000.00; the books 0 + 594 − 12.44 − 940 + 90 = −268.44 after —
    # 1 268.44 apart: the opening 1 068.44 and the 200.00 left a draft
    assert seen["balances"].endswith("на портале на 1 268.44 ₼ больше, чем в программе.")
    assert "2619000000000004" not in rows  # rejected
    assert seen["balances"].startswith("На портале сейчас 1 000.00 ₼, в программе 0.00 ₼")
    assert seen["canWrite"] is True
    assert documents(folder) == before
    assert token not in json.dumps(seen)  # the token is never said back


def test_the_window_opens_once_and_the_token_is_kept(site, folder, window):
    for _ in range(2):
        assert signed(site, folder) == {"done": True}
        status, _seen = post(site, f"bank/{folder[1]}/portal/check", PERIOD)
        assert status == 200
    assert window.opened == [OWN_TIN]


def test_reading_the_portal_never_opens_the_window(site, folder, window):
    """The check takes the token kept, it never waits for a window: the page signs in by a
    request of its own first."""
    status, seen = post(site, f"bank/{folder[1]}/portal/check", PERIOD)
    assert status == 400 and "нажмите ещё раз" in seen["error"]
    assert window.opened == []


def test_the_sign_in_and_the_portal_run_outside_the_reader():
    """The portal answers slowly: the rest of the site — the page asking how far the
    reading got among it — goes on answering meanwhile."""
    assert alone("/api/c/Firm/bank/68-1/portal/signin")
    assert alone("/api/c/Firm/bank/68-1/portal/check")
    assert alone("/api/c/Firm/bank/68-1/portal")
    assert not alone("/api/c/Firm/doc")


def test_the_page_is_told_how_far_the_reading_got(site, folder, monkeypatch):
    """2026-12-10: «не могу понять, загрузка идёт или стоит». Each page of the portal
    says the operations read so far; when done, nothing is said."""
    signed(site, folder)
    where = ("Firm", folder[1])
    said = []
    real = portal.say
    monkeypatch.setattr(portal, "say", lambda w, text: said.append(text) or real(w, text))
    status, _seen = post(site, f"bank/{folder[1]}/portal/check", PERIOD)
    assert status == 200
    assert said[0] == "Остаток ƏDV depozit на портале…"
    assert "Загружено операций: 6" in said
    assert said[-1] == ""
    assert get(site, f"/api/c/Firm/bank/{folder[1]}/portal/progress") == {"step": ""}
    portal.say(where, "Загружено операций: 3")
    assert get(site, f"/api/c/Firm/bank/{folder[1]}/portal/progress") == {
        "step": "Загружено операций: 3"
    }
    portal.say(where, "")


def test_a_tick_and_the_load_do_not_read_the_portal_again(site, folder, fake):
    """The portal is read once by «Загрузить с портала»; a tick and «Провести» take what
    the page shows. Loaded — the next look reads the portal anew."""
    signed(site, folder)
    post(site, f"bank/{folder[1]}/portal/check", PERIOD)
    read = len(fake.calls)
    status, _seen = post(site, f"bank/{folder[1]}/portal/check", {**PERIOD, "take": []})
    assert status == 200
    status, done = post(site, f"bank/{folder[1]}/portal", {**PERIOD, "take": ["2619000000000002"]})
    assert status == 200 and done["written"] is True
    assert len(fake.calls) == read
    post(site, f"bank/{folder[1]}/portal/check", {**PERIOD, "take": []})
    assert len(fake.calls) > read


def test_coming_back_to_the_page_shows_what_was_read(site, folder, fake):
    """2026-12-11: «кликну на другую вкладку и вернусь — загрузка пропадает». What was read
    is kept a few minutes: the page that comes back is told so (`kept`, its period) and
    asks for it without reading the portal again; loaded — nothing is kept."""
    signed(site, folder)
    assert get(site, f"/api/c/Firm/bank/{folder[1]}/portal")["kept"] is False
    post(site, f"bank/{folder[1]}/portal/check", PERIOD)
    read = len(fake.calls)
    page = get(site, f"/api/c/Firm/bank/{folder[1]}/portal")
    assert (page["kept"], page["start"]) == (True, False)
    assert page["period"] == {"from": PERIOD["from"], "to": PERIOD["to"]}
    status, seen = post(site, f"bank/{folder[1]}/portal/check", {**PERIOD, "kept": True})
    assert status == 200 and seen["rows"]
    assert len(fake.calls) == read
    post(site, f"bank/{folder[1]}/portal", PERIOD)
    assert get(site, f"/api/c/Firm/bank/{folder[1]}/portal")["kept"] is False


def test_a_sign_in_for_another_firm_is_refused(site, folder, window):
    window.token = fake_token("1999999999", name="BAŞQA MMC")
    status, seen = post(site, f"bank/{folder[1]}/portal/signin", {})
    assert status == 400
    assert "BAŞQA MMC" in seen["error"] and OWN_TIN in seen["error"]


def test_the_window_closed_says_so(site, folder, window):
    window.token = None
    status, seen = post(site, f"bank/{folder[1]}/portal/signin", {})
    assert status == 400 and "окно портала закрыто" in seen["error"]


def test_an_old_token_is_not_used_again(site, folder, window, token):
    signing._TOKENS[OWN_TIN] = fake_token(OWN_TIN, lifetime=-10)
    signed(site, folder)
    status, _seen = post(site, f"bank/{folder[1]}/portal/check", PERIOD)
    assert status == 200 and window.opened == [OWN_TIN]


def test_the_load_posts_and_loading_again_adds_nothing(site, folder, token):
    before = documents(folder)
    signed(site, folder)
    status, done = post(site, f"bank/{folder[1]}/portal", PERIOD)
    assert status == 200, done
    assert done["written"] is True and done["canWrite"] is False
    added = documents(folder) - before
    assert added == 5  # four posted, one draft
    page = get(site, f"/api/c/Firm/bank/{folder[1]}/portal")
    assert page["loaded"].startswith("Уже загружено с портала: 01.10–03.10.2026")
    status, again = post(site, f"bank/{folder[1]}/portal", PERIOD)
    assert status == 200 and documents(folder) - before == added
    assert all(r["state"].startswith("уже есть") for r in again["rows"])


def test_the_period_loaded_is_deleted_and_loaded_again(site, folder, token):
    """«Удалить загруженное за период»: the five lines of 01–03.10 go (their documents
    with them), the page is no more «loaded»; loading again writes the five back."""
    before = documents(folder)
    signed(site, folder)
    post(site, f"bank/{folder[1]}/portal", PERIOD)
    status, done = post(site, f"bank/{folder[1]}/remove-loaded", PERIOD)
    assert status == 200, done
    assert done["message"] == "Удалено строк: 5. Теперь загрузите выписку снова."
    assert documents(folder) == before
    page = get(site, f"/api/c/Firm/bank/{folder[1]}/portal")
    assert page["loaded"] == "С портала в этот счёт ещё ничего не загружалось."
    status, _again = post(site, f"bank/{folder[1]}/portal", PERIOD)
    assert status == 200 and documents(folder) - before == 5
    status, nothing = post(
        site, f"bank/{folder[1]}/remove-loaded", {"from": "2026-11-01", "to": "2026-11-30"}
    )
    assert nothing["message"] == "За этот период загруженных строк нет."


def test_only_the_ticked_are_loaded(site, folder, token):
    before = documents(folder)
    body = {**PERIOD, "take": ["2619000000000002"]}
    signed(site, folder)
    status, done = post(site, f"bank/{folder[1]}/portal", body)
    assert status == 200, done
    assert documents(folder) - before == 1


def test_not_a_deposit_account_is_refused(site, folder, token):
    conn = connect(folder[0] / "Firm.gl")
    ledger = Ledger(conn)
    cid = conn.execute("SELECT id FROM companies").fetchone()[0]
    acc51 = ledger.account_id(cid, "51")
    bank = ledger.bank.add_bank_account(cid, "Kapital", acc51, "current")
    conn.close()
    status, seen = post(site, f"bank/{acc51}-{bank}/portal/check", PERIOD)
    assert status == 400 and "депозит" in seen["error"]


def test_the_window_is_the_program_and_its_last_line_the_token(monkeypatch, token):
    import subprocess

    command = signing.sign_in_command(OWN_TIN, "az")
    assert command[-4:] == ["--portal-login", OWN_TIN, "--lang", "az"]
    ran = []

    def run(cmd, **kwargs):
        ran.append(cmd)
        return subprocess.CompletedProcess(cmd, 0, f"Qt says hello\n{token}\n", "")

    monkeypatch.setattr(signing.subprocess, "run", run)
    assert signing.window_sign_in(OWN_TIN) == token
    monkeypatch.setattr(
        signing.subprocess, "run", lambda cmd, **kw: subprocess.CompletedProcess(cmd, 1, "", "")
    )
    assert signing.window_sign_in(OWN_TIN) is None
    assert ran and ran[0][-3] == OWN_TIN


def _without_tin(folder):
    conn = connect(folder[0] / "Firm.gl")
    ledger = Ledger(conn)
    cid = conn.execute("SELECT id FROM companies").fetchone()[0]
    ledger.set_company_tax_id(cid, None)
    conn.close()


def _tin(folder):
    conn = connect(folder[0] / "Firm.gl")
    try:
        return conn.execute("SELECT tax_id FROM companies").fetchone()[0]
    finally:
        conn.close()


def test_without_its_vöen_the_company_is_asked_whose_the_firm_is(site, folder, window, token):
    """As the program asks (D113): the window for any firm, then «Это компания …?»;
    «Да» remembers the VÖEN, and the portal is read without another window."""
    _without_tin(folder)
    seen = signed(site, folder)
    assert window.opened == [""]  # any firm
    assert seen["askTin"] == OWN_TIN and "Это компания «Firm»?" in seen["ask"]
    assert _tin(folder) is None  # nothing remembered yet
    status, _done = post(site, f"bank/{folder[1]}/portal/tin", {"tin": OWN_TIN})
    assert status == 200 and _tin(folder) == OWN_TIN
    assert signed(site, folder) == {"done": True}
    status, seen = post(site, f"bank/{folder[1]}/portal/check", PERIOD)
    assert status == 200 and seen["rows"] and window.opened == [""]


def test_only_a_firm_signed_in_now_can_be_remembered(site, folder, window):
    _without_tin(folder)
    status, _seen = post(site, f"bank/{folder[1]}/portal/tin", {"tin": "1999999999"})
    assert status == 400 and _tin(folder) is None


ALFA = "1100000001|out"  # its money out: one decision of the page (D290)


def _account(folder, code):
    conn = connect(folder[0] / "Firm.gl")
    try:
        cid = conn.execute("SELECT id FROM companies").fetchone()[0]
        return Ledger(conn).account_id(cid, code)
    finally:
        conn.close()


def test_another_account_for_a_counterparty(site, folder, fake):
    """The company's chart may keep its suppliers elsewhere than 60: the account chosen on
    the page for Alfa (VÖEN 1100000001) goes on its line — before loading and in the books;
    Beta's lines keep their 62.1. The portal is not read again for the choice."""
    signed(site, folder)
    status, seen = post(site, f"bank/{folder[1]}/portal/check", PERIOD)
    alfa = by_reference(seen)["2619000000000002"]
    names = account_names(folder[0] / "Firm.gl")
    assert (alfa["account"], alfa["party"]) == (names["60.1"], ALFA)
    read = len(fake.calls)
    other = _account(folder, "76.3")  # with the counterparty, as 60
    chosen = {
        **PERIOD,
        "take": [r["reference"] for r in seen["rows"]],
        "accounts": {"1100000001": other},
    }
    status, again = post(site, f"bank/{folder[1]}/portal/check", chosen)
    assert status == 200, again
    rows = by_reference(again)
    assert rows["2619000000000002"]["becomes"] == f"{names['76.3']} · MT261011000003"
    assert rows["2619000000000001"]["account"] == names["62.1"]
    assert len(fake.calls) == read
    status, done = post(site, f"bank/{folder[1]}/portal", chosen)
    assert status == 200, done
    assert by_reference(done)["2619000000000002"]["state"] == "проведена"
    assert by_reference(done)["2619000000000002"]["party"] is None  # written: no choice
    conn = connect(folder[0] / "Firm.gl")
    try:  # Alfa's 12.44 paid from the deposit: Дт 76.3 Кт 55
        posted = conn.execute(
            "SELECT p.amount FROM postings p WHERE p.debit_account_id = ? "
            "AND p.credit_account_id = ?",
            (other, folder[2].account_id),
        ).fetchall()
    finally:
        conn.close()
    assert [r["amount"] for r in posted] == [1244]


def test_a_choice_of_no_account_is_refused(site, folder):
    signed(site, folder)
    body = {**PERIOD, "accounts": {"1100000001": "x"}}
    status, seen = post(site, f"bank/{folder[1]}/portal/check", body)
    assert status == 400 and "счетов" in seen["error"]


def test_the_kind_said_for_a_counterparty(site, folder, fake):
    """D282: the deposit's line says its kind, the account by name, the e-qaimə apart; the
    kind said for Alfa (a refund to a customer) brings the customers' account, 62.1."""
    signed(site, folder)
    status, seen = post(site, f"bank/{folder[1]}/portal/check", PERIOD)
    assert status == 200, seen
    alfa = by_reference(seen)["2619000000000002"]
    names = account_names(folder[0] / "Firm.gl")
    assert (alfa["kind"], alfa["account"], alfa["invoices"]) == (
        "supplier",
        names["60.1"],
        "MT261011000003",
    )
    assert [k["label"] for k in seen["kinds"]["out"]][:2] == ["ƏDV поставщику", "В бюджет"]
    beta = by_reference(seen)["2619000000000001"]  # two e-qaimə: each with its money
    assert beta["invoices"] == "MT260411000001 540.00, MT260812000002 54.00"
    said = {**PERIOD, "kinds": {"1100000001": "customer"}}
    status, again = post(site, f"bank/{folder[1]}/portal/check", said)
    assert status == 200, again
    alfa = by_reference(again)["2619000000000002"]
    assert (alfa["kind"], alfa["account"]) == ("customer", names["62.1"])


def test_a_kind_the_deposit_has_not_is_refused(site, folder):
    signed(site, folder)
    body = {**PERIOD, "kinds": {"1100000001": "salary"}}
    status, seen = post(site, f"bank/{folder[1]}/portal/check", body)
    assert status == 400 and "тип операции" in seen["error"]


def test_a_kind_of_the_companys_own_from_the_list(site, folder):
    """D282: «Kapital xərclər» added under the suppliers with its 76.3 — Alfa's line given
    it shows the kind and the account; a second one of the name is refused."""
    signed(site, folder)
    capex = _account(folder, "76.3")
    body = {"nature": "supplier", "name": "Kapital xərclər", "account": capex}
    status, made = post(site, "bank/types", body)
    assert status == 200, made
    status, twice = post(site, "bank/types", body)
    assert status == 400 and "уже есть" in twice["error"]
    said = {**PERIOD, "kinds": {"1100000001": made["kind"]}}
    status, seen = post(site, f"bank/{folder[1]}/portal/check", said)
    assert status == 200, seen
    alfa = by_reference(seen)["2619000000000002"]
    conn = connect(folder[0] / "Firm.gl")
    try:
        name = conn.execute("SELECT name FROM accounts WHERE id = ?", (capex,)).fetchone()[0]
    finally:
        conn.close()
    assert (alfa["kind"], alfa["nature"], alfa["account"]) == (made["kind"], "supplier", name)
    assert {"kind": made["kind"], "label": "ƏDV поставщику · Kapital xərclər"} in seen["kinds"][
        "out"
    ]


def group_of(seen, key):
    return next(g for g in seen["groups"] if g["key"] == key)


def test_the_operations_are_looked_through_by_counterparty(site, folder):
    """D290: five operations are four rows — Beta's two in one, 594 + 90 = 684.00; first
    the one to check (the own transfer, a draft), then by amount; in 594 + 90 + 200 =
    884.00, out 12.44 + 940 = 952.44."""
    signed(site, folder)
    _status, seen = post(site, f"bank/{folder[1]}/portal/check", PERIOD)
    assert [(g["key"], len(g["operations"]), g["in"], g["out"]) for g in seen["groups"]] == [
        (f"{OWN_TIN}|in", 1, "200.00", ""),
        ("1602473621|out", 1, "", "940.00"),
        (f"{BETA}|in", 2, "684.00", ""),
        (ALFA, 1, "", "12.44"),
    ]
    assert seen["groups"][0]["doubt"].startswith("Станет черновиком")
    assert seen["summary"] == "Операций 5  ·  приход 884.00 ₼  ·  расход 952.44 ₼"
    assert group_of(seen, f"{BETA}|in")["kind"] == "customer"


def test_one_action_for_two_counterparties(site, folder):
    """The marked Alfa and Beta given one account, 76.3: three operations, one request."""
    signed(site, folder)
    other = _account(folder, "76.3")
    said = {**PERIOD, "accounts": {ALFA: other, f"{BETA}|in": other}, "confirmed": [ALFA]}
    status, seen = post(site, f"bank/{folder[1]}/portal/check", said)
    assert status == 200, seen
    name = account_names(folder[0] / "Firm.gl")["76.3"]
    assert [group_of(seen, k)["account"] for k in (ALFA, f"{BETA}|in")] == [name, name]


def test_what_the_first_load_lacks_is_the_opening_balance(site, folder):
    """The own transfer left out of the portal's period: 01–02.10 — in 594.00, out 952.44;
    the balance now 1 000.00 less 90 + 200 after it — at the start 1 068.44. Taken after the
    load, at the end of 02.10 the books have 710.00, today's portal has 290.00 more — the
    two operations of 03.10; taken back — the books have nothing again."""
    key = folder[1]
    signed(site, folder)
    _status, done = post(site, f"bank/{key}/portal", TWO_DAYS)
    offered = done["opening"]
    assert "1 068.44" in offered["button"].replace("\u00a0", " ")
    assert offered["balances"] == (
        "На портале сейчас 1 000.00 ₼, в программе 710.00 ₼ — на портале на 290.00 ₼ "
        "больше, чем в программе."
    )
    assert post(site, f"bank/{key}/opening", {})[0] == 200
    page = get(site, f"/api/c/Firm/bank/{key}?from=2026-01-01&to=2026-12-31")
    start = page["statements"][-1]  # the opening balance is no turnover and no statement
    assert (start["from"], start["words"], start["tone"]) == (
        "2026-09-30",
        "начальный остаток",
        None,
    )
    assert (start["in"], start["closing"]) == ("0.00", "1068.44")
    assert page["total"] == {"in": "594.00", "out": "952.44", "lines": 3, "drafts": 0}
    accounts = get(site, "/api/c/Firm/bank")["groups"]
    assert accounts[0]["accounts"][0]["checks"] == "всё сверено"
    status, gone = post(site, f"bank/{key}/remove-loaded", TWO_DAYS)
    assert status == 200 and "1 068.44" in gone["opening"]["text"].replace("\u00a0", " ")
    assert post(site, f"bank/{key}/opening/remove", {})[0] == 200
    assert documents(folder) == 0
    status, again = post(site, f"bank/{key}/opening/remove", {})
    assert (status, again["error"]) == (400, "Начального остатка на этом счёте нет")


def test_the_gap_of_the_first_load_is_said_before_it(site, folder, fake):
    """Without the draft (the own transfer not there) the whole gap is the opening:
    1 000.00 − (594 − 12.44 − 940 + 90) = 1 268.44, and it is no alarm."""
    fake.rows = [r for r in fake.rows if r["tin"] != OWN_TIN]
    signed(site, folder)
    _status, seen = post(site, f"bank/{folder[1]}/portal/check", PERIOD)
    assert seen["balances"].startswith("На начало 01.10.2026 на портале было 1 268.44 ₼")
    assert seen["differs"] is False


def test_a_doubt_not_answered_waits_and_the_result_says_so(site, folder, fake):
    """D292. The 90.00 of 03.10 comes from Alfa, which is paid 12.44: a firm in both roles,
    the way of less money (12.44 out) is asked. Loaded with no answer: 12.44 is a draft that
    says the question — as the own transfer of 200.00, a draft of old; the result says two
    wait. Answered («Всё верно») — it would be posted (`test_deposit_review`)."""
    late = next(r for r in fake.rows if r["id"] == "id20261003100000")
    late.update(tin=ALFA.split("|", maxsplit=1)[0], name="ALFA MMC")
    signed(site, folder)
    _status, seen = post(site, f"bank/{folder[1]}/portal/check", PERIOD)
    assert group_of(seen, ALFA)["doubt"].startswith("Эта фирма и сама платит вам")
    status, done = post(site, f"bank/{folder[1]}/portal", PERIOD)
    assert status == 200, done
    row = by_reference(done)["2619000000000002"]
    assert row["tone"] == "amber" and row["state"].startswith(
        "черновик: Эта фирма и сама платит вам"
    )
    assert "Не проведено операций: 2 — ответьте на них в выписке" in done["opening"]["balances"]


def test_one_cause_of_a_difference_is_said_once(site, folder):
    """The opening not entered: 01, 02 and 03.10 all lack 1 068.44 (03.10 — 1 268.44 with
    the draft): red on the day the difference appeared, quiet on the others;
    said of the portal, not of a bank. In 594 + 90 = 684.00, out 952.44, 4 lines."""
    key = folder[1]
    signed(site, folder)
    post(site, f"bank/{key}/portal", PERIOD)
    page = get(site, f"/api/c/Firm/bank/{key}?from=2026-10-01&to=2026-10-31")
    said = [(s["from"], s["words"], s["tone"]) for s in reversed(page["statements"])]
    assert said[0] == (
        "2026-10-01",
        "на портале на 1 068.44 ₼ больше, чем в программе",
        "red",
    )
    assert said[1] == ("2026-10-02", "та же разница", None)
    # 03.10 lacks 1 268.44, but 200.00 of it is its draft (D299): the cause is the same one
    assert said[2] == ("2026-10-03", "та же разница", None)
    assert page["total"] == {"in": "684.00", "out": "952.44", "lines": 4, "drafts": 1}


TWO_DAYS = {"from": "2026-10-01", "to": "2026-10-02"}


def test_a_loaded_period_is_reconciled_with_the_portal(site, folder):
    """01–02.10 by the portal: 1 000.00 now, 90 + 200 came after → 710.00 at the end;
    in 594.00, out 12.44 + 940.00 = 952.44 → 1 068.44 at the start. The books start from
    nothing: in and out are the same, the end is 594 − 952.44 = −358.44 — 1 068.44 apart."""
    signed(site, folder)
    assert post(site, f"bank/{folder[1]}/portal/check", TWO_DAYS)[0] == 200
    status, done = post(site, f"bank/{folder[1]}/portal", {**TWO_DAYS, "post": True})
    assert status == 200, done
    found = done["reconciliation"]
    assert (found["agreed"], found["marked"], found["rows"]) == (False, False, [])
    assert found["words"] == (
        "Совпадает 3, отличается 0, только на портале 0, только в программе 0"
        "; остатки на конец расходятся на 1 068.44 ₼."
    )
    status, said = post(site, f"bank/{folder[1]}/portal/reconciled", TWO_DAYS)
    assert (status, said["error"]) == (
        400,
        "Период не совпадает с порталом — сначала разберите расхождения",
    )
    # the opening balance of the account entered: 1 068.44 on 30.09 — the end is 710.00
    conn = connect(folder[0] / "Firm.gl")
    ledger = Ledger(conn)
    cid = 1
    owner = ledger.add_subconto_value(cid, ledger.subconto_kind_id(cid, "counterparty"), "Təsisçi")
    ledger.post_new(
        cid,
        "2026-09-30",
        [
            PostingInput(
                folder[2].account_id,
                ledger.account_id(cid, "80"),
                "1068.44",
                [folder[2].value_id],
                [owner],
            )
        ],
    )
    conn.close()
    status, seen = post(site, f"bank/{folder[1]}/portal/check", TWO_DAYS)
    assert status == 200, seen
    found = seen["reconciliation"]
    assert (seen["canWrite"], found["agreed"], found["marked"]) == (False, True, False)
    assert found["words"] == "Всё совпадает: операции и остатки портала и программы одинаковы."
    status, said = post(site, f"bank/{folder[1]}/portal/reconciled", TWO_DAYS)
    assert status == 200, said
    assert said["message"].startswith("Период 01.10–02.10.2026 отмечен сверенным")
    status, seen = post(site, f"bank/{folder[1]}/portal/check", TWO_DAYS)
    assert (seen["reconciliation"]["marked"], seen["changes"]) == (True, [])


def test_while_there_is_something_to_load_nothing_is_reconciled(site, folder):
    signed(site, folder)
    status, seen = post(site, f"bank/{folder[1]}/portal/check", TWO_DAYS)
    assert (status, seen["canWrite"], seen["reconciliation"]) == (200, True, None)
