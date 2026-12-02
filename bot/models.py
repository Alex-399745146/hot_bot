from django.db import models

from bot import constants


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
