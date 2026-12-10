"""«Удалить загруженное за период»: a statement loaded wrong deleted at once, to load again."""

from __future__ import annotations

AZ = {
    "Удалить загруженное за период…": "Dövr üzrə yüklənəni sil…",
    "Удалить строки, загруженные из банка и с портала, за {period}? Введённые вручную "
    "останутся. Удалённые видны в выписке красным, пока их не загрузят снова.": (
        "{period} üzrə bankdan və portaldan yüklənmiş sətirlər silinsin? Əllə daxil "
        "edilənlər qalacaq. Silinənlər yenidən yüklənənədək çıxarışda qırmızı görünür."
    ),
    "Удалено строк: {n}. Теперь загрузите выписку снова.": (
        "Silinən sətirlər: {n}. İndi çıxarışı yenidən yükləyin."
    ),
    "За этот период загруженных строк нет.": "Bu dövr üzrə yüklənmiş sətir yoxdur.",
}
