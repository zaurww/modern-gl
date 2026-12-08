"""The same VÖEN twice (D254): one VÖEN is one counterparty. The person is warned and
offered the one that has it — to take it instead of a new element, or to merge an edited
element into it; «Сохранить отдельно» is still there (the person decides)."""

from __future__ import annotations

from PySide6.QtWidgets import QMessageBox, QWidget

from modern_gl.application.catalog import SubcontoInfo
from modern_gl.desktop.session import Session
from modern_gl.i18n import tr

SAME, APART, BACK = "same", "apart", "back"  # the person's answer

TaxInput = tuple[str | None, bool, str | None]  # VÖEN, non-resident, country


def taken_by(
    session: Session, kind_id: int, tax: TaxInput, value_id: int | None = None
) -> SubcontoInfo | None:
    """Another element with this VÖEN (a non-resident's number is not a VÖEN)."""
    tax_id, foreign, _ = tax
    if tax_id is None or foreign:
        return None
    others = session.catalog.with_tax_id(kind_id, tax_id, value_id)
    return others[0] if others else None


def ask_same_firm(parent: QWidget, other: SubcontoInfo, tax_id: str, merge: bool) -> str:
    """SAME — take (or merge into) `other`, APART — save as a separate element, BACK."""
    box = QMessageBox(parent)
    box.setIcon(QMessageBox.Icon.Warning)
    box.setWindowTitle(tr("VÖEN"))
    box.setText(
        tr(
            "VÖEN {tax_id} уже есть у «{name}». Один VÖEN — один контрагент.",
            tax_id=tax_id,
            name=other.name,
        )
    )
    label = (
        tr("Объединить с «{name}»…", name=other.name)
        if merge
        else tr("Взять «{name}»", name=other.name)
    )
    same = box.addButton(label, QMessageBox.ButtonRole.AcceptRole)
    apart = box.addButton(tr("Сохранить отдельно"), QMessageBox.ButtonRole.ActionRole)
    box.addButton(QMessageBox.StandardButton.Cancel)
    box.setDefaultButton(same)
    box.exec()
    clicked = box.clickedButton()
    return SAME if clicked is same else APART if clicked is apart else BACK
