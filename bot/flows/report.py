"""Экран «Отметиться»: отметка дня и правка вчерашнего/сегодняшнего дня.

Правила:
- обычный «Отметиться» из меню — только на сегодня и только если отметки нет;
- из календаря можно открыть сегодня и вчера (даже если отметка уже есть);
- «День выполнен» за вчера (поздняя правка) → ОП_1 (первые 3) или ОП_0;
- ОП_0 = 0 баллов и идёт в счётчик Chill; ОП_1 = 1 балл;
- Chill и Больничный при правке вчера не превращаются в опоздание.
"""

import logging
from dataclasses import dataclass
from datetime import date, timedelta

import requests
from django.core.files.base import ContentFile
from django.db import IntegrityError, transaction
from django.utils import timezone

from bot import constants, texts
from bot.flows.common import set_state, update_payload
from bot.keyboard import (
    back_keyboard,
    chill_keyboard,
    done_keyboard,
    report_keyboard,
    sick_keyboard,
)
from bot.models import Attachment, DayMark, ParticipantPeriod, Period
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


def _target_day(participant) -> date:
    raw = (participant.dialog_payload or {}).get("report_day")
    return date.fromisoformat(raw) if raw else reporting_date()


def _edit_mode(participant) -> bool:
    return bool((participant.dialog_payload or {}).get("report_edit"))


def get_context(participant, day: date | None = None) -> ReportContext:
    day = day or _target_day(participant)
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


def chill_count(participation: ParticipantPeriod, exclude_day: date | None = None) -> int:
    """Сколько chill уже было в сезоне (ОП_0 тоже считается chill)."""
    marks = DayMark.objects.filter(
        participant_period=participation,
        status__in=constants.CHILL_STATUSES,
    )
    if exclude_day is not None:
        marks = marks.exclude(date=exclude_day)
    return marks.count()


def open_day_from_calendar(vk, participant, day: date) -> None:
    """Открыть «Отметиться» для сегодня/вчера из календаря (правка разрешена)."""
    today = reporting_date()
    if day not in (today, today - timedelta(days=1)):
        send_message(vk, participant.vk_id, texts.EDIT_ONLY_DAYS)
        return

    update_payload(
        participant,
        report_day=day.isoformat(),
        report_edit=True,
        done_files=[],
        done_comment="",
    )
    show_report_menu(vk, participant)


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
        show_done_prompt(vk, participant)
        return

    if text == texts.BTN_DAY_CHILL:
        show_chill_confirm(vk, participant)
        return

    show_sick_confirm(vk, participant)


# ---------------------------------------------------------------------------
# «День выполнен» с медиа
# ---------------------------------------------------------------------------


def show_done_prompt(vk, participant) -> None:
    """Экран «День выполнен»: собираем файлы до нажатия «Готово»."""
    context = _guard(vk, participant)
    if context is None:
        return

    update_payload(participant, done_files=[], done_comment="")
    set_state(participant, DialogState.REPORT_DONE)
    send_message(
        vk,
        participant.vk_id,
        texts.REPORT_DONE_PROMPT.format(
            max_files=constants.MAX_ATTACHMENTS,
            max_mb=constants.MAX_PHOTO_BYTES // (1024 * 1024),
            max_seconds=constants.MAX_VIDEO_SECONDS,
        ),
        keyboard=done_keyboard(),
    )


def handle_done_report(vk, participant, message: dict) -> None:
    """Собрать 1–3 вложения из одного или нескольких сообщений, потом сохранить."""
    context = _guard(vk, participant)
    if context is None:
        return

    text = (message.get("text") or "").strip()

    if text == texts.BTN_FINISH:
        _submit_done(vk, participant, context)
        return

    attachments = message.get("attachments") or []

    if not attachments:
        if text:
            update_payload(participant, done_comment=text)
            send_message(vk, participant.vk_id, texts.REPORT_COMMENT_SAVED, keyboard=done_keyboard())
        else:
            send_message(vk, participant.vk_id, texts.REPORT_DONE_EMPTY, keyboard=done_keyboard())
        return

    # Один файл за сообщение: так VK не теряет вложения альбома.
    if len(attachments) > 1:
        send_message(vk, participant.vk_id, texts.REPORT_ONE_AT_A_TIME, keyboard=done_keyboard())
        return

    item = attachments[0]
    if item.get("type") not in {"photo", "video"}:
        send_message(vk, participant.vk_id, texts.REPORT_BAD_TYPE, keyboard=done_keyboard())
        return

    draft = list((participant.dialog_payload or {}).get("done_files") or [])
    if len(draft) >= constants.MAX_ATTACHMENTS:
        send_message(
            vk,
            participant.vk_id,
            texts.REPORT_TOO_MANY.format(max_files=constants.MAX_ATTACHMENTS),
            keyboard=done_keyboard(),
        )
        return

    draft.append(item)
    update_payload(participant, done_files=draft)
    if text:
        update_payload(participant, done_comment=text)

    send_message(
        vk,
        participant.vk_id,
        texts.REPORT_DONE_ADDED,
        keyboard=done_keyboard(),
    )
    logger.debug("Черновик отчёта: vk_id=%s файлов=%s", participant.vk_id, len(draft))


def _submit_done(vk, participant, context: ReportContext) -> None:
    payload = participant.dialog_payload or {}
    draft = payload.get("done_files") or []

    if not draft:
        send_message(vk, participant.vk_id, texts.REPORT_DONE_EMPTY, keyboard=done_keyboard())
        return

    files = []
    for item in draft:
        if item.get("type") == "photo":
            content = _download_photo(vk, participant, item.get("photo") or {})
            if content is None:
                return
            files.append(("photo", item, content))
        else:
            files.append(("video", item, None))

    status = _resolve_status(context, DayMark.Status.DONE)
    mark = _save_done(context, status, payload.get("done_comment", ""), files)
    if mark is None:
        send_message(
            vk,
            participant.vk_id,
            texts.REPORT_ALREADY.format(
                date=f"{context.day:%d.%m.%Y}",
                status="уже отмечено",
            ),
            keyboard=report_keyboard(),
        )
        return

    logger.info(
        "День выполнен: vk_id=%s date=%s status=%s files=%s",
        participant.vk_id,
        context.day,
        status,
        len(files),
    )

    late_number = _late_count(context) + 1
    if status == DayMark.Status.OP1:
        message = texts.REPORT_DONE_OP1.format(
            date=f"{context.day:%d.%m.%Y}",
            n=late_number,
            limit=constants.MAX_LATE_WITH_POINTS,
        )
    elif status == DayMark.Status.OP0:
        message = texts.REPORT_DONE_OP0.format(
            date=f"{context.day:%d.%m.%Y}",
            n=late_number,
            limit=constants.MAX_LATE_WITH_POINTS,
        )
    else:
        message = texts.REPORT_DONE_SAVED

    _finish(vk, participant, message)


def _late_count(context: ReportContext) -> int:
    """Сколько опозданий уже было в сезоне (без учёта текущего дня)."""
    return (
        DayMark.objects.filter(
            participant_period=context.participation,
            status__in=(DayMark.Status.OP1, DayMark.Status.OP0),
        )
        .exclude(date=context.day)
        .count()
    )


def _resolve_status(context: ReportContext, status: str) -> str:
    """Поздний отчёт «День выполнен» за вчера становится ОП_1 / ОП_0."""
    today = reporting_date()
    if context.day >= today or status != DayMark.Status.DONE:
        return status

    if _late_count(context) < constants.MAX_LATE_WITH_POINTS:
        return DayMark.Status.OP1
    return DayMark.Status.OP0


def _save_done(context: ReportContext, status: str, comment: str, files) -> DayMark | None:
    """Сохранить (или перезаписать) отметку и вложения одной транзакцией."""
    try:
        with transaction.atomic():
            _remove_mark(context.mark)
            mark = DayMark.objects.create(
                participant_period=context.participation,
                date=context.day,
                status=status,
                comment=comment,
                marked_at=timezone.now(),
                source=DayMark.Source.BOT,
            )
            for order, (kind, raw, content) in enumerate(files):
                attachment = Attachment(
                    day_mark=mark,
                    kind=Attachment.Kind.PHOTO if kind == "photo" else Attachment.Kind.VIDEO,
                    vk_attachment=_vk_string(kind, raw.get(kind) or {}),
                    order=order,
                )
                if content is not None:
                    attachment.file.save(f"{kind}.jpg", ContentFile(content), save=False)
                attachment.save()
            return mark
    except IntegrityError:
        return None


def _remove_mark(mark: DayMark | None) -> None:
    """Удалить существующую отметку и её файлы (при перезаписи)."""
    if mark is None:
        return
    for attachment in mark.attachments.all():
        if attachment.file:
            attachment.file.delete(save=False)
    mark.delete()


def _vk_string(kind: str, obj: dict) -> str:
    base = f"{kind}{obj.get('owner_id')}_{obj.get('id')}"
    access_key = obj.get("access_key")
    return f"{base}_{access_key}" if access_key else base


def _download_photo(vk, participant, photo: dict) -> bytes | None:
    url = _best_photo_url(photo)
    if not url:
        send_message(vk, participant.vk_id, texts.REPORT_PHOTO_ERROR, keyboard=back_keyboard())
        return None

    try:
        response = requests.get(url, timeout=20)
        response.raise_for_status()
    except requests.RequestException:
        logger.exception("Не удалось скачать фото: vk_id=%s", participant.vk_id)
        send_message(vk, participant.vk_id, texts.REPORT_PHOTO_ERROR, keyboard=back_keyboard())
        return None

    if len(response.content) > constants.MAX_PHOTO_BYTES:
        send_message(
            vk,
            participant.vk_id,
            texts.REPORT_PHOTO_TOO_BIG.format(max_mb=constants.MAX_PHOTO_BYTES // (1024 * 1024)),
            keyboard=back_keyboard(),
        )
        return None

    return response.content


def _best_photo_url(photo: dict) -> str:
    sizes = photo.get("sizes") or []
    if not sizes:
        return ""
    best = max(sizes, key=lambda size: size.get("width", 0))
    return best.get("url", "")


# ---------------------------------------------------------------------------
# Chill и Больничный
# ---------------------------------------------------------------------------


def show_chill_confirm(vk, participant) -> None:
    context = _guard(vk, participant)
    if context is None:
        return

    number = chill_count(context.participation, exclude_day=context.day if context.mark else None) + 1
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


# ---------------------------------------------------------------------------
# Общие проверки и запись
# ---------------------------------------------------------------------------


def _guard(vk, participant) -> ReportContext | None:
    """Общие проверки: сезон, цели, пауза, отсутствие отметки (кроме правки)."""
    context = get_context(participant)
    edit_mode = _edit_mode(participant)

    if context.period is None:
        send_message(vk, participant.vk_id, texts.REPORT_NO_SEASON)
        return None

    if context.participation is None or not context.participation.has_goals:
        send_message(vk, participant.vk_id, texts.GOALS_REQUIRED)
        return None

    if context.participation.status == ParticipantPeriod.Status.PAUSED:
        send_message(vk, participant.vk_id, texts.PAUSED_NOTICE)
        return None

    if context.mark is not None and not edit_mode:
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
    """Записать (или перезаписать в режиме правки) отметку."""
    try:
        with transaction.atomic():
            _remove_mark(context.mark)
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
