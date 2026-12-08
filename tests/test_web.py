"""The reports in a browser (D207): only reading, on this computer only.

Figures — the golden example of conftest (hand-calculated there): February 2026,
531 opening Ct 200, turnover Ct 500, closing Ct 700; total closing 10 700 / 10 700.
"""

import hashlib
import http.client
import json
import threading
from concurrent.futures import ThreadPoolExecutor
from http.server import ThreadingHTTPServer
from pathlib import Path
from urllib.parse import quote

import pytest

from modern_gl.application.ledger import Ledger
from modern_gl.application.workspace import Workspace
from modern_gl.assistant.companies import Companies
from modern_gl.desktop.theme.palette import SYSTEM_PAIR, THEMES, Palette
from modern_gl.i18n import set_language
from modern_gl.infrastructure.db import connect
from modern_gl.web.bundle import STATIC
from modern_gl.web.layout import COLORS
from modern_gl.web.server import JSON, Site, make_handler
from tests.conftest import build_demo

FEBRUARY = "from=2026-02-01&to=2026-02-28"


@pytest.fixture(autouse=True)
def russian():
    set_language("ru")
    yield
    set_language("az")


@pytest.fixture
def folder(tmp_path):
    data = tmp_path / "data"
    data.mkdir()
    conn = connect(data / "Alfa.gl")
    build_demo(Ledger(conn), "Alfa MMC")
    conn.close()
    return data


@pytest.fixture
def site(folder):
    companies = Companies(Workspace(folder))
    yield Site(companies)
    companies.close()


def test_one_company_opens_at_once(site):
    reply = site.answer("/")
    assert reply.status == 302
    assert reply.location == "/c/Alfa%20MMC/osv"


def test_trial_balance_shows_the_hand_calculated_figures(site):
    reply = site.answer(f"/api/c/Alfa/osv?{FEBRUARY}")
    assert (reply.status, reply.kind) == (200, JSON)
    osv = json.loads(reply.body)
    row = next(r for r in osv["rows"] if r["code"] == "531")
    assert row["opening"] == {"debit": "0.00", "credit": "200.00"}
    assert row["turnover"] == {"debit": "0.00", "credit": "500.00"}
    assert row["closing"] == {"debit": "0.00", "credit": "700.00"}
    assert osv["total"]["closing"] == {"debit": "10700.00", "credit": "10700.00"}
    assert osv["period"] == {"from": "2026-02-01", "to": "2026-02-28", "book": "common"}
    assert osv["labels"]["balanced"] == "Дебет и кредит сходятся  ✓"


def test_trial_balance_page_is_the_react_build_and_its_script_is_served(site):
    """D258: the page is the bundle; the script it names is served."""
    page = site.answer(f"/c/Alfa/osv?{FEBRUARY}")
    assert page.status == 200
    script = page.body.split('src="')[1].split('"')[0]
    assert script.startswith("/assets/")
    reply = site.answer(script)
    assert (reply.status, reply.kind) == (200, "text/javascript; charset=utf-8")
    assert '"/style.css"' in page.body  # one look with the server pages


def test_only_files_of_the_build_are_served(site):
    for target in ("/assets/../server.py", "/assets/..%2Findex.html", "/assets/x.js"):
        assert site.answer(target).status == 404


@pytest.mark.parametrize(
    "target",
    [
        "/api/c/Nobody/osv",
        "/api/c/Alfa/card?account=000",
        "/api/c/Alfa/card",
        "/api/c/Alfa/doc/99999",
    ],
)
def test_a_problem_of_the_api_is_json(site, target):
    reply = site.answer(target)
    assert (reply.status, reply.kind) == (404, JSON)
    assert json.loads(reply.body)["error"]


def test_the_build_is_made_from_the_current_sources():
    """A change in `frontend/` without `npm run build` fails here (stamp.mjs writes the hash)."""
    root = Path(__file__).parents[1] / "frontend"
    names = ("index.html", "package.json", "package-lock.json", "tsconfig.json", "vite.config.ts")
    files = [root / n for n in names] + [p for p in (root / "src").rglob("*") if p.is_file()]
    digest = hashlib.sha256()
    for name in sorted(p.relative_to(root).as_posix() for p in files):
        digest.update(f"{name}\n".encode())
        digest.update((root / name).read_bytes().replace(b"\r\n", b"\n") + b"\n")
    assert (STATIC / "sources.sha256").read_text().strip() == digest.hexdigest()


def _split(site, query):
    reply = site.answer(f"/api/c/Alfa/split?{query}")
    assert (reply.status, reply.kind) == (200, JSON), reply.body
    return json.loads(reply.body)


def _figures(row):
    return [
        row[part][side]
        for part in ("opening", "turnover", "closing")
        for side in ("debit", "credit")
    ]


def test_osv_rows_say_what_they_open_by(site):
    """D190: 531 has the subconto «Контрагенты» — it comes first; a month of February
    alone gives no «by months»; 201 has no subconto."""
    rows = json.loads(site.answer(f"/api/c/Alfa/osv?{FEBRUARY}").body)["rows"]
    kinds = {r["code"]: [k["kind"] for k in r["kinds"]] for r in rows}
    assert kinds["531"] == ["sc1", "corr"]
    assert kinds["201"] == ["corr"]
    year = json.loads(site.answer("/api/c/Alfa/osv?from=2026-01-01&to=2026-12-31").body)
    assert [k["kind"] for k in next(r for r in year["rows"] if r["code"] == "531")["kinds"]] == [
        "sc1",
        "corr",
        "month",
    ]


def test_osv_split_by_counterparty_then_by_corr_account(site):
    """Hand: A — opening Ct 1200 − Dt 1000 = Ct 200, nothing in February; B — Ct 500 on
    02-03 against 201. Together Ct 200 / Ct 500 / Ct 700, the row of 531."""
    split = _split(site, f"account=531&{FEBRUARY}")
    assert split["by"] == "sc1"
    rows = {r["name"]: r for r in split["rows"]}
    assert _figures(rows["Поставщик A"]) == ["0.00", "200.00", "0.00", "0.00", "0.00", "200.00"]
    assert _figures(rows["Поставщик B"]) == ["0.00", "0.00", "0.00", "500.00", "0.00", "500.00"]
    assert [k["kind"] for k in rows["Поставщик B"]["kinds"]] == ["corr"]
    steps = quote(json.dumps([["sc1", rows["Поставщик B"]["value"]]]))
    under = _split(site, f"account=531&steps={steps}&by=corr&{FEBRUARY}")["rows"]
    assert [(r["code"], _figures(r)) for r in under] == [
        ("201", ["0.00", "0.00", "0.00", "500.00", "0.00", "0.00"])  # turnovers only
    ]


def test_osv_split_by_months_carries_the_balance(site):
    """Hand, 531 in 2026: January Dt 1000 Ct 1200 → Ct 200; February Ct 500 → Ct 700;
    March to December nothing moves, Ct 700 stays."""
    rows = _split(site, "account=531&by=month&from=2026-01-01&to=2026-12-31")["rows"]
    assert len(rows) == 12
    assert _figures(rows[0]) == ["0.00", "0.00", "1000.00", "1200.00", "0.00", "200.00"]
    assert _figures(rows[1]) == ["0.00", "200.00", "0.00", "500.00", "0.00", "700.00"]
    assert _figures(rows[11]) == ["0.00", "700.00", "0.00", "0.00", "0.00", "700.00"]


def _card(site, query):
    reply = site.answer(f"/api/c/Alfa/card?account=531&{query}")
    assert (reply.status, reply.kind) == (200, JSON), reply.body
    return json.loads(reply.body)["card"]


def test_a_split_row_opens_the_card_of_its_counterparty(site):
    """Hand, February: B — nothing before, Ct 500 on 02-03, closing Ct 500; A — Ct 200
    from January, nothing in February. Their cards add up to the card of 531."""
    rows = {r["name"]: r for r in _split(site, f"account=531&{FEBRUARY}")["rows"]}
    b, a = rows["Поставщик B"], rows["Поставщик A"]
    assert b["card"] == {"subconto": [b["value"]], "from": "2026-02-01", "to": "2026-02-28"}
    card_b = _card(site, f"{FEBRUARY}&subconto={quote(json.dumps(b['card']['subconto']))}")
    assert card_b["subconto_names"] == ["Поставщик B"]
    assert (card_b["opening_balance"], card_b["closing_balance"]) == ("0.00", "-500.00")
    assert [line["credit"] for line in card_b["lines"]] == ["500.00"]
    card_a = _card(site, f"{FEBRUARY}&subconto={quote(json.dumps([a['value']]))}")
    assert (card_a["opening_balance"], card_a["lines"], card_a["closing_balance"]) == (
        "-200.00",
        [],
        "-200.00",
    )
    steps = quote(json.dumps([["sc1", b["value"]]]))
    under = _split(site, f"account=531&steps={steps}&by=corr&{FEBRUARY}")["rows"]
    assert under[0]["card"]["subconto"] == [b["value"]]  # a corr row: still B's card


def test_a_month_row_opens_the_card_of_that_month(site):
    january = _split(site, "account=531&by=month&from=2026-01-01&to=2026-12-31")["rows"][0]
    assert january["card"] == {"subconto": [], "from": "2026-01-01", "to": "2026-01-31"}
    assert "subconto_names" not in _card(site, "from=2026-01-01&to=2026-01-31")


@pytest.mark.parametrize(
    ("subconto", "status"),
    [("zz", 400), ('["x"]', 400), ("[true]", 400), ("[1, 2, 3, 4]", 400), ("[999999]", 404)],
)
def test_a_wrong_card_filter_is_explained(site, subconto, status):
    reply = site.answer(f"/api/c/Alfa/card?account=531&subconto={quote(subconto)}")
    assert (reply.status, reply.kind) == (status, JSON)
    assert json.loads(reply.body)["error"]


@pytest.mark.parametrize(
    ("query", "status"),
    [
        ("account=000", 404),
        ("account=531&by=sc2", 400),  # 531 has one subconto
        ("account=201&by=sc1", 400),
        ("account=531&steps=nonsense", 400),
        ("account=531&steps=" + quote('[["sc1", "x"]]'), 400),
    ],
)
def test_a_wrong_split_is_explained(site, query, status):
    reply = site.answer(f"/api/c/Alfa/split?{query}")
    assert (reply.status, reply.kind) == (status, JSON)
    assert json.loads(reply.body)["error"]


def test_card_shows_the_hand_calculated_balance(site):
    reply = site.answer(f"/api/c/Alfa/card?account=531&{FEBRUARY}")
    assert (reply.status, reply.kind) == (200, JSON)
    card = json.loads(reply.body)["card"]
    assert (card["opening_balance"], card["closing_balance"]) == ("-200.00", "-700.00")
    assert [line["credit"] for line in card["lines"]] == ["500.00"]
    assert site.answer(f"/c/Alfa/doc/{card['lines'][0]['document']}").status == 200


@pytest.mark.parametrize(
    "target", ["card?account=531", "journal?q=x", "doc/4", "osv?from=abc&to=<x>"]
)
def test_every_page_is_the_react_build(site, target):
    page = site.answer(f"/c/Alfa/{target}")
    assert (page.status, page.body) == (200, site.answer("/c/Alfa/osv").body)


def test_journal_lists_the_period_and_finds_by_a_word_or_a_number(site):
    def found(query=""):
        reply = site.answer(f"/api/c/Alfa/journal?{FEBRUARY}{query}")
        return [d["number"] for d in json.loads(reply.body)["documents"]]

    assert 4 in found()  # Ct 531 500.00 of February (the card above)
    assert found("&q=zzzz") == []
    assert found("&q=4") == [4]


def test_document_shows_its_postings(site):
    doc = json.loads(site.answer("/api/c/Alfa/doc/4").body)["document"]
    posting = doc["postings"][0]
    assert posting["debit"]["account"].startswith("201")
    assert posting["credit"]["account"].startswith("531")
    assert posting["amount"] == "500.00"


@pytest.mark.parametrize(
    "target", ["/nothing", "/c/Alfa/nothing", "/c/Nobody/osv", "/c/Alfa/doc/x"]
)
def test_a_wrong_address_is_explained(site, target):
    reply = site.answer(target)
    assert reply.status == 404
    assert "Не удалось показать страницу" in reply.body


def test_what_the_address_says_does_not_reach_the_page(site):
    """The page is the build as it is; a memo or a search reaches it only as JSON data,
    which React shows as text."""
    assert "alert" not in site.answer("/c/Alfa/journal?q=<script>alert(1)</script>").body


def test_the_file_is_not_changed_by_reading(folder, site):
    file = folder / "Alfa.gl"
    before = hashlib.sha256(file.read_bytes()).hexdigest()
    for target in (
        "/",
        "/c/Alfa/osv",
        "/api/c/Alfa/osv",
        "/api/c/Alfa/journal",
        "/api/c/Alfa/doc/4",
        "/api/c/Alfa/card?account=531",
    ):
        site.answer(target)
    assert hashlib.sha256(file.read_bytes()).hexdigest() == before


def test_colors_follow_the_palette():
    """The browser shows the light theme of «as the system»: «calm»."""
    palette = Palette()
    for name, value in THEMES[SYSTEM_PAIR[0]][1].items():
        setattr(palette, name, value)
    assert {name: getattr(palette, name) for name in COLORS} == COLORS


@pytest.fixture
def port(site):
    reader = ThreadPoolExecutor(max_workers=1)
    server = ThreadingHTTPServer(("127.0.0.1", 0), make_handler(site, reader))
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    yield server.server_address[1]
    server.shutdown()
    server.server_close()
    reader.submit(site.companies.close).result()
    reader.shutdown()


def request(port, method="GET", host=None):
    conn = http.client.HTTPConnection("127.0.0.1", port, timeout=10)
    conn.putrequest(method, "/c/Alfa/osv", skip_host=True)
    conn.putheader("Host", host or f"127.0.0.1:{port}")
    conn.endheaders()
    response = conn.getresponse()
    response.read()
    conn.close()
    return response


def test_pages_are_served_with_a_content_policy(port):
    response = request(port)
    assert response.status == 200
    policy = response.getheader("Content-Security-Policy") or ""
    assert "default-src 'none'" in policy
    assert "connect-src 'self'" in policy  # the React page reads /api


def test_another_host_name_is_refused(port):
    assert request(port, host=f"evil.example:{port}").status == 403


@pytest.mark.parametrize("method", ["POST", "PUT", "DELETE"])
def test_nothing_but_reading_is_answered(port, method):
    assert request(port, method).status == 501
