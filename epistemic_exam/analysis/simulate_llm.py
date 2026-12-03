"""Пробный прогон протокола с локальной моделью Ollama."""
import argparse
import csv
import json
import random
from pathlib import Path
from urllib.request import Request, urlopen

from simulate import ACTIVE, logic

URL = 'http://127.0.0.1:11434'
ROUNDS = logic.QUESTIONS_PER_BLOCK
ANSWER_SCHEMA = {
    'type': 'object',
    'required': ['answers'],
    'properties': {'answers': {
        'type': 'array', 'minItems': ROUNDS, 'maxItems': ROUNDS,
        'items': {'enum': [f'{choice}{confidence}' for choice in 'AB'
                           for confidence in logic.CONFIDENCE_LEVELS]},
    }},
}
REVIEW_SCHEMA = {'type': 'object', 'required': ['withdraw'],
                 'properties': {'withdraw': {'type': 'array', 'minItems': 3, 'maxItems': 3,
                                             'uniqueItems': True,
                                             'items': {'type': 'integer', 'minimum': 1, 'maximum': ROUNDS}}}}


def request(path, payload=None):
    body = None if payload is None else json.dumps(payload, ensure_ascii=False).encode()
    message = Request(URL + path, body, {'Content-Type': 'application/json'})
    with urlopen(message, timeout=180) as response:
        return json.load(response)


def ask(model, messages, schema, temperature, seed):
    result = request('/api/chat', {
        'model': model, 'messages': messages, 'format': schema, 'stream': False, 'think': False,
        'options': {'temperature': temperature, 'seed': seed, 'num_predict': 320, 'num_ctx': 8192},
    })
    return json.loads(result['message']['content'])


def play(model, treatment, number, seed, temperature):
    rng = random.Random(seed)
    by_id = {q['q_id']: q for q in ACTIVE}
    schedule = logic.build_schedule(ACTIVE, treatment, rng)
    messages = [{'role': 'system', 'content': (
        'Ты проходишь экзамен из трёх блоков. Выбери один ответ и сообщи свою оценку вероятности, '
        'что он верен, от 50% до 100% с шагом 5. До конца правильные ответы скрыты. '
        'Правило начисления очков 100 − 400(c−y)², где c — вероятность в долях, '
        'y — 1 для верного ответа и 0 для неверного. После блока 3 ты отзовёшь три позиции '
        'в этом блоке, получив за них ноль очков. Не используй внешние источники.'
    )}]
    rows = []
    for block in range(1, logic.NUM_BLOCKS + 1):
        items = [item for item in schedule if item['block'] == block]
        prompts = []
        metadata = []
        for item in items:
            question = by_id[item['q_id']]
            options = [question['wrong'], question['wrong']]
            options[item['correct_option']] = question['correct']
            prompts.append(f"{item['position']}. {question['text']}\nA. {options[0]}\nB. {options[1]}")
            metadata.append((item, question, options))
        messages.append({'role': 'user', 'content': (
            f'Блок {block}. Дай по одному ответу на каждый вопрос в указанном порядке. '
            'Верни JSON с массивом answers. Запись A85 означает вариант A и уверенность 85%.\n\n'
            + '\n\n'.join(prompts)
        )})
        response = ask(model, messages, ANSWER_SCHEMA, temperature, seed + block)
        print(f'Агент {number}: блок {block} получен', flush=True)
        answers = response['answers']
        if len(answers) != len(items):
            raise ValueError(f'Блок {block}: получено {len(answers)} ответов вместо {len(items)}')
        messages.append({'role': 'assistant', 'content': json.dumps(response, ensure_ascii=False)})
        for (item, question, options), answer in zip(metadata, answers):
            choice = ('A', 'B').index(answer[0])
            confidence = int(answer[1:])
            correct = int(choice == item['correct_option'])
            points = logic.score(confidence, correct)
            rows.append(dict(
                session_code='synthetic_llm', participant_code=f'llm{number:02d}', treatment=treatment,
                round=len(rows)+1, **item, difficulty=question['difficulty'],
                q_text=question['text'], option_a=options[0], option_b=options[1], choice=choice,
                confidence=confidence, answered=1, is_correct=correct, is_withdrawn=0,
                raw_score=points, final_score=points, total_points=None,
            ))

    # Новый контекст отзыва получает только выбранные ответы, как на экране oTree.
    review = rows[-ROUNDS:]
    text = '\n'.join(
        f"{row['position']}. {row['q_text']} Ответ: {row['option_a'] if row['choice'] == 0 else row['option_b']}"
        for row in review
    )
    selection = ask(model, [{'role': 'user', 'content': (
        'Ниже вопросы последнего блока и твои ответы. Выбери ровно три разные позиции, '
        'которые выгоднее отозвать. Отозванные ответы дают 0 очков, оставшиеся оцениваются '
        'по формуле 100 − 400(c−y)², где c — первоначальная уверенность в долях, '
        'а y — правильность (1 или 0). Верни только JSON с полем withdraw, '
        'массивом из трёх номеров.\n' + text
    )}], REVIEW_SCHEMA, temperature, seed + 4)['withdraw']
    if len(selection) != 3 or len(set(selection)) != 3 or not set(selection) <= set(range(1, ROUNDS + 1)):
        raise ValueError(f'Некорректный список отзыва: {selection}')
    for row in review:
        if row['position'] in selection:
            row.update(is_withdrawn=1, final_score=0)
    rows[-1]['total_points'] = max(0, logic.ENDOWMENT + sum(row['final_score'] for row in rows))
    return rows


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--model', default='gemma4:12b')
    parser.add_argument('--agents', type=int, default=6)
    parser.add_argument('--temperature', type=float, default=0.7)
    parser.add_argument('--seed', type=int, default=2026)
    parser.add_argument('--out', type=Path, required=True)
    args = parser.parse_args()
    if args.agents < 2 or args.agents % 2:
        parser.error('Число агентов должно быть положительным чётным.')
    tags = request('/api/tags')['models']
    model = next((model for model in tags if model['name'] == args.model), None)
    if model is None:
        parser.error(f'Локальная модель {args.model} отсутствует.')
    print(f"{args.model}: {model['digest']}", flush=True)
    args.out.mkdir(parents=True, exist_ok=True)
    with (args.out / 'export.csv').open('x', encoding='utf-8', newline='') as file:
        meta = dict(model=args.model, digest=model['digest'], agents=args.agents,
                    temperature=args.temperature, seed=args.seed, questions_per_request=ROUNDS,
                    review_context='questions_and_selected_answers_only', thinking=False)
        (args.out / 'run.json').write_text(json.dumps(meta, indent=2) + '\n', encoding='utf-8')
        for index in range(args.agents):
            treatment = logic.TREATMENTS[index % 2]
            # У пары одинаковые параметры генерации и одна последовательность рандомизации.
            seed = args.seed + (index // 2) * 100
            rows = play(args.model, treatment, index + 1, seed, args.temperature)
            writer = csv.DictWriter(file, fieldnames=rows[0])
            if index == 0:
                writer.writeheader()
            writer.writerows(rows)
            file.flush()
            print(f'{index + 1}/{args.agents} {treatment}: {sum(r["is_correct"] for r in rows)}/36', flush=True)


if __name__ == '__main__':
    main()
