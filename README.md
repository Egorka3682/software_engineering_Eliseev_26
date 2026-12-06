# Media Tracker (Веб-версия для запуска на Railway)

Веб-приложение «Персональный менеджер медиаколлекции (Media Tracker)», адаптированное для развёртывания на облачной платформе **Railway** (или локального запуска в браузере).

## Архитектура
Сохранена многослойная архитектура **Model-Repository-Service-View**:
- `MediaItem` (`Model`) — модель медиазаписи (ID, Название, Создатель, Тип, Статус, Оценка 1–10).
- `MediaRepository` (`Repository`) — потокобезопасное хранилище на базе SQLite (`media_tracker.db`).
- `MediaService` (`Service`) — бизнес-логика: валидация, детектор дубликатов без учёта регистра, живой поиск/фильтрация, экспорт в CSV (`utf-8-sig`).
- `Flask + templates/index.html` (`View`) — веб-интерфейс, работающий по публичной ссылке в браузере.

## Локальный запуск
```bash
pip install -r requirements.txt
python app.py
```
Откройте в браузере: `http://127.0.0.1:5000`

## Запуск модульных тестов
```bash
python -m unittest test_app.py
```

## Развёртывание на Railway (получение публичной ссылки)
1. Создайте новый репозиторий на GitHub и загрузите в его корень все файлы из этого архива (`app.py`, `templates/index.html`, `requirements.txt`, `Procfile`, `railway.json`, `test_app.py`).
2. Войдите на [railway.app](https://railway.app) через GitHub.
3. Нажмите **New Project → Deploy from GitHub repo** и выберите ваш репозиторий.
4. Дождитесь завершения сборки (1–2 минуты).
5. Перейдите во вкладку **Settings → Networking → Public Networking** и нажмите **Generate Domain**.
6. Откройте сгенерированную ссылку вида `https://ваш-проект.up.railway.app` в браузере.

### Сохранение базы данных при обновлениях (опционально)
Чтобы записи в SQLite сохранялись при повторном деплое:
1. В проекте Railway нажмите **+ New → Volume** и примонтируйте его по пути `/data`.
2. Во вкладке **Variables** добавьте переменную `DB_PATH` со значением `/data/media_tracker.db`.
