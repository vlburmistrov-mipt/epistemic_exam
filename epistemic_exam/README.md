# Эпистемический экзамен

36 вопросов, три блока и две случайно назначенные группы. В первом блоке измеряется исходное завышение уверенности. В следующих двух проверяется, меньше ли абсолютный разрыв между уверенностью и точностью у тех, кто получает сводку.

[Текст проекта](paper/project.pdf) · [Карточка для семинара на синтетических данных](paper/figures/confidence_80.pdf)

## Запуск эксперимента

Нужен Python 3.11 (подойдёт и другая версия, поддерживаемая oTree).

```
cd otree_project
pip install -r requirements.txt
otree test epistemic_exam 6     # боты проходят весь эксперимент
otree devserver                 # затем открыть http://localhost:8000
```

В админке: Sessions → Create new session → Эпистемический экзамен. После сессии данные скачиваются на странице Data, раздел Custom export.

## Анализ

Нужны numpy, pandas, scipy, matplotlib.

```
python analysis/analyze.py custom_export.csv --out results
```

В папке `results` появятся отчёт по трём гипотезам, таблица вопросов, графики и готовая к показу карточка `confidence_80.pdf`. Для пробы подойдёт файл `analysis/synthetic_export.csv`: это смоделированные данные, а не результаты эксперимента.

## Пересборка текста

```
python analysis/theory_tables.py          # таблицы раздела 5 и банк вопросов
python analysis/power_simulation.py       # таблица мощности, 500 повторов на размер выборки
python tests/build_tex_parts.py           # инструкция и контрольные вопросы
cd paper && xelatex project.tex && xelatex project.tex
```

## Что где лежит

- `otree_project/epistemic_exam/`: приложение. Правила очков находятся в `logic.py`, вопросы в `questions.csv`.
- `analysis/`: анализ, расчёты для раздела 5, симуляция мощности.
- `tests/`: проверка логики на заглушке oTree (`python tests/test_app.py`) и просмотр страниц (`python tests/preview.py <папка>`). Эти тесты не заменяют `otree test`.
- `paper/`: текст проекта. Файлы в `generated/` создаются скриптами.
