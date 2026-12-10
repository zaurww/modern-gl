"""The site: an address → an answer (knows nothing of sockets, `server` does). Which section
answers an address the registry says (`sections`): nothing here names a section."""

from __future__ import annotations

import json
from dataclasses import dataclass
from datetime import date
from http import HTTPStatus
from urllib.parse import parse_qs, unquote, urlsplit

from modern_gl.application import queries
from modern_gl.assistant.companies import Companies
from modern_gl.domain.company import STOCK_ONLY
from modern_gl.domain.errors import LedgerError, NotFoundError, ValidationError
from modern_gl.i18n import tr
from modern_gl.infrastructure.backup import BackupError
from modern_gl.web import answer, bundle, companies, pages, sections
from modern_gl.web.layout import CSS, company_path
from modern_gl.web.view import View, book_of, iso_date

HTML = "text/html; charset=utf-8"
JSON = "application/json; charset=utf-8"


@dataclass(frozen=True)
class Reply:
    status: int
    body: str = ""
    kind: str = HTML
    location: str = ""


class Site:
    """Answers an address with a page or the figures of one."""

    def __init__(self, companies: Companies, writable: bool = False) -> None:
        self.companies = companies
        self.writable = writable

    def save(self, target: str, body: bytes) -> Reply:
        """What a form sends (D259): `POST /api/c/<company>/<path>` of a section — only when
        started with `--write`; one `Ledger` scenario."""
        parts = [unquote(p) for p in urlsplit(target).path.split("/") if p]
        try:
            if not self.writable:
                raise PermissionError(tr("Запись выключена: запустите modern-gl-web --write"))
            found = sections.find_write(parts[3:]) if parts[:2] == ["api", "c"] else None
            if found is None and parts != ["api", "companies"]:
                raise NotFoundError(tr("Такой страницы нет"))
            data = json.loads(body.decode("utf-8"))
            if not isinstance(data, dict):
                raise ValueError(tr("Неверные данные формы"))
            if found is None:  # a new company: the frame's, not a section's
                made = companies.create(self.companies, data)
                return Reply(HTTPStatus.OK, answer.as_json(made), JSON)
            _, write, params = found
            done = write.answer(sections.Sent(self.companies, parts[2], data, params))
            return Reply(HTTPStatus.OK, answer.as_json(done), JSON)
        except PermissionError as e:
            return Reply(HTTPStatus.FORBIDDEN, answer.problem(str(e)), JSON)
        except NotFoundError as e:
            return Reply(HTTPStatus.NOT_FOUND, answer.problem(str(e)), JSON)
        except ValidationError as e:
            return Reply(HTTPStatus.BAD_REQUEST, answer.problem(str(e), e.line, e.cell), JSON)
        except (LedgerError, BackupError, ValueError, UnicodeDecodeError) as e:
            return Reply(HTTPStatus.BAD_REQUEST, answer.problem(str(e)), JSON)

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
            return Reply(status, answer.problem(message), JSON)
        return Reply(status, pages.problem(message))

    def _route(self, parts: list[str], query: dict[str, str]) -> Reply:
        if parts == ["style.css"]:
            return Reply(HTTPStatus.OK, CSS, "text/css; charset=utf-8")
        if len(parts) == 2 and parts[0] == "assets" and (found := bundle.asset(parts[1])):
            return Reply(HTTPStatus.OK, *found)
        names = [f.name for f in self.companies.files()]
        if not parts:
            if len(names) == 1:
                return Reply(HTTPStatus.FOUND, location=company_path(names[0], sections.home()))
            return Reply(HTTPStatus.FOUND, location="/companies")
        if parts == ["companies"]:
            return Reply(HTTPStatus.OK, bundle.index())  # React asks /api/companies
        if parts == ["api", "companies"]:
            found = companies.listing(self.companies, self.writable)
            return Reply(HTTPStatus.OK, answer.as_json(found), JSON)
        if len(parts) >= 4 and parts[:2] == ["api", "c"]:  # what the React pages read
            return Reply(HTTPStatus.OK, self._read(parts[2], parts[3:], query, names), JSON)
        if len(parts) >= 3 and parts[0] == "c":
            section, read, _ = self._find(parts[2:])
            if read.page:
                self._view(parts[1], query, names, section)  # no such company: said at once
                return Reply(HTTPStatus.OK, bundle.index())  # React (D258) asks /api
        raise NotFoundError(tr("Такой страницы нет"))

    def _read(self, name: str, rest: list[str], query: dict[str, str], names: list[str]) -> str:
        section, read, params = self._find(rest)
        view = self._view(name, query, names, section)
        found = read.answer(sections.Asked(view, params, query))
        return answer.page(view, found) if read.page else answer.as_json(found)

    def _find(self, rest: list[str]) -> tuple[sections.Section, sections.Read, dict[str, str]]:
        found = sections.find_read(rest)
        if found is None or (found[1].writable and not self.writable):
            raise NotFoundError(tr("Такой страницы нет"))
        return found

    def _view(
        self, name: str, query: dict[str, str], names: list[str], section: sections.Section
    ) -> View:
        conn, company_id = self.companies.open(name)
        stock_only = queries.company_mode(conn, company_id) == STOCK_ONLY
        if stock_only and section.books:  # D90: no books shown
            raise ValueError(tr("Компания ведёт только склад — отчётов по книгам нет"))
        year = date.today().year
        return View(
            conn,
            company_id,
            queries.company_name(conn, company_id),
            len(names) > 1,
            iso_date(query.get("from", ""), f"{year}-01-01"),
            iso_date(query.get("to", ""), f"{year}-12-31"),
            book_of(query.get("book", "")),
            queries.parallel_books(conn, company_id),
            query.get("q", ""),
            self.writable,
            stock_only,
        )
