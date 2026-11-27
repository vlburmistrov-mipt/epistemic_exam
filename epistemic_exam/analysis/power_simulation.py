"""Мощность трёх запланированных проверок при предположениях simulate.py."""
import sys
from pathlib import Path

import numpy as np

from analyze import primary_tests
from simulate import simulate_export

OUT = Path(__file__).resolve().parents[1] / 'paper/generated/power.tex'


def main(reps):
    lines = [r'\begin{tabular}{rrrr}\toprule', r'Участники & H1 & H2 & H3 \\\midrule']
    for n in (20, 30, 40):
        rejected = []
        for seed in range(reps):
            sample = simulate_export(n, 10000 * n + seed)
            _, adjusted, _ = primary_tests(sample)
            rejected.append([adjusted[name] < .05 for name in ('H1', 'H2', 'H3')])
        powers = [f'{v:.2f}'.replace('.', ',') for v in np.mean(rejected, axis=0)]
        lines.append(' & '.join([str(n), *powers]) + r' \\')
    lines += [r'\bottomrule\end{tabular}', r'\quad ' + f'({reps} симуляций на строку)']
    OUT.write_text('\n'.join(lines) + '\n', encoding='utf-8')


if __name__ == '__main__':
    main(int(sys.argv[1]) if len(sys.argv) > 1 else 500)
