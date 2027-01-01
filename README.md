# Лабораторная работа 2. ООП-версия задачи «Миллиард строк»



## Описание
ООП-реализация задачи «Миллиард строк»: класс `StationStats` (`__slots__`, `update`, `merge`, `@property min/max/mean/count`, `__repr__`), ручной парсинг `parse_temp`, `bytes.find`, `multiprocessing.Pool` для больших файлов.

## Запуск
uv run main.py data/measurements_1k.txt

## Проверка
uv run python -c "import subprocess; open('out_lab2.txt','wb').write(subprocess.check_output(['uv','run','main.py','data/measurements_1k.txt']))"
uv run data/check.py data/measurements_1k.out out_lab2.txt

Ожидается OK.

git checkout main
chcp 65001
$env:PYTHONIOENCODING = "utf-8"

# вывод
uv run main.py data/measurements_1k.txt | Select-Object -First 20

# сохранить и проверить
uv run python -c "import subprocess; open('out_lab1.txt','wb').write(subprocess.check_output(['uv','run','main.py','data/measurements_1k.txt']))"
uv run data/check.py data/measurements_1k.out out_lab1.txt




git checkout lab3
chcp 65001
$env:PYTHONIOENCODING = "utf-8"

# v1
uv run lab3/versions/v1_lab1.py data/measurements_1k.txt | Select-Object -First 10
uv run python -c "import subprocess; open('out_v1.txt','wb').write(subprocess.check_output(['uv','run','lab3/versions/v1_lab1.py','data/measurements_1k.txt']))"
uv run data/check.py data/measurements_1k.out out_v1.txt

# v2
uv run lab3/versions/v2_stationstats.py data/measurements_1k.txt | Select-Object -First 10
uv run python -c "import subprocess; open('out_v2.txt','wb').write(subprocess.check_output(['uv','run','lab3/versions/v2_stationstats.py','data/measurements_1k.txt']))"
uv run data/check.py data/measurements_1k.out out_v2.txt

# v3
uv run lab3/versions/v3_lab2_opt.py data/measurements_1k.txt | Select-Object -First 10
uv run python -c "import subprocess; open('out_v3.txt','wb').write(subprocess.check_output(['uv','run','lab3/versions/v3_lab2_opt.py','data/measurements_1k.txt']))"
uv run data/check.py data/measurements_1k.out out_v3.txt

# v4
uv run lab3/versions/v4_lab2_final.py data/measurements_1k.txt | Select-Object -First 10
uv run python -c "import subprocess; open('out_v4.txt','wb').write(subprocess.check_output(['uv','run','lab3/versions/v4_lab2_final.py','data/measurements_1k.txt']))"
uv run data/check.py data/measurements_1k.out out_v4.txt

# замеры и графики (если ещё не запускали или нужно перезапустить)
uv run lab3/bench.py --quick
uv run lab3/analyze.py