"""The sections of the browser's pages, by name (D271), as the modules of the
program are in `application.modules` (D250).

The frame of the site (`site`, `server`, `answer`) never names a section: a section's
package registers itself as it loads — the addresses it answers, the words of its pages,
whether the sidebar lists it, whether it shows the books — and the frame asks this registry.
`PACKAGES` is the one list of the sections; it holds their packages by name, so nothing here
imports a section, and a section not installed is simply not there. A section imports the
frame, `web.shared` and itself — never another section (`tests/test_web_sections.py`)."""

from __future__ import annotations

import importlib
from collections.abc import Callable, Iterator, Sequence
from contextlib import contextmanager
from dataclasses import dataclass, field
from typing import Any

from modern_gl.application.ledger import Ledger
from modern_gl.assistant.companies import Companies
from modern_gl.infrastructure.db import Connection
from modern_gl.web.view import View

# a section's name → its package; the order is the order of the sidebar
PACKAGES = {
    "osv": "modern_gl.web.osv",
    "card": "modern_gl.web.card",
    "journal": "modern_gl.web.journal",
    "document": "modern_gl.web.document",
    "cells": "modern_gl.web.cells",
    "bank": "modern_gl.web.bank",
    "bindings": "modern_gl.web.bindings",
    "company": "modern_gl.web.company",
}

Answer = dict[str, Any]
MAX_BODY = 1_000_000  # what a form sends: a document of a few thousand lines


@dataclass(frozen=True)
class Asked:
    """A GET of a section: the company as the address asks it (period, book, search), the
    parts of the address named in the route (`{key}`), the query."""

    view: View
    params: dict[str, str]
    query: dict[str, str]


@dataclass(frozen=True)
class Sent:
    """A POST of a section's form (only with `--write`, D259): its JSON and the company."""

    companies: Companies
    company: str
    data: dict[str, Any]
    params: dict[str, str]

    @contextmanager
    def ledger(self) -> Iterator[tuple[Ledger, int]]:
        """The company file itself, briefly (as the assistant's drafts, D84): the program may
        have it open — SQLite lets both write in turn; one `Ledger` scenario a request."""
        conn, company_id = self.companies.workspace.open(
            self.companies.path(self.company), lock=False
        )
        try:
            yield Ledger(conn), company_id
        finally:
            conn.close()

    def snapshot(self) -> tuple[Connection, int]:
        """The copy the reports read: for a POST that only reads (a pasted text)."""
        return self.companies.open(self.company)


@dataclass(frozen=True)
class Read:
    """`GET /api/c/<company>/<path>`. The path's parts: a word, `{name}` — any part,
    `{name:int}` — digits. `page` — the browser opens it too (`/c/<company>/<path>`, React)
    and the answer comes with the page around it (`answer.page`); `writable` — only when
    started with `--write`."""

    path: str
    answer: Callable[[Asked], Answer]
    page: bool = False
    writable: bool = False


@dataclass(frozen=True)
class Write:
    """`POST /api/c/<company>/<path>`: always only with `--write`; `max_body` — the most it
    may send (statement files are bigger than a document); `alone` — it may wait minutes
    (the portal's window, D273, D274): it runs in its own thread, not the reader's, so the rest of
    the site goes on answering — it opens only its own connection (`Sent.ledger`) and holds
    none while it waits."""

    path: str
    answer: Callable[[Sent], Answer]
    max_body: int = MAX_BODY
    alone: bool = False


@dataclass(frozen=True)
class Bindings:
    """A section's block of «Коды привязки счетов» (D294): the accounts its module posts
    to, as the company says them. `read` → `{title, groups: [{title, hint, rows: [{key,
    label, hint, nothing, account, state, without}]}], offer}` — `state`: "set" (the
    company said it), "auto" (the program takes `nothing` by itself), "ask" (a load will
    ask), `without` — the state with no account; `save`
    takes `{rows: {key: account}, action}` — the rows changed, one `Ledger` scenario — and
    answers `{message, offer}`. The page (`web.bindings`)
    gathers the blocks and names no section."""

    read: Callable[[Ledger, int], Answer]
    save: Callable[[Ledger, int, dict[str, Any]], Answer]


@dataclass(frozen=True)
class Section:
    """A registered section: `labels` — the words of its pages (`tr`, asked at each answer:
    the language may change); `nav` — the sidebar lists it under `labels()[name]`, its first
    page without parts as the address; `books` — it shows the books: not for a company that
    keeps only stock (D90)."""

    name: str
    reads: tuple[Read, ...] = ()
    writes: tuple[Write, ...] = ()
    labels: Callable[[], dict[str, str]] = field(default=dict)
    nav: bool = False
    books: bool = True
    bindings: Bindings | None = None
    settings: bool = False  # the sidebar lists it under «Настройки», after the work pages

    @property
    def home(self) -> str:
        """The address of the section in the sidebar: its first page without parts."""
        return next(r.path for r in self.reads if r.page and "{" not in r.path)


_REGISTERED: dict[str, Section] = {}


def register(section: Section) -> None:
    """Called by a section's package as it loads; a name not in `PACKAGES` is an error of
    the program."""
    if section.name not in PACKAGES:
        raise ValueError(f"section {section.name!r} is not in sections.PACKAGES")
    _REGISTERED[section.name] = section


def load() -> None:
    """Every section's package; one that is not installed is left out."""
    for package in PACKAGES.values():
        try:
            importlib.import_module(package)
        except ModuleNotFoundError as e:
            if e.name != package:
                raise  # the package is there and lacks something: a bug, not a choice


def registered() -> tuple[Section, ...]:
    """The loaded sections in the order of `PACKAGES`."""
    load()
    return tuple(_REGISTERED[name] for name in PACKAGES if name in _REGISTERED)


def match(path: str, parts: Sequence[str]) -> dict[str, str] | None:
    """The named parts of `parts` by the route's `path`; None — not this route."""
    pattern = path.split("/")
    if len(pattern) != len(parts):
        return None
    params: dict[str, str] = {}
    for want, part in zip(pattern, parts, strict=True):
        if want.startswith("{"):
            name, _, kind = want[1:-1].partition(":")
            if not part or (kind == "int" and not part.isdecimal()):
                return None
            params[name] = part
        elif want != part:
            return None
    return params


def words_first(path: str) -> tuple[bool, ...]:
    """How exact a route is: a word beats a `{part}` at the same place — "bank/file" is
    found before "bank/{key}"."""
    return tuple(not part.startswith("{") for part in path.split("/"))


def find_read(parts: Sequence[str]) -> tuple[Section, Read, dict[str, str]] | None:
    found = [
        (section, read, params)
        for section in registered()
        for read in section.reads
        if (params := match(read.path, parts)) is not None
    ]
    return max(found, key=lambda f: words_first(f[1].path), default=None)


def find_write(parts: Sequence[str]) -> tuple[Section, Write, dict[str, str]] | None:
    found = [
        (section, write, params)
        for section in registered()
        for write in section.writes
        if (params := match(write.path, parts)) is not None
    ]
    return max(found, key=lambda f: words_first(f[1].path), default=None)


def body_limit(parts: Sequence[str]) -> int:
    """The most a POST to `/api/c/<company>/<parts>` may send."""
    found = find_write(parts)
    return found[1].max_body if found else MAX_BODY


def alone(parts: Sequence[str]) -> bool:
    """A POST to `/api/c/<company>/<parts>` runs outside the reader (`Write.alone`)."""
    found = find_write(parts)
    return bool(found and found[1].alone)


def labels() -> dict[str, str]:
    """The words of every section's pages."""
    found: dict[str, str] = {}
    for section in registered():
        found.update(section.labels())
    return found


def nav(stock_only: bool) -> list[dict[str, str]]:
    """The sidebar: the sections it lists, in the order of `PACKAGES`; `group` — "settings"
    for those under «Настройки»."""
    return [
        {
            "section": s.name,
            "page": s.home,
            "title": s.labels()[s.name],
            "group": "settings" if s.settings else "",
        }
        for s in registered()
        if s.nav and not (s.books and stock_only)
    ]


def home() -> str:
    """The page a company opens on: the first of the sidebar."""
    return nav(stock_only=False)[0]["page"]
