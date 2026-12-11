"""Azerbaijani: a bank's statement file looked through by counterparty before it is loaded
(D293) — what a line may be said to be, what is asked of a counterparty."""

AZ: dict[str, str] = {
    "Оплата покупателя": "Müştərinin ödənişi",
    "Возврат от поставщика": "Təchizatçıdan qaytarma",
    "Возврат покупателю": "Müştəriyə qaytarma",
    "Этой фирме вы и платите: приход считаем оплатой покупателя. "
    "Если это возврат от поставщика — смените вид": (
        "Bu firmaya siz də ödəyirsiniz: mədaxil müştərinin ödənişi sayılır. "
        "Təchizatçı pulu qaytarıbsa, növü dəyişin"
    ),
    "Эта фирма и сама платит вам: расход считаем оплатой поставщику. "
    "Если это возврат покупателю — смените вид": (
        "Bu firma özü də sizə ödəyir: məxaric təchizatçıya ödəniş sayılır. "
        "Müştəriyə qaytarılıbsa, növü dəyişin"
    ),
    "Поставщик вернул деньги? Если это платит покупатель — смените вид": (
        "Təchizatçı pulu qaytarıb? Ödəyən müştəridirsə, növü dəyişin"
    ),
    "По контрагентам": "Kontragentlər üzrə",
}
