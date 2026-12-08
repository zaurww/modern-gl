"""Which bank account a statement file may go to: a file is of one account — its IBAN
says which. An account that has an IBAN takes only its own file; one without takes a
file whose IBAN no other account has, and not of a bank its name names otherwise («Kapital
Bank AZN» takes no PAŞA Bank file). The user: «səhvən paşabank çıxarışını kapitalbank
hesabına yüklədim, bunu necəsə limitləmək mümkündür?»"""

from __future__ import annotations

from collections.abc import Mapping, Sequence

from modern_gl.application.bank.files import BankFile, BankFileError, bank_names
from modern_gl.application.bank.places import BankPlace
from modern_gl.i18n import fold, tr
from modern_gl.infrastructure.db import Connection

PlaceKey = tuple[int, int | None]


def place_ibans(conn: Connection, company_id: int) -> dict[PlaceKey, str]:
    """(GL account, element) -> the IBAN its details keep; an account without one is absent."""
    return {
        (r["account_id"], r["value_id"]): r["iban"]
        for r in conn.execute(
            "SELECT account_id, value_id, iban FROM bank_account_details "
            "WHERE company_id = ? AND iban <> ''",
            (company_id,),
        )
    }


def misfit(file: BankFile, place: BankPlace, ibans: Mapping[PlaceKey, str]) -> str:
    """Why the file is not the account's statement; "" — it may be."""
    own = ibans.get(place.key, "")
    if own:
        if own == file.iban:
            return ""
        return tr(
            "{file} — выписка счёта {iban} ({bank}), а у счёта «{account}» IBAN {own}",
            file=file.file_name,
            iban=file.iban,
            bank=file.bank,
            account=place.name,
            own=own,
        )
    if file.iban in ibans.values():
        return tr(
            "{file} — выписка счёта {iban}: этот IBAN у другого счёта, не у «{account}»",
            file=file.file_name,
            iban=file.iban,
            account=place.name,
        )
    named = _bank_named(place.name)
    if named and named != _bank_key(file.bank):
        return tr(
            "{file} — выписка {bank}, а «{account}» — счёт другого банка",
            file=file.file_name,
            bank=file.bank,
            account=place.name,
        )
    return ""


def check_files_fit(
    conn: Connection, company_id: int, files: Sequence[BankFile], places: Mapping[str, BankPlace]
) -> None:
    """Every file chosen an account goes only to its own: else nothing is loaded."""
    ibans = place_ibans(conn, company_id)
    for file in files:
        place = places.get(file.iban)
        if place is not None and (why := misfit(file, place, ibans)):
            raise BankFileError(why)


def file_choices(
    conn: Connection, company_id: int, file: BankFile, choices: list[BankPlace]
) -> list[BankPlace]:
    """The accounts of `choices` the file may go to."""
    ibans = place_ibans(conn, company_id)
    return [p for p in choices if not misfit(file, p, ibans)]


def _bank_key(name: str) -> str:
    """«PAŞA Bank» -> «pasa»: the words of a bank's name a place's name would have."""
    return " ".join(w for w in fold(name).split() if w != "bank")


def _bank_named(place_name: str) -> str:
    """The bank of the forms known whose name the account's name has, "" — none."""
    words = f" {' '.join(fold(place_name).split())} "
    for bank in bank_names():
        key = _bank_key(bank)
        if f" {key} " in words or f" {key}bank " in words:
            return key
    return ""


__all__ = ["check_files_fit", "file_choices", "misfit", "place_ibans"]
