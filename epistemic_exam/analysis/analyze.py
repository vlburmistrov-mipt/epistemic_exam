"""Анализ плоской выгрузки oTree для протокола из двух блоков."""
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
            'answered', 'confidence', 'is_correct', 'raw_score', 'total_points'}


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


def confidence_by_correctness(data):
    """Сравнение уверенности в верных и неверных ответах одного участника."""
    answers = data[data.block.eq(2) & data.answered.eq(1)]
    by_outcome = answers.groupby([*PERSON, 'treatment', 'is_correct']).confidence.agg(['mean', 'size'])
    columns = pd.MultiIndex.from_product([['mean', 'size'], [1, 0]])
    summary = by_outcome.unstack('is_correct').reindex(columns=columns)
    summary.columns = ['correct_confidence', 'incorrect_confidence', 'n_correct', 'n_incorrect']
    summary = summary.dropna(subset=['correct_confidence', 'incorrect_confidence']).reset_index()
    summary[['n_correct', 'n_incorrect']] = summary[['n_correct', 'n_incorrect']].astype(int)
    summary['confidence_gap'] = summary.correct_confidence - summary.incorrect_confidence
    return summary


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
    if not data['round'].between(1, logic.NUM_QUESTIONS).all() or not data.block.isin([1, 2]).all():
        raise ValueError('Анализатор рассчитан на новый протокол из 24 вопросов и двух блоков.')
    people = data.groupby(PERSON)
    joined = people.answered.max().eq(1)
    finished = people.total_points.count().eq(1)
    rows = data.join(finished.rename('finished'), on=PERSON)
    completed = rows[rows.finished]
    if len(completed) != logic.NUM_QUESTIONS * finished.sum():
        raise ValueError('Для завершившего участника отсутствуют строки раундов.')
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
    h3 = confidence_by_correctness(rows)
    estimate, low, high, p = mean_test((h3.confidence_gap,), 'greater')
    labels += ['## H3. Уверенность в верных и неверных ответах', '',
               f'Участников с обоими типами ответов в блоке 2: {len(h3)} из {len(h2)}.',
               f'Средняя уверенность в верных ответах {h3.correct_confidence.mean():.2f}%, '
               f'в неверных {h3.incorrect_confidence.mean():.2f}%. '
               f'Разность {estimate:+.2f} п.п., 95% ДИ [{low:.2f}; {high:.2f}]. '
               f'Односторонний парный t-тест p={p:.4g}.', '',
               'nan означает, что оценка недоступна либо тест к показателю не применяется.']
    out.mkdir(parents=True, exist_ok=True)
    h1.to_csv(out / 'h1_participants.csv', index=False)
    h2.to_csv(out / 'h2_participants.csv', index=False)
    h3.to_csv(out / 'h3_participants.csv', index=False)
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
