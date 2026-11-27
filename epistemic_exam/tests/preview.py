"""Статический просмотр страниц и проверка JavaScript на странице вопроса.

Запуск: python3 tests/preview.py <папка_вывода> [путь_к_bootstrap.min.css]
Страницы собираются упрощённым рендерером из harness.py, без сервера oTree.
"""
import sys
from pathlib import Path

import harness
from playwright.sync_api import sync_playwright


def main():
    out = Path(sys.argv[1])
    out.mkdir(parents=True, exist_ok=True)
    css = sys.argv[2] if len(sys.argv) > 2 else ''
    captured = {}

    def on_render(page, player, blocks, timer):
        key = page.__name__
        if key not in captured:
            # Страницы сводки интереснее показывать после реальных ответов.
            captured[key] = (blocks, timer)

    session, participants = harness.make_session(6)
    for participant in participants:
        harness.play_participant(participant, on_render)

    head = f'<link rel="stylesheet" href="file://{css}">' if css else ''
    for name, (blocks, timer) in captured.items():
        html = f"""<!doctype html><html lang="ru"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">{head}{blocks.get('styles', '')}</head>
<body><div class="otree-body container"><h2 class="otree-title page-header">{blocks.get('title', '')}</h2>{timer}
<form class="otree-form" id="form" onsubmit="return false">{blocks.get('content', '')}</form></div>{blocks.get('scripts', '')}</body></html>"""
        (out / f'{name}.html').write_text(html, encoding='utf-8')

    with sync_playwright() as p:
        browser = p.chromium.launch()
        page = browser.new_page(viewport={'width': 900, 'height': 900})
        errors = []
        page.on('pageerror', lambda e: errors.append(str(e)))
        for name in captured:
            page.goto(f'file://{out / name}.html')
            page.screenshot(path=str(out / f'{name}.png'), full_page=True)

        # Поведение страницы вопроса.
        page.goto(f'file://{out}/Question.html')
        next_button = page.locator('#next-question')
        assert next_button.is_disabled()
        assert page.locator('#gain').inner_text() == '—'
        page.locator('.opt').first.click()
        assert next_button.is_disabled(), 'кнопка должна ждать уверенность'
        assert page.locator('#f-choice').input_value() == '0'
        page.locator('.conf[data-value="80"]').click()
        assert page.locator('#f-confidence').input_value() == '80'
        assert page.locator('#gain').inner_text() == '+84'
        assert page.locator('#loss').inner_text() == '−156'
        assert not next_button.is_disabled()
        assert int(page.locator('#f-rt').input_value()) >= 0
        page.locator('.conf[data-value="50"]').click()
        assert page.locator('#gain').inner_text() == '0'
        assert page.locator('#loss').inner_text() == '0'
        page.locator('.conf[data-value="100"]').click()
        assert page.locator('#gain').inner_text() == '+100'
        assert page.locator('#loss').inner_text() == '−300'
        assert page.locator('.conf.is-on').count() == 1
        page.evaluate("window.dispatchEvent(new Event('blur'))")
        assert page.locator('#f-blur').input_value() == '1'
        page.screenshot(path=str(out / 'Question_filled.png'), full_page=True)

        phone = browser.new_page(viewport={'width': 390, 'height': 800}, device_scale_factor=1)
        for name in ('Question', 'BlockFeedback', 'Results'):
            phone.goto(f'file://{out}/{name}.html')
            width = phone.evaluate('document.documentElement.scrollWidth')
            assert width <= 390, f'{name}: горизонтальная прокрутка на телефоне ({width}px)'
            phone.screenshot(path=str(out / f'{name}_phone.png'), full_page=True)
        phone.goto(f'file://{out}/Question.html')
        phone.locator('.opt').first.click()
        phone.locator('.conf[data-value="70"]').click()
        phone.screenshot(path=str(out / 'Question_phone.png'), full_page=True)

        browser.close()
    assert not errors, errors
    print('Страницы:', ', '.join(captured))
    print('JavaScript страницы вопроса работает, горизонтальной прокрутки на телефоне нет.')


if __name__ == '__main__':
    main()
