# hot_bot

Чат-бот ВКонтакте «Горячий разгон» + Django-админка.

## Стек

- Python 3.13
- Django 5.2 LTS
- SQLite (позже PostgreSQL)
- vk_api (LongPoll, синхронный)

## Установка

```bash
cd C:\Python\Projects\hot_bot
py -3.13 -m venv .venv
.venv\Scripts\activate
pip install -r requirements.txt
copy .env.example .env
```

В `.env` заполнить `VK_GROUP_TOKEN` и `VK_GROUP_ID`.

## Запуск

```bash
# админка
.venv\Scripts\python.exe manage.py runserver

# бот (отдельный терминал)
.venv\Scripts\python.exe manage.py run_bot
```

## Структура

```
config/     настройки проекта
bot/        всё, что связано с ботом
  constants.py   лимиты и пороги
  texts.py       тексты сообщений
  models.py      модели БД
  services/      бизнес-логика (периоды, скоринг, закрытие дня)
  flows/         сценарии диалога
docs/       решения по ТЗ
media/      скачанные фото отчётов
logs/       логи
```

## Документация

- `docs/plan.md` — пошаговый план разработки и текущий прогресс.
- `docs/decisions.md` — зафиксированные решения по ТЗ (приоритет над ТЗ).

## Мелочи Windows

Если в консоли кракозябры вместо русского — выполнить `chcp 65001` в этом терминале.
