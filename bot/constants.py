"""Все лимиты, пороги и правила бота.

Меняются здесь, а не в сценариях и не в шаблонах.
"""

# --- Период ---
PERIOD_START_DAY = 1
PERIOD_END_DAY = 28
GOALS_WINDOW_END_DAY = 4  # окно целей: с дня после конца прошлого периода по 4-е
DAY_DEADLINE_HOUR = 1  # сутки закрываются в 01:00 следующего дня

MONTH_NAMES_RU = (
    "",
    "Январь",
    "Февраль",
    "Март",
    "Апрель",
    "Май",
    "Июнь",
    "Июль",
    "Август",
    "Сентябрь",
    "Октябрь",
    "Ноябрь",
    "Декабрь",
)

# --- Баллы ---
POINTS_DONE = 1
POINTS_OP1 = 1
POINTS_OP0 = 0
POINTS_CHILL = 0
POINTS_SICK = 0
POINTS_PER_ACTIVITY = 1
MAX_DAY_POINTS = PERIOD_END_DAY

# --- Лимиты ---
MAX_CHILL_DAYS = 3
MAX_LATE_WITH_POINTS = 3
MAX_SELF_DAYS_PER_PERIOD = 4
MAX_ATTACHMENTS = 3
MAX_PHOTO_BYTES = 10 * 1024 * 1024
MAX_VIDEO_SECONDS = 60
