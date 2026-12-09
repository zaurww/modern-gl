# 2026-12-09 — Форма в браузере: новый элемент из ячейки

- Пользователь: шаблоны пока не важны (сервер шаблонов готов в ветке
  `claude/web-templates`, не слит); дальше — сделать веб-форму пригодной для работы:
  новый элемент из ячейки, потом действия с документом. 0.1.35 уже выпущен.
- `application/journal/new_value.add_typed_value` — добавить или взять уже введённого
  контрагента; Qt (`desktop/new_cell_value`) теперь через него. `POST …/value`, тесты
  `test_web_new_value.py` («ABSERON holdinq mmc» → «Abşeron Holdinq MMC», договор — своему).
- `Picker` (shared/ui): необязательный `create` — строка «+ Добавить…» в конце списка.
- В браузере (Chrome): 60 → «Yeni Tədarükçü MMC» Enter → «M-7» Enter — договор у нового
  контрагента; 52 → «Bank Respublika USD» Enter сразу, «U» — ушло в «Валюта».
