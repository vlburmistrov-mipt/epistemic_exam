# Эпистемический экзамен

[Текст проекта](paper/project.pdf)

36 вопросов. Лёгкий и трудный старт сменяются общим блоком. После третьего блока участники отзывают три позиции, прежде чем увидят результаты.

## Первый запуск на Mac

Из корня проекта активируйте окружение. Если папки `.venv` ещё нет, выполните `python3 -m venv .venv`.

~~~bash
source .venv/bin/activate
python -m pip install -r otree_project/requirements.txt
~~~

Создайте чистую папку для пробы. Команда копирует приложение и шаблоны. База старых сессий остаётся в проекте.

~~~bash
run_dir="$(mktemp -d /tmp/epistemic-exam.XXXXXX)"
cp -R otree_project/_static otree_project/_templates otree_project/epistemic_exam otree_project/settings.py "$run_dir/"
echo "$run_dir"
cd "$run_dir"
~~~

## Проверка и пробный запуск

В чистой папке запустите шесть ботов. При успехе oTree напечатает `Bots completed session`.

~~~bash
otree test epistemic_exam 6
otree devserver 127.0.0.1:8000
~~~

Откройте [localhost:8000](http://localhost:8000). В разделе **Demo** выберите «Эпистемический экзамен» и откройте ссылку участника. Проверьте весь путь:

1. Пройдите контрольные вопросы. Оставьте один вопрос без ответа до конца таймера и убедитесь, что открылся следующий вопрос.
2. После 36-го вопроса проверьте экран отзыва. Кнопка подтверждения должна стать доступна, когда отмечены ровно три позиции.
3. На экране результатов проверьте очки по блокам, сравнение способов отзыва и итоговую выплату.

Для групповой пробы откройте **Sessions → Create new session → Эпистемический экзамен** и создайте сессию на несколько участников. Адрес `127.0.0.1` доступен с этого компьютера. Чтобы остановить сервер, нажмите `Ctrl+C`. Для повторного запуска той же пробы откройте напечатанную папку и снова выполните `otree devserver 127.0.0.1:8000` из активированного окружения.

## Анализ новой сессии

Скачайте **Data → Custom export → epistemic_exam**. В новом окне Терминала вернитесь в корень проекта, выполните `source .venv/bin/activate` и подставьте путь к скачанному CSV:

~~~bash
python -m pip install -r analysis/requirements.txt
python analysis/analyze.py "/путь/к/custom_export.csv" --out results
~~~

При выгрузке нескольких сессий добавьте параметр --session КОД. Код находится в столбце session_code. Скрипт выводит отчёт в консоль и сохраняет results/results.md и три таблицы по участникам.

Для пробного прогона с синтетическими данными:

~~~bash
python analysis/simulate.py synthetic_withdrawal.csv
python analysis/analyze.py synthetic_withdrawal.csv --out results_demo
~~~

## Локальные тесты и пересборка

~~~bash
python tests/test_app.py
python tests/test_analysis.py
python tests/build_tex_parts.py
cd paper
xelatex project.tex
xelatex project.tex
~~~

Инструкция и контрольные вопросы генерируются из oTree. Для пересборки PDF нужен XeLaTeX.

## Пробный прогон с локальной моделью

При запущенном Ollama и установленной `gemma4:12b` из корня проекта:

~~~bash
python analysis/simulate_llm.py --agents 6 --out results_llm/новый_прогон
python analysis/analyze.py results_llm/новый_прогон/export.csv --out results_llm/новый_прогон/analysis
~~~

Модель получает вопросы целыми блоками без таймера. В отдельный запрос на отзыв передаются только вопросы и выбранные ответы последнего блока. Повторные прогоны одной модели дают описательные результаты для этого промпта и настроек. Они не служат выборкой людей для проверки H1–H4.
