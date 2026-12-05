"""The note after a document is posted, saved or deleted names it as the user does."""

from __future__ import annotations

from modern_gl import i18n
from modern_gl.application.document_kinds import document_done


def test_a_purchase_is_not_called_a_warehouse_document():
    """«179 №-li anbar sənədi keçirildi» stood after a purchase of services."""
    assert document_done("receipt", 179, "posted") == "Покупка №179: проведено"
    assert document_done("sale", 7, "saved") == "Продажа №7: сохранено"
    assert document_done("landed_cost", 3, "deleted") == "Дополнительные расходы №3: удалено"
    i18n.set_language("az")
    try:
        assert document_done("receipt", 179, "posted") == "Alış №179: keçirildi"
    finally:
        i18n.set_language("ru")
