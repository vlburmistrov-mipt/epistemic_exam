# Эпистемический экзамен

[Текст проекта](paper/project.pdf)

36 вопросов. Лёгкий и трудный старт сменяются общим блоком. После третьего блока участники отзывают три позиции, прежде чем увидят результаты.

## Запуск

~~~bash
cd otree_project
python -m pip install -r requirements.txt
otree devserver 127.0.0.1:8000
~~~

Откройте http://localhost:8000. Для индивидуальной пробы выберите Demo. Для группового запуска откройте Sessions → Create new session → «Эпистемический экзамен».

Новый протокол меняет схему данных. При наличии базы старой версии запускайте приложение из отдельной чистой копии папки otree_project без db.sqlite3. Сохраните старую базу для доступа к прежним сессиям.

## Анализ новой сессии

Скачайте **Data → Custom export → epistemic_exam**. Из корня проекта выполните:

~~~bash
python -m pip install -r analysis/requirements.txt
python analysis/analyze.py custom_export.csv --out results
~~~

При выгрузке нескольких сессий добавьте параметр --session КОД. Код находится в столбце session_code. Скрипт выводит отчёт в консоль и сохраняет results/results.md и три таблицы по участникам.

Для пробного прогона с синтетическими данными:

~~~bash
python analysis/simulate.py synthetic_withdrawal.csv
python analysis/analyze.py synthetic_withdrawal.csv --out results_demo
~~~

## Проверки и пересборка

~~~bash
python tests/test_app.py
python tests/test_analysis.py
python tests/build_tex_parts.py
cd paper
xelatex project.tex
xelatex project.tex
~~~

Инструкция и контрольные вопросы генерируются из oTree. Серверный прогон: otree test epistemic_exam 6 из чистой копии otree_project.
