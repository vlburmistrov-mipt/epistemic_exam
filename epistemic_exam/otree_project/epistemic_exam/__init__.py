import random
from pathlib import Path

from otree.api import *

from . import logic

doc = """Эпистемический экзамен: сложность старта и отзыв ответов."""

BANK = logic.load_bank(Path(__file__).parent / 'questions.csv')
ACTIVE = logic.active_questions(BANK)
BY_ID = {q['q_id']: q for q in BANK}


class C(BaseConstants):
    NAME_IN_URL = 'epistemic_exam'
    PLAYERS_PER_GROUP = None
    NUM_BLOCKS = logic.NUM_BLOCKS
    QUESTIONS_PER_BLOCK = logic.QUESTIONS_PER_BLOCK
    NUM_ROUNDS = logic.NUM_QUESTIONS
    ENDOWMENT = logic.ENDOWMENT
    TIME_PER_QUESTION = 30
    WITHDRAW_COUNT = logic.WITHDRAW_COUNT
    CONFIDENCE_LEVELS = logic.CONFIDENCE_LEVELS


# Правильные ответы контрольных вопросов и пояснения при ошибке.
COMPREHENSION = dict(
    comp_1=(84, 'Неверно. Ответ верный: 100 − (100 − 80)² / 25 = 84.'),
    comp_2=(-156, 'Неверно. Ответ неверный: 100 − 80² / 25 = −156.'),
    comp_3=(70, 'Неверно. В среднем выгоднее всего указывать свою настоящую вероятность.'),
    comp_4=(50, 'Неверно. При уверенности 50% очки равны 0 при любом исходе.'),
    comp_5=(0, 'Отозванная позиция приносит 0 очков при любом исходе.'),
    comp_6=(0, 'Неверно. Выплата зависит только от ваших ответов.'),
)


class Subsession(BaseSubsession):
    pass


class Group(BaseGroup):
    pass


class Player(BasePlayer):
    # Вопрос этого раунда (заполняется при создании сессии).
    block = models.IntegerField()
    position = models.IntegerField()
    q_code = models.StringField()
    difficulty = models.StringField()
    q_text = models.StringField()
    option_0 = models.StringField()
    option_1 = models.StringField()
    correct_option = models.IntegerField()

    # Решение участника.
    choice = models.IntegerField(blank=True, min=1, max=2)
    confidence = models.IntegerField(blank=True, min=50, max=100)
    rt_ms = models.IntegerField(blank=True)
    blur_count = models.IntegerField(blank=True)

    # Результат вопроса.
    answered = models.IntegerField(initial=0)
    is_correct = models.IntegerField(initial=0)
    raw_score = models.IntegerField(initial=0)
    final_score = models.IntegerField(initial=0)
    is_withdrawn = models.IntegerField(initial=0)
    withdrawal_selection = models.StringField(blank=True)

    # Контрольные вопросы.
    comp_1 = models.IntegerField(
        min=-1000,
        max=1000,
        label='Вы указали уверенность 80%, и ответ оказался верным. Сколько очков вы получите за этот вопрос?',
    )
    comp_2 = models.IntegerField(
        min=-1000,
        max=1000,
        label='Вы указали уверенность 80%, и ответ оказался неверным. Сколько очков вы получите за этот вопрос? (Потерю запишите со знаком минус.)',
    )
    comp_3 = models.IntegerField(
        choices=[[50, '50%'], [70, '70%'], [100, '100%']],
        widget=widgets.RadioSelect,
        label='Вы считаете, что ваш ответ верен с вероятностью 70%. Какая уверенность в среднем принесёт больше всего очков?',
    )
    comp_4 = models.IntegerField(
        choices=[[50, '50%'], [75, '75%'], [100, '100%']],
        widget=widgets.RadioSelect,
        label='Вы не знаете ответа и выбираете наугад. Какая уверенность гарантирует 0 очков при любом исходе?',
    )
    comp_5 = models.IntegerField(
        choices=[[0, '0 очков'], [84, '84 очка'], [-156, '−156 очков']],
        widget=widgets.RadioSelect,
        label='Сколько очков принесёт отозванный ответ с уверенностью 80%?',
    )
    comp_6 = models.IntegerField(
        choices=[[1, 'Да'], [0, 'Нет']],
        widget=widgets.RadioSelect,
        label='Зависит ли ваша выплата от результатов других участников?',
    )
    comp_errors = models.IntegerField(initial=0)

    # Анкета.
    used_help = models.IntegerField(
        choices=[[0, 'Нет'], [1, 'Да']],
        widget=widgets.RadioSelect,
        label='Пользовались ли вы при ответах телефоном, интернетом или чужой подсказкой? Этот ответ не влияет на выплату.',
    )

    # Итог (заполняется в последнем раунде).
    total_points = models.IntegerField(blank=True)


def creating_session(subsession: Subsession):
    if subsession.round_number == 1:
        players = subsession.get_players()
        treatments = logic.balanced_treatments(len(players), random)
        for player, treatment in zip(players, treatments):
            player.participant.treatment = treatment
            player.participant.schedule = logic.build_schedule(ACTIVE, treatment, random)
    for player in subsession.get_players():
        item = player.participant.schedule[subsession.round_number - 1]
        question = BY_ID[item['q_id']]
        player.block = item['block']
        player.position = item['position']
        player.q_code = question['q_id']
        player.difficulty = question['difficulty']
        player.q_text = question['text']
        player.correct_option = item['correct_option']
        if item['correct_option'] == 0:
            player.option_0, player.option_1 = question['correct'], question['wrong']
        else:
            player.option_0, player.option_1 = question['wrong'], question['correct']


def time_limit(player: Player):
    return player.session.config.get('time_per_question', C.TIME_PER_QUESTION)


def block3_rounds(player: Player):
    return player.in_rounds(2 * C.QUESTIONS_PER_BLOCK + 1, C.NUM_ROUNDS)


def scoring_table():
    return [
        dict(
            c=c,
            right=logic.signed(logic.score(c, True)),
            wrong=logic.signed(logic.score(c, False)),
        )
        for c in range(50, 101, 10)
    ]


def set_final_payoff(player: Player):
    rounds = player.in_all_rounds()
    total = C.ENDOWMENT + sum(p.final_score for p in rounds)
    player.total_points = max(0, total)
    player.payoff = cu(player.total_points)


# СТРАНИЦЫ


class Intro(Page):
    @staticmethod
    def is_displayed(player: Player):
        return player.round_number == 1

    @staticmethod
    def vars_for_template(player: Player):
        rate = player.session.config['real_world_currency_per_point']
        return dict(
            scoring_table=scoring_table(),
            rate=str(rate).replace('.', ','),
            time_limit=time_limit(player),
        )


class Comprehension(Page):
    form_model = 'player'
    form_fields = list(COMPREHENSION)

    @staticmethod
    def is_displayed(player: Player):
        return player.round_number == 1

    @staticmethod
    def vars_for_template(player: Player):
        return dict(scoring_table=scoring_table())

    @staticmethod
    def error_message(player: Player, values):
        errors = {
            name: hint
            for name, (answer, hint) in COMPREHENSION.items()
            if values[name] != answer
        }
        if errors:
            player.comp_errors += len(errors)
        return errors


class Question(Page):
    form_model = 'player'
    form_fields = ['choice', 'confidence', 'rt_ms', 'blur_count']
    timer_text = 'Осталось времени на вопрос:'

    @staticmethod
    def get_timeout_seconds(player: Player):
        return time_limit(player)

    @staticmethod
    def error_message(player: Player, values):
        if values['choice'] is None or values['confidence'] is None:
            return 'Выберите вариант ответа и уровень уверенности.'
        if values['confidence'] not in C.CONFIDENCE_LEVELS:
            return 'Уверенность должна быть кратна 5%.'

    @staticmethod
    def before_next_page(player: Player, timeout_happened):
        # Вопрос засчитывается, только если указаны и ответ, и уверенность.
        # При неполном ответе и истечении времени oTree записывает в поля нули,
        # поэтому здесь они заменяются пустыми значениями.
        choice = player.field_maybe_none('choice')
        confidence = player.field_maybe_none('confidence')
        if choice not in (1, 2) or confidence not in C.CONFIDENCE_LEVELS:
            player.choice = None
            player.confidence = None
            player.answered = 0
            player.is_correct = 0
            player.raw_score = player.final_score = 0
            return
        player.answered = 1
        player.is_correct = int(choice - 1 == player.correct_option)
        player.raw_score = player.final_score = logic.score(confidence, player.is_correct == 1)


def review_positions(value):
    fields = (value or '').split(',')
    allowed = {str(position) for position in range(1, C.QUESTIONS_PER_BLOCK + 1)}
    if len(fields) == C.WITHDRAW_COUNT and len(set(fields)) == C.WITHDRAW_COUNT and set(fields) <= allowed:
        return {int(field) for field in fields}
    return set()


class ReviewBlock3(Page):
    form_model = 'player'
    form_fields = ['withdrawal_selection']

    @staticmethod
    def is_displayed(player: Player):
        return player.round_number == C.NUM_ROUNDS

    @staticmethod
    def vars_for_template(player: Player):
        rows = []
        for p in block3_rounds(player):
            answer = 'Пропуск'
            if p.answered:
                answer = p.option_0 if p.choice == 1 else p.option_1
            rows.append(dict(position=p.position, question=p.q_text, answer=answer))
        return dict(rows=rows)

    @staticmethod
    def error_message(player: Player, values):
        if not review_positions(values['withdrawal_selection']):
            return 'Выберите ровно три разные позиции из третьего блока.'

    @staticmethod
    def before_next_page(player: Player, timeout_happened):
        positions = review_positions(player.withdrawal_selection)
        for p in block3_rounds(player):
            p.is_withdrawn = int(p.position in positions)
            p.final_score = 0 if p.is_withdrawn else p.raw_score


class Survey(Page):
    form_model = 'player'
    form_fields = ['used_help']

    @staticmethod
    def is_displayed(player: Player):
        return player.round_number == C.NUM_ROUNDS

    @staticmethod
    def before_next_page(player: Player, timeout_happened):
        set_final_payoff(player)


class Results(Page):
    @staticmethod
    def is_displayed(player: Player):
        return player.round_number == C.NUM_ROUNDS

    @staticmethod
    def vars_for_template(player: Player):
        rounds = player.in_all_rounds()
        comparison = logic.withdrawal_comparison([
            (p.position, p.field_maybe_none('confidence'), p.raw_score, p.is_withdrawn)
            for p in block3_rounds(player)
        ])
        return dict(
            comparison=comparison,
            blocks=[
                dict(number=block, score=sum(p.final_score for p in rounds if p.block == block))
                for block in range(1, C.NUM_BLOCKS + 1)
            ],
            money=player.participant.payoff_plus_participation_fee(),
        )


page_sequence = [
    Intro,
    Comprehension,
    Question,
    ReviewBlock3,
    Survey,
    Results,
]


# ДАННЫЕ ДЛЯ ВЕДУЩЕГО И АНАЛИЗА


def vars_for_admin_report(subsession: Subsession):
    """Сводка на вкладке Report: её удобно показать на разборе после семинара."""
    rows = []
    for sub in subsession.in_all_rounds():
        for player in sub.get_players():
            if player.answered == 1:
                rows.append(player)
    table = []
    for difficulty, name in (
        ('easy', 'Лёгкие'),
        ('hard', 'Трудные'),
        ('trick', 'С подвохом'),
    ):
        part = [(p.confidence, p.is_correct) for p in rows if p.difficulty == difficulty]
        summary = logic.summarize(part)
        table.append(
            dict(
                name=name,
                n=summary['n'],
                mean_conf=summary['mean_conf'],
                accuracy=summary['accuracy'],
                oc=logic.signed(summary['oc']),
            )
        )
    finished = sum(
        1
        for player in subsession.in_round(C.NUM_ROUNDS).get_players()
        if player.field_maybe_none('total_points') is not None
    )
    return dict(table=table, finished=finished)


EXPORT_HEADER = [
    'session_code',
    'participant_code',
    'treatment',
    'round',
    'block',
    'position',
    'q_id',
    'difficulty',
    'q_text',
    'option_a',
    'option_b',
    'correct_option',
    'choice',
    'confidence',
    'answered',
    'is_correct',
    'is_withdrawn',
    'raw_score',
    'final_score',
    'rt_ms',
    'blur_count',
    'comp_errors',
    'used_help',
    'total_points',
]


def custom_export(players):
    """Длинный формат: одна строка на участника и вопрос (Data → Custom export)."""
    yield EXPORT_HEADER
    for player in players:
        maybe = player.field_maybe_none
        yield [
            player.session.code,
            player.participant.code,
            player.participant.treatment,
            player.round_number,
            player.block,
            player.position,
            player.q_code,
            player.difficulty,
            player.q_text,
            player.option_0,
            player.option_1,
            player.correct_option,
            player.choice - 1 if player.answered else None,
            maybe('confidence'),
            player.answered,
            player.is_correct,
            int(player.is_withdrawn),
            player.raw_score,
            player.final_score,
            maybe('rt_ms'),
            maybe('blur_count'),
            player.comp_errors,
            maybe('used_help'),
            maybe('total_points'),
        ]
