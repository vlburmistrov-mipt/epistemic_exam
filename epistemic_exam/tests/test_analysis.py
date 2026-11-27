"""Проверки показателей до и после сводки. Запуск: python tests/test_analysis.py."""
import sys
from pathlib import Path

import numpy as np
import pandas as pd
from scipy import stats

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'analysis'))
import analyze


def test_period_and_direction():
    rows = [
        ('a', 'feedback', 1, 'easy', 80, 1, 1),
        ('a', 'feedback', 1, 'hard', 60, 0, 1),
        ('a', 'feedback', 1, 'trick', 100, 0, 1),
        ('a', 'feedback', 2, 'easy', 60, 1, 1),
        ('a', 'feedback', 3, 'hard', 0, 0, 0),
        ('b', 'control', 2, 'hard', 80, 1, 1),
    ]
    frame = pd.DataFrame(rows, columns=['participant_code', 'treatment', 'block', 'difficulty',
                                       'confidence', 'is_correct', 'answered'])
    samples = analyze.primary_statistics(frame)
    assert samples['H1'][0].tolist() == [20]
    assert samples['H2'][0].tolist() == [80]
    assert [s.tolist() for s in samples['H3']] == [[40], [20]]
    result, adjusted, _ = analyze.primary_tests(frame)
    assert result['H3'][0] == 20 and np.isnan(adjusted['H3'])


def test_mean_inference():
    a = pd.Series([11., 4., 9., 3.])
    b = pd.Series([22., 9., 11.])
    for samples, reference, tail in [
        ((a,), stats.ttest_1samp(a, 0), 'greater'),
        ((a, b), stats.ttest_ind(a, b, equal_var=False), 'less'),
    ]:
        estimate, low, high, p = analyze.mean_test(samples, tail)
        assert np.allclose([low, high], reference.confidence_interval())
        assert np.isclose(p, reference.pvalue / 2)
        assert low < estimate < high


if __name__ == '__main__':
    test_period_and_direction()
    test_mean_inference()
    print('Проверки анализа пройдены.')
