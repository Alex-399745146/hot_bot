"""Админка: рабочее место организатора.

Задача — чтобы всё делалось мышкой: найти участника, посмотреть дни,
поправить статус, открыть фото, забанить.
"""

from django.contrib import admin
from django.db.models import Count, Min, Q
from django.utils.html import format_html, format_html_join

from bot import constants

from bot.models import (
    Activity,
    ActivityAttachment,
    Attachment,
    BannedUser,
    DayMark,
    Participant,
    ParticipantPeriod,
    PausedParticipant,
    Period,
)
from bot.services.scoring import score_participation


# ---------------------------------------------------------------------------
# Периоды
# ---------------------------------------------------------------------------


@admin.register(Period)
class PeriodAdmin(admin.ModelAdmin):
    list_display = ("label", "starts_on", "ends_on", "goals_from", "goals_to")
    list_display_links = ("label",)
    search_fields = ("year",)
    ordering = ("-year", "-month")
    readonly_fields = ("created_at",)

    @admin.display(description="Период", ordering="year")
    def label(self, obj):
        return str(obj)


# ---------------------------------------------------------------------------
# Участники
# ---------------------------------------------------------------------------


class ParticipantPeriodInline(admin.TabularInline):
    """Сезоны участника прямо в его карточке."""

    model = ParticipantPeriod
    extra = 0
    fields = ("period", "status", "goal_habit", "goal_quit", "goals_set_at")
    autocomplete_fields = ("period",)
    show_change_link = True


@admin.register(Participant)
class ParticipantAdmin(admin.ModelAdmin):
    list_display = ("vk_id", "full_name", "sex", "consented_at", "last_seen_at")
    list_display_links = ("vk_id", "full_name")
    search_fields = ("vk_id", "full_name", "first_name", "last_name")
    list_filter = ("sex",)
    readonly_fields = ("vk_id", "dialog_state", "created_at", "updated_at", "photo_id", "photo_url")
    ordering = ("last_name", "first_name")
    inlines = (ParticipantPeriodInline,)
    actions = ("ban_participants",)

    @admin.action(description="Забанить выбранных (бот будет молча игнорировать)")
    def ban_participants(self, request, queryset):
        created = 0
        for participant in queryset:
            _, was_created = BannedUser.objects.get_or_create(vk_id=participant.vk_id)
            created += int(was_created)
        self.message_user(request, f"Забанено новых: {created} из {queryset.count()}")


# ---------------------------------------------------------------------------
# Участие в сезоне
# ---------------------------------------------------------------------------


class DayMarkInline(admin.TabularInline):
    """Дни участника: просмотр и правка статуса."""

    model = DayMark
    extra = 0
    fields = ("date", "status", "source", "comment")
    ordering = ("date",)
    show_change_link = True


class ActivityInline(admin.TabularInline):
    """Активности участника в сезоне: просмотр рядом с днями."""

    model = Activity
    extra = 0
    fields = ("date", "kind", "comment")
    ordering = ("-date",)


@admin.register(ParticipantPeriod)
class ParticipantPeriodAdmin(admin.ModelAdmin):
    list_display = (
        "participant_name",
        "period",
        "status",
        "pause_months",
        "has_goals",
        "points",
        "activity_points",
        "chill_days",
        "late_days",
        "final_status",
    )
    list_display_links = ("participant_name",)
    list_filter = ("status", ("period", admin.RelatedOnlyFieldListFilter))
    search_fields = ("participant__full_name", "participant__vk_id", "goal_habit", "goal_quit")
    autocomplete_fields = ("participant", "period")
    readonly_fields = ("created_at",)
    save_on_top = True
    inlines = (DayMarkInline, ActivityInline)

    def get_queryset(self, request):
        # Отметки тянем одним запросом: скоринг считается на prefetch-кэше.
        return (
            super()
            .get_queryset(request)
            .select_related("participant", "period")
            .prefetch_related("day_marks", "activities")
        )

    @admin.display(description="Участник")
    def participant_name(self, obj):
        return obj.participant

    @admin.display(boolean=True, description="Цели есть")
    def has_goals(self, obj):
        return obj.has_goals

    @admin.display(description="Баллы")
    def points(self, obj):
        return score_participation(obj).total

    @admin.display(description="Активности")
    def activity_points(self, obj):
        return score_participation(obj).activity_points

    @admin.display(description="Chill")
    def chill_days(self, obj):
        return score_participation(obj).chill

    @admin.display(description="Опоздания")
    def late_days(self, obj):
        return score_participation(obj).late

    @admin.display(description="Статус")
    def final_status(self, obj):
        return score_participation(obj).status


@admin.register(PausedParticipant)
class PausedParticipantAdmin(ParticipantPeriodAdmin):
    """Только те, кто сейчас на паузе."""

    list_display = ("participant_name", "period", "pause_months", "pause_since", "pause_days", "final_status")
    list_filter = (("period", admin.RelatedOnlyFieldListFilter),)
    inlines = ()
    ordering = ("-period__year", "-period__month", "participant__last_name")

    def get_queryset(self, request):
        paused_days = Q(day_marks__status=constants.DAY_PAUSED)
        return (
            super()
            .get_queryset(request)
            .annotate(
                pause_days=Count("day_marks", filter=paused_days),
                pause_since=Min("day_marks__date", filter=paused_days),
            )
            .filter(Q(status=ParticipantPeriod.Status.PAUSED) | Q(pause_days__gt=0))
            .exclude(status=ParticipantPeriod.Status.EXCLUDED)
        )

    @admin.display(description="На паузе с", ordering="pause_since")
    def pause_since(self, obj):
        return obj.pause_since or "—"

    @admin.display(description="Дней паузы", ordering="pause_days")
    def pause_days(self, obj):
        return obj.pause_days

    def has_add_permission(self, request):
        return False


# ---------------------------------------------------------------------------
# Отметки дней
# ---------------------------------------------------------------------------


def _vk_video_link(obj):
    """Ссылка на видео в VK: храним только строку video<owner>_<id>[_key]."""
    value = obj.vk_attachment or ""
    if not value.startswith("video"):
        return "—"
    parts = value[len("video"):].split("_")
    if len(parts) < 2:
        return "—"
    return format_html(
        '<a href="https://vk.com/video{}_{}" target="_blank">в VK</a>',
        parts[0],
        parts[1],
    )


def _preview_html(obj, height: int = 80):
    """Миниатюра фото со ссылкой на оригинал. Для видео и файлов без копии — прочерк."""
    if not obj.file or obj.kind != Attachment.Kind.PHOTO:
        return "—"
    return format_html(
        '<a href="{0}" target="_blank"><img src="{0}" style="max-height:{1}px;border-radius:6px"></a>',
        obj.file.url,
        height,
    )


class AttachmentInline(admin.TabularInline):
    model = Attachment
    extra = 0
    fields = ("kind", "vk_attachment", "file", "preview", "file_link", "order")
    readonly_fields = ("preview", "file_link")
    ordering = ("order", "id")

    @admin.display(description="Превью")
    def preview(self, obj):
        return _preview_html(obj)

    @admin.display(description="Ссылка")
    def file_link(self, obj):
        if obj.file:
            return format_html('<a href="{}" target="_blank">открыть</a>', obj.file.url)
        return _vk_video_link(obj)


@admin.register(DayMark)
class DayMarkAdmin(admin.ModelAdmin):
    list_display = ("participant_name", "period_label", "date", "status", "photos", "source", "marked_at")
    list_display_links = ("date",)
    list_editable = ("status",)
    list_filter = ("status", "source", ("participant_period__period", admin.RelatedOnlyFieldListFilter))
    search_fields = ("participant_period__participant__full_name", "participant_period__participant__vk_id")
    date_hierarchy = "date"
    autocomplete_fields = ("participant_period",)
    list_select_related = ("participant_period__participant", "participant_period__period")
    readonly_fields = ("gallery",)
    save_on_top = True
    inlines = (AttachmentInline,)

    def get_queryset(self, request):
        return super().get_queryset(request).prefetch_related("attachments")

    @admin.display(description="Участник")
    def participant_name(self, obj):
        return obj.participant_period.participant

    @admin.display(description="Фото")
    def photos(self, obj):
        files = [item for item in obj.attachments.all() if item.file]
        if not files:
            return "—"
        return format_html_join(
            " ",
            '<a href="{0}" target="_blank"><img src="{0}" style="height:56px;border-radius:4px"></a>',
            ((item.file.url,) for item in files),
        )

    @admin.display(description="Все фото дня")
    def gallery(self, obj):
        files = [item for item in obj.attachments.all() if item.file]
        if not files:
            return "—"
        return format_html_join(
            " ",
            '<a href="{0}" target="_blank"><img src="{0}" style="max-height:160px;border-radius:6px"></a>',
            ((item.file.url,) for item in files),
        )

    @admin.display(description="Период")
    def period_label(self, obj):
        return obj.participant_period.period.label



# ---------------------------------------------------------------------------
# Активности
# ---------------------------------------------------------------------------


class ActivityAttachmentInline(admin.TabularInline):
    model = ActivityAttachment
    extra = 0
    fields = ("kind", "vk_attachment", "file", "preview")
    readonly_fields = ("preview",)
    ordering = ("id",)

    @admin.display(description="Превью")
    def preview(self, obj):
        return _preview_html(obj)


@admin.register(Activity)
class ActivityAdmin(admin.ModelAdmin):
    list_display = ("participant_name", "period_label", "date", "kind", "short_comment")
    list_filter = ("kind", ("participant_period__period", admin.RelatedOnlyFieldListFilter))
    search_fields = (
        "participant_period__participant__full_name",
        "participant_period__participant__vk_id",
        "comment",
    )
    date_hierarchy = "date"
    autocomplete_fields = ("participant_period",)
    list_select_related = ("participant_period__participant", "participant_period__period")
    inlines = (ActivityAttachmentInline,)

    @admin.display(description="Участник")
    def participant_name(self, obj):
        return obj.participant_period.participant

    @admin.display(description="Период")
    def period_label(self, obj):
        return obj.participant_period.period.label

    @admin.display(description="Комментарий")
    def short_comment(self, obj):
        return (obj.comment or "")[:60]


# ---------------------------------------------------------------------------
# Вложения
# ---------------------------------------------------------------------------


@admin.register(Attachment)
class AttachmentAdmin(admin.ModelAdmin):
    list_display = ("id", "day_mark", "kind", "vk_attachment", "preview", "file_link", "created_at")
    list_filter = ("kind",)
    search_fields = (
        "vk_attachment",
        "day_mark__participant_period__participant__full_name",
        "day_mark__participant_period__participant__vk_id",
    )
    autocomplete_fields = ("day_mark",)
    readonly_fields = ("created_at", "preview", "file_link")

    @admin.display(description="Превью")
    def preview(self, obj):
        return _preview_html(obj, 120)

    @admin.display(description="Файл")
    def file_link(self, obj):
        if not obj.file:
            return "—"
        return format_html('<a href="{}" target="_blank">открыть</a>', obj.file.url)


# ---------------------------------------------------------------------------
# Доступ
# ---------------------------------------------------------------------------


@admin.register(BannedUser)
class BannedUserAdmin(admin.ModelAdmin):
    list_display = ("vk_id", "reason", "created_at")
    list_display_links = ("vk_id",)
    search_fields = ("vk_id", "reason")
    ordering = ("-created_at",)
