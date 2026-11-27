"""Минимальная замена otree.api для проверки логики приложения без oTree.

Повторяет те правила настоящего oTree, от которых зависит приложение (значения
по числовым полям, ошибка при чтении пустого поля, порядок вызовов страницы).
Это не проверка совместимости с oTree: её выполняет команда `otree test`.
"""


class Currency(float):
    pass


cu = Currency


class BaseConstants:
    pass


class Field:
    def __init__(self, kind, **props):
        self.kind = kind
        self.props = props


class models:
    @staticmethod
    def IntegerField(**props):
        return Field('int', **props)

    @staticmethod
    def StringField(**props):
        return Field('str', **props)


class widgets:
    RadioSelect = 'RadioSelect'
    RadioSelectHorizontal = 'RadioSelectHorizontal'


class BaseSubsession:
    def __init__(self, session, round_number):
        self.session = session
        self.round_number = round_number
        self.players = []

    def get_players(self):
        return self.players

    def in_all_rounds(self):
        return self.session.subsessions

    def in_round(self, number):
        return self.session.subsessions[number - 1]


class BaseGroup:
    pass


class BasePlayer:
    def __init__(self, session, participant, round_number, id_in_subsession):
        object.__setattr__(self, '_ready', False)
        fields = {
            name: value
            for klass in type(self).__mro__
            for name, value in vars(klass).items()
            if isinstance(value, Field)
        }
        object.__setattr__(self, '_fields', fields)
        for name, field in fields.items():
            object.__setattr__(self, name, field.props.get('initial'))
        self.session = session
        self.participant = participant
        self.round_number = round_number
        self.id_in_subsession = id_in_subsession
        self.payoff = Currency(0)
        object.__setattr__(self, '_ready', True)

    def __getattribute__(self, name):
        value = object.__getattribute__(self, name)
        if value is None and not name.startswith('_') and name in object.__getattribute__(self, '_fields'):
            raise TypeError(f'player.{name} is None. Accessing a null field is an error.')
        return value

    def __setattr__(self, name, value):
        if object.__getattribute__(self, '_ready') and name not in object.__getattribute__(self, '_fields') and name != 'payoff':
            raise AttributeError(f'нет такого поля у Player: {name}')
        object.__setattr__(self, name, value)

    def field_maybe_none(self, name):
        return object.__getattribute__(self, name)

    def in_all_rounds(self):
        return self.participant.players

    def in_rounds(self, first, last):
        return self.participant.players[first - 1:last]

    def in_round(self, number):
        return self.participant.players[number - 1]


class Page:
    form_model = None
    form_fields = []
    timeout_seconds = None
    timer_text = None


class WaitPage(Page):
    pass


class Submission:
    def __init__(self, page, post=None, *, check_html=True, timeout_happened=False):
        self.page = page
        self.post = dict(post or {})
        self.check_html = check_html
        self.timeout_happened = timeout_happened
        self.must_fail = False


class SubmissionMustFail(Submission):
    def __init__(self, page, post=None, *, check_html=True):
        super().__init__(page, post, check_html=check_html)
        self.must_fail = True


def expect(actual, expected):
    if actual != expected:
        raise AssertionError(f'expect: получено {actual!r}, ожидалось {expected!r}')


class Bot:
    def __init__(self, player_getter):
        self._player_getter = player_getter

    @property
    def player(self):
        return self._player_getter()

    @property
    def round_number(self):
        return self.player.round_number

    @property
    def participant(self):
        return self.player.participant
