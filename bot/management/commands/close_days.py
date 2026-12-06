from django.core.management.base import BaseCommand

from bot.services.closing import close_days


class Command(BaseCommand):
    help = "Закрыть прошедшие дни: где нет отметки, поставить Chill."

    def handle(self, *args, **options):
        created = close_days()
        self.stdout.write(f"Создано отметок Chill: {created}")
