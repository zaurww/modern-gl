"""uv run modern-gl-web [--data FOLDER] [--file X.gl …] [--lang az|ru] [--port N] [--no-browser]

The reports in a browser on this computer. The server listens on 127.0.0.1 only and answers
only by an address of this computer (a site cannot reach it through a name of its own);
One thread reads: an SQLite connection stays where it was opened; a POST that may wait
minutes (the portal's window) runs in its own (`sections.Write.alone`).
"""

from __future__ import annotations

import argparse
import webbrowser
from concurrent.futures import ThreadPoolExecutor
from http import HTTPStatus
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import unquote, urlsplit

from modern_gl import i18n
from modern_gl.assistant.companies import Companies
from modern_gl.assistant.server import workspace_from
from modern_gl.infrastructure.app_settings import read_settings
from modern_gl.web import sections
from modern_gl.web.site import Reply, Site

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


def body_limit(target: str) -> int:
    """The most a POST may send: as its section says (statement files are bigger)."""
    parts = [unquote(p) for p in urlsplit(target).path.split("/") if p]
    return sections.body_limit(parts[3:]) if parts[:2] == ["api", "c"] else sections.MAX_BODY


def alone(target: str) -> bool:
    """A POST that may wait minutes (the portal's window): its own thread, not the reader."""
    parts = [unquote(p) for p in urlsplit(target).path.split("/") if p]
    return parts[:2] == ["api", "c"] and sections.alone(parts[3:])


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
            if alone(self.path):
                self._send(site.save(self.path, body))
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
