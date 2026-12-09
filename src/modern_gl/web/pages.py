"""What the server still draws itself: the list of companies and a problem (D258)."""

from __future__ import annotations

from modern_gl.i18n import tr
from modern_gl.web.layout import company_path, esc, link, page


def companies(names: list[str]) -> str:
    if not names:
        body = f'<p class="empty">{esc(tr("Нет файлов компаний в этой папке"))}</p>'
    else:
        items = "".join(link(company_path(name, "osv"), name) for name in names)
        body = f'<div class="list">{items}</div>'
    return page(tr("Все компании"), tr("Только просмотр"), body)


def problem(message: str) -> str:
    return page(tr("Не удалось показать страницу"), message, link("/", tr("Все компании")))
