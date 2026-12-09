"""Прогон приложения на заглушке otree.api: страницы, формы, шаблоны, боты, экспорт.

Шаблоны рендерятся строго: неизвестная переменная считается ошибкой. Форматы
тегов соответствуют шаблонизатору oTree, но это упрощённая реализация.
"""
import csv
import importlib
import random
import re
import sys
from pathlib import Path
from types import SimpleNamespace

ROOT = Path(__file__).resolve().parent.parent
PROJECT = ROOT / 'otree_project'
sys.path.insert(0, str(ROOT / 'tests' / 'stubs'))
sys.path.insert(0, str(PROJECT))

app = importlib.import_module('epistemic_exam')
tests_module = importlib.import_module('epistemic_exam.tests')
logic_module = importlib.import_module('epistemic_exam.logic')
APP_DIR = PROJECT / 'epistemic_exam'
TOKEN = re.compile(r'\{\{(.*?)\}\}', re.S)


# Шаблоны


def parse(text):
    """Разбирает шаблон в дерево узлов."""
    root, stack = [], []
    current = root
    pos = 0
    for match in TOKEN.finditer(text):
        current.append(('text', text[pos:match.start()]))
        pos = match.end()
        expr = match.group(1).strip()
        head = expr.split(None, 1)[0]
        if head in ('block', 'for', 'if'):
            node = [head, expr.split(None, 1)[1], []]
            current.append(tuple(node))
            stack.append(current)
            current = node[2]
        elif head in ('elif', 'else'):
            current.append((head, expr[len(head):].strip()))
        elif head in ('endblock', 'endfor', 'endif'):
            current = stack.pop()
        else:
            current.append(('expr', expr))
    current.append(('text', text[pos:]))
    if stack:
        raise ValueError('незакрытый тег в шаблоне')
    return root


def resolve(expr, context):
    expr = expr.strip()
    if expr.lstrip('-').isdigit():
        return int(expr)
    obj = context
    for word in expr.split('.'):
        if isinstance(obj, dict) and word in obj:
            obj = obj[word]
        elif not isinstance(obj, dict) and hasattr(obj, word):
            obj = getattr(obj, word)
        else:
            raise KeyError(f'в шаблоне неизвестно: {expr}')
    return obj


def condition(expr, context):
    match = re.match(r'(.+?)\s+(==|!=|<|>)\s+(.+)', expr)
    if match:
        left, op, right = match.groups()
        a, b = resolve(left, context), resolve(right, context)
        return {'==': a == b, '!=': a != b, '<': a < b, '>': a > b}[op]
    return bool(resolve(expr, context))


def render_nodes(nodes, context, blocks):
    out = []
    for node in nodes:
        kind = node[0]
        if kind == 'text':
            out.append(node[1])
        elif kind == 'block':
            blocks[node[1]] = render_nodes(node[2], context, blocks)
        elif kind == 'for':
            name, _, source = node[1].partition(' in ')
            for value in resolve(source, context):
                out.append(render_nodes(node[2], {**context, name.strip(): value}, blocks))
        elif kind == 'if':
            branches, condition_text, part = [], node[1], []
            for child in node[2]:
                if child[0] in ('elif', 'else'):
                    branches.append((condition_text, part))
                    condition_text, part = (child[1] if child[0] == 'elif' else None), []
                else:
                    part.append(child)
            branches.append((condition_text, part))
            for text, part in branches:
                if text is None or condition(text, context):
                    out.append(render_nodes(part, context, blocks))
                    break
        elif kind == 'expr':
            expr = node[1]
            if expr.startswith('include_sibling'):
                name = expr.split("'")[1]
                out.append(render_nodes(parse((APP_DIR / name).read_text(encoding='utf-8')), context, blocks))
            elif expr == 'next_button':
                out.append('<p><button class="otree-btn-next btn btn-primary">Далее</button></p>')
            elif expr == 'formfields':
                out.append(render_form(context['_page'], context['player']))
            else:
                out.append(str(resolve(expr, context)))
    return ''.join(out)


def render_form(page, player):
    html = []
    for name in page.form_fields:
        props = type(player).__dict__[name].props
        html.append(f'<div class="mb-3"><label class="col-form-label">{props.get("label", name)}</label>')
        choices = props.get('choices')
        if choices:
            for choice in choices:
                value, label = choice if isinstance(choice, (list, tuple)) else (choice, choice)
                html.append(
                    f'<div class="form-check"><input class="form-check-input" type="radio" name="{name}" value="{value}">'
                    f'<label class="form-check-label">{label}</label></div>'
                )
        else:
            input_type = 'text' if type(player).__dict__[name].kind == 'str' else 'number'
            html.append(f'<input class="form-control" type="{input_type}" name="{name}" style="max-width:12rem">')
        html.append('</div>')
    return ''.join(html)


def render_page(page, player, extra):
    template = APP_DIR / f'{page.__name__}.html'
    context = {
        'player': player,
        'C': app.C,
        'participant': player.participant,
        'session': player.session,
        '_page': page,
        **extra,
    }
    blocks = {}
    render_nodes(parse(template.read_text(encoding='utf-8')), context, blocks)
    timer = ''
    limit = page.get_timeout_seconds(player) if hasattr(page, 'get_timeout_seconds') else page.timeout_seconds
    if limit:
        timer = f'<div class="otree-timer alert alert-warning"><p>{page.timer_text} <b>0:{limit:02d}</b></p></div>'
    return blocks, timer


# Формы


def validate(page, player, post):
    """Повторяет проверку форм oTree. Возвращает (значения, ошибки)."""
    fields = page.form_fields
    if hasattr(page, 'get_form_fields'):
        fields = page.get_form_fields(player)
    values, errors = {}, {}
    for name in fields:
        props = type(player).__dict__[name].props
        raw = post.get(name)
        if raw in (None, ''):
            values[name] = None
            if not props.get('blank'):
                errors[name] = 'обязательное поле'
            continue
        value = raw if type(player).__dict__[name].kind == 'str' else int(raw)
        values[name] = value
        choices = props.get('choices')
        if choices:
            allowed = [c[0] if isinstance(c, (list, tuple)) else c for c in choices]
            if value not in allowed:
                errors[name] = 'нет такого варианта'
        elif isinstance(value, int):
            low = props.get('min', 0)
            high = props.get('max')
            if value < low or (high is not None and value > high):
                errors[name] = 'вне диапазона'
    if not errors and hasattr(page, 'error_message'):
        result = page.error_message(player, values)
        if isinstance(result, dict):
            errors.update(result)
        elif result:
            errors['__all__'] = result
    return values, errors


def submit(page, player, submission, rendered_fields):
    if submission.check_html:
        missing = [name for name in submission.post if name not in rendered_fields]
        if missing:
            raise AssertionError(f'{page.__name__}: в HTML нет полей {missing}')
    values, errors = validate(page, player, submission.post)
    if submission.timeout_happened:
        # Как в oTree: ошибка всей формы заменяет все поля значениями по умолчанию
        # (0 для чисел), ошибка поля заменяет только это поле.
        for name, value in values.items():
            replaced = '__all__' in errors or name in errors
            setattr(player, name, 0 if replaced else value)
    elif submission.must_fail:
        if not errors:
            raise AssertionError(f'{page.__name__}: неверная отправка прошла проверку')
        return False
    elif errors:
        raise AssertionError(f'{page.__name__}: ошибка формы {errors}, данные {submission.post}')
    else:
        for name, value in values.items():
            setattr(player, name, value)
    if hasattr(page, 'before_next_page'):
        page.before_next_page(player, submission.timeout_happened)
    return True


# Сессия


def make_session(n, seed=0):
    random.seed(seed)
    config = dict(real_world_currency_per_point=0.05, participation_fee=0.0, time_per_question=30)
    session = SimpleNamespace(config=config, code='stubrun', subsessions=[])
    participants = []
    for i in range(n):
        participant = SimpleNamespace(code=f'p{i:03d}', players=[], treatment=None, schedule=None)
        participant.payoff_plus_participation_fee = (
            lambda p=participant: f'{float(p.players[-1].payoff) * 0.05:.2f} ₽'
        )
        participants.append(participant)
    for round_number in range(1, app.C.NUM_ROUNDS + 1):
        subsession = app.Subsession(session, round_number)
        for i, participant in enumerate(participants, start=1):
            player = app.Player(session, participant, round_number, i)
            participant.players.append(player)
            subsession.players.append(player)
        session.subsessions.append(subsession)
        app.creating_session(subsession)
    return session, participants


def play_participant(participant, on_render=None):
    """Проводит участника по страницам, беря отправки у бота из tests.py."""
    state = {}
    bot = tests_module.PlayerBot(lambda: state['player'])
    last_page = None
    for player in participant.players:
        state['player'] = player
        generator = bot.play_round()
        pending = []

        def next_submission():
            try:
                item = next(generator)
            except StopIteration:
                return None
            if isinstance(item, app_submission):
                return item
            if isinstance(item, tuple):
                return app_submission(item[0], item[1])
            return app_submission(item)

        for page in app.page_sequence:
            if hasattr(page, 'is_displayed') and not page.is_displayed(player):
                continue
            extra = page.vars_for_template(player) if hasattr(page, 'vars_for_template') else {}
            blocks, timer = render_page(page, player, extra)
            if on_render:
                on_render(page, player, blocks, timer)
            last_page = page
            if page is app.Results:
                continue
            while True:
                submission = pending.pop() if pending else next_submission()
                if submission is None:
                    raise AssertionError(f'бот закончил раньше страницы {page.__name__}')
                if submission.page is not page:
                    raise AssertionError(
                        f'раунд {player.round_number}: бот отправляет {submission.page.__name__}, '
                        f'а участник на {page.__name__}'
                    )
                html = ''.join(blocks.values())
                rendered = set(re.findall(r'name="(\w+)"', html))
                if submit(page, player, submission, rendered):
                    break
                extra = page.vars_for_template(player) if hasattr(page, 'vars_for_template') else {}
                blocks, timer = render_page(page, player, extra)
        if next_submission() is not None:
            raise AssertionError(f'раунд {player.round_number}: у бота остались лишние отправки')
    if last_page is not app.Results:
        raise AssertionError('участник не дошёл до страницы результатов')


from otree.api import Submission as app_submission  # noqa: E402


def export_rows(participants):
    players = sorted(
        (p for participant in participants for p in participant.players),
        key=lambda p: (p.round_number, p.participant.code),
    )
    return list(app.custom_export(players))


def write_export(participants, path):
    with Path(path).open('w', encoding='utf-8', newline='') as f:
        csv.writer(f).writerows(export_rows(participants))
