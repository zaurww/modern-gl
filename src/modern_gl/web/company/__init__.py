"""«Компания» in the browser (D274): the company's card — its name and VÖEN (D113), which the tax
portal's pages need (D273); changed only with `--write`."""

from __future__ import annotations

from modern_gl.i18n import tr
from modern_gl.web.company.answers import card, save
from modern_gl.web.sections import Read, Section, Write, register


def labels() -> dict[str, str]:
    """The words of the company's card."""
    return {
        "company": tr("Компания"),
        "companyName": tr("Название"),
        "companyTin": tr("VÖEN"),
        "companyMode": tr("Что ведётся"),
        "saved": tr("Сохранено"),
        "accountBindings": tr("Коды привязки счетов"),
        "tinHint": tr("10 цифр. Нужен для портала e-taxes: данные другой фирмы не загрузятся."),
    }


register(
    Section(
        "company",
        reads=(Read("company", card, page=True),),
        writes=(Write("company", save),),
        labels=labels,
        nav=True,
        books=False,
    )
)
