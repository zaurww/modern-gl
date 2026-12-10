"""`modern-gl --portal-login <VÖEN>` (D273): the program's portal window alone; the token —
one line of its output, for the web server; nothing when the window is closed."""

from __future__ import annotations

import pytest

from modern_gl import i18n
from modern_gl.portal_window import main as portal_signin
from tests.helpers.eqaime import fake_token


@pytest.fixture(autouse=True)
def language():
    before = i18n.language()
    yield
    i18n.set_language(before)


def test_the_token_is_the_one_line_of_the_output(qapp, monkeypatch, capsys):
    token = fake_token("1400000001")
    asked = []
    monkeypatch.setattr(
        portal_signin, "sign_in", lambda parent, company: asked.append(company) or token
    )
    assert portal_signin.main(["--portal-login", "1400000001", "--lang", "ru"]) == 0
    assert capsys.readouterr().out == token + "\n"
    assert asked == ["1400000001"]


def test_a_closed_window_says_nothing(qapp, monkeypatch, capsys):
    monkeypatch.setattr(portal_signin, "sign_in", lambda parent, company: None)
    assert portal_signin.main(["--portal-login", "1400000001"]) == 1
    assert capsys.readouterr().out == ""
