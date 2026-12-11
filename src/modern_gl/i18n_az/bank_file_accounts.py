"""Azerbaijani: the company's own bank accounts a statement file brings — offered in the
window of the load, made with their IBANs."""

AZ: dict[str, str] = {
    "свой счёт {iban} не заведён — загрузите его выписку вместе с этой": (
        "öz hesabınız {iban} proqramda yoxdur — onun çıxarışını bununla birlikdə yükləyin"
    ),
    "{bank} карта": "{bank} kart",
    "{file}: это выписка депозитного счёта ƏDV с портала — она загружается на "
    "счёте ƏDV: «⋯ → Загрузить с портала…»": (
        "{file}: bu portaldan ƏDV depozit hesabının çıxarışıdır — onu ƏDV hesabında "
        "yükləyin: «⋯ → Portaldan yüklə…»"
    ),
    "+ новый счёт: {name}": "+ yeni hesab: {name}",
    "новых счетов: {n}": "yeni hesablar: {n}",
    "Счёт — для всех строк этого контрагента": "Hesab — bu kontragentin bütün sətirləri üçün",
    "Новых строк нет — будет добавлен счёт": "Yeni sətir yoxdur — hesab əlavə olunacaq",
    # the form of a new bank account: what it is first
    "Расчётный счёт": "Hesablaşma hesabı",
    "Валютный счёт": "Valyuta hesabı",
    "Бизнес-карта": "Biznes kart",
    "Счёт фирмы в банке в манатах.": "Şirkətin bankda manatla hesabı.",
    "Счёт фирмы в банке в долларах, евро… — суммы и в валюте.": (
        "Şirkətin bankda dollar, avro… ilə hesabı — məbləğlər valyutada da."
    ),
    "Карта фирмы: последние 4 цифры и у кого она.": "Şirkətin kartı: son 4 rəqəm və kimdədir.",
    "Депозитный счёт ƏDV на портале e-taxes — операции загружаются с портала.": (
        "e-taxes portalında ƏDV depozit hesabı — əməliyyatlar portaldan yüklənir."
    ),
}
