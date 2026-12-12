"""«Банк и касса» in the browser (D78, D268, D269, D272): the bank accounts by group, the
statements of one, a statement with its lines; a statement loaded from the bank's files,
the ƏDV deposit from the portal — `application.bank` decides, nothing is decided here."""

from __future__ import annotations

from functools import partial

from modern_gl.web.bank import bindings, waiting
from modern_gl.web.bank.answers import (
    account_add,
    accounts_page,
    advances_check,
    advances_offset,
    closing_take,
    details_take,
    file_check,
    file_load,
    file_page,
    folder_take,
    line_change,
    line_fact,
    line_lists,
    line_parts,
    line_post,
    line_split,
    lines_found,
    loaded_remove,
    marked_change,
    marked_directories,
    opening_remove,
    opening_take,
    portal_check,
    portal_load,
    portal_page,
    portal_progress,
    portal_reconciled,
    portal_signin,
    portal_tin,
    rates_load,
    rates_page,
    rates_progress,
    rates_set,
    removal_undo,
    removed_change,
    statement_page,
    statements_page,
    type_add,
)
from modern_gl.web.bank.labels import labels
from modern_gl.web.sections import Bindings, Read, Section, Write, register

LISTS = ("accounts", "last", "invoices")  # what a statement's line asks (D270)
MAX_FILES = 30_000_000  # statement files, base64: a year of a busy account in Excel

register(
    Section(
        "bank",
        reads=(
            Read("bank", accounts_page, page=True),
            Read("bank/{key}", statements_page, page=True),
            Read("bank/{key}/statement", statement_page, page=True),
            Read("bank/file", file_page, page=True, writable=True),
            Read("bank/rates", rates_page, page=True),
            Read("bank/rates/progress", rates_progress, writable=True),
            Read("bank/{key}/portal", portal_page, page=True, writable=True),
            Read("bank/{key}/portal/progress", portal_progress, writable=True),
            Read("bank/{key}/parts", line_parts, writable=True),
            Read("bank/{key}/fact", line_fact, writable=True),
            Read("bank/{key}/found", lines_found),
            Read("bank/{key}/directories", marked_directories, writable=True),
            *(Read(f"bank/{{key}}/{w}", partial(line_lists, w), writable=True) for w in LISTS),
        ),
        writes=(
            Write("bank/new", account_add),
            Write("bank/types", type_add),
            Write("bank/folder", folder_take),
            Write("bank/advances", advances_offset),
            Write("bank/advances/check", advances_check),
            Write("bank/rates", rates_load, alone=True),
            Write("bank/rates/set", rates_set),
            Write("bank/file", file_load, max_body=MAX_FILES),
            Write("bank/file/check", file_check, max_body=MAX_FILES),
            Write("bank/{key}/line", line_post),
            Write("bank/{key}/split", line_split),
            Write("bank/{key}/change", line_change),
            Write("bank/{key}/marked", marked_change),
            Write("bank/{key}/recheck", waiting.recheck),
            Write("bank/{key}/iban", waiting.iban_answer),
            Write("bank/{key}/text", waiting.text_answer),
            Write("bank/{key}/removed", removed_change),
            Write("bank/{key}/undo", removal_undo),
            Write("bank/{key}/opening", opening_take),
            Write("bank/{key}/opening/remove", opening_remove),
            Write("bank/{key}/closing", closing_take),
            Write("bank/{key}/details", details_take),
            Write("bank/{key}/remove-loaded", loaded_remove),
            Write("bank/{key}/portal", portal_load, alone=True),
            Write("bank/{key}/portal/check", portal_check, alone=True),
            Write("bank/{key}/portal/reconciled", portal_reconciled, alone=True),
            Write("bank/{key}/portal/signin", portal_signin, alone=True),
            Write("bank/{key}/portal/tin", portal_tin),
        ),
        labels=labels,
        nav=True,
        bindings=Bindings(bindings.read, bindings.save),
    )
)
