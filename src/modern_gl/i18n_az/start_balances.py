"""Azerbaijani: the opening balances the bank's statements give the start of the books."""

AZ: dict[str, str] = {
    "Взять начальные остатки": "İlkin qalıqları götür",
    "Начальных остатков на {date} в программе нет. По выпискам: {balances}.": (
        "{date} tarixinə ilkin qalıqlar proqramda yoxdur. Çıxarışlara görə: {balances}."
    ),
    "Начальные остатки на {date} взяты из выписок — документ №{n}.": (
        "{date} tarixinə ilkin qalıqlar çıxarışlardan götürüldü — sənəd №{n}."
    ),
    "Нет курса ЦБА на дни операций в валюте": "Valyuta əməliyyatları günlərinə AMB məzənnəsi yoxdur",
    "Курсы ЦБА на эти дни": "Bu günlərə AMB məzənnələri",
}
