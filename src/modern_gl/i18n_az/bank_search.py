"""The search of the bank's lines and the changes to the marked ones (D-new-bank-search)."""

from __future__ import annotations

AZ = {
    "Имя, VÖEN, назначение или сумма": "Ad, VÖEN, təyinat və ya məbləğ",
    "Найдено: {n} · приход {money_in} · расход {money_out}": (
        "Tapıldı: {n} · mədaxil {money_in} · məxaric {money_out}"
    ),
    "Отметить галочкой все найденные строки": "Tapılan bütün sətirləri işarələ",
    "Отметить найденные: {n}": "Tapılanları işarələ: {n}",
    "Сменить контрагента у отмеченных…": "Seçilənlərin kontragentini dəyiş…",
    "Сменить вид операции у отмеченных…": "Seçilənlərin əməliyyat növünü dəyiş…",
    "Статья, договор у отмеченных…": "Seçilənlərin maddəsi, müqaviləsi…",
    "Статья, договор у отмеченных": "Seçilənlərin maddəsi, müqaviləsi",
    "Сменить контрагента": "Kontragenti dəyiş",
    "Сменить вид операции": "Əməliyyat növünü dəyiş",
    "Вид операции": "Əməliyyat növü",
    "Строки уйдут на счёт вида (60, 62, 70…), «Прочее» оставит их как есть.": (
        "Sətirlər növün hesabına keçəcək (60, 62, 70…), «Digər» onları olduğu kimi saxlayacaq."
    ),
    "Строкам, у счёта которых нет справочника, — нет.": (
        "Hesabında bu soraqça olmayan sətirlərə — yox."
    ),
    "У счетов отмеченных строк нет справочников": "Seçilən sətirlərin hesablarında soraqça yoxdur",
    "Начните вводить…": "Yazmağa başlayın…",
    "Ничего не изменено: {e}": "Heç nə dəyişmədi: {e}",
    "Изменено операций: {n}": "Dəyişdirilən əməliyyat: {n}",
    "№{n}: у операции вида «{kind}» нет контрагента": (
        "№{n}: «{kind}» növlü əməliyyatın kontragenti olmur"
    ),
    "перевод между своими счетами — по одной операции: у каждой свой счёт": (
        "öz hesablar arasında köçürmə — bir-bir: hər birinin öz hesabı var"
    ),
    "№{n}: «{name}» — другого контрагента": "№{n}: «{name}» — başqa kontragentindir",
    "в настройках банка не указан счёт комиссии": (
        "bank parametrlərində komissiya hesabı göstərilməyib"
    ),
    "налоговых счетов несколько — счёт выберите: «Сменить счёт у отмеченных»": (
        "vergi hesabları bir neçədir — hesabı seçin: «Seçilənlərin hesabını dəyiş»"
    ),
    "на плане счетов нет счёта для вида «{kind}»": (
        "hesablar planında «{kind}» növü üçün hesab yoxdur"
    ),
    "№{n}: с депозитного счёта ƏDV платится только ƏDV": (
        "№{n}: ƏDV depozit hesabından yalnız ƏDV ödənilir"
    ),
    "№{n}: в кассе нет комиссии банка": "№{n}: kassada bank komissiyası yoxdur",
}
