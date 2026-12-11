# Modern GL

Бухгалтерская программа (главная книга) в стиле 1С 7.7: проводки Дт/Кт с субконто, несколько компаний, параллельные книги (общая / МСФО / налог). Пользователь общается по-русски.

Начало сессии: прочитать `docs/CONCEPT.md` (рамка — меняется только решением пользователя), `docs/STATUS.md` (что есть, что дальше), `docs/ENGINEERING.md`; `docs/ARCHITECTURE.md` — когда работа касается устройства; `docs/DESIGN.md` — когда касается вида (страницы, отчёты). Решения — `docs/decisions/` (файл на решение); при расхождении решение важнее остальных документов. `docs/history/` — архив, читать при надобности.
Конец сессии: запись — свой файл `docs/history/sessions/ГГГГ-ММ-ДД-<ветка>.md`, сделанное убрать из `docs/STATUS.md`, обновить «Долг» в `docs/ENGINEERING.md`, проверки `docs/CODE_QUALITY.md` (разделы 4 и 5 — код и документы: `tests/test_docs_size.py`); раз в ~5 сессий и перед слиянием большой ветки — полный обзор кода и документов по чек-листам оттуда же.

## Параллельные сессии (D131)
- **Одна сессия** (`ListAgents` — других нет, в основной папке ничего чужого): работать прямо в основной папке, в `master`, коммит на каждую законченную правку. Появилась вторая — она уходит в рабочую папку.
- **Несколько:** своя ветка в постоянной рабочей папке `.claude/worktrees/work1`, `work2`… (не удалять). Свободна — без незакоммиченного, её ветка в `master`, без живой сессии; там `git switch -c claude/<имя> master`; свободной нет — `git worktree add .claude/worktrees/workN -b claude/<имя> master`. Без своего `.venv`/`uv run`: `D:/GL AZE/.venv/Scripts/python.exe`, `PYTHONPATH=src`. Основная папка тогда — только для слияния, чужое не трогать.
- **Номера — при слиянии:** решение в ветке — `docs/decisions/D-new-<slug>.md`, при слиянии — следующий номер `master` везде (`grep -rn "D-new"`, переименовать, индекс — `scripts/decisions_index.py`); миграция занята — переименовать, поправить `FROZEN`.
- **Свои файлы:** запись сессии — `docs/history/sessions/`, переводы — `i18n_az/<функция>.py`; общие документы — короткие правки в конце.
- **Тесты бережно (D-new):** в работе — тесты затронутого; в конце — раз прогон `-m "not slow"`, `-n 3`, `--basetemp D:/_temp/pt-<имя>`. Полный — тронуты миграции, `demo_year/`, перестроение — и перед выпуском.
- **Слияние:** `git merge master` → прогон → `git merge --ff-only` в `master`; `master` ушёл вперёд — повторить (тесты пришедшего).
- **После — сам убрать хвосты:** ветку, `D:/_temp/pt-*`; рабочую папку — `git switch --detach master`; чужой worktree — если ветка в `master` и сессии нет.

## Команды
- Тесты: `uv run pytest -q -n 3 -m "not slow"` (один файл — без `-n`)
- Линтер: `uv run ruff check . && uv run ruff format --check .`
- Типы: `uv run pyright` (0 ошибок)
- Программа: `uv run modern-gl` — компании это файлы `*.gl` в «Документы\Modern GL» (`--data <папка>` — другая папка, запоминается); `--demo` добавляет демо-компанию в пустую папку; `--demo-year` — компанию с целым 2026 годом во всех модулях (`demo_year/`), `--demo-years` — за 2025 и 2026
- Скриншоты для проверки дизайна: `uv run python scripts/screenshots.py <папка>`
- Размеры кода и документов: `uv run python tests/test_code_size.py`, `tests/test_docs_size.py`
- Замеры на большой базе: `uv run python scripts/benchmark.py <папка>` (`--check` — перед выпуском)
- CLI: `uv run modern-gl-cli chart|trial-balance|export|import <файл.gl>` — JSON (`docs/API.md`, D130)
- AI-помощник (MCP): `uv run modern-gl-mcp` (только чтение; `--allow-drafts` — AI готовит черновики) — подключение в `docs/ASSISTANT.md`

## Структура
- `src/modern_gl/domain` — деньги, даты, ошибки. Без SQL и Qt. Переводы — пакет `src/modern_gl/i18n_az/` (новое — свой файл).
- `src/modern_gl/application/ledger/` — все операции записи и правила учёта: `Ledger` собран из групп (`companies`, `currencies`, `subconto` + `tags`, `chart` + `account_types`, `templates`, `documents`, `validation`, `document_import`, `revaluation`, `opening`, `subconto_details`, `account_form`); общее модулей — `module.py`; счёт по умолчанию — `default_accounts.py` (по роли/типу, не по коду).
- `src/modern_gl/application/` (общее): `books` — книги и `docs_cte` (D7); `invoices/` — проводки по номеру e-qaimə, неоплаченные (`rules` — D120); `journal/` — журнал, импорт, история, закрытие периода; `modules/` — реестр модулей (D250), `rebuild` (D101), `attention` («Требует внимания»); `workspace/` — файлы компаний, `chart_csv`; `queries`, `catalog` — чтение форм; `default_accounts`, `common`; `updates` (D191); `quantities` (D199), `balance_fill` (D198).
- **Модули — пакет целиком, чтение и запись (D123):** `application/bank/` (счета, выписки, операции, авансы, ƏDV DH, файлы банков `files/`; запись — `*commands` → `BankModule`), `application/conversion/` (`calc` + `commands` → `ConversionModule`), `application/eqaime/` (импорт черновиков `parsing`/`planning`/`drafts`, `portal`, `commands` → `EqaimeModule`), `vat/` (ƏDV), `accountable/` (подотчёт), `quick_entry/`; ручки `ledger.bank`… — через реестр. Новый модуль — так же; `modules.register`, таблицы в `MODULE_TABLE`, пакет в `MODULE_CODE` и `PACKAGES`.
- `src/modern_gl/application/inventory/` — склад: `Inventory` собран так же из групп (`catalog`, `drafts`, `stock`, `receipts` — черновики покупки, `movements`, `sales` + `sale_accounts`, `landed_cost`, `accruals`, `posting`, `rebuild` — перепровести с даты); `model` — константы и dataclass-строки, `amounts` — чистая арифметика.
- `src/modern_gl/reporting/` — отчёты, агрегация в SQL (движения Дт/Кт — `books.legs_cte`): `reports/` (ОСВ `osv` + развороты `osv_expand` (D190), по субконто `subconto`, карточка и анализ `card`, субконто `subconto_analysis`, `subconto_card` — D125, D126; `reconciliation`), `report_common`, `plaintext` (hledger, D79), `handover` («Передача дел», D81), `inventory/` (склад; `declarations` — D85).
- `src/modern_gl/api` — API для разработчиков (D130, `docs/API.md`): `open_company` → `Company`, `cli`; меняется только с `API_VERSION` (`tests/test_api.py`). Файл обмена — `application/exchange/` (`lines` — строки по именам, общие с AI) + `reporting/exchange.py` (`docs/EXCHANGE.md`).
- `src/modern_gl/assistant` — MCP-сервер для AI (D83): `protocol`, `companies`, `server` (ответы — `reporting/answers.py`); `drafts` + `draft_tools` — черновики (D84, `--allow-drafts`); `edits` + `edit_tools` — правка проведённого (`--allow-edits`).
- `src/modern_gl/web` — браузер: разделы-пакеты в реестре `sections` + `frontend/src/features/` (D271).
- `src/modern_gl/infrastructure` — движок: `db.py`, `company_file.py` (файл компании движком), `backup.py`, `github_releases.py`; миграции (`migrations/NNNN_*.sql`), шаблоны плана `templates/`, CSV/Excel, порталы (`cbar`, `etaxes`).
- `src/modern_gl/portal_window` — окно входа на портал для веба (D273), без `desktop`; `desktop` не импортирует никто (`test_architecture.py`).
- `src/modern_gl/desktop` — интерфейс PySide6 (с 2026-12-10 новое — только веб, программу не трогать): `main_window/`, `document_page/`, `postings/`, `cell_editing` (ячейки как в 1С), `period_field` (D105, D129), `bank_page/` (D78), `bank_operation_page/`, `portal_login`, `inventory_page/` (D88), `reports_page/`, `list_table` (D133), `reports_hub/` (D114), `directories_page/`, `theme/` (цвета и шрифты), `icons` (Lucide), `resources/` (Inter, Lucide), `widgets.PageHeader`.

## Правила
- **Слои — только сверху вниз (D122):** `i18n` → `domain` → `infrastructure` → `application` → `reporting` → `desktop`/`assistant`/`api`/`web`; слой импортирует себя и слои ниже (`test_architecture.py`), новый пакет верхнего уровня — сначала в `LAYERS`. Языки: код — английский, документы и коммиты — русский, интерфейс — `tr()`.
- **Инженерные правила (D71, D72)** — перед каждой новой функцией пройти чек-лист `docs/ENGINEERING.md`: модульность и масштабируемость (ядро не знает о модулях, модуль — свой пакет и таблицы), архитектура данных (один источник правды, производное пересчитывается, импорт без дублей), структура базы (`company_id NOT NULL`, составные FK, индекс на каждую ссылку, `CHECK`, миграции неизменны), разработка (тест прежде исправления, транзакция на сценарий, CI зелёный). `tests/test_architecture.py` и `tests/test_database.py` должны быть зелёными; исключения в них не добавлять без записи в «Долг». В ответе пользователю о новой функции — одной строкой, затронула ли она эти правила.
- Деньги — только `int` в копейках; никаких `float`.
- Проведённое не исправляется без следа: в закрытом периоде — только `Ledger.reverse` (красное сторно, D5); в открытом — правка на месте (`Ledger.repost`, D32), отмена проведения или удаление (D19), и полная копия прежнего — в журнал действий (`audit_events`). Документ, сделанный модулем (склад, банк, конвертация) или взятый им (расход партии), правится только там — через представление `document_owners`.
- Каждый запрос фильтрует по `company_id`; новые таблицы — с составными FK `(company_id, id)`.
- Схема меняется только новой миграцией; старые миграции не редактировать.
- **База за одним модулем (D77):** `sqlite3` импортирует только `infrastructure`; типы `Connection`/`Row`/ошибки — из `infrastructure.db`; SQL — не ухудшать переносимость (`string_agg`, не `GROUP_CONCAT`; без `PRAGMA`, `rowid`, `INSERT OR`) — следит `test_architecture.py`.
- **Только склад (D90):** `session.stock_only` — страницы книг, корр. счета и ссылки на проводки не показываются; проводки создаются как обычно. Новая страница книг — в `SECTIONS`, но не в `STOCK_SECTIONS` (`main_window/sidebar.py`).
- **Окно не открывает транзакцию (D93):** сценарий — один метод `Ledger`/`Inventory`; правила учёта — в `application`, не в виджете (`test_architecture.py`). Тяжёлое чтение страницы — через `Session.read` (большой — в фоне, `desktop/background.py`); `fetch(conn)` читает только SQL, `present(data)` заполняет страницу.
- **Только просмотр (D80):** компания может быть открыта снимком без права записи (`session.read_only`). Новая кнопка, которая что-то меняет, — через `hide_when_viewing(session.read_only, …)`; форма документа учитывает `session.read_only`; страница при открытии ничего не пишет — следит `tests/test_read_only_ui.py`.
- Любое изменение логики учёта — с тестом, в котором ожидаемые цифры посчитаны вручную.
- Сообщения об ошибках для пользователя — по-русски.
- **Размер кода** (D70, `docs/CODE_QUALITY.md`): модуль — одна задача; большая страница — форма (`form.py`) + группы-классы по задачам, общие вызовы — «крючки» в форме; пределы — модуль 600 строк, класс 500, функция 80, их проверяет `tests/test_code_size.py`. Список долга `OVER_LIMIT` пуст и не пополняется — сначала разделить. Крупный модуль превращается в пакет с тем же именем; перенос кода — отдельным коммитом, без изменения логики.
- **Дизайн — главный приоритет; вид един во всех модулях (D275):** окна, цвета, элементы, таблицы, размеры цифр — одинаковы в каждом модуле, программе и вебе: только тема (`desktop/theme/`) и общие элементы, своего у модуля нет; **после каждого изменения вида — пройти все вкладки** и сверить: ширина, шапка, кнопки, размеры. Подробно — `docs/DESIGN.md`. D86: шапка одна — поиск, **одна** синяя кнопка (`PageHeader.primary`), остальное в «⋯» (`PageHeader.more`); **курсива нет**; сделанное тише (`P.muted`), ждущее — громче; заголовки — цветом текста; иконки — только Lucide (`desktop/icons.py`).
- UI: `src/modern_gl/desktop` (PySide6). Никакого SQL в виджетах — только `application/queries.py`, `application/catalog.py`, `reporting`.
- В тестах UI модальные диалоги подменяются (`no_modal_dialogs`).
- **Языки**: интерфейс азербайджанский (по умолчанию) и русский. Текст для пользователя — `tr("русский текст {x}", x=...)`, текст в документ (проводку) — `trd()` (язык документов компании, D152); перевод — в свой файл `i18n_az/<функция>.py` (`tests/test_i18n.py`). Шаблон плана — `templates/chart_1c77_{az,ru}.csv`, структура одна.
- Поиск по справочникам — через `i18n.fold` (İ/ı/ş/ç/ə… = i/s/c/e…).
- В тестах текст вводить `type_text()` (`QTest.keyClicks` под Windows падает на не-латинице).
