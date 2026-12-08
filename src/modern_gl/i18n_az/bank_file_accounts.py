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
}
