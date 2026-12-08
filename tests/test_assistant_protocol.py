"""The MCP protocol layer survives a bad call: wrong argument types, broken params,
an unexpected exception in a tool (a locked database) — an answer, never a dead server."""

import io
import json
import sqlite3

import pytest

from modern_gl.assistant.protocol import (
    INTERNAL_ERROR,
    INVALID_PARAMS,
    INVALID_REQUEST,
    Server,
    Tool,
)


def _echo(**arguments) -> dict:
    return {"got": arguments}


def _locked(**arguments) -> dict:
    raise sqlite3.OperationalError("database is locked")


TOOLS = [
    Tool(
        "echo",
        "Echo the arguments.",
        _echo,
        {
            "reason": {"type": "string"},
            "number": {"type": "integer"},
            "share": {"type": "number"},
            "flag": {"type": "boolean"},
            "lines": {"type": "array"},
            "extra": {"type": "object"},
            "position": {"type": "integer", "enum": [1, 2, 3]},
        },
        ("reason",),
    ),
    Tool("locked", "Always fails like a locked database.", _locked),
]


@pytest.fixture
def server():
    return Server("t", "0", TOOLS)


def request(server, params, request_id=1, method="tools/call"):
    return server.handle({"jsonrpc": "2.0", "id": request_id, "method": method, "params": params})


def echo(server, **arguments):
    return request(server, {"name": "echo", "arguments": arguments})


def test_right_types_pass(server):
    answer = echo(
        server, reason="x", number=5, share=1.5, flag=True, lines=[1], extra={}, position=2
    )
    assert answer["result"]["structuredContent"]["got"]["number"] == 5
    assert echo(server, reason="x", share=2)["result"]["structuredContent"]["got"]["share"] == 2


@pytest.mark.parametrize(
    "arguments",
    [
        {"reason": 5},
        {"reason": None},
        {"reason": "x", "number": "5"},
        {"reason": "x", "number": True},  # a bool is not an integer in JSON
        {"reason": "x", "number": 1.5},
        {"reason": "x", "share": "1.5"},
        {"reason": "x", "flag": 1},
        {"reason": "x", "lines": "a,b"},
        {"reason": "x", "extra": []},
        {"reason": "x", "position": 4},
    ],
)
def test_wrong_argument_type_is_invalid_params(server, arguments):
    answer = echo(server, **arguments)
    assert answer["error"]["code"] == INVALID_PARAMS
    assert next(iter(arguments.keys() - {"reason"}), "reason") in answer["error"]["message"]


@pytest.mark.parametrize(
    "params",
    [
        {"name": "echo", "arguments": ["reason", "x"]},
        {"name": "echo", "arguments": "reason=x"},
        {"name": 1, "arguments": {}},
        ["echo"],
        "echo",
    ],
)
def test_broken_params_are_invalid_params(server, params):
    assert request(server, params)["error"]["code"] == INVALID_PARAMS


def test_method_not_a_string(server):
    assert request(server, {}, method=5)["error"]["code"] == INVALID_REQUEST  # type: ignore[arg-type]


def test_initialize_with_odd_params(server):
    answer = request(server, {"clientInfo": "x", "protocolVersion": []}, method="initialize")
    assert answer["result"]["protocolVersion"] == "2025-06-18"  # the newest one


def test_unexpected_exception_in_dispatch_is_internal_error(server, monkeypatch):
    def broken(method, params):
        raise RuntimeError("bug")

    monkeypatch.setattr(server, "_dispatch", broken)
    assert request(server, {}, method="ping")["error"]["code"] == INTERNAL_ERROR
    assert server.handle({"jsonrpc": "2.0", "method": "ping"}) is None  # a notification


def test_unexpected_tool_exception_is_a_tool_error(server):
    answer = request(server, {"name": "locked", "arguments": {}})
    assert answer["result"]["isError"] is True
    assert "database is locked" in answer["result"]["content"][0]["text"]


def test_serve_survives_every_bad_line(server):
    lines = [
        {"jsonrpc": "2.0", "id": 1, "method": "tools/call", "params": {"name": "locked"}},
        {"jsonrpc": "2.0", "id": 2, "method": "tools/call", "params": [1]},
        {
            "jsonrpc": "2.0",
            "id": 3,
            "method": "tools/call",
            "params": {"name": "echo", "arguments": {"reason": 5}},
        },
        {
            "jsonrpc": "2.0",
            "id": 4,
            "method": "tools/call",
            "params": {"name": "echo", "arguments": {"reason": "ok"}},
        },
    ]
    stdin = io.BytesIO(b"".join(json.dumps(m).encode() + b"\n" for m in lines))
    stdout = io.BytesIO()
    server.serve(stdin, stdout)
    answers = [json.loads(x) for x in stdout.getvalue().splitlines()]
    assert [a["id"] for a in answers] == [1, 2, 3, 4]
    assert answers[0]["result"]["isError"] is True
    assert answers[1]["error"]["code"] == INVALID_PARAMS
    assert answers[2]["error"]["code"] == INVALID_PARAMS
    assert answers[3]["result"]["structuredContent"] == {"got": {"reason": "ok"}}
