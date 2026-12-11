"""Kapital Bank's card statement («Kartdan çıxarış»): what its form may say when it is not
read, and why an account does not take the statement of a card."""

AZ: dict[str, str] = {
    "{file}: не понят номер карты «{text}»": "{file}: kartın nömrəsi «{text}» başa düşülmədi",
    "{file}: в выписке карты нет строк, а остаток в шапке — на день, когда её "
    "взяли, не на конец периода: загружать нечего": (
        "{file}: kart çıxarışında sətir yoxdur, başlıqdakı qalıq isə dövrün sonuna deyil, "
        "çıxarışın götürüldüyü günədir: yüklənəcək heç nə yoxdur"
    ),
    "{file} — выписка карты {card} ({bank}), а у счёта «{account}» карта *{own}": (
        "{file} — {card} kartının çıxarışıdır ({bank}), «{account}» hesabının kartı isə *{own}"
    ),
    "{file} — выписка карты {card}: эта карта у другого счёта, не у «{account}»": (
        "{file} — {card} kartının çıxarışıdır: bu kart «{account}» hesabının deyil, başqa hesabındır"
    ),
    "{file} — выписка карты {card}, а «{account}» — счёт с IBAN {own}, не карта": (
        "{file} — {card} kartının çıxarışıdır, «{account}» isə IBAN-ı {own} olan hesabdır, kart deyil"
    ),
    "— нет счёта с картой {card} —": "— kartı {card} olan hesab yoxdur —",
}
