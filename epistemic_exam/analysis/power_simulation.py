"""Мощность тестов при разном числе участников (таблица в разделе 5.6).

Запуск: python analysis/power_simulation.py [число_повторов]
Результат записывается в paper/generated/power.tex.
"""
import sys
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path

import numpy as np
from scipy import stats

sys.path.insert(0, str(Path(__file__).resolve().parent))
from analyze import holm, primary_pvalues, primary_statistics  # noqa: E402
from simulate import simulate_export  # noqa: E402

ALPHA = 0.05
SIZES = (16, 20, 24, 30, 40)
OUT = Path(__file__).resolve().parent.parent / 'paper' / 'generated' / 'power.tex'


def one_run(args):
    n, seed, effect, feedback_effect = args
    statistics = primary_statistics(
        simulate_export(n, seed, effect=effect, feedback_effect=feedback_effect)
    )
    pvalues = primary_pvalues(statistics)
    adjusted = holm(pvalues)
    change = statistics['H3']
    oc_p = stats.mannwhitneyu(
        change.loc[change['treatment'] == 'feedback', 'oc'],
        change.loc[change['treatment'] == 'control', 'oc'],
        alternative='less',
    ).pvalue
    result = {name: adjusted[name] < ALPHA for name in adjusted}
    result['H3_raw'] = pvalues['H3'] < ALPHA
    result['H3_oc_raw'] = oc_p < ALPHA
    return result


def power(n, reps, effect, feedback_effect, pool):
    tasks = [(n, 10_000 * n + seed, effect, feedback_effect) for seed in range(reps)]
    runs = list(pool.map(one_run, tasks, chunksize=20))
    return {key: float(np.mean([run[key] for run in runs])) for key in runs[0]}


def main():
    reps = int(sys.argv[1]) if len(sys.argv) > 1 else 1000
    with ProcessPoolExecutor() as pool:
        base = {n: power(n, reps, 1.0, 5.0, pool) for n in SIZES}
        half = {n: power(n, reps, 0.5, 5.0, pool) for n in SIZES}
        weak = {n: power(n, reps, 1.0, 3.0, pool) for n in SIZES}
        strong = {n: power(n, reps, 1.0, 8.0, pool) for n in SIZES}

    def row(label, table, key):
        cells = ' & '.join(f'{table[n][key]:.2f}'.replace('.', ',') for n in SIZES)
        return f'{label} & {cells} \\\\'

    lines = [
        r'\begin{tabular}{l' + 'c' * len(SIZES) + '}',
        r'\toprule',
        r'Тест и сценарий & ' + ' & '.join(f'$N={n}$' for n in SIZES) + r' \\',
        r'\midrule',
        r'\multicolumn{' + str(len(SIZES) + 1) + r'}{l}{\emph{Эффекты в полную величину, с поправкой Холма}} \\',
        row(r'H1', base, 'H1'),
        row(r'H2a', base, 'H2a'),
        row(r'H2b', base, 'H2b'),
        row(r'H3, $\delta = 3$', weak, 'H3'),
        row(r'H3, $\delta = 5$', base, 'H3'),
        row(r'H3, $\delta = 8$', strong, 'H3'),
        row(r'H4', base, 'H4'),
        r'\midrule',
        r'\multicolumn{' + str(len(SIZES) + 1) + r'}{l}{\emph{Эффекты вдвое меньше, с поправкой Холма}} \\',
        row(r'H1', half, 'H1'),
        row(r'H2a', half, 'H2a'),
        row(r'H2b', half, 'H2b'),
        r'\midrule',
        r'\multicolumn{' + str(len(SIZES) + 1) + r'}{l}{\emph{H3 при $\delta = 5$ без поправки: выбор показателя}} \\',
        row(r'Изменение уверенности', base, 'H3_raw'),
        row(r'Изменение OC', base, 'H3_oc_raw'),
        r'\bottomrule',
        r'\end{tabular}',
    ]
    OUT.parent.mkdir(parents=True, exist_ok=True)
    OUT.write_text('\n'.join(lines) + '\n', encoding='utf-8')
    print('\n'.join(lines))


if __name__ == '__main__':
    main()
