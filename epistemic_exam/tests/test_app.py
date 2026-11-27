"""Проверки логики приложения без oTree.

Запуск: python3 tests/test_app.py [файл_для_экспорта.csv]
"""
import collections
import random
import sys

import harness
from harness import app, logic_module as logic


def test_scoring():
    assert [logic.score(c, True) for c in range(50, 101, 10)] == [0, 36, 64, 84, 96, 100]
    assert [logic.score(c, False) for c in range(50, 101, 10)] == [0, -44, -96, -156, -224, -300]
    for c in logic.CONFIDENCE_LEVELS:
        for y in (0, 1):
            assert abs(logic.score(c, y == 1) - (100 - 400 * (y - c / 100) ** 2)) < 1e-9
    # Для любого убеждения p лучший дискретный отчёт ближе всех к p.
    for p in [x / 100 for x in range(50, 101)]:
        best = max(
            logic.CONFIDENCE_LEVELS,
            key=lambda c: p * logic.score(c, True) + (1 - p) * logic.score(c, False),
        )
        assert abs(best / 100 - p) <= 0.025 + 1e-9


def test_bonus():
    assert [logic.bonus(9, 9 - d) for d in range(5)] == [100, 90, 60, 10, 0]
    assert logic.bonus(0, 12) == 0


def test_schedule():
    active = logic.active_questions(app.BANK)
    seen = set()
    for seed in range(200):
        schedule = logic.build_schedule(active, random.Random(seed))
        assert len(schedule) == 36
        assert len({item['q_id'] for item in schedule}) == 36
        for block in (1, 2, 3):
            part = [item for item in schedule if item['block'] == block]
            assert [item['position'] for item in part] == list(range(1, 13))
            kinds = collections.Counter(app.BY_ID[item['q_id']]['difficulty'] for item in part)
            assert kinds == {'easy': 4, 'hard': 4, 'trick': 4}
        seen.add((schedule[0]['q_id'], schedule[0]['correct_option']))
    assert len(seen) > 20, 'расписание почти не меняется'


def test_treatments():
    for n in (1, 2, 7, 24, 31):
        treatments = logic.balanced_treatments(n, random.Random(n))
        assert len(treatments) == n
        difference = treatments.count('feedback') - treatments.count('control')
        assert abs(difference) <= 1


def test_summary():
    rows = [(90, 1), (90, 0), (70, 1), (50, 0)]
    summary = logic.summarize(rows)
    assert summary['correct'] == 2 and summary['n'] == 4
    assert summary['mean_conf'] == 75 and summary['accuracy'] == 50 and summary['oc'] == 25
    assert summary['overestimated'] and not summary['underestimated']
    assert summary['points'] == 96 - 224 + 64 + 0
    assert logic.summarize([])['n'] == 0
    assert logic.summarize([])['gain'] == 0
    # Без обрезки шкалы выигрыш от сдвига равен 400 * OC^2 на вопрос.
    rows = [(70, 1), (75, 0), (80, 1), (70, 0)]
    oc = 0.2375
    assert abs(logic.recalibration_gain(rows) - round(4 * 400 * oc**2)) <= 1


def test_comprehension_answers():
    # Контрольные ответы должны совпадать с правилами, а не быть записаны отдельно.
    answers = {name: answer for name, (answer, _) in app.COMPREHENSION.items()}
    assert answers['comp_1'] == logic.score(80, True)
    assert answers['comp_2'] == logic.score(80, False)
    assert answers['comp_4'] == 50 and logic.score(50, True) == logic.score(50, False) == 0
    assert answers['comp_5'] == logic.bonus(9, 7)
    assert tests_answers() == answers


def tests_answers():
    return harness.tests_module.RIGHT_ANSWERS


def test_full_run(export_path=None):
    session, participants = harness.make_session(24)
    seen_pages = collections.Counter()

    def on_render(page, player, blocks, timer):
        seen_pages[page.__name__] += 1

    for participant in participants:
        harness.play_participant(participant, on_render)

    assert seen_pages['Question'] == 24 * 36
    assert seen_pages['BlockEstimate'] == 24 * 3
    feedback = sum(p.treatment == 'feedback' for p in participants)
    assert feedback == 12
    assert seen_pages['BlockFeedback'] == feedback * 2
    assert seen_pages['BlockPause'] == (24 - feedback) * 2
    assert seen_pages['Results'] == 24

    for participant in participants:
        last = participant.players[-1]
        points = sum(p.points for p in participant.players)
        bonus = sum(p.estimate_bonus for p in participant.players)
        assert last.total_points == max(0, logic.ENDOWMENT + points + bonus)
        assert float(last.payoff) == last.total_points
        assert all(float(p.payoff) == 0 for p in participant.players[:-1])

    # Истечение времени: первый участник один раз не ответил.
    first = participants[0].players[12]
    assert first.answered == 0 and first.points == 0

    rows = harness.export_rows(participants)
    assert len(rows) == 1 + 24 * 36
    assert len({len(row) for row in rows}) == 1

    report = app.vars_for_admin_report(session.subsessions[0])
    assert report['finished'] == 24
    assert sum(row['n'] for row in report['table']) == 24 * 36 - 1

    if export_path:
        harness.write_export(participants, export_path)


def test_partial_timeout():
    """Истечение времени: засчитывается только полный ответ."""
    session, participants = harness.make_session(2)
    player = participants[0].players[0]
    page = app.Question
    # Выбран только вариант: oTree запишет нули, приложение заменит их пустыми значениями.
    timeout = harness.app_submission(page, {'choice': 1}, timeout_happened=True)
    assert harness.submit(page, player, timeout, {'choice'})
    assert player.answered == 0 and player.points == 0
    assert player.field_maybe_none('choice') is None
    assert player.field_maybe_none('confidence') is None
    # Выбрано и то и другое.
    player = participants[0].players[1]
    timeout = harness.app_submission(
        page, {'choice': player.correct_option, 'confidence': 80}, timeout_happened=True
    )
    assert harness.submit(page, player, timeout, {'choice', 'confidence'})
    assert player.answered == 1 and player.is_correct == 1 and player.points == 84
    # Подделанная уверенность не принимается.
    values, errors = harness.validate(page, player, {'choice': 1, 'confidence': 77})
    assert errors
    values, errors = harness.validate(page, player, {'choice': 1, 'confidence': 120})
    assert errors


def test_lost_answer_is_not_read_as_none():
    """Чтение пустого поля должно падать так же, как в oTree."""
    session, participants = harness.make_session(1)
    player = participants[0].players[0]
    try:
        player.confidence
    except TypeError:
        return
    raise AssertionError('заглушка не воспроизводит ошибку чтения пустого поля')


if __name__ == '__main__':
    export = sys.argv[1] if len(sys.argv) > 1 else None
    for name, test in list(globals().items()):
        if name.startswith('test_') and callable(test):
            test(export) if name == 'test_full_run' else test()
            print('ok', name)
    print('Все проверки пройдены.')
