from os import environ

SESSION_CONFIGS = [
    dict(
        name='epistemic_exam',
        display_name='Эпистемический экзамен',
        app_sequence=['epistemic_exam'],
        num_demo_participants=6,
        time_per_question=30,
    ),
]

SESSION_CONFIG_DEFAULTS = dict(
    real_world_currency_per_point=0.05,
    participation_fee=0.00,
    doc='Эксперимент о калибровке уверенности с квадратичным правилом оценки.',
)

PARTICIPANT_FIELDS = ['treatment', 'schedule']
SESSION_FIELDS = []

LANGUAGE_CODE = 'ru'
REAL_WORLD_CURRENCY_CODE = 'RUB'
USE_POINTS = True
POINTS_CUSTOM_NAME = 'очк.'

ADMIN_USERNAME = 'admin'
# Пароль администратора задаётся переменной окружения OTREE_ADMIN_PASSWORD.
ADMIN_PASSWORD = environ.get('OTREE_ADMIN_PASSWORD')

DEMO_PAGE_INTRO_HTML = ''

# Перед запуском на сервере задайте собственный ключ в OTREE_SECRET_KEY.
SECRET_KEY = environ.get('OTREE_SECRET_KEY', 'epistemic-exam-local-development-key')
