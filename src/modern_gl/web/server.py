"""uv run modern-gl-web [--data FOLDER] [--file X.gl …] [--lang az|ru] [--port N] [--no-browser]

The reports in a browser on this computer. The server listens on 127.0.0.1 only and answers
only by an address of this computer (a site cannot reach it through a name of its own);
nothing here writes. One thread reads: an SQLite connection stays where it was opened.
"""

from __future__ import annotations

import argparse
import json
import webbrowser
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass
from datetime import date
from http import HTTPStatus
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from typing import Any
from urllib.parse import parse_qs, unquote, urlsplit

from modern_gl import i18n
from modern_gl.application import queries
from modern_gl.application.catalog import Catalog
from modern_gl.assistant.companies import Companies
from modern_gl.assistant.server import workspace_from
from modern_gl.domain.company import STOCK_ONLY
from modern_gl.domain.errors import LedgerError, NotFoundError, ValidationError
from modern_gl.i18n import tr
from modern_gl.infrastructure.app_settings import read_settings
from modern_gl.infrastructure.backup import BackupError
from modern_gl.web import api, bank_entry, bank_file, bundle, entry, pages
from modern_gl.web.layout import CSS, company_path

HTML = "text/html; charset=utf-8"
JSON = "application/json; charset=utf-8"
MAX_BODY = 1_000_000  # a document of a few thousand lines
# what a POST may write (D259, D269)
WRITES = (
    ["doc"],
    ["doc", "check"],
    ["doc", "paste"],
    ["doc", "unpost"],
    ["doc", "delete"],
    ["value"],
    ["bank", "file"],
    ["bank", "file", "check"],
)
MAX_FILES = 30_000_000  # statement files, base64: a year of a busy account in Excel
HEADERS = {
    "Content-Security-Policy": (
        "default-src 'none'; style-src 'self'; script-src 'self'; connect-src 'self'; "
        "form-action 'self'; "
        "base-uri 'none'; frame-ancestors 'none'"
    ),
    "X-Content-Type-Options": "nosniff",
    "Referrer-Policy": "no-referrer",
    "Cache-Control": "no-store",
}


@dataclass(frozen=True)
class Reply:
    status: int
    body: str = ""
    kind: str = HTML
    location: str = ""


class Site:
    """Answers an address with a page; knows nothing of sockets."""

    def __init__(self, companies: Companies, writable: bool = False) -> None:
        self.companies = companies
        self.writable = writable

    def save(self, target: str, body: bytes) -> Reply:
        """A document of the journal sent by the form (D259): `POST /api/c/<company>/doc`
        saves it, `…/doc/check` says whether it would post and what (nothing written)."""
        parts = [unquote(p) for p in urlsplit(target).path.split("/") if p]
        try:
            if not self.writable:
                raise PermissionError(tr("Запись выключена: запустите modern-gl-web --write"))
            line = len(parts) == 6 and parts[3] == "bank" and parts[5] == "line"
            if parts[:2] != ["api", "c"] or (parts[3:] not in WRITES and not line):
                raise NotFoundError(tr("Такой страницы нет"))
            data = json.loads(body.decode("utf-8"))
            if not isinstance(data, dict):
                raise ValueError(tr("Неверные данные формы"))
            return self._write(parts[2], parts[3:], data)
        except PermissionError as e:
            return Reply(HTTPStatus.FORBIDDEN, api.problem(str(e)), JSON)
        except NotFoundError as e:
            return Reply(HTTPStatus.NOT_FOUND, api.problem(str(e)), JSON)
        except ValidationError as e:
            return Reply(HTTPStatus.BAD_REQUEST, api.problem(str(e), e.line, e.cell), JSON)
        except (LedgerError, BackupError, ValueError, UnicodeDecodeError) as e:
            return Reply(HTTPStatus.BAD_REQUEST, api.problem(str(e)), JSON)

    def _write(self, name: str, rest: list[str], data: dict[str, Any]) -> Reply:
        if rest == ["doc", "paste"]:  # read only: the snapshot the lists come from
            conn, company_id = self.companies.open(name)
            found = entry.pasted(Catalog(conn, company_id), str(data.get("text") or ""))
            return Reply(HTTPStatus.OK, api.as_json(found), JSON)
        with entry.writing(self.companies, name) as (ledger, company_id):
            match rest:
                case ["bank", "file", "check"]:  # a bank's statement files (D269)
                    return _json(bank_file.check(ledger, company_id, data))
                case ["bank", "file"]:
                    return _json(bank_file.load(ledger, company_id, data))
                case ["bank", key, "line"]:  # a statement's line typed (D270)
                    return _json(bank_entry.post_line(ledger, company_id, key, data))
                case ["doc", ("unpost" | "delete") as what]:
                    entry.change(ledger, company_id, what, data)
                    return _json({"done": True})
                case ["value"]:
                    return _json(entry.new_value(ledger, company_id, data))
                case ["doc", "check"]:
                    return _json(entry.check(ledger, company_id, data))
                case _:
                    return _json({"number": entry.save(ledger, company_id, data)})

    def answer(self, target: str) -> Reply:
        address = urlsplit(target)
        query = {k: v[-1] for k, v in parse_qs(address.query).items()}
        parts = [unquote(p) for p in address.path.split("/") if p]
        try:
            return self._route(parts, query)
        except NotFoundError as e:
            status, message = HTTPStatus.NOT_FOUND, str(e)
        except (LedgerError, BackupError, ValueError) as e:
            status, message = HTTPStatus.BAD_REQUEST, str(e)
        if parts[:1] == ["api"]:
            return Reply(status, api.problem(message), JSON)
        return Reply(status, pages.problem(message))

    def _route(self, parts: list[str], query: dict[str, str]) -> Reply:
        if parts == ["style.css"]:
            return Reply(HTTPStatus.OK, CSS, "text/css; charset=utf-8")
        if len(parts) == 2 and parts[0] == "assets" and (found := bundle.asset(parts[1])):
            return Reply(HTTPStatus.OK, *found)
        names = [f.name for f in self.companies.files()]
        if not parts:
            if len(names) == 1:
                return Reply(HTTPStatus.FOUND, location=company_path(names[0], "osv"))
            return Reply(HTTPStatus.OK, pages.companies(names))
        if len(parts) >= 4 and parts[:2] == ["api", "c"]:  # what the React pages read
            return Reply(HTTPStatus.OK, self._report(parts[2], parts[3:], query, names), JSON)
        if len(parts) >= 3 and parts[0] == "c" and _is_page(parts[2:]):
            self._view(parts[1], query, names)  # no such company: said at once, not by the page
            return Reply(HTTPStatus.OK, bundle.index())  # React (D258) asks /api for the figures
        raise NotFoundError(tr("Такой страницы нет"))

    def _report(self, name: str, rest: list[str], query: dict[str, str], names: list[str]) -> str:
        view = self._view(name, query, names)
        match rest:
            case ["osv"]:
                return api.trial_balance(view)
            case ["split"]:
                return api.osv_split(view, query)
            case ["card"] if query.get("account"):
                return api.account_card(view, query["account"], query.get("subconto", ""))
            case ["journal"]:
                return api.journal(view)
            case ["bank", *_]:
                return _bank(view, rest[1:], query)
            case ["doc", "new"] if view.writable:
                return api.new_document(view, query)
            case ["doc", number] if number.isdecimal():
                return api.document(view, int(number))
            case ["choices"] if view.writable:
                return api.choices(view, query)
            case ["last"] if view.writable:
                return api.last_time(view, query)
        raise NotFoundError(tr("Такой страницы нет"))

    def _view(self, name: str, query: dict[str, str], names: list[str]) -> pages.View:
        conn, company_id = self.companies.open(name)
        if queries.company_mode(conn, company_id) == STOCK_ONLY:  # D90: no books shown
            raise ValueError(tr("Компания ведёт только склад — отчётов по книгам нет"))
        year = date.today().year
        return pages.View(
            conn,
            company_id,
            queries.company_name(conn, company_id),
            len(names) > 1,
            pages.iso_date(query.get("from", ""), f"{year}-01-01"),
            pages.iso_date(query.get("to", ""), f"{year}-12-31"),
            pages.book_of(query.get("book", "")),
            queries.parallel_books(conn, company_id),
            query.get("q", ""),
            self.writable,
        )


def _json(data: dict[str, Any]) -> Reply:
    return Reply(HTTPStatus.OK, api.as_json(data), JSON)


def _bank(view: pages.View, rest: list[str], query: dict[str, str]) -> str:
    """«Банк и касса» (D268): the accounts, one's statements, a statement; loading a file."""
    match rest:
        case []:
            return api.bank_accounts(view)
        case ["file"] if view.writable:
            return api.page(view)
        case [key]:
            return api.bank_statements(view, key)
        case [key, "statement"]:
            return api.bank_statement(view, key)
        case [key, ("accounts" | "last" | "invoices") as what] if view.writable:
            return api.as_json(bank_entry.lists(view.conn, view.company_id, key, what, query))
    raise NotFoundError(tr("Такой страницы нет"))


def _is_page(rest: list[str]) -> bool:
    """The pages of a company; what they show — `Site._report`."""
    return rest in (["osv"], ["card"], ["journal"], ["doc", "new"], ["bank"]) or (
        (len(rest) == 2 and rest[0] == "doc" and rest[1].isdecimal())
        or (len(rest) in (2, 3) and rest[0] == "bank" and rest[2:] in ([], ["statement"]))
    )


def body_limit(target: str) -> int:
    """The most a POST may send: statement files are bigger than a document."""
    parts = [unquote(p) for p in urlsplit(target).path.split("/") if p]
    return MAX_FILES if parts[3:5] == ["bank", "file"] else MAX_BODY


def make_handler(site: Site, reader: ThreadPoolExecutor) -> type[BaseHTTPRequestHandler]:
    class Handler(BaseHTTPRequestHandler):
        timeout = 30  # a browser keeps spare connections open without asking anything

        def do_GET(self) -> None:
            port = self.connection.getsockname()[1]
            if self.headers.get("Host") not in (f"127.0.0.1:{port}", f"localhost:{port}"):
                self._send(Reply(HTTPStatus.FORBIDDEN, kind="text/plain"))
                return
            self._send(reader.submit(site.answer, self.path).result())

        def do_POST(self) -> None:
            """Only the form of this site: the same host and origin, JSON (a page of
            another site can send neither without asking first — and nothing answers it)."""
            port = self.connection.getsockname()[1]
            hosts = (f"127.0.0.1:{port}", f"localhost:{port}")
            length = int(self.headers.get("Content-Length") or 0)
            limit = body_limit(self.path)
            # read before answering, even a refusal: a reply to a request not read through
            # makes Windows reset the connection, and the sender sees no answer at all
            body = self.rfile.read(length) if 0 < length <= limit else b""
            if (
                self.headers.get("Host") not in hosts
                or self.headers.get("Origin") not in {f"http://{h}" for h in hosts}
                or self.headers.get("Content-Type", "").split(";")[0] != "application/json"
                or not 0 < length <= limit
            ):
                self._send(Reply(HTTPStatus.FORBIDDEN, kind="text/plain"))
                return
            self._send(reader.submit(site.save, self.path, body).result())

        def _send(self, reply: Reply) -> None:
            body = reply.body.encode("utf-8")
            self.send_response(reply.status)
            self.send_header("Content-Type", reply.kind)
            self.send_header("Content-Length", str(len(body)))
            for name, value in HEADERS.items():
                self.send_header(name, value)
            if reply.location:
                self.send_header("Location", reply.location)
            self.end_headers()
            self.wfile.write(body)

        def log_message(self, format: str, *args: object) -> None:
            """Addresses hold account codes and company names: not printed."""

    return Handler


def main() -> None:
    parser = argparse.ArgumentParser(description="Modern GL: the reports in a browser")
    parser.add_argument("--data", type=Path, help="folder of company files")
    parser.add_argument("--file", type=Path, action="append", default=[], help="a company file")
    parser.add_argument("--lang", choices=sorted(i18n.LANGUAGES))
    parser.add_argument("--port", type=int, default=8765)
    parser.add_argument("--no-browser", action="store_true", help="do not open the browser")
    parser.add_argument(
        "--write", action="store_true", help="the journal's documents can be entered"
    )
    args = parser.parse_args()
    language = args.lang or read_settings().language
    i18n.set_language(language if language in i18n.LANGUAGES else i18n.DEFAULT)
    companies = Companies(workspace_from(args))
    reader = ThreadPoolExecutor(max_workers=1)
    server = ThreadingHTTPServer(
        ("127.0.0.1", args.port), make_handler(Site(companies, args.write), reader)
    )
    address = f"http://127.0.0.1:{server.server_address[1]}/"
    print(address, flush=True)  # noqa: T201 only the address: a console may lack «ı», «ə»
    if not args.no_browser:
        webbrowser.open(address)
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        pass
    finally:
        server.server_close()
        reader.submit(companies.close).result()
        reader.shutdown()


if __name__ == "__main__":
    main()
