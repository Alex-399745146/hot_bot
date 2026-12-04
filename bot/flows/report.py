"""Экран «Отметиться»: выбор статуса дня.

Сохранение: Chill и Больничный — здесь, «День выполнен» с медиа — шаг 10
(передан второму разработчику).
"""

import logging
from dataclasses import dataclass
from datetime import date

from django.db import IntegrityError, transaction
from django.utils import timezone

from bot import constants, texts
from bot.flows.common import set_state
from bot.keyboard import chill_keyboard, report_keyboard, sick_keyboard
from bot.models import DayMark, ParticipantPeriod, Period
from bot.services.clock import reporting_date
from bot.services.periods import current_period
from bot.states import DialogState
from bot.vk import send_message

logger = logging.getLogger("bot")

STATUS_BUTTONS = {texts.BTN_DAY_DONE, texts.BTN_DAY_CHILL, texts.BTN_DAY_SICK}


@dataclass(frozen=True)
class ReportContext:
    period: Period | None
    participation: ParticipantPeriod | None
    day: date
    mark: DayMark | None


def get_context(participant, day: date | None = None) -> ReportContext:
    day = day or reporting_date()
    period = current_period(day)

    if period is None:
        return ReportContext(period=None, participation=None, day=day, mark=None)

    participation = ParticipantPeriod.objects.filter(
        participant=participant,
        period=period,
    ).first()

    if participation is None:
        return ReportContext(period=period, participation=None, day=day, mark=None)

    mark = DayMark.objects.filter(participant_period=participation, date=day).first()
    return ReportContext(period=period, participation=participation, day=day, mark=mark)


def chill_count(participation: ParticipantPeriod) -> int:
    """Сколько chill уже было в сезоне (ОП_0 тоже считается chill)."""
    return DayMark.objects.filter(
        participant_period=participation,
        status__in=(DayMark.Status.CHILL, DayMark.Status.OP0),
    ).count()


def show_report_menu(vk, participant) -> None:
    context = _guard(vk, participant)
    if context is None:
        return

    set_state(participant, DialogState.REPORT_MENU)
    send_message(vk, participant.vk_id, texts.REPORT_ASK, keyboard=report_keyboard())


def handle_report_menu(vk, participant, text: str) -> None:
    if text not in STATUS_BUTTONS:
        send_message(vk, participant.vk_id, texts.UNKNOWN_TEXT)
        return

    if text == texts.BTN_DAY_DONE:
        # Медиа и сохранение «Дня выполнен» — шаг 10, реализует второй разработчик.
        send_message(vk, participant.vk_id, texts.COMING_SOON.format(title=text))
        return

    if text == texts.BTN_DAY_CHILL:
        show_chill_confirm(vk, participant)
        return

    show_sick_confirm(vk, participant)


def show_chill_confirm(vk, participant) -> None:
    context = _guard(vk, participant)
    if context is None:
        return

    number = chill_count(context.participation) + 1
    set_state(participant, DialogState.REPORT_CHILL)
    send_message(
        vk,
        participant.vk_id,
        texts.REPORT_CHILL_CONFIRM.format(
            number=number,
            limit=constants.MAX_CHILL_DAYS,
        ),
        keyboard=chill_keyboard(),
    )


def handle_chill_confirm(vk, participant, text: str) -> None:
    if text != texts.BTN_CONFIRM:
        send_message(vk, participant.vk_id, texts.UNKNOWN_TEXT)
        return

    context = _guard(vk, participant)
    if context is None:
        return

    mark = _save(vk, participant, context, DayMark.Status.CHILL)
    if mark is None:
        return

    number = chill_count(context.participation)
    message = texts.REPORT_CHILL_DONE.format(date=f"{context.day:%d.%m.%Y}")
    if number > constants.MAX_CHILL_DAYS:
        message += "\n\n" + texts.REPORT_CHILL_LIMIT.format(number=number)

    logger.info(
        "Chill отмечен: vk_id=%s date=%s count=%s",
        participant.vk_id,
        context.day,
        number,
    )
    _finish(vk, participant, message)


def show_sick_confirm(vk, participant) -> None:
    context = _guard(vk, participant)
    if context is None:
        return

    set_state(participant, DialogState.REPORT_SICK)
    send_message(vk, participant.vk_id, texts.REPORT_SICK, keyboard=sick_keyboard())


def handle_sick_confirm(vk, participant, text: str) -> None:
    if text != texts.BTN_SICK_NOTIFIED:
        send_message(vk, participant.vk_id, texts.UNKNOWN_TEXT)
        return

    context = _guard(vk, participant)
    if context is None:
        return

    mark = _save(vk, participant, context, DayMark.Status.SICK)
    if mark is None:
        return

    logger.info("Больничный отмечен: vk_id=%s date=%s", participant.vk_id, context.day)
    _finish(vk, participant, texts.REPORT_SICK_DONE.format(date=f"{context.day:%d.%m.%Y}"))


def _guard(vk, participant) -> ReportContext | None:
    """Общие проверки: сезон, цели, отсутствие отметки за день."""
    context = get_context(participant)

    if context.period is None:
        send_message(vk, participant.vk_id, texts.REPORT_NO_SEASON)
        return None

    if context.participation is None or not context.participation.has_goals:
        send_message(vk, participant.vk_id, texts.GOALS_REQUIRED)
        return None

    if context.mark is not None:
        send_message(
            vk,
            participant.vk_id,
            texts.REPORT_ALREADY.format(
                date=f"{context.day:%d.%m.%Y}",
                status=context.mark.get_status_display(),
            ),
            keyboard=report_keyboard(),
        )
        return None

    return context


def _save(vk, participant, context: ReportContext, status: str) -> DayMark | None:
    """Записать отметку. Гонку по уникальному ключу превращаем в понятный ответ."""
    try:
        with transaction.atomic():
            return DayMark.objects.create(
                participant_period=context.participation,
                date=context.day,
                status=status,
                marked_at=timezone.now(),
                source=DayMark.Source.BOT,
            )
    except IntegrityError:
        send_message(
            vk,
            participant.vk_id,
            texts.REPORT_ALREADY.format(
                date=f"{context.day:%d.%m.%Y}",
                status="уже отмечено",
            ),
            keyboard=report_keyboard(),
        )
        return None


def _finish(vk, participant, message: str) -> None:
    # Локальный импорт: flows/menu импортирует report, обратная зависимость не нужна.
    from bot.flows.menu import show_menu

    show_menu(vk, participant, prefix=message)
