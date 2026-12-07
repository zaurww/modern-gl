"""Azerbaijani: what the bank says is a fact — a line of the bank keeps its amount, and a
line deleted stays in the statement to be restored."""

AZ: dict[str, str] = {
    "по банку {bank}, в операции {books} — сумма строки банка не меняется: разнесите по "
    "строкам всю сумму банка (разница {diff})": (
        "bankda {bank}, əməliyyatda {books} — bank sətrinin məbləği dəyişmir: bankın bütün "
        "məbləğini sətirlər üzrə bölün (fərq {diff})"
    ),
    "по банку это приход — направление строки банка не меняется": (
        "bank üzrə bu mədaxildir — bank sətrinin istiqaməti dəyişmir"
    ),
    "по банку это расход — направление строки банка не меняется": (
        "bank üzrə bu məxaricdir — bank sətrinin istiqaməti dəyişmir"
    ),
    "по банку {bank}, в книгах {books} — исправьте операцию №{n}": (
        "bankda {bank}, uçotda {books} — əməliyyat №{n} düzəldilməlidir"
    ),
    "удалена как дубль": "təkrar kimi silinib",
    "строка №{n} не восстановлена: {why}": "sətir №{n} bərpa olunmadı: {why}",
    "удалённая строка банка не найдена": "silinmiş bank sətri tapılmadı",
    "восстановлена черновиком: {why}": "qaralama kimi bərpa olundu: {why}",
    "Удалённые строки банка": "Silinmiş bank sətirləri",
    "{place}, операция №{n} от {day}: по банку {bank}, в книгах {books}": (
        "{place}, əməliyyat №{n}, {day}: bankda {bank}, uçotda {books}"
    ),
    "{place}, {day}: строка банка на {amount} удалена — восстановите её в выписке или "
    "отметьте дублем": (
        "{place}, {day}: {amount} məbləğində bank sətri silinib — çıxarışda bərpa edin və ya "
        "təkrar kimi qeyd edin"
    ),
    "по банку {amount}": "bankda {amount}",
    "Удалить отмеченные  Del": "Seçilənləri sil  Del",
    ", сумма не как в банке: {n} (красные строки)": (
        ", məbləği bankdakı kimi deyil: {n} (qırmızı sətirlər)"
    ),
    "уже есть: {why}": "artıq var: {why}",
    "удалено строк банка: {n}": "silinmiş bank sətirləri: {n}",
    "удалена — правый щелчок: восстановить": "silinib — sağ klik: bərpa et",
    "Удалена · дубль": "Silinib · təkrar",
    "Строка удалена: правый щелчок — «Восстановить»": "Sətir silinib: sağ klik — «Bərpa et»",
    "Удалено строк банка: {n} на {amount} — восстановите их (правый щелчок по строке) или "
    "отметьте дублем.": (
        "Silinmiş bank sətirləri: {n}, məbləğ {amount} — bərpa edin (sətirdə sağ klik) və ya "
        "təkrar kimi qeyd edin."
    ),
    "Возвращено операций: {n}": "Qaytarılan əməliyyatlar: {n}",
    "Не дубль: вернуть в недостающие": "Təkrar deyil: çatışmayanlara qaytar",
    "Это дубль — не нужна": "Bu təkrardır — lazım deyil",
    "Восстановлено операций: {n}": "Bərpa olunan əməliyyatlar: {n}",
    "строк банка {n} — остались в выписке": "bank sətirləri {n} — çıxarışda qaldı",
    "других документов {n} — не тронуты": "başqa sənədlər {n} — toxunulmayıb",
    "Восстановить": "Bərpa et",
}
