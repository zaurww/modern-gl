"""The release (D189-release-updates): one version in `pyproject.toml`, shown by the
program and described in `CHANGELOG.md`; the build files name the same program."""

from __future__ import annotations

import re
import tomllib
from pathlib import Path

import modern_gl
from modern_gl.desktop import crash_dialog

ROOT = Path(__file__).parent.parent


def project_version() -> str:
    with (ROOT / "pyproject.toml").open("rb") as f:
        return tomllib.load(f)["project"]["version"]


def test_the_program_knows_its_version():
    assert modern_gl.__version__ == project_version()
    assert re.fullmatch(r"\d+\.\d+\.\d+", modern_gl.__version__)


def test_the_changelog_describes_the_version():
    text = (ROOT / "CHANGELOG.md").read_text(encoding="utf-8")
    assert f"## [{project_version()}] — 20" in text, "раздел версии с датой"


def test_an_error_report_starts_with_the_version(monkeypatch):
    shown: list[str] = []
    monkeypatch.setattr(crash_dialog, "show_crash", shown.append)
    try:
        raise ZeroDivisionError("пример")
    except ZeroDivisionError as error:
        crash_dialog.report_crash(type(error), error, error.__traceback__)
    assert shown[0].startswith(f"Modern GL {modern_gl.__version__}\n")
    assert "ZeroDivisionError" in shown[0]


def test_the_sidebar_shows_the_version(demo_window):
    assert demo_window.sidebar.hint.text().endswith(f"Modern GL {modern_gl.__version__}")


def test_the_build_files_agree():
    spec = (ROOT / "packaging" / "modern-gl.spec").read_text(encoding="utf-8")
    iss = (ROOT / "packaging" / "modern-gl.iss").read_text(encoding="utf-8")
    workflow = (ROOT / ".github" / "workflows" / "release.yml").read_text(encoding="utf-8")
    assert 'name="modern-gl"' in spec and 'copy_metadata("modern-gl")' in spec
    assert (ROOT / "packaging" / "modern-gl.ico").exists()
    assert (ROOT / "src" / "modern_gl" / "desktop" / "resources" / "app.png").exists()
    assert "modern-gl.exe" in iss and "{app}\\_internal" in iss
    assert "packaging/modern-gl.spec" in workflow and "modern-gl.iss" in workflow
    assert "workflow_dispatch" in workflow and 'tags: ["v*"]' in workflow


def test_the_installer_stops_the_assistant_server_itself():
    """0.1.24: «Setup was unable to automatically close all applications» — the AI
    assistant's server (`modern-gl-mcp.exe`, started by the AI client) has no window, so
    Inno's Restart Manager cannot close it; the setup stops the installed one before
    looking for files in use — only the one in its own folder, not a run from the source."""
    iss = (ROOT / "packaging" / "modern-gl.iss").read_text(encoding="utf-8")
    code = iss.split("[Code]", 1)[1]
    assert "function PrepareToInstall(var NeedsRestart: Boolean): String;" in code
    assert "modern-gl-mcp" in code and "Stop-Process" in code
    assert "{app}\\modern-gl-mcp.exe" in code, "только сервер из папки установки"


def test_the_build_excludes_nothing_the_program_imports():
    """0.1.1 excluded QtWebEngine for size — and the portal window crashed at the colleague's."""
    spec = (ROOT / "packaging" / "modern-gl.spec").read_text(encoding="utf-8")
    found = re.search(r"excludes=\[(.*?)\]", spec, re.S)
    excluded = set(re.findall(r"[\"']([\w.]+)[\"']", found.group(1))) if found else set()
    imported: set[str] = set()
    for path in (ROOT / "src" / "modern_gl").rglob("*.py"):
        text = path.read_text(encoding="utf-8")
        imported.update(re.findall(r"^\s*from (PySide6\.\w+) import", text, re.M))
        imported.update(re.findall(r"^\s*import (PySide6\.\w+)", text, re.M))
    assert not excluded & imported, "сборка исключает то, что программа импортирует"


def test_a_build_without_the_browser_says_so(qtbot, monkeypatch):
    """A message instead of a crash when QtWebEngine is missing (the colleague's 0.1.1)."""
    from modern_gl.desktop import portal_login

    def no_browser(*_args, **_kwargs):
        raise ImportError("No module named 'PySide6.QtWebEngineWidgets'")

    shown: list[str] = []
    monkeypatch.setattr(portal_login, "PortalLoginDialog", no_browser)
    monkeypatch.setattr(
        portal_login.QMessageBox, "warning", lambda _parent, _title, text: shown.append(text)
    )
    assert portal_login.sign_in(None, "1234567890") is None
    assert len(shown) == 1
    assert "браузер" in shown[0] or "brauzer" in shown[0]
