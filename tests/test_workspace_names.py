"""The list of companies reads a file's name once, until the file changes: the browser asks
the list on every request, and opening a file under Windows costs tens of milliseconds."""

import modern_gl.application.workspace as workspace_module
from modern_gl.application.ledger import Ledger
from modern_gl.application.workspace import Workspace


def test_a_name_is_read_once_until_the_file_changes(tmp_path, monkeypatch):
    ws = Workspace(tmp_path)
    path = ws.create("Alfa", chart=None)
    opened = []
    real = workspace_module.company_name
    monkeypatch.setattr(workspace_module, "company_name", lambda p: opened.append(p) or real(p))

    assert [c.name for c in ws.companies()] == ["Alfa"]
    assert [c.name for c in ws.companies()] == ["Alfa"]
    assert len(opened) == 1

    conn, company_id = ws.open(path)
    Ledger(conn).rename_company(company_id, "Beta")
    conn.close()
    assert [c.name for c in ws.companies()] == ["Beta"]  # changed: read again
    assert len(opened) == 2
