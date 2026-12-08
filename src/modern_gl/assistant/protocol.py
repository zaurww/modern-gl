"""Model Context Protocol over stdio — only what a server of tools needs (D83).

JSON-RPC 2.0, one message per line: initialize, ping, tools/list, tools/call.
A tool's own failure (a LedgerError, a wrong date) is a result with isError, so the model
reads the message and can try again; a broken request is a JSON-RPC error. Arguments are
checked against the tool's schema (type, enum) before the tool runs, and no single call —
an unexpected exception, a locked database — ends the server: it is logged and answered.
"""

from __future__ import annotations

import json
import logging
from collections.abc import Callable, Sequence
from dataclasses import dataclass, field
from typing import BinaryIO

from modern_gl.domain.errors import LedgerError

VERSIONS = ("2025-06-18", "2025-03-26", "2024-11-05")  # newest first
PARSE_ERROR, INVALID_REQUEST, NO_METHOD, INVALID_PARAMS = -32700, -32600, -32601, -32602
INTERNAL_ERROR = -32603
log = logging.getLogger(__name__)
# JSON Schema type → the Python values json.loads gives for it (a bool is not a number)
JSON_TYPES: dict[str, tuple[type, ...]] = {
    "string": (str,),
    "integer": (int,),
    "number": (int, float),
    "boolean": (bool,),
    "array": (list,),
    "object": (dict,),
    "null": (type(None),),
}


@dataclass(frozen=True)
class Tool:
    name: str
    description: str
    run: Callable[..., dict]
    properties: dict[str, dict] = field(default_factory=dict)  # JSON Schema of each argument
    required: tuple[str, ...] = ()
    writes: bool = False  # changes the books (drafts, D84; edits with --allow-edits)
    destructive: bool = False  # changes what is posted: the client asks the person first

    def listed(self) -> dict:
        return {
            "name": self.name,
            "description": self.description,
            "inputSchema": {
                "type": "object",
                "properties": self.properties,
                "required": list(self.required),
                "additionalProperties": False,
            },
            "annotations": {
                "readOnlyHint": not self.writes,
                "destructiveHint": self.destructive,
            },
        }


@dataclass
class Session:
    """Who is on the other side: the client's name, from initialize."""

    client: str = ""


class RequestError(Exception):
    def __init__(self, code: int, message: str) -> None:
        super().__init__(message)
        self.code = code


class Server:
    def __init__(
        self,
        name: str,
        version: str,
        tools: Sequence[Tool],
        about: str = "",
        session: Session | None = None,
    ) -> None:
        self.info = {"name": name, "version": version}
        self.session = session or Session()
        self.about = about  # instructions for the model: what the server is for
        self.tools = {t.name: t for t in tools}

    def serve(self, stdin: BinaryIO, stdout: BinaryIO) -> None:
        for line in stdin:
            if not line.strip():
                continue
            answer = self.handle_line(line)
            if answer is not None:
                stdout.write(json.dumps(answer, ensure_ascii=False).encode("utf-8") + b"\n")
                stdout.flush()

    def handle_line(self, line: bytes | str) -> dict | None:
        try:
            message = json.loads(line)
        except ValueError:
            return _error(None, PARSE_ERROR, "not JSON")
        if not isinstance(message, dict):
            return _error(None, INVALID_REQUEST, "a request is an object")
        return self.handle(message)

    def handle(self, message: dict) -> dict | None:
        """The answer to a request; None for a notification (no id) or an answer."""
        if "method" not in message:
            return None  # an answer from the client: we never ask, so nothing to match
        request_id = message.get("id")
        method, params = message["method"], message.get("params") or {}
        try:
            if not isinstance(method, str):
                raise RequestError(INVALID_REQUEST, "method is a string")
            if not isinstance(params, dict):
                raise RequestError(INVALID_PARAMS, "params is an object")
            result = self._dispatch(method, params)
        except RequestError as e:
            return None if request_id is None else _error(request_id, e.code, str(e))
        except Exception as e:  # one broken call must not end the server
            log.exception("MCP request %r failed", method)
            return None if request_id is None else _error(request_id, INTERNAL_ERROR, repr(e))
        if request_id is None:
            return None
        return {"jsonrpc": "2.0", "id": request_id, "result": result}

    def _dispatch(self, method: str, params: dict) -> dict:
        if method == "initialize":
            client = params.get("clientInfo")
            self.session.client = str(client.get("name") or "") if isinstance(client, dict) else ""
            asked = params.get("protocolVersion")
            return {
                "protocolVersion": asked
                if isinstance(asked, str) and asked in VERSIONS
                else VERSIONS[0],
                "capabilities": {"tools": {"listChanged": False}},
                "serverInfo": self.info,
                "instructions": self.about,
            }
        if method == "tools/list":
            return {"tools": [t.listed() for t in self.tools.values()]}
        if method == "tools/call":
            return self._call(params)
        if method == "ping" or method.startswith("notifications/"):
            return {}
        raise RequestError(NO_METHOD, f"unknown method: {method}")

    def _call(self, params: dict) -> dict:
        name = params.get("name", "")
        tool = self.tools.get(name) if isinstance(name, str) else None
        if tool is None:
            raise RequestError(INVALID_PARAMS, f"unknown tool: {name}")
        arguments = params.get("arguments") or {}
        if not isinstance(arguments, dict):
            raise RequestError(INVALID_PARAMS, "arguments is an object")
        _check_arguments(tool, arguments)
        try:
            result = tool.run(**arguments)
        except (LedgerError, LookupError, ValueError) as e:
            return _tool_error(str(e))
        except Exception as e:  # a locked database, a bug: the model is told, the server lives
            log.exception("MCP tool %s failed", tool.name)
            return _tool_error(f"internal error: {e!r}")
        text = json.dumps(result, ensure_ascii=False)
        return {"content": [{"type": "text", "text": text}], "structuredContent": result}


def _check_arguments(tool: Tool, arguments: dict) -> None:
    """Names, then each value's JSON type and enum, as the tool's inputSchema says."""
    unknown = set(arguments) - set(tool.properties)
    missing = set(tool.required) - set(arguments)
    if unknown or missing:
        raise RequestError(INVALID_PARAMS, f"unknown {sorted(unknown)}, missing {sorted(missing)}")
    for key, value in arguments.items():
        schema = tool.properties[key]
        kind = schema.get("type")
        kinds = kind if isinstance(kind, list) else [kind] if kind else []
        if kinds and not any(_is_type(value, k) for k in kinds):
            raise RequestError(INVALID_PARAMS, f"{key}: expected {'/'.join(kinds)}")
        if "enum" in schema and value not in schema["enum"]:
            raise RequestError(INVALID_PARAMS, f"{key}: one of {schema['enum']}")


def _is_type(value: object, kind: str) -> bool:
    if isinstance(value, bool) and kind != "boolean":
        return False  # True is an int in Python, not in JSON
    return isinstance(value, JSON_TYPES.get(kind, (object,)))


def _tool_error(text: str) -> dict:
    return {"content": [{"type": "text", "text": text}], "isError": True}


def _error(request_id: object, code: int, message: str) -> dict:
    return {"jsonrpc": "2.0", "id": request_id, "error": {"code": code, "message": message}}
