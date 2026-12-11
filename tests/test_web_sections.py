"""The sections of the browser's pages (D271), checked as `test_architecture.py`
checks the modules (D250): the frame of the site names no section, a section imports no
other, every address and every word has one owner, and every page the server opens React
has a route in `frontend/`."""

import ast
import json
import re
from pathlib import Path

import pytest

from modern_gl.application.ledger import Ledger
from modern_gl.application.workspace import Workspace
from modern_gl.assistant.companies import Companies
from modern_gl.domain.company import STOCK_ONLY
from modern_gl.i18n import set_language
from modern_gl.web import answer, sections
from modern_gl.web.site import Site
from tests.helpers.web import get

WEB = Path(__file__).parents[1] / "src" / "modern_gl" / "web"
FEATURES = Path(__file__).parents[1] / "frontend" / "src" / "features"
APP_ROUTES = Path(__file__).parents[1] / "frontend" / "src" / "app" / "routes.ts"
NOT_SECTIONS = {"shared", "static", "__pycache__"}  # `shared` — what several sections need


@pytest.fixture(autouse=True)
def russian():
    set_language("ru")
    yield
    set_language("az")


def section_of(path: Path) -> str | None:
    """The section a file of `web/` belongs to; None — the frame or `shared`."""
    parts = path.relative_to(WEB).parts
    return parts[0] if len(parts) > 1 and parts[0] not in NOT_SECTIONS else None


def imported(path: Path) -> set[str]:
    """Every module a file imports, `from modern_gl.web import bank` as `modern_gl.web.bank`."""
    found = set()
    for node in ast.walk(ast.parse(path.read_text(encoding="utf-8"))):
        if isinstance(node, ast.Import):
            found.update(alias.name for alias in node.names)
        elif isinstance(node, ast.ImportFrom) and node.module:
            found.add(node.module)
            found.update(f"{node.module}.{alias.name}" for alias in node.names)
    return found


def sections_imported(path: Path) -> set[str]:
    names = set()
    for module in imported(path):
        parts = module.split(".")
        if parts[:2] == ["modern_gl", "web"] and len(parts) > 2 and parts[2] in sections.PACKAGES:
            names.add(parts[2])
    return names


SOURCES = sorted(WEB.rglob("*.py"))


def test_every_package_of_web_is_a_section():
    packages = {p.parent.name for p in WEB.glob("*/__init__.py")} - NOT_SECTIONS
    assert packages == set(sections.PACKAGES), "новый пакет веба — в sections.PACKAGES"
    assert all(v == f"modern_gl.web.{k}" for k, v in sections.PACKAGES.items())


def test_every_section_registers_itself():
    assert [s.name for s in sections.registered()] == list(sections.PACKAGES)


@pytest.mark.parametrize("path", SOURCES, ids=lambda p: p.relative_to(WEB).as_posix())
def test_the_frame_names_no_section_and_a_section_no_other(path):
    """The frame (`site`, `answer`, `server`…) and `shared` reach a section only through the
    registry; a section imports the frame, `shared` and itself."""
    own = section_of(path)
    others = sections_imported(path) - {own}
    assert not others, f"{path.relative_to(WEB).as_posix()} импортирует раздел {sorted(others)}"


def _overlap(a: str, b: str) -> bool:
    """Could one address match both routes?"""
    left, right = a.split("/"), b.split("/")
    if len(left) != len(right):
        return False
    for x, y in zip(left, right, strict=True):
        if x.startswith("{") and y.startswith("{"):
            continue
        if x.startswith("{") or y.startswith("{"):
            word, param = (y, x) if x.startswith("{") else (x, y)
            if param.endswith(":int}") and not word.isdecimal():
                return False
            continue
        if x != y:
            return False
    return True


@pytest.mark.parametrize("kind", ["reads", "writes"])
def test_an_address_has_one_owner(kind):
    routes = [(s.name, r.path) for s in sections.registered() for r in getattr(s, kind)]
    for i, (owner, path) in enumerate(routes):
        for other, path2 in routes[i + 1 :]:
            # a word beats a `{part}` («bank/file» before «bank/{key}»); the same shape — ambiguous
            same = sections.words_first(path) == sections.words_first(path2)
            assert not (_overlap(path, path2) and same), f"{owner}:{path} и {other}:{path2}"
    first = {}
    for owner, path in routes:  # a word at the start of an address belongs to one section
        word = path.split("/")[0]
        assert first.setdefault(word, owner) == owner, f"«{word}» — у {first[word]} и {owner}"


def test_a_word_has_one_owner():
    """The words of the frame and of each section do not overwrite each other."""
    seen = {key: "frame" for key in answer._frame_labels()}
    for section in sections.registered():
        for key in section.labels():
            assert key not in seen, f"слово «{key}» — у {seen[key]} и {section.name}"
            seen[key] = section.name


def test_the_sidebar_comes_from_the_sections():
    nav = sections.nav(stock_only=False)
    assert [n["section"] for n in nav] == ["osv", "journal", "bank", "bindings", "company"]
    assert sections.home() == "osv"
    assert all(n["title"] for n in nav)


def frontend_pages() -> dict[str, str]:
    """`pages: ["doc"]` of every `features/<name>/route.tsx` → the feature."""
    found = {}
    for route in sorted(FEATURES.glob("*/route.tsx")):
        match = re.search(r"pages:\s*\[([^\]]*)\]", route.read_text(encoding="utf-8"))
        assert match, f"{route}: нет pages"
        for page in re.findall(r'"([^"]+)"', match.group(1)):
            assert page not in found, f"страница «{page}» — у {found[page]} и {route.parent.name}"
            found[page] = route.parent.name
    return found


def test_every_page_of_the_server_has_a_route_in_react():
    server = {r.path.split("/")[0] for s in sections.registered() for r in s.reads if r.page}
    assert server == set(frontend_pages())


def test_the_app_knows_every_route_of_a_feature():
    text = APP_ROUTES.read_text(encoding="utf-8")
    for feature in set(frontend_pages().values()):
        assert f"../features/{feature}/route.tsx" in text, f"{feature}: маршрут не в app/routes.ts"


def ask(site, target):
    reply = site.answer(target)
    return reply.status, json.loads(reply.body)


def route_of(*parts: str) -> str | None:
    found = sections.find_read(parts)
    return found[1].path if found else None


def test_a_word_beats_a_part_of_an_address():
    assert route_of("bank", "file") == "bank/file"
    assert route_of("bank", "21-4") == "bank/{key}"
    assert route_of("doc", "new") == "doc/new"
    assert route_of("doc", "12") == "doc/{number:int}"
    assert route_of("doc", "x") is None


def test_files_may_be_bigger_than_a_form():
    assert sections.body_limit(["bank", "file", "check"]) > sections.body_limit(["doc"])
    assert sections.body_limit(["nothing"]) == sections.MAX_BODY


def test_a_page_answer_carries_the_sidebar(site):
    data = get(site, "/api/c/Alfa/journal")
    assert [n["page"] for n in data["nav"]] == ["osv", "journal", "bank", "bindings", "company"]


def test_a_stock_only_company_has_no_section_of_the_books(web_folder):
    companies = Companies(Workspace(web_folder))
    conn, company_id = companies.workspace.open(companies.path("Alfa"), lock=False)
    Ledger(conn).set_company_mode(company_id, STOCK_ONLY)
    conn.close()
    try:
        site = Site(companies, writable=True)
        for target in ("/api/c/Alfa/osv", "/api/c/Alfa/journal", "/api/c/Alfa/bank"):
            status, data = ask(site, target)
            assert status == 400, target
            assert "только склад" in data["error"]
        status, _ = ask(site, "/api/c/Alfa/choices?what=account&q=")
        assert status == 200  # the cells of a form are not the books
    finally:
        companies.close()
