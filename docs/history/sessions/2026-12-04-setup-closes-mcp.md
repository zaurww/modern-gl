# 2026-12-04 — установщик сам останавливает сервер AI-помощника

Ветка `claude/setup-closes-mcp`.

## Что было
Обновление до 0.1.24 остановилось на «Setup was unable to automatically close all
applications». В папке установки работали два `modern-gl-mcp.exe --allow-edits` (их запустили
Claude Desktop и Claude Code): у процесса нет окна, Restart Manager за `CloseApplications`
закрыть его не может.

## Что сделано
- `packaging/modern-gl.iss`: `[Code] PrepareToInstall` — до поиска занятых файлов снимает
  `modern-gl-mcp.exe` из `{app}` (по пути, чтобы не задеть запуск из исходников).
- `tests/test_release.py::test_the_installer_stops_the_assistant_server_itself`.
- D191 дополнено.

## Не проверено
Inno Setup на этом компьютере нет — скрипт не компилировался локально; первая сборка в CI
(пробная версия) покажет. Фильтр PowerShell по пути проверен на живых процессах.
Действует начиная с установщика следующей версии: 0.1.24 ставится старым установщиком.
