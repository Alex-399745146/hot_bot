# hot_bot

Чат-бот ВКонтакте «Горячий разгон» + Django-админка.

## Стек

- Python 3.13
- Django 5.2 LTS
- SQLite (позже PostgreSQL)
- vk_api (LongPoll, синхронный)

## Установка

**Git Bash** (как у тебя в VS Code):

```bash
cd /c/Python/Projects/hot_bot
py -3.13 -m venv .venv
.venv/Scripts/python.exe -m pip install -r requirements.txt
cp .env.example .env
```

**PowerShell / cmd:**

```bat
cd C:\Python\Projects\hot_bot
py -3.13 -m venv .venv
.venv\Scripts\python.exe -m pip install -r requirements.txt
copy .env.example .env
```

В `.env` заполнить `VK_GROUP_TOKEN` и `VK_GROUP_ID`.

## Запуск

Два отдельных терминала.

**Git Bash:**

```bash
# админка
.venv/Scripts/python.exe manage.py runserver

# бот
.venv/Scripts/python.exe manage.py run_bot
```

**PowerShell / cmd:**

```bat
.venv\Scripts\python.exe manage.py runserver
.venv\Scripts\python.exe manage.py run_bot
```

> В Git Bash пути только с прямыми слэшами `/`. Обратный слэш `\` там
> считается экранированием, поэтому `.venv\Scripts\python.exe` не работает.

### Проверка, что бот жив

1. В сообществе включены сообщения и LongPoll, токен выдан с правами на сообщения.
2. Запустить `run_bot` — в консоли «Бот запущен».
3. Написать сообществу от своего аккаунта: `/start` — приветствие, далее согласие и меню.
4. Остановка — `Ctrl+C` в терминале бота.

Бот не видит сообщения от других ботов и сообществ.

## Команды

**Git Bash:**

```bash
.venv/Scripts/python.exe manage.py ensure_periods    # создать периоды
.venv/Scripts/python.exe manage.py close_days        # закрыть прошедшие дни
.venv/Scripts/python.exe manage.py createsuperuser   # админ Django
```

**PowerShell / cmd:** те же команды, но `.venv\Scripts\python.exe`.

`close_days` также вызывается при старте бота и дальше не чаще раза в час — пока бот работает, дни закрываются сами.

## Структура

```
config/     настройки проекта
bot/        всё, что связано с ботом
  constants.py   лимиты, статусы, пороги
  texts.py       тексты сообщений
  models.py      модели БД
  states.py      состояния диалога
  services/      бизнес-логика (периоды, закрытие дней, скоринг)
  flows/         сценарии диалога
docs/       решения по ТЗ и план
media/      скачанные фото отчётов
logs/       логи
```

## Если что-то не работает

- **Бот молчит.** Токен с правами на сообщения, сообщения сообщества и LongPoll включены; в админке участник не в бане. Смотреть `logs/hot_bot.log`.
- **Фото в админке дают 404.** Нужен `DEBUG=1` и `runserver`. На сервере папку `media/` раздаёт nginx.
- **«Unknown level» в логах.** В `.env` комментарий дописан в строку со значением — вынести на отдельную строку.
- **Кракозябры в консоли.** `chcp 65001`.
- **Кнопки не меняются.** Нажать `/start`: клавиатура обновляется только вместе с сообщением бота.
- **Кнопки целей и паузы видны после 4-го.** В `.env` стоит `FULL_MENU=1` — поставить `0`.

## Документация

- `docs/plan.md` — пошаговый план разработки и текущий прогресс.
- `docs/decisions.md` — зафиксированные решения по ТЗ (приоритет над ТЗ).
- `docs/checklist.md` — чек-лист ручного прогона перед выкладкой.

## Медиа

Фото отчётов лежат в `media/`. В разработке (`DEBUG=1`) их отдаёт сам Django по `/media/...`, поэтому в админке видны превью и ссылка «открыть». Видео не скачивается — в админке на него ссылка «в VK».

На сервере `media/` должен раздавать веб-сервер (nginx и т.п.): Django в боевом режиме файлы не отдаёт.

## Отладка

`FULL_MENU=1` в `.env` — меню в отладочном режиме: все кнопки видны вне окна целей, «Изменить цели» и «Пауза» работают. Бот пишет предупреждение в лог при старте.

Включать только локально: в этом режиме бот принимает цели и вне окна 29–04.

## Мелочи Windows

Если в консоли кракозябры вместо русского — `chcp 65001` в этом терминале.
