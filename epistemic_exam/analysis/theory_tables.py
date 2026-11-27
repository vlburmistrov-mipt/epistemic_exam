"""Расчёты для раздела 5: таблицы формируются здесь, а не переписываются вручную.

Запуск: python analysis/theory_tables.py
Результат записывается в paper/generated/.
"""
import sys
from pathlib import Path

import numpy as np
from scipy import optimize, stats

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / 'otree_project' / 'epistemic_exam'))
import logic  # noqa: E402

OUT = ROOT / 'paper' / 'generated'
N = logic.NUM_QUESTIONS
E = logic.ENDOWMENT


def comma(x, digits=2):
    return f'{x:.{digits}f}'.replace('.', ',').replace('-', '−')


def s_right(c):
    return 100 - 400 * (1 - c) ** 2


def s_wrong(c):
    return 100 - 400 * c**2


def crra_report(p, r, wealth):
    """Оптимальная уверенность при CRRA-полезности u(x) = x^(1-r)/(1-r)."""

    def foc(c):
        w1 = wealth + s_right(c)
        w0 = wealth + s_wrong(c)
        return p * (1 - c) * w1 ** (-r) - (1 - p) * c * w0 ** (-r)

    return optimize.brentq(foc, 0.5, 0.999999)


def loss_averse_report(p, lam):
    """Оптимум при неприятии потерь и оценке каждого вопроса по отдельности."""
    odds = p / (lam * (1 - p))
    return max(0.5, odds / (1 + odds))


def risk_table():
    probabilities = (0.6, 0.7, 0.8, 0.9)
    rows = [
        ('CRRA, $r = 0{,}5$', [crra_report(p, 0.5, E) for p in probabilities]),
        ('CRRA, $r = 1$', [crra_report(p, 0.999999, E) for p in probabilities]),
        ('CRRA, $r = 2$', [crra_report(p, 2, E) for p in probabilities]),
        ('Неприятие потерь, $\\lambda = 1{,}5$', [loss_averse_report(p, 1.5) for p in probabilities]),
        ('Неприятие потерь, $\\lambda = 2$', [loss_averse_report(p, 2) for p in probabilities]),
    ]
    lines = [
        r'\begin{tabular}{lcccc}',
        r'\toprule',
        r'Предпочтения & $p = 60\%$ & $p = 70\%$ & $p = 80\%$ & $p = 90\%$ \\',
        r'\midrule',
    ]
    for label, reports in rows:
        lines.append(label + ' & ' + ' & '.join(comma(100 * c, 1) + r'\%' for c in reports) + r' \\')
    lines += [r'\bottomrule', r'\end{tabular}']
    (OUT / 'risk.tex').write_text('\n'.join(lines) + '\n', encoding='utf-8')
    return rows


def scenario_table():
    scenarios = [
        ('Всегда 50\\%, точность 50\\%', 0.5, 0.50),
        ('Калиброван: $c = p = 70\\%$', 0.7, 0.70),
        ('Калиброван: $c = p = 85\\%$', 0.85, 0.85),
        ('Завышает: $c = 90\\%$, $p = 60\\%$', 0.6, 0.90),
        ('Занижает: $c = 60\\%$, $p = 80\\%$', 0.8, 0.60),
        ('Всегда 100\\%, точность 70\\%', 0.7, 1.00),
        ('Всегда 100\\%, точность 50\\%', 0.5, 1.00),
    ]
    lines = [
        r'\begin{tabular}{lrrrr}',
        r'\toprule',
        r'Поведение & $\mathbb{E}S$ на вопрос & Итог в среднем & СО итога & $\Pr(\text{итог} < 0)$ \\',
        r'\midrule',
    ]
    results = []
    for label, p, c in scenarios:
        right, wrong = s_right(c), s_wrong(c)
        mean = p * right + (1 - p) * wrong
        sd = abs(right - wrong) * np.sqrt(p * (1 - p) * N)
        # Точная вероятность: итог определяется числом верных ответов k ~ Bin(N, p).
        k = np.arange(N + 1)
        totals = E + k * right + (N - k) * wrong
        ruin = stats.binom.pmf(k, N, p)[totals < 0].sum()
        results.append((label, mean, E + N * mean, sd, ruin))
        ruin_text = r'$<10^{-6}$' if ruin < 1e-6 else comma(ruin, 3 if ruin < 0.01 else 2)
        lines.append(
            f'{label} & {comma(mean, 1)} & {comma(E + N * mean, 0)} & {comma(sd, 0)} & {ruin_text} \\\\'
        )
    lines += [r'\bottomrule', r'\end{tabular}']
    (OUT / 'scenarios.tex').write_text('\n'.join(lines) + '\n', encoding='utf-8')
    return results


def bonus_optimum():
    """Какая оценка числа верных ответов максимизирует средний бонус при k ~ Bin(12, p)."""
    n = logic.QUESTIONS_PER_BLOCK
    k = np.arange(n + 1)
    rows = []
    for p in (0.4, 0.5, 0.6, 0.7, 0.8, 0.9):
        pmf = stats.binom.pmf(k, n, p)
        expected = [sum(pmf[i] * logic.bonus(e, i) for i in k) for e in k]
        rows.append((p, n * p, int(np.argmax(expected)), max(expected)))
    return rows


def bank_table():
    """Банк вопросов для приложения А текста проекта (из того же файла, что и в приложении)."""
    bank = logic.load_bank(ROOT / 'otree_project' / 'epistemic_exam' / 'questions.csv')
    names = dict(easy='Лёгкие вопросы', hard='Трудные вопросы', trick='Вопросы с подвохом')

    def tex(text):
        return text.replace('%', r'\%').replace('&', r'\&')

    def rows(items):
        return [
            f"{q['q_id']} & {tex(q['text'])} & {tex(q['correct'])} & {tex(q['wrong'])} & {tex(q['note'])} \\\\"
            for q in items
        ]

    lines = [
        r'\begin{longtable}{@{}lP{4.2cm}P{2.6cm}P{2.6cm}P{3.3cm}@{}}',
        r'\toprule',
        r'ID & Вопрос & Верный ответ & Неверный ответ & Основание \\',
        r'\midrule',
        r'\endhead',
    ]
    for difficulty, name in names.items():
        lines.append(r'\multicolumn{5}{l}{\textbf{' + name + r'}} \\')
        lines += rows([q for q in bank if q['difficulty'] == difficulty and q['active'] == 1])
        lines.append(r'\addlinespace')
    lines.append(r'\multicolumn{5}{l}{\textbf{Резерв для замены после пилота}} \\')
    lines += rows([q for q in bank if q['active'] == 0])
    lines += [r'\bottomrule', r'\end{longtable}']
    (OUT / 'bank.tex').write_text('\n'.join(lines) + '\n', encoding='utf-8')


def numeric_checks():
    """Проверка утверждений раздела 5 численно."""
    checks = []
    # Предложение 1: максимум ожидаемых очков при c = p.
    grid = np.linspace(0.5, 1, 501)
    for p in (0.5, 0.6, 0.73, 0.9, 1.0):
        best = grid[np.argmax(p * s_right(grid) + (1 - p) * s_wrong(grid))]
        checks.append(abs(best - p) < 1e-9)
    # Потеря от искажения равна 400 (c - p)^2.
    for p, c in ((0.6, 0.9), (0.8, 0.6), (0.7, 0.75)):
        loss = (p * s_right(p) + (1 - p) * s_wrong(p)) - (p * s_right(c) + (1 - p) * s_wrong(c))
        checks.append(abs(loss - 400 * (c - p) ** 2) < 1e-9)
    # Сдвиг всех оценок на OC даёт выигрыш 400 OC^2 на вопрос, если шкала не обрезает оценки.
    rng = np.random.default_rng(1)
    c = rng.uniform(0.6, 0.9, 400)
    y = (rng.random(400) < 0.65).astype(float)
    oc = (c - y).mean()
    gain = (400 * (y - c) ** 2 - 400 * (y - (c - oc)) ** 2).mean()
    checks.append(abs(gain - 400 * oc**2) < 1e-9)
    return all(checks)


def main():
    OUT.mkdir(parents=True, exist_ok=True)
    print('Численные проверки раздела 5:', 'пройдены' if numeric_checks() else 'ОШИБКА')
    bank_table()
    print('Искажение отчётов:')
    for label, reports in risk_table():
        print(' ', label, [round(100 * c, 1) for c in reports])
    print('Сценарии (название, E[S], итог, СО, вероятность итога < 0):')
    for row in scenario_table():
        print(' ', row[0], round(row[1], 1), round(row[2]), round(row[3]), f'{row[4]:.2e}')
    print('Оптимальная оценка числа верных ответов (p, 12p, оптимум, средний бонус):')
    for p, mean, best, value in bonus_optimum():
        print(' ', p, round(mean, 1), best, round(value, 1))


if __name__ == '__main__':
    main()
