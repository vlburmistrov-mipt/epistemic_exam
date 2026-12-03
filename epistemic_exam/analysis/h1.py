"""Проверка исходного завышения уверенности по первому блоку."""
import argparse
from pathlib import Path

from analyze import load, mean_test


def analyze(data):
    finished = data.loc[data.total_points.notna(), 'participant_code']
    answers = data[data.participant_code.isin(finished) & data.answered.eq(1)
                   & data.block.eq(1) & data.difficulty.isin(['easy', 'hard'])]
    people = answers.groupby('participant_code').agg(
        confidence=('confidence', 'mean'), accuracy=('is_correct', 'mean'),
        answers=('is_correct', 'size'))
    people['accuracy'] *= 100
    people['overconfidence'] = people.confidence - people.accuracy
    estimate, low, high, p = mean_test((people.overconfidence,), 'greater')
    return people, (estimate, low, high, p)


if __name__ == '__main__':
    parser = argparse.ArgumentParser()
    parser.add_argument('export', type=Path)
    parser.add_argument('--session')
    parser.add_argument('--out', type=Path, default=Path('results_h1'))
    args = parser.parse_args()
    data = load(args.export, args.session)
    if data.session_code.nunique() != 1:
        parser.error('Выберите одну сессию через --session КОД.')
    people, (estimate, low, high, p) = analyze(data)
    title = 'Синтетические данные' if data.session_code.eq('synthetic').all() else 'Данные сессии'
    text = (f'{title}. H1 — завышение уверенности\n'
            f'Участников в расчёте: {len(people)}\n'
            f'Средняя уверенность: {people.confidence.mean():.2f}%\n'
            f'Средняя точность: {people.accuracy.mean():.2f}%\n'
            f'Средний разрыв: {estimate:.2f} п.п.\n'
            f'95% ДИ: [{low:.2f}; {high:.2f}]\n'
            f'Одностороннее p: {p:.4f}\n'
            'При недостатке наблюдений или вариации ДИ и p обозначены nan.\n')
    args.out.mkdir(parents=True, exist_ok=True)
    people.to_csv(args.out / 'participants.csv')
    (args.out / 'h1.txt').write_text(text, encoding='utf-8')
    print(text)
