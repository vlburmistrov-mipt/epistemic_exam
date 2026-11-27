"""Синтетические данные в формате экспорта oTree.

Нужны для двух целей: проверить скрипт анализа до реального эксперимента и
оценить мощность тестов. Это НЕ результаты эксперимента. Все величины эффектов
ниже являются предположениями, их обоснование дано в разделе 5.6 текста проекта.
"""
import random
import sys
from pathlib import Path

import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / 'otree_project' / 'epistemic_exam'))
import logic  # noqa: E402

BANK = logic.load_bank(ROOT / 'otree_project' / 'epistemic_exam' / 'questions.csv')
ACTIVE = logic.active_questions(BANK)

# Предполагаемая средняя точность и превышение уверенности над точностью, п.п.
ACCURACY = dict(easy=85.0, hard=60.0, trick=35.0)
GAP = dict(easy=2.0, hard=10.0, trick=35.0)
ITEM_SD = 8.0          # разброс точности между вопросами одного типа
ABILITY_SD = 5.0       # разброс способностей участников
BIAS_SD = 7.0          # устойчивые различия в уверенности между участниками
NOISE_SD = 10.0        # шум уверенности внутри участника
RESOLUTION = 4.0       # насколько уверенность выше при верном ответе
ESTIMATE_NOISE = 1.0   # шум оценки числа верных ответов, в вопросах


def simulate_export(n, seed, effect=1.0, feedback_effect=5.0, frequency_gap=10.0):
    """Возвращает таблицу с теми же столбцами, что и custom_export приложения.

    effect          множитель при превышении уверенности над точностью;
    feedback_effect снижение уверенности под влиянием сводки, п.п.;
    frequency_gap   насколько оценка числа верных ответов ниже средней уверенности, п.п.
    """
    rng = np.random.default_rng(seed)
    py_rng = random.Random(seed)
    item_accuracy = {
        q['q_id']: ACCURACY[q['difficulty']] + rng.normal(0, ITEM_SD) for q in ACTIVE
    }
    difficulty = {q['q_id']: q['difficulty'] for q in ACTIVE}
    treatments = logic.balanced_treatments(n, py_rng)
    rows = []
    for i in range(n):
        code = f's{i:03d}'
        treatment = treatments[i]
        ability = rng.normal(0, ABILITY_SD)
        bias = rng.normal(0, BIAS_SD)
        risk = int(rng.integers(0, 11))
        total = logic.ENDOWMENT
        block_conf, block_correct = [], 0
        participant_rows = []
        for r, item in enumerate(logic.build_schedule(ACTIVE, py_rng), start=1):
            kind = difficulty[item['q_id']]
            p = np.clip((item_accuracy[item['q_id']] + ability) / 100, 0.02, 0.98)
            correct = int(rng.random() < p)
            # На вопросах с подвохом связь уверенности с верностью обратная.
            sign = -1 if kind == 'trick' else 1
            latent = (
                ACCURACY[kind]
                + effect * GAP[kind]
                + bias
                + rng.normal(0, NOISE_SD)
                + sign * RESOLUTION * (1 if correct else -1)
            )
            if treatment == 'feedback' and item['block'] > 1:
                latent -= feedback_effect
            confidence = int(np.clip(5 * round(latent / 5), 50, 100))
            points = logic.score(confidence, correct == 1)
            total += points
            block_conf.append(confidence)
            block_correct += correct
            estimate = actual = None
            bonus = 0
            if item['position'] == logic.QUESTIONS_PER_BLOCK:
                raw = logic.QUESTIONS_PER_BLOCK * (np.mean(block_conf) - frequency_gap) / 100
                estimate = int(np.clip(round(raw + rng.normal(0, ESTIMATE_NOISE)), 0, 12))
                actual = block_correct
                bonus = logic.bonus(estimate, actual)
                total += bonus
                block_conf, block_correct = [], 0
            participant_rows.append(
                dict(
                    session_code='synthetic',
                    participant_code=code,
                    treatment=treatment,
                    round=r,
                    block=item['block'],
                    position=item['position'],
                    q_id=item['q_id'],
                    difficulty=kind,
                    correct_option=item['correct_option'],
                    choice=item['correct_option'] if correct else 1 - item['correct_option'],
                    confidence=confidence,
                    answered=1,
                    is_correct=correct,
                    points=points,
                    rt_ms=int(rng.integers(3000, 25000)),
                    blur_count=0,
                    estimate=estimate,
                    actual_correct=actual,
                    estimate_bonus=bonus,
                    comp_errors=0,
                    gender='na',
                    study_year=3,
                    risk=risk,
                    used_help=0,
                    total_points=None,
                )
            )
        participant_rows[-1]['total_points'] = max(0, total)
        rows.extend(participant_rows)
    return pd.DataFrame(rows)


if __name__ == '__main__':
    out = Path(sys.argv[1]) if len(sys.argv) > 1 else ROOT / 'analysis' / 'synthetic_export.csv'
    simulate_export(n=30, seed=2026).to_csv(out, index=False)
    print(f'Синтетические данные записаны в {out}')
