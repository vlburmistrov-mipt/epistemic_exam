"""Анализ данных эпистемического экзамена.

Запуск:
    python analysis/analyze.py путь/к/custom_export.csv --out results

Вход: файл из вкладки Data → Custom export в oTree. На выходе отчёт results.md
и рисунки. Гипотезы и тесты описаны в разделе 9 текста проекта.
"""
import argparse
from pathlib import Path

import numpy as np
import pandas as pd
from scipy import stats

PRIMARY = ['H1', 'H2a', 'H2b', 'H3', 'H4']
TYPE_NAMES = {'easy': 'Лёгкие', 'hard': 'Трудные', 'trick': 'С подвохом'}
QUESTIONS_PER_BLOCK = 12
SERIES = ('#2a78d6', '#eb6834', '#1baf7a')  # цвета рядов в фиксированном порядке


def load(path):
    df = pd.read_csv(path)
    finished = df.loc[df['total_points'].notna(), 'participant_code'].unique()
    return df[df['participant_code'].isin(finished)].copy()


def subject_means(answered):
    """Средняя уверенность и точность участника в процентах."""
    grouped = answered.groupby('participant_code')
    return pd.DataFrame(
        {
            'conf': grouped['confidence'].mean(),
            'acc': 100 * grouped['is_correct'].mean(),
        }
    )


def oc_of(answered):
    means = subject_means(answered)
    return means['conf'] - means['acc']


def one_sided_wilcoxon(values):
    values = np.asarray(values, dtype=float)
    values = values[~np.isnan(values)]
    if len(values) == 0 or np.all(values == 0):
        return 1.0
    return float(stats.wilcoxon(values, alternative='greater').pvalue)


def holm(pvalues):
    """Поправка Холма: словарь {название: p} в словарь скорректированных p."""
    ordered = sorted(pvalues.items(), key=lambda kv: kv[1])
    adjusted, running = {}, 0.0
    for rank, (name, p) in enumerate(ordered):
        running = max(running, (len(ordered) - rank) * p)
        adjusted[name] = min(1.0, running)
    return adjusted


def primary_statistics(df):
    """Статистики гипотез на уровне участника.

    H3 сравнивает изменение уверенности, а не OC: точность от сводки в блоке
    не зависит, а случайный шум у неё намного больше (см. раздел 5.6).
    """
    a = df[df['answered'] == 1]
    oc_core = oc_of(a[a['difficulty'].isin(['easy', 'hard'])])
    oc_easy = oc_of(a[a['difficulty'] == 'easy'])
    oc_hard = oc_of(a[a['difficulty'] == 'hard'])
    oc_trick = oc_of(a[a['difficulty'] == 'trick'])

    first = subject_means(a[a['block'] == 1])
    later = subject_means(a[a['block'] > 1])
    treatment = a.groupby('participant_code')['treatment'].first()
    points = a.assign(period=np.where(a['block'] == 1, 'first', 'later')).pivot_table(
        index='participant_code', columns='period', values='points', aggfunc='mean'
    )
    change = pd.DataFrame(
        {
            'conf': later['conf'] - first['conf'],
            'acc': later['acc'] - first['acc'],
            'abs_oc': (later['conf'] - later['acc']).abs() - (first['conf'] - first['acc']).abs(),
            'points': points['later'] - points['first'],
            'treatment': treatment,
        }
    ).dropna(subset=['conf'])
    change['oc'] = change['conf'] - change['acc']

    estimates = df[(df['block'] == 1) & df['estimate'].notna()].set_index('participant_code')
    local_global = first['conf'] - 100 * estimates['estimate'] / QUESTIONS_PER_BLOCK
    return dict(
        H1=oc_core,
        H2a=(oc_hard - oc_easy).dropna(),
        H2b=(oc_trick - oc_hard).dropna(),
        H3=change,
        H4=local_global.dropna(),
    )


def primary_pvalues(statistics):
    change = statistics['H3']
    feedback = change.loc[change['treatment'] == 'feedback', 'conf']
    control = change.loc[change['treatment'] == 'control', 'conf']
    if len(feedback) and len(control):
        h3 = float(stats.mannwhitneyu(feedback, control, alternative='less').pvalue)
    else:
        h3 = 1.0
    return dict(
        H1=one_sided_wilcoxon(statistics['H1']),
        H2a=one_sided_wilcoxon(statistics['H2a']),
        H2b=one_sided_wilcoxon(statistics['H2b']),
        H3=h3,
        H4=one_sided_wilcoxon(statistics['H4']),
    )


def bootstrap_ci(values, seed=1, reps=5000):
    values = np.asarray(values, dtype=float)
    rng = np.random.default_rng(seed)
    means = rng.choice(values, size=(reps, len(values)), replace=True).mean(axis=1)
    return np.percentile(means, [2.5, 97.5])


def bootstrap_diff_ci(a, b, seed=1, reps=5000):
    a, b = np.asarray(a, dtype=float), np.asarray(b, dtype=float)
    rng = np.random.default_rng(seed)
    left = rng.choice(a, size=(reps, len(a)), replace=True).mean(axis=1)
    right = rng.choice(b, size=(reps, len(b)), replace=True).mean(axis=1)
    return np.percentile(left - right, [2.5, 97.5])


def difficulty_table(df):
    a = df[df['answered'] == 1]
    rows = []
    for kind in TYPE_NAMES:
        part = a[a['difficulty'] == kind]
        rows.append(
            dict(
                type=TYPE_NAMES[kind],
                answers=len(part),
                confidence=part['confidence'].mean(),
                accuracy=100 * part['is_correct'].mean(),
                oc=part['confidence'].mean() - 100 * part['is_correct'].mean(),
            )
        )
    return pd.DataFrame(rows)


def item_table(df):
    """Точность и связь уверенности с верностью по каждому вопросу."""
    a = df[df['answered'] == 1]
    rows = []
    for (q_id, kind), part in a.groupby(['q_id', 'difficulty']):
        right = part.loc[part['is_correct'] == 1, 'confidence']
        wrong = part.loc[part['is_correct'] == 0, 'confidence']
        rows.append(
            dict(
                q_id=q_id,
                difficulty=kind,
                answers=len(part),
                accuracy=100 * part['is_correct'].mean(),
                confidence=part['confidence'].mean(),
                conf_right=right.mean() if len(right) else np.nan,
                conf_wrong=wrong.mean() if len(wrong) else np.nan,
            )
        )
    table = pd.DataFrame(rows)
    table['right_minus_wrong'] = table['conf_right'] - table['conf_wrong']
    return table


def resolution_by_type(items):
    """Выше ли уверенность у верных ответов: тест по вопросам внутри типа."""
    rows = []
    for kind in TYPE_NAMES:
        diffs = items.loc[items['difficulty'] == kind, 'right_minus_wrong'].dropna()
        p = float('nan')
        if len(diffs) and not np.all(diffs == 0):
            p = float(stats.wilcoxon(diffs).pvalue)
        rows.append(
            dict(type=TYPE_NAMES[kind], items=len(diffs), right_minus_wrong=diffs.mean(), p_two_sided=p)
        )
    return pd.DataFrame(rows)


def cost_of_bias(df):
    """Цена систематического завышения в очках за весь экзамен: 400 * OC^2 * n."""
    a = df[df['answered'] == 1]
    oc = oc_of(a) / 100
    n = a.groupby('participant_code').size()
    cost = 400 * oc**2 * n
    return dict(
        mean_cost=cost.mean(),
        group_level_cost=400 * oc.mean() ** 2 * n.mean(),
        share_overconfident=(oc > 0).mean(),
    )


def data_quality(df):
    a = df[df['answered'] == 1]
    per_person = df.drop_duplicates('participant_code')
    last = df[df['total_points'].notna()]
    return dict(
        participants=df['participant_code'].nunique(),
        feedback=(per_person['treatment'] == 'feedback').sum(),
        control=(per_person['treatment'] == 'control').sum(),
        unanswered=int((df['answered'] == 0).sum()),
        rows_with_blur=int((a['blur_count'].fillna(0) > 0).sum()),
        used_help=int((last['used_help'] == 1).sum()),
        comp_errors=float(df[df['round'] == 1]['comp_errors'].mean()),
        share_at_50=float((a['confidence'] == 50).mean()),
        share_at_100=float((a['confidence'] == 100).mean()),
    )


def robustness(df):
    """Те же тесты без вопросов с уходом со страницы и без признавшихся в подсказках."""
    helped = df.loc[df['used_help'] == 1, 'participant_code'].unique()
    clean = df[~df['participant_code'].isin(helped)].copy()
    clean.loc[clean['blur_count'].fillna(0) > 0, 'answered'] = 0
    return primary_pvalues(primary_statistics(clean))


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


def fmt_p(p):
    return '<0,001' if p < 0.001 else f'{p:.3f}'.replace('.', ',')


def report(df, out):
    statistics = primary_statistics(df)
    pvalues = primary_pvalues(statistics)
    adjusted = holm(pvalues)
    robust = robustness(df)
    robust_adjusted = holm(robust)
    change = statistics['H3']
    feedback = change[change['treatment'] == 'feedback']
    control = change[change['treatment'] == 'control']

    effects = {}
    for name in ('H1', 'H2a', 'H2b', 'H4'):
        values = statistics[name]
        effects[name] = (values.mean(), *bootstrap_ci(values))
    effects['H3'] = (
        feedback['conf'].mean() - control['conf'].mean(),
        *bootstrap_diff_ci(feedback['conf'], control['conf']),
    )

    labels = dict(
        H1='OC на лёгких и трудных вопросах > 0',
        H2a='OC(трудные) − OC(лёгкие) > 0',
        H2b='OC(с подвохом) − OC(трудные) > 0',
        H3='Δуверенности: сводка − контроль < 0',
        H4='Уверенность − оценка частоты в блоке 1 > 0',
    )
    lines = ['# Результаты эпистемического экзамена', '']
    quality = data_quality(df)
    lines += ['## Качество данных', '']
    lines += [f'- {k}: {v}' for k, v in quality.items()]
    lines += ['', '## Основные гипотезы (один файл, поправка Холма на 5 тестов)', '']
    lines += ['| Гипотеза | Показатель | Оценка, п.п. | 95% ДИ | p | p (Холм) | p (Холм), чистая выборка |']
    lines += ['|---|---|---|---|---|---|---|']
    for name in PRIMARY:
        value, low, high = effects[name]
        lines.append(
            f'| {name} | {labels[name]} | {value:.1f} | [{low:.1f}; {high:.1f}] '
            f'| {fmt_p(pvalues[name])} | {fmt_p(adjusted[name])} | {fmt_p(robust_adjusted[name])} |'
        )

    lines += ['', '## По типам вопросов', '', md_table(difficulty_table(df).round(1))]

    lines += ['', '## H3: разложение эффекта сводки (изменение блоки 2–3 против блока 1)', '']
    decomposition = []
    for name, column in (
        ('Уверенность', 'conf'),
        ('Точность', 'acc'),
        ('OC', 'oc'),
        ('Модуль OC', 'abs_oc'),
        ('Очки на вопрос', 'points'),
    ):
        decomposition.append(
            dict(
                показатель=name,
                сводка=feedback[column].mean(),
                контроль=control[column].mean(),
                p_двусторонний=float(stats.mannwhitneyu(feedback[column], control[column]).pvalue),
            )
        )
    lines += [md_table(pd.DataFrame(decomposition).round(3))]

    items = item_table(df)
    lines += ['', '## Дополнительно: уверенность верных и неверных ответов', '']
    lines += [md_table(resolution_by_type(items).round(3))]

    cost = cost_of_bias(df)
    lines += ['', '## Дополнительно: цена систематического завышения за экзамен', '']
    lines += [f'- средняя индивидуальная цена, очков: {cost["mean_cost"]:.0f}']
    lines += [f'- цена при среднем по группе завышении, очков: {cost["group_level_cost"]:.0f}']
    lines += [f'- доля участников с OC > 0: {cost["share_overconfident"]:.2f}']

    out_of_band = items[
        ((items['difficulty'] == 'easy') & (items['accuracy'] < 70))
        | ((items['difficulty'] == 'hard') & ((items['accuracy'] < 40) | (items['accuracy'] > 80)))
        | ((items['difficulty'] == 'trick') & (items['accuracy'] > 60))
    ]
    lines += ['', '## Вопросы вне ожидаемого диапазона сложности', '']
    lines += [
        md_table(out_of_band[['q_id', 'difficulty', 'answers', 'accuracy']].round(1))
        if len(out_of_band)
        else 'Нет.'
    ]

    risk = df.dropna(subset=['risk']).drop_duplicates('participant_code').set_index('participant_code')['risk']
    means = subject_means(df[df['answered'] == 1])
    if len(risk) > 2 and risk.nunique() > 1:
        rho, p = stats.spearmanr(risk, means.loc[risk.index, 'conf'])
        lines += ['', '## Склонность к риску и средняя уверенность', '']
        lines += [f'Корреляция Спирмена: {rho:.2f}, p = {fmt_p(p)}']

    out.mkdir(parents=True, exist_ok=True)
    (out / 'results.md').write_text('\n'.join(lines) + '\n', encoding='utf-8')
    items.round(2).to_csv(out / 'items.csv', index=False)
    plot_calibration(df, out / 'calibration.png')
    plot_right_wrong(df, out / 'right_wrong.png')
    return '\n'.join(lines)


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('export', type=Path)
    parser.add_argument('--out', type=Path, default=Path('results'))
    args = parser.parse_args()
    print(report(load(args.export), args.out))


if __name__ == '__main__':
    main()
