"""Скоринг сезона: баллы, Chill, итоговый статус.

Считается по запросу, без кэша в БД: отметки — источник истины.

Правила (docs/decisions.md):
- День выполнен и ОП_1 — по 1 баллу;
- Chill, ОП_0, Больничный, Пауза — 0 баллов;
- ОП_0 входит в счётчик Chill;
- больше MAX_CHILL_DAYS Chill — «Выбыл» (данные продолжают писаться);
- Пауза (цели не поставлены к 5-му) — статус «—», в рейтинге не участвует;
- активности (День для себя, Буст, Встреча) — 2-я итерация.
"""

from dataclasses import dataclass, replace

from bot import constants
from bot.models import ParticipantPeriod


@dataclass(frozen=True)
class Score:
    points: int  # баллы за дни
    days_done: int  # ✔️ без опозданий
    chill: int  # chill + ОП_0
    sick: int  # Б
    late: int  # ОП_1 + ОП_0
    paused: bool  # сезон не начат (Пауза)
    activity_points: int = 0  # активности: 1 балл каждая

    @property
    def total(self) -> int:
        return self.points + self.activity_points

    @property
    def is_out(self) -> bool:
        return self.chill > constants.MAX_CHILL_DAYS

    @property
    def status(self) -> str:
        """Итоговый статус без учёта мест (места считает отчёт)."""
        if self.paused:
            return "—"
        if self.is_out:
            return "Выбыл"
        return "В разгоне"


def score_marks(marks) -> Score:
    counts: dict[str, int] = {}
    for mark in marks:
        counts[mark.status] = counts.get(mark.status, 0) + 1

    done = counts.get(constants.DAY_DONE, 0)
    op1 = counts.get(constants.DAY_OP1, 0)
    op0 = counts.get(constants.DAY_OP0, 0)
    chill = counts.get(constants.DAY_CHILL, 0)
    sick = counts.get(constants.DAY_SICK, 0)
    paused = counts.get(constants.DAY_PAUSED, 0)

    return Score(
        points=done + op1,
        days_done=done,
        chill=chill + op0,
        sick=sick,
        late=op1 + op0,
        paused=paused > 0,
    )


def score_participation(participation: ParticipantPeriod) -> Score:
    score = score_marks(participation.day_marks.all())
    return replace(score, activity_points=participation.activities.count())


def period_table(period) -> list[tuple[ParticipantPeriod, Score, int | None]]:
    """Строки таблицы периода: участие, счёт, место (1–3 или None).

    Места делятся при равенстве баллов; выбывшие и участники на паузе
    мест не занимают.
    """
    participations = (
        period.participants.select_related("participant")
        .prefetch_related("day_marks")
        .all()
    )

    rows = [(pp, score_participation(pp)) for pp in participations]

    active_points = sorted(
        {score.total for _, score in rows if not score.paused and not score.is_out},
        reverse=True,
    )
    places = {points: index + 1 for index, points in enumerate(active_points[:3])}

    result = []
    for participation, score in rows:
        place = None
        if not score.paused and not score.is_out:
            place = places.get(score.total)
        result.append((participation, score, place))

    result.sort(key=lambda row: (-row[1].total, str(row[0].participant)))
    return result
