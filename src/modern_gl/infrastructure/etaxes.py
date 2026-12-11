"""The API of new.e-taxes.gov.az: the e-qaimə, as the user's etaxes-ext extension calls it
(its `lib/api.js`, `docs/api-reference.md`), and the ƏDV deposit account (D112, as the
portal's own page «ƏDV depozit hesabı» calls it).

Signing in is the portal's own (ASAN İmza in its page); this client only carries the JWT
the portal keeps in `localStorage['aztax-jwt']`. The token lives 10 minutes. Amounts come
as JSON numbers: they are read as Decimal, never float."""

from __future__ import annotations

import base64
import json
import time
import urllib.error
import urllib.request
from collections.abc import Callable, Iterator
from dataclasses import dataclass
from datetime import date, timedelta
from decimal import Decimal
from typing import Any, cast

from modern_gl.domain.dates import ru_date
from modern_gl.domain.eqaime import TURNOVER
from modern_gl.i18n import language, tr
from modern_gl.infrastructure import tls

BASE_URL = "https://new.e-taxes.gov.az"
PORTAL_TOKEN_KEY = "aztax-jwt"  # noqa: S105 the key's name in the page's storage, not a token
INBOX = "/api/po/invoice/public/v2/invoice/find.inbox"  # received: purchases
OUTBOX = "/api/po/invoice/public/v2/invoice/find.outbox"  # sent: sales
DETAIL = "/api/po/invoice/public/v2/invoice/"
VAT_ACCOUNT = "/api/po/vatacc/public/v1/accountInfo"  # the ƏDV deposit account's balance
VAT_OPERATIONS = "/api/po/vatacc/public/v1/operation/find.outbox"  # its operations
PAGE_SIZE = 50
APPROVED = TURNOVER  # the API takes one status at a time


class PortalError(Exception):
    """The portal did not answer as expected; the message is for the user."""

    def __init__(self, message: str, code: int = 0) -> None:
        super().__init__(message)
        self.code = code  # the HTTP status, 0 if the portal was not reached


class TokenExpiredError(PortalError):
    """The portal no longer accepts the token: the user signs in again."""


@dataclass(frozen=True)
class Response:
    """What the portal answered: the HTTP status and the raw body."""

    status: int
    body: bytes


# (method, url, headers, body) -> response; replaced in tests
Send = Callable[[str, str, dict[str, str], bytes | None], Response]
JsonObject = dict[str, Any]  # an object of the portal's JSON, as `json.loads` gives it


def urllib_send(method: str, url: str, headers: dict[str, str], body: bytes | None) -> Response:
    """Send a request with urllib; an HTTP error is an answer (status, body), not raised.
    No connection — OSError."""
    if not url.startswith("https://"):
        raise ValueError(f"the portal is reached only over https: {url}")
    # S310: the scheme is checked just above
    request = urllib.request.Request(url, data=body, headers=headers, method=method)  # noqa: S310
    try:
        secure = tls.context()  # roots only (infrastructure/tls.py)
        with urllib.request.urlopen(request, timeout=90, context=secure) as answer:  # noqa: S310
            return Response(answer.status, answer.read())
    except urllib.error.HTTPError as exc:
        return Response(exc.code, exc.read())


def portal_date(day: date, time: str) -> str:
    """The date format of the request body: "DD-MM-YYYY HH:MM"."""
    return f"{day:%d-%m-%Y} {time}"


def _said(body: bytes) -> str:
    """What the portal says in an error: its message in the interface language
    ({"message": {"az": "Sorğu məlumatları yalnışdır…"}}), else the start of the body."""
    try:
        message = json.loads(body).get("message")
    except (ValueError, AttributeError):
        message = None
    if isinstance(message, dict):
        texts = cast(dict[str, object], message)  # a JSON object: {"az": …, "ru": …}
        message = texts.get(language()) or texts.get("az") or next(iter(texts.values()), "")
    if isinstance(message, str) and message:
        return message
    return body[:120].decode(errors="replace")


class EtaxesClient:
    """The e-taxes.gov.az portal with a signed-in token: e-qaimə lists and details, the ƏDV
    deposit. Raises TokenExpiredError (401) and PortalError (other errors, no connection)."""

    def __init__(self, token: str, send: Send = urllib_send) -> None:
        self.token = token
        self.send = send

    def _call(self, method: str, path: str, body: dict[str, object] | None = None) -> Any:
        headers = {
            "x-authorization": f"Bearer {self.token}",  # not Authorization: the portal's way
            "Accept": "application/json",
            "Content-Type": "application/json",
        }
        data = None if body is None else json.dumps(body).encode()
        try:
            answer = self.send(method, f"{BASE_URL}{path}", headers, data)
        except OSError as exc:
            raise PortalError(tr("портал недоступен: {error}", error=exc)) from exc
        if answer.status == 401:
            raise TokenExpiredError(tr("вход на портал истёк — войдите ещё раз"))
        if answer.status >= 400:
            raise PortalError(
                tr("портал ответил {code}: {text}", code=answer.status, text=_said(answer.body)),
                answer.status,
            )
        return json.loads(answer.body, parse_float=Decimal)

    def invoices(
        self,
        outgoing: bool,
        date_from: date,
        date_to: date,
        statuses: tuple[str, ...] = APPROVED,
    ) -> Iterator[JsonObject]:
        """The e-qaimə list rows of a period: received (purchases) or sent (sales)."""
        for status in statuses:

            def pages(first: date, last: date, status: str = status) -> Iterator[list[JsonObject]]:
                return self._invoice_pages(outgoing, first, last, status)

            yield from _each_once(pages, date_from, date_to, set())

    def _invoice_pages(
        self, outgoing: bool, date_from: date, date_to: date, status: str
    ) -> Iterator[list[JsonObject]]:
        offset = 0
        while True:
            data = self._call(
                "POST",
                OUTBOX if outgoing else INBOX,
                {
                    "sortBy": "creationDate",
                    "sortAsc": True,
                    "statuses": [status],
                    "types": None,
                    "kinds": None,
                    "serialNumber": None,
                    "senderTin": None,
                    "receiverTin": None,
                    "senderName": None,
                    "productName": None,
                    "productCode": None,
                    "receiverName": None,
                    "creationDateFrom": portal_date(date_from, "00:00"),
                    "creationDateTo": portal_date(date_to, "23:59"),
                    "amountFrom": None,
                    "amountTo": None,
                    "offset": offset,
                    "maxCount": PAGE_SIZE,
                    "actionOwner": None,
                },
            )
            page: list[JsonObject] = data.get("invoices") or []  # not «content»
            yield page
            if not data.get("hasMore") or not page:
                break
            offset += PAGE_SIZE

    def detail(self, invoice_id: str, source_system: str) -> JsonObject:
        """One e-qaimə with its lines (items)."""
        data = self._call("GET", f"{DETAIL}{invoice_id}?sourceSystem={source_system or 'avis'}")
        return data.get("invoice", data)

    def vat_deposit_balance(self) -> tuple[Decimal, str]:
        """The ƏDV deposit account's balance now, and when the portal read it
        ("2026-10-23T12:18:35.2…")."""
        data = self._call("GET", VAT_ACCOUNT)
        return Decimal(str(data.get("mainAccount") or 0)), str(data.get("informationOn") or "")

    def vat_deposit_operations(self, date_from: date, date_to: date) -> Iterator[JsonObject]:
        """The operations of the ƏDV deposit account in a period, all statuses."""
        yield from _each_once(self._deposit_pages, date_from, date_to, set())

    def _deposit_pages(self, date_from: date, date_to: date) -> Iterator[list[JsonObject]]:
        offset = 0
        while True:
            data = self._call(
                "POST",
                VAT_OPERATIONS,
                {
                    "creationDateFrom": date_from.isoformat(),
                    "creationDateTo": date_to.isoformat(),
                    "accounts": None,
                    "operationTypes": [],
                    "operationStatuses": [],
                    "receiptNumber": None,
                    "taxCodes": None,
                    "offset": offset,
                    "maxCount": PAGE_SIZE,
                    "counterpartyTin": None,
                    "sortAsc": True,
                    "sortBy": "DATE",
                    "paymentTypes": None,
                },
            )
            page: list[JsonObject] = data.get("operations") or []
            yield page
            if not data.get("hasMore") or not page:
                break
            offset += PAGE_SIZE


def _each_once(
    pages: Callable[[date, date], Iterator[list[JsonObject]]],
    date_from: date,
    date_to: date,
    given: set[str],
) -> Iterator[JsonObject]:
    """The rows of a period's pages not `given` yet (by the portal's id), each once.

    The portal sorts by the moment only: rows of one moment may change places between two
    pages, and then one comes twice and another never. So one seen on an earlier page means
    one lost — the period is read again in halves, down to a day."""
    earlier: set[str] = set()  # on the pages of this reading before
    shuffled = False
    for page in pages(date_from, date_to):
        ids = {str(row.get("id") or "") for row in page} - {""}
        shuffled = shuffled or bool(ids & earlier)
        earlier |= ids
        for row in page:
            key = str(row.get("id") or "")
            if key and key in given:
                continue
            given.add(key)
            yield row
    if not shuffled:
        return
    if date_from >= date_to:
        raise PortalError(
            tr(
                "портал отдал список за {day} не полностью — загрузите ещё раз",
                day=ru_date(date_from.isoformat()),
            )
        )
    middle = date_from + (date_to - date_from) // 2
    yield from _each_once(pages, date_from, middle, given)
    yield from _each_once(pages, middle + timedelta(days=1), date_to, given)


# ---- the token (a JWT): whose it is, how long it lives ---------------------------


def token_payload(token: str) -> dict[str, Any]:
    """The JWT's payload (VÖEN, name, expiry); {} if it is not one."""
    try:
        part = token.split(".")[1]
        found = json.loads(base64.urlsafe_b64decode(part + "=" * (-len(part) % 4)))
    except (IndexError, ValueError):
        return {}
    return cast("dict[str, Any]", found) if isinstance(found, dict) else {}


def token_alive(token: str | None, margin: int = 60) -> bool:
    """A token that will still work for a minute (it lives 10)."""
    if not token:
        return False
    expires = token_payload(token).get("exp")
    return isinstance(expires, int) and expires - margin > time.time()


def company_tin(token: str) -> str:
    """The VÖEN of the firm chosen on the portal ("" — none yet)."""
    payload = token_payload(token)
    return "".join(
        ch for ch in str(payload.get("voen") or payload.get("tin") or "") if ch.isdigit()
    )


def company_name(token: str) -> str:
    """The name of the firm chosen on the portal."""
    payload = token_payload(token)
    for key in ("organizationName", "orgName", "taxpayerName", "name", "fullName"):
        if payload.get(key):
            return str(payload[key])
    return ""
