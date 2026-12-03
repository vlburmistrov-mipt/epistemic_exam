# Эпистемический экзамен

[Текст проекта](paper/project.pdf)

36 вопросов. Лёгкий и трудный старт сменяются общим блоком. После третьего блока участники отзывают три позиции, прежде чем увидят результаты.

## Подготовка на Linux или macOS

Откройте терминал в корне проекта, где лежит этот README. Для новой установки используйте Python 3.11. На Debian и Ubuntu при ошибке создания окружения может понадобиться пакет `python3-venv` для установленного системного Python.

~~~bash
python3 -m venv .venv
source .venv/bin/activate
python -m pip install -r otree_project/requirements.txt

run_dir="$(mktemp -d /tmp/epistemic-exam.XXXXXX)"
cp -R otree_project/_static otree_project/_templates otree_project/epistemic_exam otree_project/settings.py "$run_dir/"
echo "$run_dir"
cd "$run_dir"
~~~

## Подготовка на Windows

Откройте PowerShell в корне проекта. Команда `py -3.11` использует установленный Python 3.11. Если в вашей установке команда называется `python`, проверьте версию через `python --version` и используйте `python -m venv .venv` вместо первой строки.

~~~powershell
py -3.11 -m venv .venv
$env:Path = "$(Resolve-Path .venv/Scripts);$env:Path"
python -m pip install -r otree_project/requirements.txt

$runDir = Join-Path ([System.IO.Path]::GetTempPath()) ("epistemic-exam-" + [guid]::NewGuid().ToString("N"))
New-Item -ItemType Directory -Path $runDir | Out-Null
Copy-Item -Path otree_project/_static, otree_project/_templates, otree_project/epistemic_exam, otree_project/settings.py -Destination $runDir -Recurse
Write-Output $runDir
Set-Location $runDir
~~~

Подготовка создаёт отдельную папку для пробы со своей базой. Сохраните напечатанный путь, если хотите вернуться к этим сессиям.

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

Для групповой пробы откройте **Sessions → Create new session → Эпистемический экзамен** и создайте сессию на несколько участников. Адрес `127.0.0.1` доступен с этого компьютера. Чтобы остановить сервер, нажмите `Ctrl+C`. Для повторного запуска той же пробы откройте напечатанную папку и снова выполните `otree devserver 127.0.0.1:8000` после подключения окружения командой для своей системы.

## Анализ новой сессии

Скачайте **Data → Custom export → epistemic_exam**. В новом окне Терминала вернитесь в корень проекта, подключите окружение командой для своей системы из раздела подготовки и подставьте путь к скачанному CSV:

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
