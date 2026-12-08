"""A statement file goes only to its own bank account: why another does not take it."""

AZ: dict[str, str] = {
    "{file} — выписка счёта {iban} ({bank}), а у счёта «{account}» IBAN {own}": (
        "{file} — {iban} hesabının çıxarışıdır ({bank}), «{account}» hesabının IBAN-ı isə {own}"
    ),
    "{file} — выписка счёта {iban}: этот IBAN у другого счёта, не у «{account}»": (
        "{file} — {iban} hesabının çıxarışıdır: bu IBAN «{account}» hesabının deyil, başqa hesabındır"
    ),
    "{file} — выписка {bank}, а «{account}» — счёт другого банка": (
        "{file} — {bank} çıxarışıdır, «{account}» isə başqa bankın hesabıdır"
    ),
    "— нет счёта с IBAN {iban} —": "— IBAN-ı {iban} olan hesab yoxdur —",
}
