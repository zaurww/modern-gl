"""The frame of `frontend/` (D-new-web-frontend), checked as `test_architecture.py` checks
the Python layers: who imports whom, the one way to the server, size, words and colors.

    app/            the entry point and the routes — imports everything below
    features/<name> a section (osv, card, journal, document…) — itself and `shared` only;
                    sections do not import each other: what two need goes down to `shared`
    shared/ui       the frame of a page, the cells — `shared/api`, `shared/lib`
    shared/api      the server: `http.ts` is the only `fetch` — `shared/lib`
    shared/lib      plain functions (money, addresses) — nothing of the frontend
"""

import re
from pathlib import Path

import pytest

SRC = Path(__file__).parents[1] / "frontend" / "src"
SOURCES = sorted(p for p in SRC.rglob("*") if p.suffix in (".ts", ".tsx"))
MAX_LINES = 300  # a file, as `test_code_size` limits a Python module (D70)
IMPORT = re.compile(r"""^\s*(?:import|export)\b[^"';]*?from\s+["']([^"']+)["']""", re.M)
COMMENT = re.compile(r"/\*.*?\*/|//[^\n]*", re.S)
# the words of the interface come from the server (`tr`, the answer's labels): none here
LETTERS = re.compile(r"[А-Яа-яЁёƏəĞğİıŞşÇç]")
COLOR = re.compile(r"#[0-9a-fA-F]{3,8}\b|rgba?\(")  # colors live in the theme's stylesheet

# what each layer may import (besides itself); a feature — only its own folder
ALLOWED = {
    "app": {"app", "features", "shared/ui", "shared/api", "shared/lib"},
    "features": {"features", "shared/ui", "shared/api", "shared/lib"},
    "shared/ui": {"shared/ui", "shared/api", "shared/lib"},
    "shared/api": {"shared/api", "shared/lib"},
    "shared/lib": {"shared/lib"},
}


def rel(path: Path) -> str:
    return path.relative_to(SRC).as_posix()


def layer(path: Path) -> str:
    parts = path.relative_to(SRC).parts
    if parts[0] == "shared":
        return f"shared/{parts[1]}"
    return parts[0]


def feature(path: Path) -> str | None:
    parts = path.relative_to(SRC).parts
    return parts[1] if parts[0] == "features" else None


def code(path: Path) -> str:
    return COMMENT.sub("", path.read_text(encoding="utf-8"))


def test_every_file_is_in_a_layer():
    assert SOURCES
    assert {layer(p) for p in SOURCES} <= set(ALLOWED), [rel(p) for p in SOURCES]


@pytest.mark.parametrize("source", SOURCES, ids=rel)
def test_imports_go_down_only(source):
    for target in IMPORT.findall(source.read_text(encoding="utf-8")):
        if not target.startswith("."):
            assert not target.startswith("/"), target
            continue  # a package: react, node:test
        found = (source.parent / target).resolve()
        assert found.is_relative_to(SRC.resolve()), f"{rel(source)}: {target}"
        found_rel = found.relative_to(SRC.resolve())
        to = SRC / found_rel
        assert layer(to) in ALLOWED[layer(source)], f"{rel(source)} → {found_rel.as_posix()}"
        if layer(source) == layer(to) == "features":
            assert feature(to) == feature(source), f"{rel(source)} → {found_rel.as_posix()}"


def test_only_the_api_client_reaches_the_server():
    reaching = [rel(p) for p in SOURCES if re.search(r"\bfetch\(|XMLHttpRequest", code(p))]
    assert reaching == ["shared/api/http.ts"]


@pytest.mark.parametrize("source", SOURCES, ids=rel)
def test_a_file_stays_small(source):
    lines = len(source.read_text(encoding="utf-8").splitlines())
    assert lines <= MAX_LINES, f"{rel(source)}: {lines} строк — разделить (D70)"


@pytest.mark.parametrize("source", [p for p in SOURCES if not p.stem.endswith(".test")], ids=rel)
def test_no_words_and_no_colors_in_the_code(source):
    text = code(source)
    assert not LETTERS.findall(text), f"{rel(source)}: текст интерфейса — с сервера (tr)"
    assert not COLOR.findall(text), f"{rel(source)}: цвета — в теме"
