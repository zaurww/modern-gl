"""«Все компании» in the browser (D274): the company files of the folder and a new one — the frame's
page, not a section's: it belongs to no company (`/companies`, `/api/companies`)."""

from __future__ import annotations

from typing import Any

from modern_gl import i18n
from modern_gl.assistant.companies import Companies
from modern_gl.domain.company import FULL, STOCK_ONLY
from modern_gl.domain.errors import ValidationError
from modern_gl.domain.tax_id import resident_tax_id
from modern_gl.i18n import fold, tr
from modern_gl.web import sections
from modern_gl.web.answer import labels as frame_labels


def labels() -> dict[str, str]:
    return {
        **frame_labels(),
        "newCompany": tr("Новая компания"),
        "companyName": tr("Название"),
        "companyTin": tr("VÖEN"),
        "companyMode": tr("Что будете вести?"),
        "full": tr("Полный учёт"),
        "stockOnly": tr("Только склад (без бухгалтерии)"),
        "create": tr("Создать"),
        "cancel": tr("Отмена"),
        "noCompanies": tr("Нет файлов компаний в этой папке"),
        "tinHint": tr("10 цифр. Нужен для портала e-taxes: данные другой фирмы не загрузятся."),
    }


def listing(companies: Companies, writable: bool) -> dict[str, Any]:
    home = sections.home()
    return {
        "language": i18n.language(),
        "labels": labels(),
        "writable": writable,
        "companies": [{"name": f.name, "page": home} for f in companies.files()],
    }


def create(companies: Companies, data: dict[str, Any]) -> dict[str, Any]:
    """A new company file in the folder: its name, VÖEN (may be empty), how it is kept (D90);
    the chart from the template, as the program makes one."""
    name = str(data.get("name") or "").strip()
    if not name:
        raise ValidationError(tr("Название компании не может быть пустым"))
    if any(fold(f.name) == fold(name) for f in companies.files()):
        raise ValidationError(tr("Компания «{name}» уже есть", name=name))
    tin = resident_tax_id(str(data.get("tin") or ""))
    mode = STOCK_ONLY if data.get("mode") == STOCK_ONLY else FULL
    companies.workspace.create(name, mode=mode, tax_id=tin)
    return {"company": name, "page": sections.home()}
