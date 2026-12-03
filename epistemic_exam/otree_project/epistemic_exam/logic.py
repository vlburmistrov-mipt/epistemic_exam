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
ENDOWMENT = 100 * NUM_QUESTIONS  # 3600 очков


def score(confidence, correct):
    """Очки за вопрос: S = 100 - 400 * (y - c)^2, где c = confidence / 100."""
    if confidence not in CONFIDENCE_LEVELS:
        raise ValueError(f'недопустимая уверенность: {confidence}')
    miss = 100 - confidence if correct else confidence
    return 100 - miss * miss // 25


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


TREATMENTS = ('easy_start', 'hard_start')
WITHDRAW_COUNT = 3


def balanced_treatments(n, rng):
    treatments = list(TREATMENTS) * (n // 2)
    if n % 2:
        treatments.append(rng.choice(TREATMENTS))
    rng.shuffle(treatments)
    return treatments


def build_schedule(active, treatment, rng):
    """Общий второй блок и комплементарные первый и третий блоки."""
    pools = {
        kind: sorted((q for q in active if q['difficulty'] == kind), key=lambda q: q['q_id'])
        for kind in DIFFICULTIES
    }
    start, remaining = ('easy', 'hard') if treatment == 'easy_start' else ('hard', 'easy')
    size = PER_DIFFICULTY_PER_BLOCK
    blocks = [
        pools[start][size:] + pools['trick'][size:2 * size],
        [q for kind in DIFFICULTIES for q in pools[kind][:size]],
        pools[remaining][size:] + pools['trick'][2 * size:],
    ]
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


def withdrawal_comparison(rows):
    """Строки: (позиция, уверенность или None, исходный балл, ручной отзыв)."""
    raw = sum(score for _, _, score, _ in rows)
    manual_positions = {position for position, _, _, withdrawn in rows if withdrawn}
    # При равенстве используется исходный случайный порядок показа.
    ranked = sorted(rows, key=lambda row: (row[1] is None, row[1] or 0, row[0]))
    auto = ranked[:WITHDRAW_COUNT]
    auto_positions = {position for position, _, _, _ in auto}
    return dict(
        raw=raw,
        manual=raw - sum(score for position, _, score, _ in rows if position in manual_positions),
        automatic=raw - sum(score for _, _, score, _ in auto),
        overlap=len(auto_positions & manual_positions),
    )


def summarize(rows):
    """Уверенность и точность по полным ответам для отчёта ведущего."""
    n = len(rows)
    correct = sum(y for _, y in rows)
    mean_conf = sum(c for c, _ in rows) / n if n else 0
    accuracy = 100 * correct / n if n else 0
    return dict(
        n=n,
        correct=correct,
        mean_conf=round(mean_conf),
        accuracy=round(accuracy),
        oc=round(mean_conf - accuracy),
    )


def signed(value):
    """Число со знаком для показа участнику: +84, −156, 0."""
    if value > 0:
        return f'+{value}'
    if value < 0:
        return f'−{-value}'
    return '0'
