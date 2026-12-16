"""Календарь сезона: недели → дни → краткий отчёт за выбранный день."""

import logging
from datetime import date, timedelta

from bot import constants, texts
from bot.flows.common import set_state, update_payload
from bot.keyboard import (
    calendar_day_keyboard,
    calendar_days_keyboard,
    calendar_weeks_keyboard,
)
from bot.services.clock import reporting_date
from bot.services.participants import start_participation
from bot.services.periods import current_period
from bot.states import DialogState
from bot.vk import send_message

logger = logging.getLogger("bot")

WEEK_LENGTH = constants.CALENDAR_WEEK_LENGTH
WEEKS = [
    (n, (n - 1) * WEEK_LENGTH + 1, n * WEEK_LENGTH)
    for n in range(1, constants.PERIOD_END_DAY // WEEK_LENGTH + 1)
]


def _context(participant):
    today = reporting_date()
    period = current_period(today)
    if period is None:
        return None, None, today
    participation, _ = start_participation(participant, period)
    return period, participation, today


def _week_label(week: tuple[int, int, int]) -> str:
    return texts.BTN_WEEK.format(n=week[0], a=week[1], b=week[2])


def show_calendar(vk, participant) -> None:
    period, _, _ = _context(participant)
    if period is None:
        send_message(vk, participant.vk_id, texts.SEASON_NOT_OPEN)
        return

    set_state(participant, DialogState.CALENDAR_WEEKS)
    send_message(
        vk,
        participant.vk_id,
        texts.CALENDAR_INTRO,
        keyboard=calendar_weeks_keyboard(WEEKS),
    )


def handle_calendar_weeks(vk, participant, text: str) -> None:
    week = next((w for w in WEEKS if _week_label(w) == text), None)
    if week is None:
        send_message(vk, participant.vk_id, texts.UNKNOWN_TEXT)
        return

    _show_days(vk, participant, week[0])


def _show_days(vk, participant, week_number: int) -> None:
    period, _, today = _context(participant)
    if period is None:
        send_message(vk, participant.vk_id, texts.SEASON_NOT_OPEN)
        return

    first = (week_number - 1) * WEEK_LENGTH + 1
    last = week_number * WEEK_LENGTH
    editable = {today, today - timedelta(days=1)}
    days = [
        (d, date(period.year, period.month, d) <= today, date(period.year, period.month, d) in editable)
        for d in range(first, last + 1)
        if d <= constants.PERIOD_END_DAY
    ]

    set_state(participant, DialogState.CALENDAR_DAYS)
    update_payload(participant, calendar_week=week_number)
    send_message(
        vk,
        participant.vk_id,
        texts.CALENDAR_PICK_DAY,
        keyboard=calendar_days_keyboard(days),
    )


def handle_calendar_days(vk, participant, text: str) -> None:
    payload = participant.dialog_payload or {}
    week = payload.get("calendar_week")
    if not week:
        show_calendar(vk, participant)
        return

    period, _, today = _context(participant)
    if period is None:
        send_message(vk, participant.vk_id, texts.SEASON_NOT_OPEN)
        return

    first = (int(week) - 1) * WEEK_LENGTH + 1
    last = int(week) * WEEK_LENGTH

    if not text.isdigit():
        send_message(vk, participant.vk_id, texts.UNKNOWN_TEXT)
        return

    day_number = int(text)
    if day_number < first or day_number > last:
        send_message(vk, participant.vk_id, texts.UNKNOWN_TEXT)
        return

    day = date(period.year, period.month, day_number)
    if day > today:
        send_message(vk, participant.vk_id, texts.CALENDAR_FUTURE)
        return

    _show_day(vk, participant, day)


def _show_day(vk, participant, day: date) -> None:
    period, participation, today = _context(participant)
    if period is None:
        send_message(vk, participant.vk_id, texts.SEASON_NOT_OPEN)
        return

    mark = participation.day_marks.filter(date=day).first()
    status = mark.get_status_display() if mark else texts.CALENDAR_NO_MARK

    statuses = list(participation.day_marks.values_list("status", flat=True))
    done = sum(1 for s in statuses if s in (constants.DAY_DONE, constants.DAY_OP1))
    chill = sum(1 for s in statuses if s in constants.CHILL_STATUSES)

    update_payload(participant, calendar_day=day.isoformat())
    set_state(participant, DialogState.CALENDAR_VIEW)

    send_message(
        vk,
        participant.vk_id,
        texts.CALENDAR_DAY_TEXT.format(
            date=f"{day:%d.%m.%Y}",
            status=status,
            done=done,
            chill=chill,
        ),
        keyboard=calendar_day_keyboard(editable=day in (today, today - timedelta(days=1))),
    )


def handle_calendar_view(vk, participant, text: str) -> None:
    if text != texts.BTN_CALENDAR_EDIT:
        send_message(vk, participant.vk_id, texts.UNKNOWN_TEXT)
        return

    payload = participant.dialog_payload or {}
    raw = payload.get("calendar_day")
    if not raw:
        show_calendar(vk, participant)
        return

    day = date.fromisoformat(raw)
    _, participation, today = _context(participant)
    if participation is None:
        send_message(vk, participant.vk_id, texts.SEASON_NOT_OPEN)
        return

    mark = participation.day_marks.filter(date=day).first()
    if mark is None and day == today:
        # Сегодня ещё не отмечено — обычный путь «Отметиться».
        from bot.flows.report import show_report_menu

        show_report_menu(vk, participant)
        return

    send_message(vk, participant.vk_id, texts.CALENDAR_EDIT_SOON)


def back_to_days(vk, participant) -> None:
    payload = participant.dialog_payload or {}
    week = payload.get("calendar_week")
    if not week:
        show_calendar(vk, participant)
        return
    _show_days(vk, participant, int(week))
