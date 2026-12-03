"""Отчёт из Custom export oTree. Одна независимая единица анализа — участник."""
import argparse
import sys
from pathlib import Path

import numpy as np
import pandas as pd
from scipy import stats

from paper_report import build_pdf, results_page

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'otree_project' / 'epistemic_exam'))
import logic

TYPE_NAMES = {'easy': 'Лёгкие', 'hard': 'Трудные', 'trick': 'С подвохом'}
SERIES = ('#2a78d6', '#eb6834', '#1baf7a')


def load(path, session=None):
    data = pd.read_csv(path, dtype={'session_code': str, 'participant_code': str})
    if session is not None:
        data = data[data.session_code.eq(session)]
        if data.empty:
            raise ValueError(f'Код сессии отсутствует в экспорте: {session}')
    return data


def primary_statistics(df):
    answers = df[df.answered.eq(1)].copy()
    answers['gap'] = answers.confidence - 100 * answers.is_correct
    baseline = answers[answers.block.eq(1) & answers.difficulty.isin(['easy', 'hard'])]
    by_type = baseline.pivot_table(index='participant_code', columns='difficulty', values='gap')
    by_type = by_type.reindex(columns=['easy', 'hard'])
    later = answers[answers.block.gt(1)].groupby(['treatment', 'participant_code']).gap.mean().abs()
    conditions = later.index.get_level_values('treatment')
    return {
        'H1': (baseline.groupby('participant_code').gap.mean(),),
        'H2': ((by_type.hard - by_type.easy).dropna(),),
        'H3': (later[conditions == 'feedback'], later[conditions == 'control']),
    }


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


def primary_tests(df):
    samples = primary_statistics(df)
    results = {}
    for name, groups in samples.items():
        results[name] = mean_test(groups, 'less' if name == 'H3' else 'greater')
    # Недоступная проверка сохраняет своё место в заранее заданном семействе.
    ordered = sorted(results, key=lambda name: np.nan_to_num(results[name][3], nan=1))
    adjusted = {}
    maximum = 0
    for rank, name in enumerate(ordered):
        p = results[name][3]
        if pd.isna(p):
            adjusted[name] = np.nan
        else:
            maximum = max(maximum, (len(ordered) - rank) * p)
            adjusted[name] = min(1, maximum)
    return results, adjusted, samples


def plot_calibration(df, path):
    import matplotlib

    matplotlib.use('Agg')
    import matplotlib.pyplot as plt

    colors = {'easy': SERIES[0], 'hard': SERIES[1], 'trick': SERIES[2]}
    markers = {'easy': 'o', 'hard': 's', 'trick': '^'}
    a = df[df['answered'] == 1]
    fig, ax = plt.subplots(figsize=(6.2, 4.3))
    ax.plot([50, 100], [50, 100], color='#8d8c86', lw=1, ls='--', zorder=1)
    ax.text(70, 74, 'идеальная калибровка', color='#52514e', fontsize=8.5, rotation=27, ha='center')
    for kind in TYPE_NAMES:
        part = a[a['difficulty'] == kind]
        by_level = part.groupby(pd.cut(part['confidence'], [49, 60, 75, 90, 100]), observed=True)
        table = by_level.agg(
            stated=('confidence', 'mean'), accuracy=('is_correct', 'mean'), n=('is_correct', 'size')
        )
        table = table[table['n'] >= 15]
        ax.plot(
            table['stated'],
            100 * table['accuracy'],
            color=colors[kind],
            marker=markers[kind],
            ms=7,
            lw=2,
            mec='white',
            mew=1,
            label=TYPE_NAMES[kind],
            zorder=3,
        )
    ax.set_xlim(48, 102)
    ax.set_ylim(0, 102)
    ax.set_xlabel('Указанная уверенность, %')
    ax.set_ylabel('Доля верных ответов, %')
    ax.grid(axis='y', color='#e8e7e2', lw=0.8)
    ax.set_axisbelow(True)
    for side in ('top', 'right'):
        ax.spines[side].set_visible(False)
    ax.legend(frameon=False, loc='upper center', bbox_to_anchor=(0.5, 1.13), ncol=3)
    fig.tight_layout()
    fig.savefig(path, dpi=200)
    plt.close(fig)


def plot_right_wrong(df, path):
    import matplotlib

    matplotlib.use('Agg')
    import matplotlib.pyplot as plt

    a = df[df['answered'] == 1]
    kinds = list(TYPE_NAMES)
    right = [a[(a['difficulty'] == k) & (a['is_correct'] == 1)]['confidence'].mean() for k in kinds]
    wrong = [a[(a['difficulty'] == k) & (a['is_correct'] == 0)]['confidence'].mean() for k in kinds]
    fig, ax = plt.subplots(figsize=(6.2, 3.1))
    y = np.arange(len(kinds))
    for i in y:
        ax.plot([right[i], wrong[i]], [i, i], color='#c9c8c2', lw=2, zorder=1)
    ax.scatter(right, y, s=70, color=SERIES[0], marker='o', edgecolor='white', zorder=3, label='Ответ верный')
    ax.scatter(wrong, y, s=70, color=SERIES[1], marker='s', edgecolor='white', zorder=3, label='Ответ неверный')
    ax.set_yticks(y, [TYPE_NAMES[k] for k in kinds])
    ax.set_ylim(len(kinds) - 0.5, -0.5)
    ax.set_xlabel('Средняя уверенность, %')
    ax.grid(axis='x', color='#e8e7e2', lw=0.8)
    ax.set_axisbelow(True)
    for side in ('top', 'right', 'left'):
        ax.spines[side].set_visible(False)
    ax.tick_params(axis='y', length=0)
    ax.legend(frameon=False, loc='upper center', bbox_to_anchor=(0.5, 1.2), ncol=2)
    fig.tight_layout()
    fig.savefig(path, dpi=200)
    plt.close(fig)


def md_table(table):
    header = '| ' + ' | '.join(str(c) for c in table.columns) + ' |'
    rule = '|' + '---|' * len(table.columns)
    rows = ['| ' + ' | '.join(str(v) for v in row) + ' |' for row in table.itertuples(index=False)]
    return '\n'.join([header, rule, *rows])


def plot_price(answers, path, synthetic):
    """Карточка для семинара. Числитель и знаменатель видны даже в малых сессиях."""
    import matplotlib.pyplot as plt

    at_80 = answers[answers.confidence.eq(80)]
    fig, ax = plt.subplots(figsize=(9, 4.5))
    fig.subplots_adjust(left=.18, right=.83, top=.70, bottom=.20)
    fig.text(.035, .90, 'Что стоит уверенность 80%?', fontsize=24, weight='bold')
    origin = 'Синтетические данные' if synthetic else 'Данные сессии'
    fig.text(.035, .81, f'{origin}  ·  {len(at_80)} ответов с уверенностью 80%  ·  все три блока')
    for y, (kind, name) in enumerate(TYPE_NAMES.items()):
        group = at_80[at_80.difficulty.eq(kind)]
        count = len(group)
        correct = int(group.is_correct.sum())
        if count:
            accuracy = 100 * correct / count
            ax.barh(y, accuracy, height=.42, color='#328479')
            message = f'{correct}/{count}  ·  {group.points.mean():+.1f} очк.'
        else:
            message = 'Нет ответов'
        ax.text(102, y, message, va='center', fontsize=10)
    ax.axvline(80, color='#273f45', ls='--', lw=1)
    ax.set(xlim=(0, 100), ylim=(2.5, -.5), yticks=range(3), yticklabels=TYPE_NAMES.values(),
           xlabel='Доля верных ответов, %')
    ax.set_xticks([0, 20, 40, 60, 80, 100])
    ax.spines[['top', 'right', 'left']].set_visible(False)
    ax.tick_params(axis='y', length=0)
    fig.text(.035, .04, 'Справа — число верных / число ответов и средние очки. Верный ответ приносит 84 очка, ошибка стоит 156.')
    fig.savefig(path, bbox_inches='tight')
    plt.close(fig)


def control_replay(answers):
    gains = []
    control = answers[answers.treatment.eq('control')]
    for _, person in control.groupby('participant_code'):
        responses = person[['confidence', 'is_correct']]
        first = list(responses[person.block.eq(1)].itertuples(index=False, name=None))
        later = list(responses[person.block.gt(1)].itertuples(index=False, name=None))
        comparison = logic.replay(first, later)
        if comparison:
            gains.append(comparison['gain'])
    if not gains:
        return 'В контроле нет участников с полными ответами в обоих периодах.'
    better = sum(g > 0 for g in gains)
    worse = sum(g < 0 for g in gains)
    tied = len(gains) - better - worse
    mean = f'{np.mean(gains):+.1f}'.replace('.', ',')
    return (f'В контроле поправка первого блока дала бы больше очков у {better} из {len(gains)} '
            f'участников, меньше у {worse}, столько же у {tied}. '
            f'Среднее изменение за блоки 2 и 3 составило {mean} очка на человека.')


def report(data, out):
    out.mkdir(parents=True, exist_ok=True)
    finished = data.loc[data.total_points.notna(), 'participant_code']
    df = data[data.participant_code.isin(finished)]
    answers = df[df.answered.eq(1)]
    synthetic = len(data) > 0 and data.session_code.eq('synthetic').all()
    title = 'Демонстрация на синтетических данных' if synthetic else 'Результаты эпистемического экзамена'
    lines = [f'# {title}', '', f'Завершили: {df.participant_code.nunique()}. '
             f'Полных ответов: {len(answers)} из {len(df)}.', '']
    participants = data[['participant_code', 'treatment']].drop_duplicates()
    for condition, name in [('feedback', 'Сводка'), ('control', 'Контроль')]:
        assigned = participants[participants.treatment.eq(condition)]
        group = df[df.treatment.eq(condition)]
        lines.append(f'- {name}: завершили {group.participant_code.nunique()} из {len(assigned)} назначенных; '
                     f'пропусков у завершивших: {group.answered.eq(0).sum()} из {len(group)}.')
    lines.append('')
    results, adjusted, samples = primary_tests(df)
    excluded = df.loc[df.used_help.eq(1), 'participant_code']
    clean = df[~df.participant_code.isin(excluded)].copy()
    clean.loc[clean.blur_count.fillna(0).gt(0), 'answered'] = 0
    _, robust, _ = primary_tests(clean)
    labels = {'H1': 'Среднее завышение до сводки', 'H2': 'Трудные минус лёгкие до сводки',
              'H3': 'Модуль разрыва после первой сводки, сводка минус контроль'}
    rows = []
    for name, (estimate, low, high, p) in results.items():
        rows.append({'Тест': name, 'Показатель': labels[name],
                     'Участников': ' / '.join(str(len(s)) for s in samples[name]),
                     'Эффект, п.п.': estimate, '95% ДИ от': low, 'до': high,
                     'p': p, 'p Холма': adjusted[name], 'p Холма после исключений': robust[name]})
    lines.extend([md_table(pd.DataFrame(rows).round(4).fillna('—')), '',
                  'H3 усредняет по участникам величину |уверенность − точность| за блоки 2–3. '
                  'Отрицательная разность означает меньшую ошибку у группы со сводкой. '
                  'Прочерк означает недостаточно наблюдений или вариации.', ''])
    later = answers[answers.block.gt(1)].groupby(['treatment', 'participant_code']).agg(
        confidence=('confidence', 'mean'), accuracy=('is_correct', 'mean'), points=('points', 'mean'))
    later['accuracy'] *= 100
    later['gap'] = later.confidence - later.accuracy
    later['abs_gap'] = later.gap.abs()
    diagnostics = later.groupby(level='treatment').mean().rename(
        columns=dict(confidence='Уверенность, %', accuracy='Точность, %', gap='Разрыв, п.п.',
                     abs_gap='Модуль разрыва, п.п.', points='Очки за ответ'))
    diagnostics.index = diagnostics.index.map({'control': 'Контроль', 'feedback': 'Сводка'})
    lines.extend(['## Блоки 2–3', '', md_table(diagnostics.rename_axis('Условие').reset_index().round(2))])
    baseline = answers[answers.block.eq(1)].groupby('difficulty').agg(
        answers=('is_correct', 'size'), confidence=('confidence', 'mean'), accuracy=('is_correct', 'mean'))
    baseline['accuracy'] *= 100
    baseline.index = baseline.index.map(TYPE_NAMES)
    baseline.columns = ['Ответов', 'Уверенность, %', 'Точность, %']
    lines.extend(['', '## Первый блок по типам вопросов', '',
                  md_table(baseline.rename_axis('Тип').reset_index().round(2))])
    items = answers.groupby(['q_id', 'difficulty']).agg(
        answers=('is_correct', 'size'), accuracy=('is_correct', 'mean'), confidence=('confidence', 'mean'))
    items['accuracy'] *= 100
    items.round(2).to_csv(out / 'items.csv')
    replay_text = control_replay(answers)
    lines.extend(['', '## Поправка первого блока на новых вопросах', '',
                  replay_text, 'Разведочный пересчёт при фиксированных ответах.'])
    # Старые сессии содержали оценку числа верных из 12, включая пропуски.
    if 'estimate' in df:
        estimates = df[df.block.eq(1) & df.estimate.notna()].set_index('participant_code').estimate
        totals = answers[answers.block.eq(1)].groupby('participant_code').confidence.sum()
        difference = (totals.reindex(estimates.index, fill_value=0) / 100 - estimates).mean()
        if pd.notna(difference):
            lines.extend(['', f'Первый блок, архивные сессии: сумма вероятностей минус оценка числа верных '
                          f'в среднем {difference:.2f} вопроса.'])
    page = results_page(synthetic, len(participants), df.participant_code.nunique(), answers,
                        results, adjusted, samples, diagnostics, replay_text)
    (out / 'session-results.tex').write_text(page + '\n', encoding='utf-8')
    plot_calibration(df, out / 'calibration.png')
    plot_right_wrong(df, out / 'right_wrong.png')
    plot_price(answers, out / 'confidence_80.pdf', synthetic)
    result = '\n'.join(lines)
    (out / 'results.md').write_text(result + '\n', encoding='utf-8')
    return result


if __name__ == '__main__':
    parser = argparse.ArgumentParser()
    parser.add_argument('export', type=Path)
    parser.add_argument('--out', type=Path, default=Path('results'))
    parser.add_argument('--session', help='Код отдельной сессии из Custom export')
    parser.add_argument('--pdf', action='store_true', help='Собрать PDF через XeLaTeX')
    args = parser.parse_args()
    data = load(args.export, args.session)
    if data.session_code.nunique() > 1 and not args.session:
        print('В отчёт войдут несколько сессий. Для выбора одной используйте --session КОД.', file=sys.stderr)
    if data.session_code.eq('synthetic').any() and not data.session_code.eq('synthetic').all():
        parser.error('Выберите одну сессию через --session: в файле есть демонстрационные и другие данные.')
    print(report(data, args.out))
    if args.pdf:
        build_pdf(args.out)
