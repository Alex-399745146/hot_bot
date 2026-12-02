from django.contrib import admin

from bot.models import Period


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
