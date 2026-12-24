Задачи добавляются командой `py main.py add "описание"`.
Очередь и история задач хранятся в локальной SQLite базе внутри `data/` (не коммитится).

Журнал экспериментов:
- `py main.py experiment add "гипотеза" --plan "план проверки"`
- `py main.py experiment list`
- `py main.py experiment update ID --status running --result "результат" --lesson "вывод"`

Почасовой запуск можно включить вручную скриптом `scripts/install_hourly_task.ps1`; установка не выполняется автоматически.
