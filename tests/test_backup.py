"""Backups: consistent checked copies, the newest 30 kept, restore that can be undone,
a backup before a schema update, damaged files refused."""

from __future__ import annotations

import sqlite3
from pathlib import Path

import pytest

from modern_gl.application.ledger import Ledger, PostingInput
from modern_gl.application.workspace import Workspace
from modern_gl.infrastructure import backup
from modern_gl.infrastructure.db import MIGRATIONS_DIR, connect
from tests.helpers.backup import company, documents


def test_backup_is_a_checked_copy_and_only_the_newest_are_kept(tmp_path):
    ws = Workspace(tmp_path / "data")
    path, conn, ledger, cid, (a, b) = company(ws)
    ledger.post_new(cid, "2026-03-01", [PostingInput(a, b, "100")])
    folder = ws.backup_folder(path)
    made = [backup.make_backup(conn, folder, "Firma", keep=3) for _ in range(5)]
    kept = backup.list_backups(folder)
    assert [k.path for k in kept] == list(reversed(made[2:]))  # newest first
    assert documents(kept[0].path) == 1
    backup.check(kept[0].path)
    assert not list(folder.glob("*.part"))
    conn.close()


def test_closing_backs_up_only_when_something_changed(tmp_path):
    ws = Workspace(tmp_path / "data")
    path, conn, ledger, cid, (a, b) = company(ws)
    assert ws.auto_backup(conn, path) is not None
    assert ws.auto_backup(conn, path) is None  # nothing new
    ledger.post_new(cid, "2026-03-01", [PostingInput(a, b, "100")])
    assert ws.auto_backup(conn, path) is not None
    assert len(ws.backups(path)) == 2
    conn.close()


def test_restore_brings_back_the_backup_and_keeps_the_current_file(tmp_path):
    ws = Workspace(tmp_path / "data")
    path, conn, ledger, cid, (a, b) = company(ws)
    ledger.post_new(cid, "2026-03-01", [PostingInput(a, b, "100")])
    saved = ws.auto_backup(conn, path)
    ledger.post_new(cid, "2026-03-02", [PostingInput(a, b, "200")])
    conn.close()

    assert saved is not None
    safety = ws.restore(saved, path)
    assert documents(path) == 1
    assert documents(safety) == 2  # the restore itself can be undone
    conn, _ = ws.open(path)  # the restored file opens and works
    Ledger(conn).post_new(cid, "2026-03-03", [PostingInput(a, b, "300")])
    conn.close()
    assert documents(path) == 2


@pytest.mark.parametrize("name", ["Firma #1", "Firma 50%20", "Firma ?mode=rw"])
def test_a_company_named_with_uri_signs_is_listed_opened_and_restored(tmp_path, name):
    """# ? % in a file name are signs of a SQLite URI: unquoted, «Firma #1» was read as
    «Firma » and the company vanished from the list."""
    from modern_gl.infrastructure.db import connect_reader, open_snapshot

    ws = Workspace(tmp_path / "data")
    path, conn, ledger, cid, (a, b) = company(ws, name)
    ledger.post_new(cid, "2026-03-01", [PostingInput(a, b, "100")])
    saved = ws.auto_backup(conn, path)
    ledger.post_new(cid, "2026-03-02", [PostingInput(a, b, "200")])
    assert [c.name for c in ws.companies()] == [name]
    reader = connect_reader(path)
    assert reader.execute("SELECT COUNT(*) FROM documents").fetchone()[0] == 2
    reader.close()
    assert backup.backup_if_changed(path, ws.backup_folder(path)) is not None
    conn.close()
    snapshot = open_snapshot(path)
    assert snapshot.execute("SELECT COUNT(*) FROM documents").fetchone()[0] == 2
    snapshot.close()
    assert saved is not None
    ws.restore(saved, path)
    assert documents(path) == 1
    conn, _ = ws.open(path)
    conn.close()
    files = [p.name for p in path.parent.iterdir() if p.is_file()]
    assert files == [path.name]  # no stray file beside it


def test_restore_keeps_what_the_current_file_holds_in_its_wal(tmp_path):
    """A file left by a crash: its last document (200.00) is still in «-wal». The copy
    kept before the restore takes the -wal along — without it the document is lost."""
    ws = Workspace(tmp_path / "data")
    path, conn, ledger, cid, (a, b) = company(ws)
    ledger.post_new(cid, "2026-03-01", [PostingInput(a, b, "100")])
    saved = ws.auto_backup(conn, path)
    crashed = path.with_name("Crashed.gl")
    other = sqlite3.connect(path)  # a second reader: the -wal outlives the write
    other.execute("PRAGMA wal_autocheckpoint = 0")
    ledger.post_new(cid, "2026-03-02", [PostingInput(a, b, "200")])
    for extra in ("", "-wal"):
        (tmp_path / f"crash{extra}").write_bytes(Path(f"{path}{extra}").read_bytes())
    other.close()
    conn.close()
    for extra in ("", "-wal"):
        Path(f"{crashed}{extra}").write_bytes((tmp_path / f"crash{extra}").read_bytes())
    assert Path(f"{crashed}-wal").stat().st_size > 0  # not opened: opening would merge it
    assert saved is not None
    kept = ws.restore(saved, crashed)
    assert documents(crashed) == 1
    assert not Path(f"{kept}-wal").exists()  # merged into the copy: one file, as every copy
    assert documents(kept) == 2  # 100.00 and 200.00


def damage_an_index(path) -> None:
    """A fault quick_check does not see: an index that no longer matches its table."""
    conn = sqlite3.connect(path, isolation_level=None)
    version = conn.execute("PRAGMA schema_version").fetchone()[0]
    conn.execute("PRAGMA writable_schema = ON")
    conn.execute(
        "UPDATE sqlite_master SET sql = 'CREATE INDEX documents_by_company_date "
        "ON documents (company_id, status, doc_date DESC)' "
        "WHERE name = 'documents_by_company_date'"
    )
    conn.execute(f"PRAGMA schema_version = {version + 1}")
    conn.close()


def test_backup_runs_the_full_check_and_keeps_the_good_ones(tmp_path):
    """Every backup is checked in full (integrity_check), so each working session ends with
    a full check of the company: a damaged one is not saved over the good backups, and
    the message says the company file needs restoring."""
    ws = Workspace(tmp_path / "data")
    path, conn, ledger, cid, (a, b) = company(ws)
    ledger.post_new(cid, "2026-03-01", [PostingInput(a, b, "100")])
    ledger.post_new(cid, "2026-03-05", [PostingInput(a, b, "50")])
    good = ws.auto_backup(conn, path)
    conn.close()
    damage_an_index(path)
    conn, _ = ws.open(path)  # the quick check on opening lets it through
    Ledger(conn).post_new(cid, "2026-03-02", [PostingInput(a, b, "200")])
    with pytest.raises(backup.BackupError, match="повреждения"):
        ws.auto_backup(conn, path)
    conn.close()
    assert [b.path for b in ws.backups(path)] == [good]
    assert list(ws.backup_folder(path).glob("*.part")) == []


@pytest.mark.parametrize("damage", ["index", "garbage"])
def test_damaged_company_is_restored_and_kept_as_it_was(tmp_path, damage):
    """Restoring is what a damaged file needs: the damaged file itself is kept beside the
    backups as it is (no check, no SQLite copy — it may not even open), then replaced."""
    ws = Workspace(tmp_path / "data")
    path, conn, ledger, cid, (a, b) = company(ws)
    ledger.post_new(cid, "2026-03-01", [PostingInput(a, b, "100")])
    ledger.post_new(cid, "2026-03-05", [PostingInput(a, b, "50")])
    good = ws.auto_backup(conn, path)
    conn.close()
    assert good is not None
    if damage == "index":
        damage_an_index(path)
    else:
        path.write_bytes(b"SQLite format 3\x00" + b"\x00" * 50 + b"garbage" * 200)
    damaged = path.read_bytes()
    kept = ws.restore(good, path)
    assert kept.read_bytes() == damaged and "до восстановления" in kept.name
    assert documents(path) == 2
    backup.check(path, full=True)


def test_damaged_file_is_refused(tmp_path):
    ws = Workspace(tmp_path / "data")
    bad = ws.folder / "Broken.gl"
    bad.write_bytes(b"SQLite format 3\x00" + b"\x00" * 50 + b"garbage" * 200)
    with pytest.raises(backup.BackupError, match="повреждён"):
        ws.open(bad)


def test_old_file_is_backed_up_before_the_schema_update(tmp_path):
    ws = Workspace(tmp_path / "data")
    path = ws.folder / "Old.gl"
    old = sqlite3.connect(path, isolation_level=None)
    old.execute("PRAGMA foreign_keys = OFF")
    for migration in sorted(MIGRATIONS_DIR.glob("*.sql")):
        version = int(migration.name.split("_", 1)[0])
        if version > 7:
            break
        sql = migration.read_text(encoding="utf-8")
        old.executescript(f"BEGIN;\n{sql}\nPRAGMA user_version = {version};\nCOMMIT;")
    old.execute("INSERT INTO companies (name, created_at) VALUES ('Old', 'now')")
    old.close()
    conn, _ = ws.open(path)
    conn.close()
    [made] = ws.backups(path)
    assert "до обновления" in made.path.name
    check = sqlite3.connect(made.path)
    assert check.execute("PRAGMA user_version").fetchone()[0] == 7  # as it was before
    check.close()
    conn, _ = ws.open(path)  # already current: no second backup
    conn.close()
    assert len(ws.backups(path)) == 1


def test_window_backs_up_on_close_and_restores(qtbot, tmp_path, monkeypatch):
    from PySide6.QtWidgets import QMessageBox

    from modern_gl.desktop.main_window import MainWindow

    monkeypatch.setattr(
        QMessageBox, "question", staticmethod(lambda *a, **k: QMessageBox.StandardButton.Discard)
    )
    ws = Workspace(tmp_path / "data")
    path, conn, ledger, cid, (a, b) = company(ws)
    ledger.post_new(cid, "2026-03-01", [PostingInput(a, b, "100")])
    conn.close()
    win = MainWindow(ws)
    qtbot.addWidget(win)
    win.start()
    assert win.ledger is not None
    win.ledger.post_new(cid, "2026-03-02", [PostingInput(a, b, "200")])
    win.shutdown()
    [first] = ws.backups(path)
    assert documents(first.path) == 2

    win.start()
    assert win.ledger is not None
    win.ledger.post_new(cid, "2026-03-03", [PostingInput(a, b, "300")])
    assert win.restore_from(first.path, path)
    assert win.conn is not None
    assert win.conn.execute("SELECT COUNT(*) FROM documents").fetchone()[0] == 2
    win.shutdown()


def test_copy_of_open_database_is_consistent(tmp_path):
    conn = connect(tmp_path / "live.gl")
    ledger = Ledger(conn)
    cid = ledger.create_company("Live")
    target = backup.copy_to(conn, tmp_path / "copy" / "Live.gl")
    assert sqlite3.connect(target).execute("SELECT name FROM companies").fetchone()[0] == "Live"
    conn.close()
    assert cid == 1


def test_failed_copy_leaves_no_partial_file(tmp_path):
    ws = Workspace(tmp_path / "data")
    _, conn, *_ = company(ws)
    target = tmp_path / "copy.gl"
    conn.close()  # backing up a closed connection fails half-way
    with pytest.raises(sqlite3.ProgrammingError):
        backup.copy_to(conn, target)
    assert list(tmp_path.glob("copy.gl*")) == []
