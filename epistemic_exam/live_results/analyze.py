"""Описательный анализ семинара. Установка зависимости: python -m pip install openpyxl."""

import argparse
import csv
from collections import defaultdict
from pathlib import Path
from statistics import mean, median

from openpyxl import load_workbook


SOURCE = Path(__file__).with_name('epistemic_exam_20261209_custom_export_2026-12-11-res.xlsx')
GROUPS = {'easy_start': 'Лёгкий', 'hard_start': 'Трудный'}
COLUMNS = (
    'session_code', 'participant_code', 'treatment', 'round', 'block', 'difficulty',
    'answered', 'confidence', 'is_correct', 'total_points', 'used_help',
)


def read_rows(path):
    workbook = load_workbook(path, read_only=True, data_only=True)
    try:
        rows = iter(workbook.active.values)
        header = next(rows)
        indices = {column: header.index(column) for column in COLUMNS}
        return [{column: row[index] for column, index in indices.items()}
                for row in rows if any(value is not None for value in row)]
    finally:
        workbook.close()


def summarize(rows, block, ordinary=False):
    answers = [r for r in rows if r['block'] == block and r['answered'] == 1
               and (not ordinary or r['difficulty'] in {'easy', 'hard'})]
    correct = sum(r['is_correct'] for r in answers)
    confidence = mean(r['confidence'] for r in answers)
    accuracy = 100 * correct / len(answers)
    return len(answers), correct, confidence, accuracy, confidence - accuracy


def collect(rows):
    if len({r['session_code'] for r in rows}) != 1:
        raise ValueError('Ожидается выгрузка одной сессии.')
    participants = defaultdict(list)
    for row in rows:
        participants[row['participant_code']].append(row)

    results = []
    for _, answers in sorted(participants.items()):
        if sorted(r['round'] for r in answers) != list(range(1, 25)):
            raise ValueError('Для каждого участника ожидаются 24 строки раундов.')
        final = next(r for r in answers if r['round'] == 24)
        if final['total_points'] is None:
            continue
        n1, k1, _, a1, _ = summarize(answers, 1, ordinary=True)
        nh, kh, ch, ah, gap = summarize(answers, 2, ordinary=True)
        n2, k2, c2, a2, _ = summarize(answers, 2)
        results.append(dict(
            id=f'У{len(results) + 1:02}', start=final['treatment'], used_help=final['used_help'],
            answered=sum(r['answered'] for r in answers),
            n1=n1, k1=k1, a1=a1, nh=nh, kh=kh, ch=ch, ah=ah, gap=gap,
            n2=n2, k2=k2, c2=c2, a2=a2,
        ))
    return results, len(participants)


def report(people, assigned):
    print(f'Завершили {len(people)} из {assigned}.')
    print('Полных ответов у завершивших:', sum(p['answered'] for p in people))
    print(f'H1: {sum(p["nh"] for p in people)} полных ответов; '
          f'уверенность {mean(p["ch"] for p in people):.2f}%, '
          f'точность {mean(p["ah"] for p in people):.2f}%, '
          f'разрыв {mean(p["gap"] for p in people):+.2f} п.п. '
          f'Медиана {median(p["gap"] for p in people):+.2f} п.п. '
          f'Положительный разрыв у {sum(p["gap"] > 0 for p in people)} человек.')
    for start, label in GROUPS.items():
        group = [p for p in people if p['start'] == start]
        print(f'{label} старт, {len(group)} чел.: '
              f'в первом блоке на обычных вопросах {sum(p["k1"] for p in group)} '
              f'из {sum(p["n1"] for p in group)} верных; '
              f'во втором блоке уверенность {mean(p["c2"] for p in group):.2f}%, '
              f'точность {mean(p["a2"] for p in group):.2f}%.')
    for sample, label in ((people, 'Все завершившие'),
                          ([p for p in people if p['used_help'] == 0], 'Без подсказок по самоотчёту')):
        easy = [p for p in sample if p['start'] == 'easy_start']
        hard = [p for p in sample if p['start'] == 'hard_start']
        delta_confidence = mean(p['c2'] for p in easy) - mean(p['c2'] for p in hard)
        delta_accuracy = mean(p['a2'] for p in easy) - mean(p['a2'] for p in hard)
        print(f'{label} ({len(sample)} чел.): H1 {mean(p["gap"] for p in sample):+.2f} п.п.; '
              f'H2 {delta_confidence:+.2f} п.п.; разность точности {delta_accuracy:+.2f} п.п.')


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('source', type=Path, nargs='?', default=SOURCE)
    parser.add_argument('--csv', type=Path, help='Сохранить показатели участников без имён и кодов oTree.')
    args = parser.parse_args()
    rows = read_rows(args.source)
    people, assigned = collect(rows)
    report(people, assigned)
    if args.csv:
        with args.csv.open('w', newline='', encoding='utf-8-sig') as file:
            writer = csv.DictWriter(file, fieldnames=list(people[0]))
            writer.writeheader()
            writer.writerows(people)


if __name__ == '__main__':
    main()
