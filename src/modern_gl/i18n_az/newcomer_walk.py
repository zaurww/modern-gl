"""The newcomer's walk through the bank and the ƏDV deposit (2026-12-10, D284): a difference
said in words, an empty place that says what to do, the rare named in «⋯»."""

AZ = {
    "в банке на {amount} больше, чем в программе": "bankda proqramdakından {amount} çoxdur",
    "в банке на {amount} меньше, чем в программе": "bankda proqramdakından {amount} azdır",
    "на портале на {amount} ₼ больше, чем в программе": (
        "portalda proqramdakından {amount} ₼ çoxdur"
    ),
    "на портале на {amount} ₼ меньше, чем в программе": (
        "portalda proqramdakından {amount} ₼ azdır"
    ),
    " · черновиков {n}": " · qaralama {n}",
    "не сходится с банком: {n}": "bankla uyğun gəlmir: {n}",
    "счёт не выбран": "hesab seçilməyib",
    "остаток банка не введён — выписок: {n}": "bankın qalığı yazılmayıb — çıxarış: {n}",
    "Добавить строку вручную": "Əl ilə sətir əlavə et",
    "Аванс — провести": "Avans — keçir",
    "Остаток по банку на конец": "Bank üzrə son qalıq",
    "Проверено — снять полосу": "Yoxlanılıb — zolağı götür",
    "С полосой слева — проведено загрузкой и ещё не проверено: {n}.": (
        "Solda zolaqla — yükləmə keçirib, hələ yoxlanılmayıb: {n}."
    ),
    "Проверили — отметьте строки галочкой и выберите «Проверено».": (
        "Yoxladınızsa — sətirləri işarələyin və «Yoxlanılıb» seçin."
    ),
    "Выбрать e-qaimə": "E-qaimə seç",
    "Что оплачено этой строкой": "Bu sətirlə nə ödənilib",
    "Части сохранены, строка осталась черновиком: {why}": (
        "Hissələr saxlanıldı, sətir qaralama qaldı: {why}"
    ),
    "Операция кассы": "Kassa əməliyyatı",
    "Не проводить — создать черновики": "Keçirmə — qaralama yarat",
    "— выберите вид —": "— növü seçin —",
    "Выбрать счёт…": "Hesab seç…",
    "выписок ещё нет": "hələ çıxarış yoxdur",
    "Выписок за этот период нет. Скачайте выписку в интернет-банке (Excel) и нажмите "
    "«Загрузить выписку…».": (
        "Bu dövr üçün çıxarış yoxdur. Çıxarışı internet-bankdan (Excel) yükləyin və "
        "«Çıxarış yüklə…» düyməsini basın."
    ),
    "Операций за этот период нет. «Загрузить с портала» прочитает депозитный счёт "
    "ƏDV на портале e-taxes.": (
        "Bu dövr üçün əməliyyat yoxdur. «Portaldan yüklə» e-taxes portalındakı ƏDV depozit "
        "hesabını oxuyacaq."
    ),
    "Операций кассы за этот период нет. «Операция кассы» — записать приход или расход.": (
        "Bu dövr üçün kassa əməliyyatı yoxdur. «Kassa əməliyyatı» — mədaxil və ya məxaric "
        "yazmaq üçün."
    ),
    "Исправить строку №{n}": "№{n} sətrini düzəlt",
    "Сумму сказал банк — она не меняется": "Məbləği bank deyib — dəyişmir",
    "Строка разделена на части — сумму меняйте в «Разделить»": (
        "Sətir hissələrə bölünüb — məbləği «Böl»də dəyişin"
    ),
    "По банку {bank} — сумма строки банка не меняется": (
        "Bank üzrə {bank} — bank sətrinin məbləği dəyişmir"
    ),
    "Строка №{n} перенесена на {day}": "№{n} sətri {day} tarixinə keçirildi",
    "Счёт закрыт": "Hesab bağlanıb",
    "Закрытый счёт остаётся в списке — в конце своей группы": (
        "Bağlanmış hesab siyahıda qalır — öz qrupunun sonunda"
    ),
    "Впишите название счёта": "Hesabın adını yazın",
    "у кассы нет реквизитов банка": "kassanın bank rekvizitləri yoxdur",
    "Комиссии банка из выписки и комиссия конвертации идут сюда": (
        "Çıxarışdakı bank komissiyaları və konvertasiya komissiyası bura yazılır"
    ),
    "Оплата поставщику больше долга — аванс": "Təchizatçıya borcdan artıq ödəniş — avans",
    "Оплата покупателя больше долга — аванс": "Alıcının borcdan artıq ödənişi — avans",
    "Строка, о которой неизвестно, что это, — потом её переносят на свой счёт": (
        "Nə olduğu bilinməyən sətir — sonra öz hesabına keçirilir"
    ),
    "Свои виды операций": "Öz əməliyyat növləri",
    "Комиссии, загруженные раньше, стоят на другом счёте: {n}.": (
        "Əvvəl yüklənmiş komissiyalar başqa hesabdadır: {n}."
    ),
    "Перенести на счёт комиссии": "Komissiya hesabına keçir",
    "Сверка с порталом": "Portalla üzləşdirmə",
    "Период отмечен сверенным": "Dövr üzləşdirilmiş kimi qeyd olunub",
    "Что отличается": "Nə fərqlənir",
    "Период не совпадает с порталом — сначала разберите расхождения": (
        "Dövr portalla üst-üstə düşmür — əvvəlcə fərqləri aydınlaşdırın"
    ),
    "Курсы валют…": "Valyuta məzənnələri…",
    "Курсы валют": "Valyuta məzənnələri",
    "За этот период нет курса ЦБА — дней: {n}": "Bu dövr üçün AMB məzənnəsi yoxdur — gün: {n}",
    "Операции в валюте без курса своего дня — дней: {n}": (
        "Öz gününün məzənnəsi olmayan valyuta əməliyyatları — gün: {n}"
    ),
    "У компании нет валют, кроме маната": "Şirkətin manatdan başqa valyutası yoxdur",
    "курса нет": "məzənnə yoxdur",
    "Курс вручную": "Məzənnə əl ilə",
    "ЦБА не дал курсов за эти дни": "AMB bu günlər üçün məzənnə vermədi",
    "Выберите валюту": "Valyutanı seçin",
    "Впишите курс": "Məzənnəni yazın",
    "Курс на {date} записан": "{date} tarixinə məzənnə yazıldı",
}
