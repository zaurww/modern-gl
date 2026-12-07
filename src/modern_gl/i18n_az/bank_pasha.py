"""PAŞA Bank's statement file: what its form may say when it is not read, and why a line
of a card account waits."""

AZ: dict[str, str] = {
    "{file}: в таблице нет строки «{label}»": "{file}: cədvəldə «{label}» sətri yoxdur",
    "{file}, строка {n}: сумма должна быть в одной из колонок — «Mədaxil» или «Məxaric»": (
        "{file}, sətir {n}: məbləğ sütunlardan birində olmalıdır — «Mədaxil» və ya «Məxaric»"
    ),
    "перевод между своими счетами: банк не назвал счёт — выберите": (
        "öz hesabları arasında köçürmə: bank hesabı göstərməyib — seçin"
    ),
}
