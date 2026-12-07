from django.contrib import admin

from bot.models import (
    Attachment,
    BannedUser,
    DayMark,
    Participant,
    ParticipantPeriod,
    Period,
)
from bot.services.scoring import score_participation


class AttachmentInline(admin.TabularInline):
    model = Attachment
    extra = 0
    fields = ("kind", "vk_attachment", "file", "order")
    ordering = ("order", "id")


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


@admin.register(Participant)
class ParticipantAdmin(admin.ModelAdmin):
    list_display = ("vk_id", "full_name", "sex", "dialog_state", "consented_at", "last_seen_at")
    list_display_links = ("vk_id", "full_name")
    search_fields = ("vk_id", "full_name", "first_name", "last_name")
    list_filter = ("sex", "dialog_state")
    readonly_fields = ("vk_id", "created_at", "updated_at", "photo_id", "photo_url")
    ordering = ("last_name", "first_name")
    actions = ("ban_participants",)

    @admin.action(description="Забанить выбранных (бот будет молча игнорировать)")
    def ban_participants(self, request, queryset):
        created = 0
        for participant in queryset:
            _, was_created = BannedUser.objects.get_or_create(vk_id=participant.vk_id)
            created += int(was_created)
        self.message_user(request, f"Забанено новых: {created} из {queryset.count()}")


@admin.register(BannedUser)
class BannedUserAdmin(admin.ModelAdmin):
    list_display = ("vk_id", "reason", "created_at")
    list_display_links = ("vk_id",)
    search_fields = ("vk_id", "reason")
    ordering = ("-created_at",)


@admin.register(ParticipantPeriod)
class ParticipantPeriodAdmin(admin.ModelAdmin):
    list_display = (
        "participant_name",
        "period",
        "status",
        "has_goals",
        "points",
        "chill_days",
        "final_status",
    )
    list_display_links = ("participant_name",)
    list_filter = ("status", ("period", admin.RelatedOnlyFieldListFilter))
    search_fields = ("participant__full_name", "participant__vk_id", "goal_habit", "goal_quit")
    autocomplete_fields = ("participant", "period")
    readonly_fields = ("created_at",)

    def get_queryset(self, request):
        # Отметки тянем одним запросом: скоринг считается на prefetch-кэше.
        return (
            super()
            .get_queryset(request)
            .select_related("participant", "period")
            .prefetch_related("day_marks")
        )

    @admin.display(description="Участник")
    def participant_name(self, obj):
        return obj.participant

    @admin.display(boolean=True, description="Цели есть")
    def has_goals(self, obj):
        return obj.has_goals

    @admin.display(description="Баллы")
    def points(self, obj):
        return score_participation(obj).points

    @admin.display(description="Chill")
    def chill_days(self, obj):
        return score_participation(obj).chill

    @admin.display(description="Статус")
    def final_status(self, obj):
        return score_participation(obj).status


@admin.register(DayMark)
class DayMarkAdmin(admin.ModelAdmin):
    list_display = ("participant_name", "period_label", "date", "status", "source", "marked_at")
    list_display_links = ("date",)
    list_filter = ("status", "source", ("participant_period__period", admin.RelatedOnlyFieldListFilter))
    search_fields = ("participant_period__participant__full_name", "participant_period__participant__vk_id")
    date_hierarchy = "date"
    inlines = (AttachmentInline,)

    @admin.display(description="Участник")
    def participant_name(self, obj):
        return obj.participant_period.participant

    @admin.display(description="Период")
    def period_label(self, obj):
        return obj.participant_period.period.label
