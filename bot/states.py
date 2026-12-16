"""Состояния диалога бота (FSM).

Важно не путать три разные вещи:

- ``DialogState``          — где сейчас находится пользователь в сценарии (этот файл);
- ``DayMark.Status``       — статус дня: выполнен / chill / больничный / опоздание;
- ``ParticipantPeriod.Status`` — участвует / на паузе / выбыл.

Здесь только шаг сценария: чего бот ждёт от пользователя.
"""

from django.db import models


class DialogState(models.TextChoices):
    IDLE = "", "Меню"
    CONSENT = "consent", "Согласие на участие"
    GOAL_HABIT = "goal_habit", "Ввод цели: привычка"
    GOAL_QUIT = "goal_quit", "Ввод цели: отказ"
    REPORT_MENU = "report_menu", "Выбор статуса дня"
    REPORT_DONE = "report_done", "Отчёт «День выполнен»"
    REPORT_CHILL = "report_chill", "Подтверждение Chill"
    REPORT_SICK = "report_sick", "Отчёт «Больничный»"
    INFO = "info", "Инструкция"
    ACTIVITY_MENU = "activity_menu", "Выбор активности"
    ACTIVITY_INPUT = "activity_input", "Ввод активности"
    PAUSE_MENU = "pause_menu", "Подтверждение паузы"
    PAUSE_CANCEL = "pause_cancel", "Отмена паузы"
    CALENDAR_WEEKS = "calendar_weeks", "Календарь: недели"
    CALENDAR_DAYS = "calendar_days", "Календарь: дни"
    CALENDAR_VIEW = "calendar_view", "Календарь: день"
