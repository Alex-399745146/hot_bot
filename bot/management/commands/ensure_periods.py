from django.core.management.base import BaseCommand
from django.utils import timezone

from bot.services.periods import ensure_periods


class Command(BaseCommand):
    help = "Создать периоды на текущий месяц и несколько месяцев вперёд."

    def add_arguments(self, parser):
        parser.add_argument(
            "--months-ahead",
            type=int,
            default=1,
            help="Сколько месяцев вперёд создать дополнительно (по умолчанию 1).",
        )

    def handle(self, *args, **options):
        created = ensure_periods(months_ahead=options["months_ahead"])

        if not created:
            self.stdout.write("Периоды уже созданы, новых нет.")
            return

        for period in created:
            self.stdout.write(
                f"Создан {period.label}: работа {period.starts_on}–{period.ends_on}, "
                f"цели {period.goals_from}–{period.goals_to}"
            )

        self.stdout.write(self.style.SUCCESS(f"Готово. Сегодня {timezone.localdate()}."))
