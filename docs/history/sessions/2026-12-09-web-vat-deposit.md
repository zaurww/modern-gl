# 2026-12-09 — ƏDV DH в браузере (claude/web-vat-deposit)

- Токен портала (VÖEN, срок, имя) — из `desktop/portal_login` в `infrastructure/etaxes`;
  слова окна ƏDV DH — в `application/bank/deposit_words` (перенос без изменений).
- Веб: страница «ƏDV depozit с портала» (D-new-web-vat-deposit), `web/bank/portal.py`,
  `BankPortal.tsx`, `portalToken.ts`; общая таблица строк импорта `rows.py`/`ImportRows.tsx`.
- Расширение E-Taxes Reporter (`D:\etaxes-ext`, ветка `modern-gl-token`, коммит ab207a8):
  `modern-gl.js` + обработчик в `background.js`, content script в манифесте.
- Тесты: `tests/test_web_vat_deposit.py` (ожидаемое — из `tests/helpers/vat_deposit.py`).
- Не проверено вживую: настоящий портал и расширение (нужны вход ASAN İmza и
  перезагрузка расширения пользователем).
