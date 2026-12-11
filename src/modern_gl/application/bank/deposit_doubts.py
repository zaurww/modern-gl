"""The questions of the ƏDV deposit's review, in its words (D290, D291): what
`import_review` asks of a counterparty, said for the deposit's money."""

from __future__ import annotations

from modern_gl.application.bank.import_review import Doubts
from modern_gl.application.bank.operations import CUSTOMER, IN, OUT, SUPPLIER, TAX
from modern_gl.i18n import N_

# a firm that both pays the company and is paid by it: each way is taken as a payment —
# from a customer, to a supplier (D291); the one asked is the way that may be a refund
BOTH_ROLES = {
    IN: N_(
        "Этой фирме вы и платите: приход считаем оплатой покупателя. "
        "Если это возврат ƏDV от поставщика — смените вид"
    ),
    OUT: N_(
        "Эта фирма и сама платит вам: расход считаем оплатой поставщику. "
        "Если это возврат ƏDV покупателю — смените вид"
    ),
}

# money going against its kind: a refund, or the kind is wrong
UNUSUAL = {
    (SUPPLIER, IN): N_("Поставщик вернул ƏDV? Если это платит покупатель — смените вид"),
    (CUSTOMER, OUT): N_("Возврат покупателю? Если это оплата поставщику — смените вид"),
    (TAX, IN): N_("Возврат из бюджета? Бывает редко — проверьте"),
}
DEPOSIT_DOUBTS = Doubts(BOTH_ROLES, UNUSUAL)
