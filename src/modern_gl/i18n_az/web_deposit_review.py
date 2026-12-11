"""The portal's operations looked through by counterparty, the result of the load, the
opening balance taken back (D290)."""

AZ = {
    "Поставщик вернул ƏDV? Если это платит покупатель — смените вид": (
        "Təchizatçı ƏDV-ni qaytarıb? Ödəyən müştəridirsə, növü dəyişin"
    ),
    "Возврат покупателю? Если это оплата поставщику — смените вид": (
        "Müştəriyə qaytarılıb? Təchizatçıya ödənişdirsə, növü dəyişin"
    ),
    "Этой фирме вы и платите: приход считаем оплатой покупателя. "
    "Если это возврат ƏDV от поставщика — смените вид": (
        "Bu firmaya siz də ödəyirsiniz: mədaxil müştərinin ödənişi sayılır. "
        "Təchizatçı ƏDV-ni qaytarıbsa, növü dəyişin"
    ),
    "Эта фирма и сама платит вам: расход считаем оплатой поставщику. "
    "Если это возврат ƏDV покупателю — смените вид": (
        "Bu firma özü də sizə ödəyir: məxaric təchizatçıya ödəniş sayılır. "
        "Müştəriyə ƏDV qaytarılıbsa, növü dəyişin"
    ),
    "Возврат из бюджета? Бывает редко — проверьте": (
        "Büdcədən qaytarılıb? Nadir hallarda olur — yoxlayın"
    ),
    "У операций разные виды — выберите один или раскройте и проверьте": (
        "Əməliyyatların növləri fərqlidir — birini seçin və ya açıb yoxlayın"
    ),
    "Новый контрагент — проверьте вид": "Yeni kontragent — növü yoxlayın",
    "Станет черновиком: {why}": "Qaralama olacaq: {why}",
    "Начальный остаток не введён — поэтому программа не сходится с порталом. На начало {date} "
    "на портале было {amount}.": (
        "Başlanğıc qalıq daxil edilməyib — ona görə proqram portalla uyğun gəlmir. {date} "
        "tarixinin əvvəlinə portalda {amount} var idi."
    ),
    "С портала: проведено {posted}": "Portaldan: keçirildi {posted}",
    "начальный остаток": "başlanğıc qalıq",
    "Остаток по порталу на конец": "Portal üzrə son qalıq",
    "без ответа операция не проводится — ждёт черновиком": (
        "cavabsız qalan əməliyyat keçirilmir — qaralama kimi gözləyir"
    ),
    "Не проведено операций: {n} — ответьте на них в выписке: пока они черновики, "
    "остаток с порталом не сойдётся.": (
        "Keçirilməmiş əməliyyat: {n} — çıxarışda onlara cavab verin: qaralama qaldıqca "
        "qalıq portalla uyğun gəlməyəcək."
    ),
    "остаток портала не загружен": "portalın qalığı yüklənməyib",
    "та же разница": "həmin fərq",
    "Все: {n}": "Hamısı: {n}",
    "Проверьте: {n}": "Yoxlayın: {n}",
    "Без e-qaimə: {n}": "e-qaiməsiz: {n}",
    "Проверьте": "Yoxlayın",
    "Остальные контрагенты": "Qalan kontragentlər",
    "Операций": "Əməliyyat",
    "без e-qaimə: {n}": "e-qaiməsiz: {n}",
    "без e-qaimə": "e-qaiməsiz",
    "Всё верно": "Düzdür",
    "Не загружать": "Yükləmə",
    "Вернуть": "Geri qaytar",
    "не загружаем": "yüklənmir",
    "не загружаем: {n}": "yüklənmir: {n}",
    "Вид для отмеченных…": "Qeyd edilənlərin növü…",
    "Счёт для отмеченных…": "Qeyd edilənlərin hesabı…",
    "Отмечено контрагентов: {n}. Применится ко всем их операциям.": (
        "Qeyd edilmiş kontragentlər: {n}. Onların bütün əməliyyatlarına tətbiq olunacaq."
    ),
    "Показать все операции: {n}": "Bütün əməliyyatları göstər: {n}",
    "Скрыть операции": "Əməliyyatları gizlət",
    "Начальный остаток введён.": "Başlanğıc qalıq daxil edildi.",
    "Убрать остаток": "Qalığı geri götür",
    "Начальный остаток {amount} остался.": "Başlanğıc qalıq {amount} qaldı.",
    "Удалить и его": "Onu da sil",
    "Начальный остаток удалён.": "Başlanğıc qalıq silindi.",
    "На начало {date} на портале было {amount} ₼ — начальный остаток. Программа предложит "
    "ввести его сразу после проведения.": (
        "{date} tarixinin əvvəlinə portalda {amount} ₼ olub — bu, başlanğıc qalıqdır. "
        "Keçirildikdən sonra proqram onu daxil etməyi təklif edəcək."
    ),
    "Операций {n}  ·  приход {came} ₼  ·  расход {went} ₼": (
        "Əməliyyat: {n}  ·  mədaxil {came} ₼  ·  məxaric {went} ₼"
    ),
    "введены вручную, будут связаны: {n}": "əl ilə daxil edilib, bağlanacaq: {n}",
    "уже есть в программе: {n}": "proqramda artıq var: {n}",
}
