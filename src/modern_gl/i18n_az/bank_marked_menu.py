"""Azerbaijani: what is done with the marked lines of a bank statement — one menu
(«Отмечено: N»), deleting as duplicates; the deleted lines under «Удалённые»."""

AZ: dict[str, str] = {
    "Удалённые": "Silinmişlər",
    "Что сделать с отмеченными строками": "Seçilən sətirlərlə nə edilsin",
    "Удалить как дубли — загружены дважды": "Təkrar kimi sil — iki dəfə yüklənib",
    "строк банка {n} — дубли": "bank sətirləri {n} — təkrar",
    "строк банка {n} — в «Удалённых» выписки": "bank sətirləri {n} — çıxarışın «Silinmişlər»ində",
    "удалено строк банка: {n} — «Удалённые»": "silinmiş bank sətirləri: {n} — «Silinmişlər»",
    "Удалено строк банка: {n} на {amount} — в «Статус → Удалённые»: восстановите их или "
    "отметьте дублем (правый щелчок).": (
        "Silinmiş bank sətirləri: {n}, məbləğ {amount} — «Status → Silinmişlər»də: bərpa edin "
        "və ya təkrar kimi qeyd edin (sağ klik)."
    ),
}
