"""Сценарная мощность H1–H3 при параметрах синтетического генератора."""
import argparse

import numpy as np

from analyze import block2, confidence_by_correctness, mean_test
from simulate import simulate_export


def run(sample_size, repetitions):
    rejected = []
    for seed in range(repetitions):
        sample = simulate_export(sample_size, seed)
        h1 = block2(sample, ordinary_only=True)
        h2 = block2(sample, ordinary_only=False)
        easy = h2[h2.treatment.eq('easy_start')]
        hard = h2[h2.treatment.eq('hard_start')]
        rejected.append([
            mean_test((h1.oc,), 'greater')[3] < .05,
            mean_test((easy.confidence, hard.confidence), 'greater')[3] < .05,
            mean_test((confidence_by_correctness(sample).confidence_gap,), 'greater')[3] < .05,
        ])
    return np.mean(rejected, axis=0)


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--size', type=int, default=30)
    parser.add_argument('--reps', type=int, default=500)
    args = parser.parse_args()
    if args.size < 4 or args.reps < 1:
        parser.error('Нужны как минимум четыре участника и один повтор.')
    print('Доля отклонений H1, H2, H3:', run(args.size, args.reps))
