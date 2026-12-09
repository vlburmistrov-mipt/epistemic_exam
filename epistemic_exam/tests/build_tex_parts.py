"""Генерирует приложения к отчёту из инструкции и контрольных вопросов oTree."""
import re
from html.parser import HTMLParser

import harness
from harness import app

OUT = harness.ROOT / 'paper' / 'generated'


def tex(text):
    text = re.sub(r'\s+', ' ', text)
    return text.replace('%', r'\%').replace('₽', 'руб.')


class ToLatex(HTMLParser):
    def __init__(self):
        super().__init__()
        self.out = []
        self.buffer = []
        self.row = None
        self.rows = []
        self.cell = None

    def flush(self):
        text = tex(''.join(self.buffer)).strip()
        self.buffer = []
        return text

    def handle_starttag(self, tag, attrs):
        if tag == 'i':
            self.handle_data(r'\emph{')
        elif tag == 'table':
            self.rows = []
        elif tag == 'tr':
            self.row = []
        elif tag in ('td', 'th'):
            self.cell = []

    def handle_endtag(self, tag):
        if tag == 'i':
            self.handle_data('}')
        elif tag == 'h5':
            self.out.append(r'\paragraph{' + self.flush() + '}')
        elif tag == 'p':
            self.out.append(self.flush() + '\n')
        elif tag in ('td', 'th'):
            self.row.append(tex(''.join(self.cell)).strip())
            self.cell = None
        elif tag == 'tr':
            self.rows.append(self.row)
        elif tag == 'table':
            columns = 'l' + 'r' * (len(self.rows[0]) - 1)
            self.out.append(r'\begin{center}\begin{tabular}{' + columns + r'}\toprule')
            self.out.append(' & '.join(self.rows[0]) + r' \\\midrule')
            for row in self.rows[1:]:
                self.out.append(' & '.join(row) + r' \\')
            self.out.append(r'\bottomrule\end{tabular}\end{center}')

    def handle_data(self, data):
        if self.cell is not None:
            self.cell.append(data)
        else:
            self.buffer.append(data)


def main():
    OUT.mkdir(parents=True, exist_ok=True)
    _, participants = harness.make_session(2)
    player = participants[0].players[0]
    context = {
        'player': player,
        'C': app.C,
        '_page': app.Intro,
        **app.Intro.vars_for_template(player),
    }
    source = (harness.APP_DIR / 'Instructions.html').read_text(encoding='utf-8')
    html = harness.render_nodes(harness.parse(source), context, {})
    parser = ToLatex()
    parser.feed(html)
    (OUT / 'instructions.tex').write_text('\n'.join(parser.out) + '\n', encoding='utf-8')

    lines = [r'\begin{enumerate}']
    for name, (answer, _) in app.COMPREHENSION.items():
        field = type(player).__dict__[name].props
        label = tex(field['label'])
        choice_labels = dict(field.get('choices') or [])
        shown = tex(str(choice_labels[answer])) if choice_labels else rf'\({answer}\)'
        lines.append(rf'\item {label} \textit{{Ответ: {shown}.}}')
    lines.append(r'\end{enumerate}')
    (OUT / 'comprehension.tex').write_text('\n'.join(lines) + '\n', encoding='utf-8')
    print('Инструкция и контрольные вопросы записаны в', OUT)


if __name__ == '__main__':
    main()
