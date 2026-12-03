"""Страница результатов и сборка короткого отчёта из экспорта сессии."""
import shutil
import subprocess
from pathlib import Path
from tempfile import TemporaryDirectory

import pandas as pd


def number(value, digits=1):
    if pd.isna(value):
        return '—'
    return f'{value:.{digits}f}'.replace('.', ',').replace('-', '−')


def results_page(synthetic, assigned, finished, answers, tests, adjusted, samples, diagnostics, replay):
    title = 'Пробный прогон на синтетических данных' if synthetic else 'Итоги сессии'
    lines = [
        r'{\Large\bfseries ' + title + r'}\par',
        f'Завершили {finished} из {assigned} назначенных участников. Полных ответов — {len(answers)}.',
    ]
    if synthetic:
        lines.append(r'В генераторе средняя точность задана отдельно для каждого типа вопросов. '
                     r'У группы со сводкой исходная уверенность снижается на 5 п.п. '
                     r'Числа ниже показывают работу анализа до проведения семинара.')
    lines += [
        r'\heading{Три проверки}',
        r'\begin{center}\begin{tabularx}{\linewidth}{@{}Xrrr@{}}\toprule',
        r'Средний эффект & Оценка, п.п. & 95\%-й ДИ & $p$ Холма \\ \midrule',
    ]
    labels = {'H1': 'Завышение в первом блоке', 'H2': 'Трудные минус лёгкие',
              'H3': 'Ошибка со сводкой минус ошибка в контроле'}
    for name, label in labels.items():
        estimate, low, high, _ = tests[name]
        p = adjusted[name]
        p_text = '$<0{,}001$' if p < .001 else number(p, 3)
        interval = '—' if pd.isna(low) else f'[{number(low)}; {number(high)}]'
        lines.append(f'{name}. {label} & {number(estimate)} & {interval} & {p_text}' + r' \\')
    lines += [
        r'\bottomrule\end{tabularx}\end{center}',
        'Интервалы двусторонние для отдельных эффектов. В последнем столбце приведены '
        'односторонние проверки с общей поправкой на три гипотезы.',
        r'\heading{Что произошло после первого блока}',
        r'\begin{center}\begin{tabular}{@{}lrrrr@{}}\toprule',
        r'Условие & Человек & Уверенность & Точность & Средняя ошибка$^{*}$ \\ \midrule',
    ]
    for name, group in zip(['Сводка', 'Контроль'], samples['H3']):
        if name in diagnostics.index:
            row = diagnostics.loc[name]
            lines.append(f"{name} & {len(group)} & " + number(row['Уверенность, %']) + r'\% & '
                         + number(row['Точность, %']) + r'\% & ' + number(row['Модуль разрыва, п.п.']) + r' п.п. \\')
        else:
            lines.append(name + r' & 0 & — & — & — \\')
    lines += [r'\bottomrule\end{tabular}\end{center}',
              r'{\small $^{*}$Для каждого человека взят модуль разницы между его средней уверенностью '
              r'и точностью за блоки 2 и 3. Затем эти ошибки усреднены.}']
    low, high = tests['H3'][1:3]
    if pd.notna(low):
        if low <= 0 <= high:
            lines.append('Интервал для H3 включает ноль. По нему с данными совместимо и отсутствие '
                         'средней разницы между группами.')
        elif high < 0:
            lines.append('Весь интервал H3 лежит ниже нуля: у группы со сводкой средняя ошибка меньше.')
        else:
            lines.append('Весь интервал H3 лежит выше нуля: у группы со сводкой средняя ошибка больше.')
    lines += [r'\heading{Стоила ли поправка очков?}', replay,
              'В этом пересчёте участвует контрольная группа: она отвечала на новые вопросы, '
              'ещё не видя первой сводки.']
    return '\n'.join(lines)


def build_pdf(out):
    source = Path(__file__).resolve().parents[1] / 'paper/project.tex'
    with TemporaryDirectory() as folder:
        work = Path(folder)
        shutil.copyfile(source, work / 'project.tex')
        shutil.copyfile(out / 'session-results.tex', work / 'session-results.tex')
        for _ in range(2):
            command = ['xelatex', '-interaction=nonstopmode', '-halt-on-error', 'project.tex']
            completed = subprocess.run(command, cwd=work, capture_output=True, text=True)
            if completed.returncode:
                raise RuntimeError(completed.stdout[-2000:])
        shutil.copyfile(work / 'project.pdf', out / 'project.pdf')
