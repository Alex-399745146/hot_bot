"""Модели данных: структура БД бота.

Схема связей (1 ── N — «один ко многим»):

    Period сезон: «Декабрь 2026», работа 01–28 + окно целей
      │
      │ 1 ── N
      ▼
    ParticipantPeriod участие человека в сезоне: цели, статус, пауза
      ▲
      │ N ── 1
      │
    Participant человек: профиль из VK, согласие, шаг диалога
      │
      │ 1 ── N (через ParticipantPeriod)
      ▼
    DayMark день участника: дата + статус дня
      │
      │ 1 ── N
      ▼
    Attachment фото/видео к отметке

Инварианты (гарантируются ограничениями в БД):

- один сезон на календарный месяц   — Period (year, month);
- одно участие человека в сезоне    — ParticipantPeriod (participant, period);
- одна отметка на день              — DayMark (participant_period, date).

Состояние диалога (FSM) — не бизнес-данные, вынесено в bot/states.py.
Все лимиты и пороги — в bot/constants.py.
"""

from pathlib import Path
from uuid import uuid4

from django.db import models
from django.utils import timezone

from bot import constants
from bot.states import DialogState

# ---------------------------------------------------------------------------
# Сезон
# ---------------------------------------------------------------------------


class Period(models.Model):
    """Сезон — один календарный месяц.

    Работа идёт с 1 по 28 число. Окно целей на этот сезон открывается
    в конце предыдущего месяца: 29-го (или 1-го, если 29-го нет) по 4-е.

    Пример: сезон «Январь 2027» — работа 01.01–28.01, окно целей 29.12–04.01.
    Границы считаются кодом (bot/services/periods.py), а не вводятся руками.
    """

    year = models.PositiveSmallIntegerField("Год")
    month = models.PositiveSmallIntegerField("Месяц")  # 1–12
    starts_on = models.DateField("Начало периода")  # всегда 1-е число
    ends_on = models.DateField("Конец периода")  # всегда 28-е число
    goals_from = models.DateField("Окно целей с")  # день после конца прошлого сезона
    goals_to = models.DateField("Окно целей по")  # всегда 4-е число
    created_at = models.DateTimeField("Создан", auto_now_add=True)

    class Meta:
        verbose_name = "Период"
        verbose_name_plural = "Периоды"
        ordering = ("-year", "-month")
        constraints = [
            # Один и тот же месяц нельзя завести дважды.
            models.UniqueConstraint(fields=("year", "month"), name="uniq_period_year_month"),
        ]

    def __str__(self):
        return self.label

    @property
    def label(self) -> str:
        """Человеческое название: «Декабрь 2026»."""
        return f"{constants.MONTH_NAMES_RU[self.month]} {self.year}"


# ---------------------------------------------------------------------------
# Люди
# ---------------------------------------------------------------------------


class Participant(models.Model):
    """Человек, который написал боту.

    Здесь только профиль и техническое состояние диалога.
    Участие, цели и пауза живут в ParticipantPeriod — у человека может быть
    много сезонов, и каждый хранится отдельно.

    Создаётся при первом сообщении (бот тянет профиль из VK),
    согласие фиксируется в consented_at.
    """

    class Sex(models.IntegerChoices):
        """Коды пола из VK API (0 — не указан)."""

        UNKNOWN = 0, "—"
        FEMALE = 1, "Ж"
        MALE = 2, "М"

    vk_id = models.PositiveBigIntegerField("VK ID", unique=True)

    # Данные из VK. Обновляются при первом контакте, дальше не трогаем.
    first_name = models.CharField("Имя", max_length=60, blank=True, default="")
    last_name = models.CharField("Фамилия", max_length=80, blank=True, default="")

    # Переопределяемое имя для отчёта: участник может быть «Ваня 🔥»,
    # а организатору нужен «Иванов Иван». Это не копия, а отдельный факт.
    full_name = models.CharField(
        "ФИО для отчёта",
        max_length=150,
        blank=True,
        default="",
        help_text="Заполняется из VK как «Фамилия Имя», правится вручную организатором.",
    )
    sex = models.PositiveSmallIntegerField("Пол", choices=Sex, default=Sex.UNKNOWN)

    # Кэш аватара для админки и будущего сайта. URL меняется при смене фото.
    photo_id = models.CharField("ID фото ВК", max_length=100, blank=True, default="")
    photo_url = models.TextField("URL фото 200px", blank=True, default="")

    # Шаг сценария: чего бот ждёт от человека. Сбрасывается в IDLE после
    # завершения любого сценария. Нужен, чтобы перезапуск бота не терял диалог.
    dialog_state = models.CharField(
        "Состояние диалога",
        max_length=40,
        choices=DialogState,
        blank=True,
        default=DialogState.IDLE,
        help_text="Техническое поле: шаг сценария, на котором бот ждёт пользователя.",
    )

    # Черновик сценария: промежуточные данные до сохранения (например, первая
    # цель, пока пользователь вводит вторую). Переживает перезапуск бота.
    dialog_payload = models.JSONField("Черновик диалога", default=dict, blank=True)

    consented_at = models.DateTimeField("Согласие на обработку", null=True, blank=True)  # пусто = не дал согласие
    last_seen_at = models.DateTimeField("Последняя активность", null=True, blank=True)

    created_at = models.DateTimeField("Создан", auto_now_add=True)
    updated_at = models.DateTimeField("Обновлён", auto_now=True)

    class Meta:
        verbose_name = "Участник"
        verbose_name_plural = "Участники"
        ordering = ("last_name", "first_name", "vk_id")

    def __str__(self):
        # Приоритет: ФИО для отчёта → данные VK → хотя бы ID.
        return self.full_name or f"{self.last_name} {self.first_name}".strip() or f"VK {self.vk_id}"

    @property
    def is_consented(self) -> bool:
        return self.consented_at is not None


# ---------------------------------------------------------------------------
# Доступ
# ---------------------------------------------------------------------------


class BannedUser(models.Model):
    """Заблокированный VK ID.

    Отдельная таблица, а не флаг у Participant: забанить можно и того,
    кто ещё не писал боту. Бан не привязан к сезону и переживает смену
    периодов; удаление участника бан не снимает.

    Поведение: сообщения забаненного бот молча игнорирует
    (фиксируется только в логе).
    """

    vk_id = models.PositiveBigIntegerField("VK ID", unique=True)
    reason = models.CharField("Причина", max_length=200, blank=True, default="")
    created_at = models.DateTimeField("Забанен", auto_now_add=True)

    class Meta:
        verbose_name = "Заблокированный"
        verbose_name_plural = "Заблокированные"
        ordering = ("-created_at",)

    def __str__(self):
        return f"VK {self.vk_id}" + (f" — {self.reason}" if self.reason else "")


# ---------------------------------------------------------------------------
# Участие в сезоне
# ---------------------------------------------------------------------------


class ParticipantPeriod(models.Model):
    """Участие конкретного человека в конкретном сезоне.

    Это центральная запись: именно она знает цели и статус участия.
    Отдельная таблица нужна, чтобы история сезонов не перезаписывалась:
    у человека одна запись на каждый месяц.

    Статус участия:
    - participating — участвует, отмечается, попадает в рейтинг;
    - paused        — на паузе (1–3 месяца подряд, 2-я итерация);
    - excluded      — «X»: был на паузе 3 месяца и не вернулся.
    """

    class Status(models.TextChoices):
        PARTICIPATING = "participating", "Участвует"
        PAUSED = "paused", "На паузе"
        EXCLUDED = "excluded", "X (выбыл после паузы)"

    participant = models.ForeignKey(
        Participant,
        on_delete=models.CASCADE,
        related_name="periods",
        verbose_name="Участник",
    )
    period = models.ForeignKey(
        Period,
        on_delete=models.CASCADE,
        related_name="participants",
        verbose_name="Период",
    )

    # Статус участия в этом сезоне (не путать со статусом дня в DayMark).
    status = models.CharField(
        "Статус участия",
        max_length=20,
        choices=Status,
        default=Status.PARTICIPATING,
    )
    # Сколько сезонов подряд человек на паузе. Для отчёта «На паузе 2 месяц».
    # Максимум 3 (constants), дальше — excluded. Заполняется во 2-й итерации.
    pause_months = models.PositiveSmallIntegerField("Месяцев паузы подряд", default=0)

    # Пользовательские цели. Физ. активность не хранится — она системная,
    # текст лежит в constants.PHYSICAL_GOAL_TEXT.
    goal_habit = models.CharField(
        "Цель: привычка", max_length=constants.MAX_GOAL_LENGTH, blank=True, default=""
    )
    goal_quit = models.CharField(
        "Цель: отказ", max_length=constants.MAX_GOAL_LENGTH, blank=True, default=""
    )
    # Маркер «цели заданы»: None — ещё не ставил. По нему строятся кнопки меню.
    goals_set_at = models.DateTimeField("Цели зафиксированы", null=True, blank=True)

    created_at = models.DateTimeField("Создан", auto_now_add=True)

    class Meta:
        verbose_name = "Участие в периоде"
        verbose_name_plural = "Участие в периодах"
        ordering = ("-period__year", "-period__month", "participant__last_name")
        constraints = [
            # Один человек — одна запись на сезон.
            models.UniqueConstraint(
                fields=("participant", "period"),
                name="uniq_participant_period",
            ),
        ]

    def __str__(self):
        return f"{self.participant} — {self.period}"

    @property
    def has_goals(self) -> bool:
        return self.goals_set_at is not None


class PausedParticipant(ParticipantPeriod):
    """Прокси для админки: отдельный раздел «Участники на паузе».

    Пауза бывает двух видов: статус участия (2-я итерация) и дни со
    статусом `paused` — когда цели не поставлены к 5-му числу.
    """

    class Meta:
        proxy = True
        verbose_name = "Участник на паузе"
        verbose_name_plural = "Участники на паузе"


# ---------------------------------------------------------------------------
# Активности
# ---------------------------------------------------------------------------


class Activity(models.Model):
    """Активность участника: день для себя, буст или встреча.

    Это отдельное событие, не статус дня: в один день можно и отметить
    «День выполнен», и добавить буст. Каждая активность — 1 балл.
    """

    class Kind(models.TextChoices):
        SELF_DAY = "self_day", "День для себя"
        BOOST = "boost", "Буст"
        MEETING = "meeting", "Встреча"

    participant_period = models.ForeignKey(
        ParticipantPeriod,
        on_delete=models.CASCADE,
        related_name="activities",
        verbose_name="Участие",
    )
    date = models.DateField("Дата")
    kind = models.CharField("Тип", max_length=20, choices=Kind)
    comment = models.TextField("Комментарий")
    created_at = models.DateTimeField("Создана", auto_now_add=True)

    class Meta:
        verbose_name = "Активность"
        verbose_name_plural = "Активности"
        ordering = ("-date", "id")

    def __str__(self):
        return f"{self.participant_period.participant} {self.date}: {self.get_kind_display()}"


def activity_attachment_path(instance: "ActivityAttachment", filename: str) -> str:
    """media/activities/2026-12/123456/2026-12-05/<uuid>.jpg"""
    activity = instance.activity
    pp = activity.participant_period
    suffix = Path(filename).suffix.lower() or ".jpg"
    return (
        f"activities/{pp.period.year}-{pp.period.month:02d}/"
        f"{pp.participant.vk_id}/{activity.date:%Y-%m-%d}/{uuid4().hex}{suffix}"
    )


class ActivityAttachment(models.Model):
    """Вложение активности: фото скачиваем, видео храним ссылкой."""

    class Kind(models.TextChoices):
        PHOTO = "photo", "Фото"
        VIDEO = "video", "Видео"

    activity = models.ForeignKey(
        Activity,
        on_delete=models.CASCADE,
        related_name="attachments",
        verbose_name="Активность",
    )
    kind = models.CharField("Тип", max_length=10, choices=Kind, default=Kind.PHOTO)
    vk_attachment = models.CharField("Вложение VK", max_length=255, blank=True, default="")
    file = models.FileField("Файл", upload_to=activity_attachment_path, blank=True, default="")
    created_at = models.DateTimeField("Создано", auto_now_add=True)

    class Meta:
        verbose_name = "Вложение активности"
        verbose_name_plural = "Вложения активностей"

    def __str__(self):
        return self.vk_attachment or self.file.name or f"Вложение #{self.pk}"


# ---------------------------------------------------------------------------
# Дни и отметки
# ---------------------------------------------------------------------------


class DayMark(models.Model):
    """Отметка участника за один день сезона.

    Это и есть «сущность дня»: у каждого участника свой день со своим статусом.
    Дата — единственный источник истины; номер дня и неделя вычисляются.

    Статусы:
    - done  — «День выполнен», 1 балл (нужен файл-подтверждение);
    - chill — осознанный отдых, 0 баллов, идёт в лимит Chill;
    - sick  — больничный, 0 баллов, в лимит Chill НЕ идёт;
    - op1   — отчёт сдан с опозданием 1–3-й раз, 1 балл (2-я итерация);
    - op0   — 4-е и последующие опоздания, 0 баллов, идёт в Chill (2-я итерация);
    - paused — «Пауза»: сезон не начат, цели не поставлены к 5-му. 0 баллов,
               в лимит Chill НЕ идёт. Снимается, если цели всё-таки появились.

    Один день — один статус: повторная запись за ту же дату запрещена БД.
    """

    class Status(models.TextChoices):
        DONE = constants.DAY_DONE, "✔️ День выполнен"
        CHILL = constants.DAY_CHILL, "Chill"
        SICK = constants.DAY_SICK, "Б (больничный)"
        OP1 = constants.DAY_OP1, "ОП_1"
        OP0 = constants.DAY_OP0, "ОП_0"
        PAUSED = constants.DAY_PAUSED, "Пауза"

    class Source(models.TextChoices):
        """Кто поставил статус. Нужно, чтобы авто-chill не перетирал правки организатора."""

        BOT = "bot", "Бот"
        ADMIN = "admin", "Организатор"

    participant_period = models.ForeignKey(
        ParticipantPeriod,
        on_delete=models.CASCADE,
        related_name="day_marks",
        verbose_name="Участие",
    )
    # Дата внутри сезона (1–28). Определяет день и неделю, дублировать не нужно.
    date = models.DateField("Дата")
    status = models.CharField("Статус дня", max_length=10, choices=Status)
    comment = models.TextField("Комментарий", blank=True, default="")  # необязательный
    # Когда отчёт фактически пришёл. Может отличаться от date (сдал после 01:00).
    marked_at = models.DateTimeField("Время отметки", default=timezone.now)
    source = models.CharField("Источник", max_length=10, choices=Source, default=Source.BOT)

    created_at = models.DateTimeField("Создан", auto_now_add=True)
    updated_at = models.DateTimeField("Обновлён", auto_now=True)

    class Meta:
        verbose_name = "Отметка дня"
        verbose_name_plural = "Отметки дней"
        ordering = ("date",)
        constraints = [
            # Один день — один статус.
            models.UniqueConstraint(
                fields=("participant_period", "date"),
                name="uniq_mark_per_day",
            ),
        ]

    def __str__(self):
        return f"{self.participant_period.participant} {self.date}: {self.get_status_display()}"

    @property
    def day_number(self) -> int:
        """Номер дня в сезоне: 1–28. Совпадает с числом месяца."""
        return self.date.day

    @property
    def week_number(self) -> int:
        """Неделя сезона: 1–4, по 7 дней."""
        return (self.date.day - 1) // 7 + 1


# ---------------------------------------------------------------------------
# Файлы
# ---------------------------------------------------------------------------


def attachment_path(instance: "Attachment", filename: str) -> str:
    """Куда складывать скачанное фото.

    Итог: media/daymarks/2026-12/123456/2026-12-02/<uuid>.jpg
    Сезон / VK ID / дата / уникальное имя — так файлы не конфликтуют
    и их легко найти руками при разборе отчёта.
    """
    mark = instance.day_mark
    pp = mark.participant_period
    suffix = Path(filename).suffix.lower() or ".jpg"
    return (
        f"daymarks/{pp.period.year}-{pp.period.month:02d}/"
        f"{pp.participant.vk_id}/{mark.date:%Y-%m-%d}/{uuid4().hex}{suffix}"
    )


class Attachment(models.Model):
    """Файл, приложенный к отметке.

    Фото скачиваем на диск (поле file) — оно не должно зависеть от VK.
    Видео храним только ссылкой (vk_attachment): скачивать его через VK API
    нестабильно. Ограничения: 1–3 файла на отметку, фото ≤ 10 МБ (constants).
    """

    class Kind(models.TextChoices):
        PHOTO = "photo", "Фото"
        VIDEO = "video", "Видео"
        OTHER = "other", "Другое"

    day_mark = models.ForeignKey(
        DayMark,
        on_delete=models.CASCADE,
        related_name="attachments",
        verbose_name="Отметка",
    )
    kind = models.CharField("Тип", max_length=10, choices=Kind, default=Kind.PHOTO)
    # Строка VK вида photo123_456 / video-123_456: ссылка на объект в VK.
    vk_attachment = models.CharField("Вложение VK", max_length=255, blank=True, default="")
    # Локальная копия (только фото). Путь считается в attachment_path().
    file = models.FileField("Файл", upload_to=attachment_path, blank=True, default="")
    # Порядок вывода в интерфейсе отчёта: 0, 1, 2.
    order = models.PositiveSmallIntegerField("Порядок", default=0)
    created_at = models.DateTimeField("Создан", auto_now_add=True)

    class Meta:
        verbose_name = "Вложение"
        verbose_name_plural = "Вложения"
        ordering = ("order", "id")

    def __str__(self):
        return self.vk_attachment or self.file.name or f"Вложение #{self.pk}"
