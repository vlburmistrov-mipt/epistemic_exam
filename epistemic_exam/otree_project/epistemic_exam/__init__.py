import random
from pathlib import Path

from otree.api import *

from . import logic

doc = """
Эпистемический экзамен. Участник отвечает на 36 вопросов с двумя вариантами
ответа и указывает вероятность того, что ответ верен. Очки начисляются по
квадратичному правилу Брайера. Половина участников получает сводку о своей
калибровке между блоками.
"""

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
    TIME_BETWEEN_BLOCKS = 120
    CONFIDENCE_LEVELS = logic.CONFIDENCE_LEVELS


# Правильные ответы контрольных вопросов и пояснения при ошибке.
COMPREHENSION = dict(
    comp_1=(84, 'Неверно. Ответ верный: 100 − (100 − 80)² / 25 = 84.'),
    comp_2=(-156, 'Неверно. Ответ неверный: 100 − 80² / 25 = −156.'),
    comp_3=(70, 'Неверно. В среднем выгоднее всего указывать свою настоящую вероятность.'),
    comp_4=(50, 'Неверно. При уверенности 50% очки равны 0 при любом исходе.'),
    comp_5=(60, 'Неверно. Ошибка в оценке равна 2, поэтому бонус равен 100 − 10 · 2² = 60.'),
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
    choice = models.IntegerField(blank=True, min=0, max=1)
    confidence = models.IntegerField(blank=True, min=50, max=100)
    rt_ms = models.IntegerField(blank=True)
    blur_count = models.IntegerField(blank=True)

    # Результат вопроса.
    answered = models.IntegerField(initial=0)
    is_correct = models.IntegerField(initial=0)
    points = models.IntegerField(initial=0)

    # Оценка числа верных ответов после блока.
    estimate = models.IntegerField(
        min=0,
        max=C.QUESTIONS_PER_BLOCK,
        label=f'На сколько из {C.QUESTIONS_PER_BLOCK} вопросов этого блока вы ответили верно?',
    )
    actual_correct = models.IntegerField(blank=True)
    estimate_bonus = models.IntegerField(initial=0)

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
        min=0,
        max=100,
        label='После блока вы оценили, что ответили верно на 9 вопросов, а на самом деле верных ответов 7. Какой бонус вы получите за оценку?',
    )
    comp_6 = models.IntegerField(
        choices=[[1, 'Да'], [0, 'Нет']],
        widget=widgets.RadioSelect,
        label='Зависит ли ваша выплата от результатов других участников?',
    )
    comp_errors = models.IntegerField(initial=0)

    # Анкета.
    gender = models.StringField(
        choices=[['f', 'Женский'], ['m', 'Мужской'], ['na', 'Не хочу указывать']],
        widget=widgets.RadioSelect,
        label='Пол',
    )
    study_year = models.IntegerField(
        choices=[
            [1, '1 курс'],
            [2, '2 курс'],
            [3, '3 курс'],
            [4, '4 курс'],
            [5, 'Магистратура'],
            [6, 'Другое'],
        ],
        label='Курс обучения',
    )
    risk = models.IntegerField(
        choices=list(range(0, 11)),
        widget=widgets.RadioSelectHorizontal,
        label='Насколько вы в целом готовы идти на риск? 0 — совсем не готов(а), 10 — полностью готов(а).',
    )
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
            player.participant.schedule = logic.build_schedule(ACTIVE, random)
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


def is_block_end(player: Player):
    return player.position == C.QUESTIONS_PER_BLOCK


def block_rounds(player: Player):
    last = player.block * C.QUESTIONS_PER_BLOCK
    return player.in_rounds(last - C.QUESTIONS_PER_BLOCK + 1, last)


def answered_rows(rounds):
    return [(p.confidence, p.is_correct) for p in rounds if p.answered == 1]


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
    total = C.ENDOWMENT + sum(p.points + p.estimate_bonus for p in rounds)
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
        if choice not in (0, 1) or confidence not in C.CONFIDENCE_LEVELS:
            player.choice = None
            player.confidence = None
            player.answered = 0
            player.points = 0
            return
        player.answered = 1
        player.is_correct = int(choice == player.correct_option)
        player.points = logic.score(confidence, player.is_correct == 1)


class BlockEstimate(Page):
    form_model = 'player'
    form_fields = ['estimate']

    @staticmethod
    def is_displayed(player: Player):
        return is_block_end(player)

    @staticmethod
    def before_next_page(player: Player, timeout_happened):
        player.actual_correct = sum(p.is_correct for p in block_rounds(player))
        player.estimate_bonus = logic.bonus(player.estimate, player.actual_correct)
        if player.round_number == C.NUM_ROUNDS:
            set_final_payoff(player)


class BlockFeedback(Page):
    timeout_seconds = C.TIME_BETWEEN_BLOCKS
    timer_text = 'Следующий блок начнётся через:'

    @staticmethod
    def is_displayed(player: Player):
        return (
            is_block_end(player)
            and player.block < C.NUM_BLOCKS
            and player.participant.treatment == 'feedback'
        )

    @staticmethod
    def vars_for_template(player: Player):
        return dict(summary=logic.summarize(answered_rows(block_rounds(player))))


class BlockPause(Page):
    timeout_seconds = C.TIME_BETWEEN_BLOCKS
    timer_text = 'Следующий блок начнётся через:'

    @staticmethod
    def is_displayed(player: Player):
        return (
            is_block_end(player)
            and player.block < C.NUM_BLOCKS
            and player.participant.treatment == 'control'
        )


class Survey(Page):
    form_model = 'player'
    form_fields = ['gender', 'study_year', 'risk', 'used_help']

    @staticmethod
    def is_displayed(player: Player):
        return player.round_number == C.NUM_ROUNDS


class Results(Page):
    @staticmethod
    def is_displayed(player: Player):
        return player.round_number == C.NUM_ROUNDS

    @staticmethod
    def vars_for_template(player: Player):
        rounds = player.in_all_rounds()
        return dict(
            summary=logic.summarize(answered_rows(rounds)),
            question_points=sum(p.points for p in rounds),
            question_points_signed=logic.signed(sum(p.points for p in rounds)),
            bonus_points=sum(p.estimate_bonus for p in rounds),
            money=player.participant.payoff_plus_participation_fee(),
        )


page_sequence = [
    Intro,
    Comprehension,
    Question,
    BlockEstimate,
    BlockFeedback,
    BlockPause,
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
    'correct_option',
    'choice',
    'confidence',
    'answered',
    'is_correct',
    'points',
    'rt_ms',
    'blur_count',
    'estimate',
    'actual_correct',
    'estimate_bonus',
    'comp_errors',
    'gender',
    'study_year',
    'risk',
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
            player.correct_option,
            maybe('choice'),
            maybe('confidence'),
            player.answered,
            player.is_correct,
            player.points,
            maybe('rt_ms'),
            maybe('blur_count'),
            maybe('estimate'),
            maybe('actual_correct'),
            player.estimate_bonus,
            player.comp_errors,
            maybe('gender'),
            maybe('study_year'),
            maybe('risk'),
            maybe('used_help'),
            maybe('total_points'),
        ]
