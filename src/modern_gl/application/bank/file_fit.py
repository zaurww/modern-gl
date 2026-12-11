"""Which bank account a statement file may go to: a file is of one account — its IBAN
says which. An account that has an IBAN takes only its own file; one without takes a
file whose IBAN no other account has, and not of a bank its name names otherwise («Kapital
Bank AZN» takes no PAŞA Bank file). The user: «səhvən paşabank çıxarışını kapitalbank
hesabına yüklədim, bunu necəsə limitləmək mümkündür?»

A card's statement without an IBAN (Kapital Bank's «Kartdan çıxarış») names the card's last
digits instead: the card with those digits takes it; a card nobody told the digits of may —
no account that is not a card and has an IBAN, no card of other digits."""

from __future__ import annotations

from collections.abc import Mapping, Sequence

from modern_gl.application.bank.accounts import CARD
from modern_gl.application.bank.files import BankFile, BankFileError, bank_names, card_digits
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


def place_cards(conn: Connection, company_id: int) -> dict[PlaceKey, str]:
    """(GL account, element) -> the last digits of the card it is ("" — nobody told them);
    an account that is not a card is absent."""
    return {
        (r["account_id"], r["value_id"]): r["card_digits"]
        for r in conn.execute(
            "SELECT account_id, value_id, card_digits FROM bank_account_details "
            "WHERE company_id = ? AND kind = ?",
            (company_id, CARD),
        )
    }


def misfit(
    file: BankFile,
    place: BankPlace,
    ibans: Mapping[PlaceKey, str],
    cards: Mapping[PlaceKey, str] | None = None,
) -> str:
    """Why the file is not the account's statement; "" — it may be."""
    if card_digits(file.iban):
        return _card_misfit(file, place, ibans, cards or {})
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
    return _other_bank(file, place)


def _card_misfit(
    file: BankFile,
    place: BankPlace,
    ibans: Mapping[PlaceKey, str],
    cards: Mapping[PlaceKey, str],
) -> str:
    """The same of a file that names its account by the card's last digits."""
    digits = card_digits(file.iban)
    own = cards.get(place.key)
    if own == digits:
        return ""
    if own:
        return tr(
            "{file} — выписка карты {card} ({bank}), а у счёта «{account}» карта *{own}",
            file=file.file_name,
            card=file.iban,
            bank=file.bank,
            account=place.name,
            own=own,
        )
    if digits in cards.values():
        return tr(
            "{file} — выписка карты {card}: эта карта у другого счёта, не у «{account}»",
            file=file.file_name,
            card=file.iban,
            account=place.name,
        )
    if own is None and place.key in ibans:
        return tr(
            "{file} — выписка карты {card}, а «{account}» — счёт с IBAN {own}, не карта",
            file=file.file_name,
            card=file.iban,
            account=place.name,
            own=ibans[place.key],
        )
    return _other_bank(file, place)


def _other_bank(file: BankFile, place: BankPlace) -> str:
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
    ibans, cards = place_ibans(conn, company_id), place_cards(conn, company_id)
    for file in files:
        place = places.get(file.iban)
        if place is not None and (why := misfit(file, place, ibans, cards)):
            raise BankFileError(why)


def file_choices(
    conn: Connection, company_id: int, file: BankFile, choices: list[BankPlace]
) -> list[BankPlace]:
    """The accounts of `choices` the file may go to."""
    ibans, cards = place_ibans(conn, company_id), place_cards(conn, company_id)
    return [p for p in choices if not misfit(file, p, ibans, cards)]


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


__all__ = ["check_files_fit", "file_choices", "misfit", "place_cards", "place_ibans"]
