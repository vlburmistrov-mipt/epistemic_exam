"""Анализ плоской выгрузки oTree для протокола с отзывом."""
import argparse
import sys
from pathlib import Path

import numpy as np
import pandas as pd
from scipy import stats

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'otree_project' / 'epistemic_exam'))
import logic

PERSON = ['session_code', 'participant_code']
REQUIRED = {*PERSON, 'treatment', 'round', 'block', 'position', 'q_id', 'difficulty',
            'answered', 'confidence', 'is_correct', 'is_withdrawn', 'raw_score',
            'final_score', 'total_points'}


def load(path, session=None):
    data = pd.read_csv(path, dtype={'session_code': str, 'participant_code': str})
    if session is not None:
        data = data[data.session_code.eq(session)]
        if data.empty:
            raise ValueError(f'Код сессии отсутствует в экспорте: {session}')
    return data


def mean_test(samples, alternative):
    """Среднее или разность средних, двусторонний 95% ДИ и односторонний p."""
    means = [sample.mean() for sample in samples]
    effect = means[0] if len(samples) == 1 else means[0] - means[1]
    missing = (effect, np.nan, np.nan, np.nan)
    if any(len(sample) < 2 for sample in samples):
        return missing
    variance_terms = [sample.var() / len(sample) for sample in samples]
    variance = sum(variance_terms)
    if variance == 0:
        return missing
    degrees = variance**2 / sum(
        term**2 / (len(sample) - 1) for term, sample in zip(variance_terms, samples)
    )
    se = np.sqrt(variance)
    margin = stats.t.ppf(0.975, degrees) * se
    statistic = effect / se
    p = stats.t.cdf(statistic, degrees) if alternative == 'less' else stats.t.sf(statistic, degrees)
    return effect, effect - margin, effect + margin, p


def md_table(table):
    header = '| ' + ' | '.join(str(c) for c in table.columns) + ' |'
    rule = '|' + '---|' * len(table.columns)
    rows = ['| ' + ' | '.join(str(v) for v in row) + ' |' for row in table.itertuples(index=False)]
    return '\n'.join([header, rule, *rows])


def metrics(answers, keys):
    table = answers.assign(brier=(answers.confidence / 100 - answers.is_correct)**2)
    summary = table.groupby(keys).agg(
        n=('is_correct', 'size'), confidence=('confidence', 'mean'),
        accuracy=('is_correct', 'mean'), brier=('brier', 'mean'),
    )
    summary['accuracy'] *= 100
    summary['oc'] = summary.confidence - summary.accuracy
    return summary


def block2(data, ordinary_only):
    """Одна строка на участника с полными ответами в целевом наборе."""
    answers = data[data.block.eq(2) & data.answered.eq(1)]
    if ordinary_only:
        answers = answers[answers.difficulty.isin(['easy', 'hard'])]
    return metrics(answers, [*PERSON, 'treatment']).reset_index()


def withdrawal_data(data):
    comparisons = []
    for key, answers in data[data.block.eq(3)].groupby(PERSON):
        rows = [
            (row.position, row.confidence if row.answered else None, row.raw_score, row.is_withdrawn)
            for row in answers.itertuples(index=False)
        ]
        comparison = logic.withdrawal_comparison(rows)
        original_total = logic.ENDOWMENT + data.loc[
            data.session_code.eq(key[0]) & data.participant_code.eq(key[1]), 'raw_score'
        ].sum()
        comparisons.append(dict(zip(PERSON, key), **comparison,
                                total_gain=max(0, original_total + comparison['manual'] - comparison['raw'])
                                           - max(0, original_total)))
    return pd.DataFrame(comparisons, columns=[*PERSON, 'raw', 'manual', 'automatic', 'overlap', 'total_gain'])


def report(data, out):
    missing = REQUIRED - set(data)
    if missing:
        raise ValueError('Выгрузка должна быть из новой версии oTree. Нет столбцов: ' + ', '.join(sorted(missing)))
    if not data.treatment.isin(logic.TREATMENTS).all():
        raise ValueError('В выгрузке есть сессии другого протокола. Выберите новую через --session.')
    if data.duplicated([*PERSON, 'round']).any():
        raise ValueError('Выгрузка содержит повторные строки для одного раунда.')
    if data.session_code.nunique() != 1:
        raise ValueError('Для анализа выберите одну сессию через --session.')
    people = data.groupby(PERSON)
    joined = people.answered.max().eq(1)
    finished = people.total_points.count().eq(1)
    rows = data.join(finished.rename('finished'), on=PERSON)
    completed = rows[rows.finished]
    if len(completed) != logic.NUM_QUESTIONS * finished.sum():
        raise ValueError('Для завершившего участника отсутствуют строки раундов.')
    expected_scores = completed.raw_score.where(completed.is_withdrawn.eq(0), 0)
    if not completed.final_score.eq(expected_scores).all():
        raise ValueError('Итоговые очки расходятся с исходными очками и отметками отзыва.')
    if not completed[completed.block.eq(3)].groupby(PERSON).is_withdrawn.sum().eq(logic.WITHDRAW_COUNT).all():
        raise ValueError('Для завершившего участника нужно ровно три отзыва в третьем блоке.')
    answers = rows[rows.answered.eq(1)]
    desc = metrics(answers, ['treatment', 'block', 'difficulty']).reset_index()
    assigned = people.treatment.first().to_frame().assign(started=joined, completed=finished)
    counts = assigned.groupby('treatment').agg(assigned=('started', 'size'),
                                               answered_any=('started', 'sum'), completed=('completed', 'sum'))
    labels = ['# Эпистемический экзамен', '']
    if data.session_code.str.startswith('synthetic').all():
        labels += ['Демонстрация на синтетических данных.', '']
    labels += ['## Участие', '', md_table(counts.reset_index()), '',
               '## Ответы по блокам, группам и типам', '',
               'Уверенность и точность в процентах, OC в процентных пунктах. '
               'Таблица описывает полные ответы, взвешенные поровну.', '',
               md_table(desc.round(3)), '']
    # Ответы блока 2 сохраняются и у тех, кто не дошёл до финала.
    h1 = block2(rows, ordinary_only=True)
    estimate, low, high, p = mean_test((h1.oc,), 'greater')
    wilcoxon = (stats.wilcoxon(h1.oc, alternative='greater').pvalue
                if len(h1) >= 2 and h1.oc.ne(0).any() else np.nan)
    labels += ['## H1. Завышение на обычных вопросах блока 2', '',
               f'Участников {len(h1)}. Уверенность {h1.confidence.mean():.2f}%, точность {h1.accuracy.mean():.2f}%. '
               f'OC {estimate:+.2f} п.п., двусторонний 95% ДИ [{low:.2f}; {high:.2f}]. '
               f'Односторонний t-тест p={p:.4g}, Уилкоксон p={wilcoxon:.4g}. '
               f'Средний Brier Score {h1.brier.mean():.4f}.', '']
    h2 = block2(rows, ordinary_only=False)
    easy = h2[h2.treatment.eq('easy_start')]
    hard = h2[h2.treatment.eq('hard_start')]
    comparison = []
    for metric in ('confidence', 'accuracy', 'oc'):
        diff, low, high, welch = mean_test((easy[metric], hard[metric]), 'greater')
        rank = np.nan
        if metric != 'confidence':
            welch = np.nan
        elif len(easy) and len(hard):
            rank = stats.mannwhitneyu(easy[metric], hard[metric], alternative='greater').pvalue
        comparison.append([metric, easy[metric].mean(), hard[metric].mean(), diff, low, high, welch, rank])
    labels += ['## H2. Перенос уверенности на общий блок 2', '',
               f'Участников easy_start: {len(easy)}, hard_start: {len(hard)}.',
               'Разность в п.п. считается как easy_start минус hard_start. '
               'Формальные тесты относятся к уверенности. Точность и OC приводятся как описательные показатели.',
               '', md_table(pd.DataFrame(comparison, columns=[
                   'Показатель', 'easy_start', 'hard_start', 'Разница', 'ДИ нижний',
                   'ДИ верхний', 'p Уэлча', 'p Манна–Уитни']).round(4)), '']
    pairs = withdrawal_data(completed)
    # При равномерном отзыве каждый балл остаётся с вероятностью 9/12,
    # в том числе нулевой балл пропуска. Сравнение до отсечения выплаты.
    retained_fraction = 1 - logic.WITHDRAW_COUNT / logic.QUESTIONS_PER_BLOCK
    pairs['random_expected'] = retained_fraction * pairs.raw
    pairs['manual_vs_random'] = pairs.manual - pairs.random_expected
    pairs['automatic_vs_manual'] = pairs.automatic - pairs.manual
    labels += ['## Отзыв в блоке 3', '',
               f'Участников {len(pairs)}. Средние очки без отзыва {pairs.raw.mean():.2f}, '
               f'при случайном отзыве {pairs.random_expected.mean():.2f}, '
               f'при ручном {pairs.manual.mean():.2f}, при автоматическом {pairs.automatic.mean():.2f}.',
               f'Изменение итоговых очков относительно отсутствия отзыва {pairs.total_gain.mean():+.2f}.', '']
    for title, differences in (
        ('H3. Ручной отзыв минус случайный', pairs.manual_vs_random),
        ('H4. Автоматический отзыв минус ручной', pairs.automatic_vs_manual),
    ):
        effect, low, high, p = mean_test((differences,), 'greater')
        labels.append(f'{title}. Разница {effect:+.2f} очка, 95% ДИ [{low:.2f}; {high:.2f}], '
                      f'парный односторонний t-тест p={p:.4g}.')
    labels += ['', f'Совпало {100 * pairs.overlap.mean() / logic.WITHDRAW_COUNT:.1f}% позиций. '
               f'Полное совпадение у {pairs.overlap.eq(logic.WITHDRAW_COUNT).sum()} из {len(pairs)} участников.', '']
    block3 = completed[completed.block.eq(3) & completed.answered.eq(1)]
    by_type = block3.groupby(['treatment', 'difficulty'])
    errors = block3[block3.is_correct.eq(0)].groupby(['treatment', 'difficulty']).is_withdrawn.agg(
        errors='size', withdrawn_errors='sum')
    review = by_type.is_withdrawn.agg(answers='size', withdrawn='sum').join(errors).fillna(0)
    review['retained_errors'] = review.errors - review.withdrawn_errors
    review['pct_errors_withdrawn'] = 100 * review.withdrawn_errors / review.errors.replace(0, np.nan)
    labels += ['Доля отозванных ошибок рассчитана среди полных неверных ответов этого типа.', '', md_table(review.reset_index().round(2)), '',
               'nan означает, что оценка недоступна либо тест к показателю не применяется.']
    out.mkdir(parents=True, exist_ok=True)
    h1.to_csv(out / 'h1_participants.csv', index=False)
    h2.to_csv(out / 'h2_participants.csv', index=False)
    pairs.to_csv(out / 'withdrawal_participants.csv', index=False)
    result = '\n'.join(labels) + '\n'
    (out / 'results.md').write_text(result, encoding='utf-8')
    return result


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('export', type=Path)
    parser.add_argument('--session')
    parser.add_argument('--out', type=Path, default=Path('results'))
    args = parser.parse_args()
    try:
        print(report(load(args.export, args.session), args.out))
    except ValueError as error:
        parser.error(str(error))
