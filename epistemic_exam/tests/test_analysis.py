"""Проверки показателей общего блока и статистических тестов. Запуск: python tests/test_analysis.py."""
import sys
from pathlib import Path

import numpy as np
import pandas as pd
from scipy import stats

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'analysis'))
import analyze


def test_common_block_metrics():
    frame = pd.DataFrame([
        ('s', 'a', 'easy_start', 1, 'easy', 100, 0, 1),
        ('s', 'a', 'easy_start', 2, 'easy', 80, 1, 1),
        ('s', 'a', 'easy_start', 2, 'hard', 60, 0, 1),
        ('s', 'a', 'easy_start', 2, 'trick', 100, 0, 1),
        ('s', 'a', 'easy_start', 2, 'hard', 0, 0, 0),
    ], columns=['session_code', 'participant_code', 'treatment', 'block', 'difficulty',
                'confidence', 'is_correct', 'answered'])
    h1 = analyze.block2(frame, ordinary_only=True).iloc[0]
    assert (h1.confidence, h1.accuracy, h1.oc, h1.n) == (70, 50, 20, 2)
    assert np.isclose(h1.brier, .20)
    assert analyze.block2(frame, ordinary_only=False).iloc[0].n == 3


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
    test_common_block_metrics()
    test_mean_inference()
    print('Проверки анализа пройдены.')
