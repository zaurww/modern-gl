# 2026-12-09 — вход на портал для веба (claude/web-portal-login)

- Пользователь: расширение — не путь (будут покупки, продажи; у работника его может не
  быть). Вход делает сервер окном самой программы: `desktop/portal_signin`
  (`modern-gl --portal-login`), `web/shared/portal.py` (вход по VÖEN в памяти, одно окно).
- Страница ƏDV DH (D272) больше не говорит с расширением: `portalToken.ts` и пометка
  `application-name` убраны. Ветка `modern-gl-token` в `D:\etaxes-ext` не нужна; папка
  расширения возвращена на `main`.
- Тесты: `tests/test_web_vat_deposit.py` (окно подменяется), `tests/test_portal_signin.py`.
- Вживую окно из веба не открывали: нужен вход ASAN İmza пользователя.
