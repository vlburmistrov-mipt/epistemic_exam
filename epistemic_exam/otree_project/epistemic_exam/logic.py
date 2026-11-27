"""Логика эксперимента без зависимости от oTree.

Здесь собрано всё, что определяет выигрыш участника и расписание вопросов.
Модуль импортируется и приложением, и скриптами анализа, поэтому правила
начисления очков заданы ровно в одном месте.
"""
import csv
from pathlib import Path

CONFIDENCE_LEVELS = list(range(50, 105, 5))
DIFFICULTIES = ('easy', 'hard', 'trick')
NUM_BLOCKS = 3
PER_DIFFICULTY_PER_BLOCK = 4
QUESTIONS_PER_BLOCK = PER_DIFFICULTY_PER_BLOCK * len(DIFFICULTIES)
NUM_QUESTIONS = NUM_BLOCKS * QUESTIONS_PER_BLOCK
ENDOWMENT = 100 * NUM_QUESTIONS  # 3600: см. раздел 5.4 текста проекта

BANDS = ((50, 60), (65, 75), (80, 90), (95, 100))


def score(confidence, correct):
    """Очки за вопрос: S = 100 - 400 * (y - c)^2, где c = confidence / 100."""
    if confidence not in CONFIDENCE_LEVELS:
        raise ValueError(f'недопустимая уверенность: {confidence}')
    miss = 100 - confidence if correct else confidence
    return 100 - miss * miss // 25


def bonus(estimate, actual):
    """Бонус за оценку числа верных ответов в блоке (не ниже нуля)."""
    return max(0, 100 - 10 * (estimate - actual) ** 2)


def load_bank(path):
    """Читает банк вопросов. Резервные вопросы (active=0) тоже попадают в список."""
    with Path(path).open(encoding='utf-8', newline='') as f:
        bank = list(csv.DictReader(f))
    for q in bank:
        q['active'] = int(q['active'])
    return bank


def active_questions(bank):
    """Возвращает активные вопросы и проверяет, что банк пригоден для эксперимента."""
    active = [q for q in bank if q['active'] == 1]
    ids = [q['q_id'] for q in bank]
    if len(ids) != len(set(ids)):
        raise ValueError('в банке есть повторяющиеся q_id')
    needed = NUM_BLOCKS * PER_DIFFICULTY_PER_BLOCK
    for difficulty in DIFFICULTIES:
        found = sum(q['difficulty'] == difficulty for q in active)
        if found != needed:
            raise ValueError(
                f'нужно {needed} активных вопросов типа {difficulty}, найдено {found}'
            )
    for q in active:
        if q['correct'] == q['wrong']:
            raise ValueError(f"одинаковые варианты в вопросе {q['q_id']}")
    return active


def balanced_treatments(n, rng):
    """Случайно делит n участников на две группы, различающиеся не более чем на 1."""
    treatments = ['feedback', 'control'] * (n // 2)
    if n % 2:
        treatments.append(rng.choice(['feedback', 'control']))
    rng.shuffle(treatments)
    return treatments


def build_schedule(active, rng):
    """Расписание одного участника.

    Вопросы каждого типа случайно раздаются по блокам поровну, поэтому состав
    блоков одинаков, а привязка конкретного вопроса к блоку случайна.
    Порядок внутри блока и порядок вариантов тоже случайны.
    """
    blocks = [[] for _ in range(NUM_BLOCKS)]
    for difficulty in DIFFICULTIES:
        items = [q for q in active if q['difficulty'] == difficulty]
        rng.shuffle(items)
        for b in range(NUM_BLOCKS):
            start = b * PER_DIFFICULTY_PER_BLOCK
            blocks[b].extend(items[start:start + PER_DIFFICULTY_PER_BLOCK])
    schedule = []
    for b, items in enumerate(blocks, start=1):
        rng.shuffle(items)
        for position, q in enumerate(items, start=1):
            schedule.append(
                dict(
                    q_id=q['q_id'],
                    block=b,
                    position=position,
                    correct_option=rng.randint(0, 1),
                )
            )
    return schedule


def recalibration_gain(rows):
    """Сколько очков дал бы сдвиг всех оценок на величину завышения (OC).

    rows: список пар (уверенность в процентах, верен ли ответ).
    Без ограничения шкалы выигрыш равен 400 * OC^2 на вопрос; здесь сдвинутая
    уверенность обрезается до [50, 100], поэтому считаем напрямую.
    """
    if not rows:
        return 0
    mean_conf = sum(c for c, _ in rows) / len(rows)
    accuracy = 100 * sum(y for _, y in rows) / len(rows)
    delta = mean_conf - accuracy

    def exact(c, y):
        miss = 100 - c if y else c
        return 100 - miss * miss / 25

    gain = sum(
        exact(min(100, max(50, c - delta)), y) - exact(c, y) for c, y in rows
    )
    return max(0, round(gain))


def summarize(rows):
    """Сводка для экранов обратной связи и анализа.

    rows: список пар (уверенность в процентах, верен ли ответ) только по
    отвеченным вопросам.
    """
    n = len(rows)
    correct = sum(y for _, y in rows)
    mean_conf = sum(c for c, _ in rows) / n if n else 0
    accuracy = 100 * correct / n if n else 0
    bands = []
    for low, high in BANDS:
        inside = [(c, y) for c, y in rows if low <= c <= high]
        if inside:
            bands.append(
                dict(
                    label=f'{low}–{high}%',
                    n=len(inside),
                    stated=round(sum(c for c, _ in inside) / len(inside)),
                    actual=round(100 * sum(y for _, y in inside) / len(inside)),
                )
            )
    return dict(
        n=n,
        correct=correct,
        mean_conf=round(mean_conf),
        accuracy=round(accuracy),
        oc=round(mean_conf - accuracy),
        oc_abs=abs(round(mean_conf - accuracy)),
        overestimated=mean_conf - accuracy >= 0.5,
        underestimated=mean_conf - accuracy <= -0.5,
        points=sum(score(c, y) for c, y in rows),
        gain=recalibration_gain(rows),
        bands=bands,
    )


def signed(value):
    """Число со знаком для показа участнику: +84, −156, 0."""
    if value > 0:
        return f'+{value}'
    if value < 0:
        return f'−{-value}'
    return '0'
