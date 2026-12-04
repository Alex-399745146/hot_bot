"""Модели данных.

Порядок — по жизненному циклу, от общего к частному:

    Period            сезон: декабрь 2026 (01–28 + окно целей)
     └ Participant    человек: профиль из VK
        └ ParticipantPeriod  его участие в сезоне: цели, пауза, статус
           └ DayMark           его день: дата + статус дня
              └ Attachment      фото/видео к этому дню

Состояние диалога (FSM) живёт отдельно — в bot/states.py.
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
    """Рабочий период: 01–28 числа месяца плюс окно целей перед ним."""

    year = models.PositiveSmallIntegerField("Год")
    month = models.PositiveSmallIntegerField("Месяц")
    starts_on = models.DateField("Начало периода")
    ends_on = models.DateField("Конец периода")
    goals_from = models.DateField("Окно целей с")
    goals_to = models.DateField("Окно целей по")
    created_at = models.DateTimeField("Создан", auto_now_add=True)

    class Meta:
        verbose_name = "Период"
        verbose_name_plural = "Периоды"
        ordering = ("-year", "-month")
        constraints = [
            models.UniqueConstraint(fields=("year", "month"), name="uniq_period_year_month"),
        ]

    def __str__(self):
        return self.label

    @property
    def label(self) -> str:
        return f"{constants.MONTH_NAMES_RU[self.month]} {self.year}"


# ---------------------------------------------------------------------------
# Люди
# ---------------------------------------------------------------------------


class Participant(models.Model):
    """Профиль участника.

    Здесь только данные человека и техническое состояние диалога.
    Цели, пауза и участие живут в ParticipantPeriod.
    """

    class Sex(models.IntegerChoices):
        UNKNOWN = 0, "—"
        FEMALE = 1, "Ж"
        MALE = 2, "М"

    vk_id = models.PositiveBigIntegerField("VK ID", unique=True)

    first_name = models.CharField("Имя", max_length=60, blank=True, default="")
    last_name = models.CharField("Фамилия", max_length=80, blank=True, default="")
    full_name = models.CharField(
        "ФИО для отчёта",
        max_length=150,
        blank=True,
        default="",
        help_text="Заполняется из VK как «Фамилия Имя», правится вручную организатором.",
    )
    sex = models.PositiveSmallIntegerField("Пол", choices=Sex, default=Sex.UNKNOWN)

    photo_id = models.CharField("ID фото ВК", max_length=100, blank=True, default="")
    photo_url = models.TextField("URL фото 200px", blank=True, default="")

    dialog_state = models.CharField(
        "Состояние диалога",
        max_length=40,
        choices=DialogState,
        blank=True,
        default=DialogState.IDLE,
        help_text="Техническое поле: шаг сценария, на котором бот ждёт пользователя.",
    )
    consented_at = models.DateTimeField("Согласие", null=True, blank=True)
    last_seen_at = models.DateTimeField("Последняя активность", null=True, blank=True)

    created_at = models.DateTimeField("Создан", auto_now_add=True)
    updated_at = models.DateTimeField("Обновлён", auto_now=True)

    class Meta:
        verbose_name = "Участник"
        verbose_name_plural = "Участники"
        ordering = ("last_name", "first_name", "vk_id")

    def __str__(self):
        return self.full_name or f"{self.last_name} {self.first_name}".strip() or f"VK {self.vk_id}"

    @property
    def is_consented(self) -> bool:
        return self.consented_at is not None


# ---------------------------------------------------------------------------
# Участие в сезоне
# ---------------------------------------------------------------------------


class ParticipantPeriod(models.Model):
    """Участие участника в конкретном сезоне: цели, статус, пауза.

    Одна запись = один человек в одном сезоне. История сезонов сохраняется.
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

    status = models.CharField(
        "Статус участия",
        max_length=20,
        choices=Status,
        default=Status.PARTICIPATING,
    )
    pause_months = models.PositiveSmallIntegerField("Месяцев паузы подряд", default=0)

    goal_habit = models.CharField("Цель: привычка", max_length=200, blank=True, default="")
    goal_quit = models.CharField("Цель: отказ", max_length=200, blank=True, default="")
    goals_set_at = models.DateTimeField("Цели зафиксированы", null=True, blank=True)

    created_at = models.DateTimeField("Создан", auto_now_add=True)

    class Meta:
        verbose_name = "Участие в периоде"
        verbose_name_plural = "Участие в периодах"
        ordering = ("-period__year", "-period__month", "participant__last_name")
        constraints = [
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


# ---------------------------------------------------------------------------
# Дни и отметки
# ---------------------------------------------------------------------------


class DayMark(models.Model):
    """Отметка участника за конкретный день сезона.

    Это и есть «сущность дня»: у каждого участника свой день со своим статусом.
    Один день — один статус, что гарантируется уникальным ограничением.
    """

    class Status(models.TextChoices):
        DONE = "done", "✔️ День выполнен"
        CHILL = "chill", "Chill"
        SICK = "sick", "Б (больничный)"
        OP1 = "op1", "ОП_1"
        OP0 = "op0", "ОП_0"

    class Source(models.TextChoices):
        BOT = "bot", "Бот"
        ADMIN = "admin", "Организатор"

    participant_period = models.ForeignKey(
        ParticipantPeriod,
        on_delete=models.CASCADE,
        related_name="day_marks",
        verbose_name="Участие",
    )
    date = models.DateField("Дата")
    status = models.CharField("Статус дня", max_length=10, choices=Status)
    comment = models.TextField("Комментарий", blank=True, default="")
    marked_at = models.DateTimeField("Время отметки", default=timezone.now)
    source = models.CharField("Источник", max_length=10, choices=Source, default=Source.BOT)

    created_at = models.DateTimeField("Создан", auto_now_add=True)
    updated_at = models.DateTimeField("Обновлён", auto_now=True)

    class Meta:
        verbose_name = "Отметка дня"
        verbose_name_plural = "Отметки дней"
        ordering = ("date",)
        constraints = [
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
    """media/daymarks/2026-12/123456/2026-12-02/<uuid>.jpg"""
    mark = instance.day_mark
    pp = mark.participant_period
    suffix = Path(filename).suffix.lower() or ".jpg"
    return (
        f"daymarks/{pp.period.year}-{pp.period.month:02d}/"
        f"{pp.participant.vk_id}/{mark.date:%Y-%m-%d}/{uuid4().hex}{suffix}"
    )


class Attachment(models.Model):
    """Вложение к отметке: фото скачиваем, видео храним ссылкой VK."""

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
    vk_attachment = models.CharField("Вложение VK", max_length=255, blank=True, default="")
    file = models.FileField("Файл", upload_to=attachment_path, blank=True, default="")
    order = models.PositiveSmallIntegerField("Порядок", default=0)
    created_at = models.DateTimeField("Создан", auto_now_add=True)

    class Meta:
        verbose_name = "Вложение"
        verbose_name_plural = "Вложения"
        ordering = ("order", "id")

    def __str__(self):
        return self.vk_attachment or self.file.name or f"Вложение #{self.pk}"
