from django.contrib import admin

from bot.models import Attachment, DayMark, Participant, ParticipantPeriod, Period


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


@admin.register(ParticipantPeriod)
class ParticipantPeriodAdmin(admin.ModelAdmin):
    list_display = ("participant_name", "period", "status", "has_goals", "goal_habit", "goal_quit")
    list_display_links = ("participant_name",)
    list_filter = ("status", ("period", admin.RelatedOnlyFieldListFilter))
    search_fields = ("participant__full_name", "participant__vk_id", "goal_habit", "goal_quit")
    autocomplete_fields = ("participant", "period")
    readonly_fields = ("created_at",)

    @admin.display(description="Участник")
    def participant_name(self, obj):
        return obj.participant

    @admin.display(boolean=True, description="Цели есть")
    def has_goals(self, obj):
        return obj.has_goals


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
