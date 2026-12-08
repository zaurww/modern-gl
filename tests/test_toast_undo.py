"""«Отменить» on the toast belongs to the company it was shown for: once that company is
closed, the undo is gone — it would write into a closed file."""


def test_the_undo_is_forgotten_when_the_company_closes(desktop_window):
    win = desktop_window
    done: list[str] = []
    win.session.notify_undoable("Проведено", lambda: done.append("undone"))
    assert win.toast.undo_button.isVisibleTo(win.toast)

    win.company.close()
    assert not win.toast.undo_button.isVisibleTo(win.toast)
    win.toast.run_undo()
    assert done == []


def test_an_undo_of_a_closed_company_is_not_run(desktop_window):
    """Even when the toast still holds it: the session it was made in is closed."""
    win = desktop_window
    done: list[str] = []
    win.session.notify_undoable("Проведено", lambda: done.append("undone"))
    undo = win.toast._undo
    assert undo is not None
    win.company.close()
    undo()
    assert done == []
