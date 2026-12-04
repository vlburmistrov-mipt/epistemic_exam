# Эпистемический экзамен

[Текст проекта](paper/project.pdf)

36 вопросов. Лёгкий и трудный старт сменяются общим блоком. После третьего блока участники отзывают три позиции, прежде чем увидят результаты.

## Запуск на Linux, macOS и Windows

Из корня проекта:

~~~text
cd otree_project
otree test epistemic_exam 6
otree devserver 127.0.0.1:8000
~~~

Если команда `otree` недоступна, один раз установите зависимости из папки `otree_project`: `python -m pip install -r requirements.txt`. Если oTree уже установлен в виртуальном окружении, используйте это окружение.

Первая команда проверяет проект шестью ботами. Успешный прогон заканчивается строкой `Bots completed session`. Для обычного запуска достаточно `otree devserver 127.0.0.1:8000`.

Откройте [localhost:8000](http://localhost:8000) и выберите **Demo → Эпистемический экзамен**. После 36-го вопроса отметьте три позиции и проверьте итоговые очки. Для групповой пробы используйте **Sessions → Create new session**. Остановка сервера — `Ctrl+C`.

## Анализ новой сессии

Скачайте **Data → Custom export → epistemic_exam**. Из корня проекта подставьте путь к скачанному CSV:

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
