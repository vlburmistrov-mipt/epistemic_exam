# Эпистемический экзамен

[Отчёт и инструкция участника](paper/project.pdf)

## Запуск oTree

Команды одинаковы для Windows, macOS и Linux. Если команда `python` отсутствует, используйте `python3`.

```text
cd otree_project
otree devserver 127.0.0.1:8000
```

Если oTree ещё не установлен, в папке `otree_project` выполните `python -m pip install -r requirements.txt`. Там же можно запустить проверку `otree test epistemic_exam 6`.

Откройте [localhost:8000](http://localhost:8000). Одиночная проба — **Demo → Эпистемический экзамен**. Групповая сессия — **Sessions → Create new session**. Остановка — `Ctrl+C`.

## Анализ

Скачайте CSV через **Data → Custom export → epistemic_exam**. Из корня проекта:

```text
python -m pip install -r analysis/requirements.txt
python analysis/analyze.py "custom_export.csv" --out results
```

Если в CSV несколько сессий, добавьте `--session КОД` из столбца `session_code`. В папке `results` появятся отчёт и две таблицы по участникам.

## Пересборка PDF

Из корня проекта:

```text
python tests/build_tex_parts.py
cd paper
xelatex project.tex
xelatex project.tex
```

## Прогон Gemma

Из корня проекта при запущенном Ollama с моделью `gemma4:12b`: `python analysis/simulate_llm.py --out results/gemma`.

[Ответы из отчёта](results_llm/gemma4_two_blocks/export.csv) · [Параметры прогона](results_llm/gemma4_two_blocks/run.json)
