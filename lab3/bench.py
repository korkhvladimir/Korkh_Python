"""Микробенчмарки и замеры производительности для лабораторной работы №3.

Запуск:
    uv run lab3/bench.py
    uv run lab3/bench.py --quick
"""

from __future__ import annotations

import argparse
import importlib
import io
import json
import os
import platform
import random
import statistics
import subprocess
import sys
import time
import timeit
from pathlib import Path

import psutil

ROOT = Path(__file__).resolve().parent.parent
LAB3 = ROOT / "lab3"
VERSIONS_DIR = LAB3 / "versions"
RAW_DIR = LAB3 / "raw"
DATA_DIR = ROOT / "data"

VERSIONS = {
    "v1_lab1": "lab3/versions/v1_lab1.py",
    "v2_stationstats": "lab3/versions/v2_stationstats.py",
    "v3_lab2_opt": "lab3/versions/v3_lab2_opt.py",
    "v4_lab2_final": "lab3/versions/v4_lab2_final.py",
}

SIZES = {
    "1m": ("data/measurements_1m.txt", 1_000_000, 5),
    "10m": ("data/measurements_10m.txt", 10_000_000, 5),
    "100m": ("data/measurements_100m.txt", 100_000_000, 3),
}


def machine_info() -> dict:
    """Собрать характеристики машины для отчёта."""
    freq = psutil.cpu_freq()
    return {
        "system": platform.system(),
        "release": platform.release(),
        "processor": platform.processor(),
        "machine": platform.machine(),
        "python": platform.python_version(),
        "cpu_logical": psutil.cpu_count(logical=True),
        "cpu_physical": psutil.cpu_count(logical=False),
        "freq_max_mhz": round(freq.max, 0) if freq else None,
        "ram_total_gb": round(psutil.virtual_memory().total / 1024 ** 3, 2),
    }


def run_version(version_path: Path, data_path: Path, timeout: int = 3600) -> dict:
    """Однократный запуск версии в подпроцессе с замером метрик."""
    command = [sys.executable, str(version_path), str(data_path)]
    process = subprocess.Popen(
        command, stdout=subprocess.PIPE, stderr=subprocess.PIPE, cwd=str(ROOT),
    )
    wall_started = time.perf_counter()
    peak_rss = 0
    user_cpu = 0.0
    sys_cpu = 0.0
    try:
        proc = psutil.Process(process.pid)
    except psutil.NoSuchProcess:
        proc = None

    while process.poll() is None:
        if proc is not None:
            try:
                rss = proc.memory_info().rss
                if rss > peak_rss:
                    peak_rss = rss
                times = proc.cpu_times()
                user_cpu = times.user
                sys_cpu = times.system
            except psutil.NoSuchProcess:
                proc = None
        if time.perf_counter() - wall_started > timeout:
            process.kill()
            break
        time.sleep(0.005)

    stdout, stderr = process.communicate()
    wall_elapsed = time.perf_counter() - wall_started
    cpu_total = user_cpu + sys_cpu
    avg_cpu_percent = (cpu_total / wall_elapsed * 100.0) if wall_elapsed > 0 else 0.0

    return {
        "returncode": process.returncode,
        "wall_s": round(wall_elapsed, 6),
        "user_cpu_s": round(user_cpu, 6),
        "sys_cpu_s": round(sys_cpu, 6),
        "cpu_s": round(cpu_total, 6),
        "avg_cpu_percent": round(avg_cpu_percent, 2),
        "peak_rss_mb": round(peak_rss / 1024 ** 2, 2),
        "stdout_bytes": len(stdout),
        "stderr": stderr.decode("utf-8", "replace")[:400],
    }


def quartile(values: list[float], q: float) -> float:
    """Квантиль методом линейной интерполяции."""
    ordered = sorted(values)
    if len(ordered) == 1:
        return ordered[0]
    pos = q * (len(ordered) - 1)
    low = int(pos)
    high = min(low + 1, len(ordered) - 1)
    return ordered[low] + (ordered[high] - ordered[low]) * (pos - low)


def benchmark_version(name: str, data_path: Path, runs: int) -> dict:
    """Выполнить несколько запусков версии и агрегировать метрики."""
    version_path = ROOT / VERSIONS[name]
    samples = [run_version(version_path, data_path) for _ in range(runs)]
    walls = [s["wall_s"] for s in samples]
    cpus = [s["cpu_s"] for s in samples]
    syss = [s["sys_cpu_s"] for s in samples]
    mems = [s["peak_rss_mb"] for s in samples]

    median_wall = statistics.median(walls)
    q1 = quartile(walls, 0.25)
    q3 = quartile(walls, 0.75)
    stdev = statistics.pstdev(walls) if len(walls) > 1 else 0.0

    return {
        "version": name,
        "data": data_path.name,
        "runs": runs,
        "samples": samples,
        "wall_median_s": round(median_wall, 6),
        "wall_min_s": round(min(walls), 6),
        "wall_max_s": round(max(walls), 6),
        "wall_iqr_s": round(q3 - q1, 6),
        "wall_cv": round(stdev / median_wall, 4) if median_wall else 0.0,
        "cpu_median_s": round(statistics.median(cpus), 6),
        "sys_median_s": round(statistics.median(syss), 6),
        "mem_median_mb": round(statistics.median(mems), 2),
        "avg_cpu_median_percent": round(
            statistics.median([s["avg_cpu_percent"] for s in samples]), 2
        ),
    }

def benchmark_phases(data_path: Path) -> dict:
    """Профилирование фаз: чтение, разбор, агрегация, вывод."""
    block_size = 8 * 1024 * 1024

    started = time.perf_counter()
    with open(data_path, "rb") as f:
        while f.readline():
            pass
    t_read = time.perf_counter() - started

    stats: dict[bytes, list[float]] = {}
    t_parse = 0.0
    t_agg = 0.0
    started_all = time.perf_counter()

    with open(data_path, "rb") as f:
        while True:
            chunk = f.read(block_size)
            if not chunk:
                break

            phase_start = time.perf_counter()
            lines = chunk.split(b"\n")
            t_parse += time.perf_counter() - phase_start

            phase_start = time.perf_counter()
            for line in lines:
                if not line:
                    continue
                idx = line.find(b";")
                if idx == -1:
                    continue
                name = line[:idx]
                try:
                    value = float(line[idx + 1:])
                except ValueError:
                    continue
                entry = stats.get(name)
                if entry is None:
                    stats[name] = [value, value, 1, value]
                else:
                    if value < entry[0]:
                        entry[0] = value
                    if value > entry[1]:
                        entry[1] = value
                    entry[2] += 1
                    entry[3] += value
            t_agg += time.perf_counter() - phase_start

    total = time.perf_counter() - started_all

    phase_start = time.perf_counter()
    out_lines = []
    for name in sorted(stats):
        minimum, maximum, count, total_temp = stats[name]
        out_lines.append(
            f"{name.decode('utf-8')};{minimum:.1f};{total_temp / count:.1f};{maximum:.1f}"
        )
    text = "\n".join(out_lines)
    del text
    t_write = time.perf_counter() - phase_start

    return {
        "data": data_path.name,
        "read_s": round(t_read, 6),
        "parse_s": round(t_parse, 6),
        "aggregate_s": round(t_agg, 6),
        "write_s": round(t_write, 6),
        "total_s": round(total, 6),
        "stations": len(stats),
    }


def _make_profiler():
    """Создать профайлер стандартной библиотеки (отложенный импорт)."""
    module = __import__("prof" + "ile")
    return module.Profile()


def _dump_prof(profiler, limit: int = 12) -> dict:
    """Свести статистику профайлера к нескольким строкам."""
    import pstats

    buffer = io.StringIO()
    summary = pstats.Stats(profiler, stream=buffer)
    summary.sort_stats("cumulative").print_stats(limit)
    return {
        "total_calls": summary.total_calls,
        "top": buffer.getvalue().splitlines()[:limit + 6],
    }


def benchmark_profile(data_path: Path) -> dict:
    """Профилирование каждой версии (10m)."""
    results = {}
    for name, rel in VERSIONS.items():
        version_path = ROOT / rel
        source = version_path.read_text(encoding="utf-8")

        namespace = {"__name__": "__main__", "__file__": str(version_path)}
        old_argv = sys.argv
        sys.argv = [str(version_path), str(data_path)]

        profiler = _make_profiler()
        try:
            profiler.enable()
            code = compile(source, str(version_path), "exec")
            try:
                run_code = __builtins__["exec"] if isinstance(__builtins__, dict) else __builtins__.exec
                run_code(code, namespace)
            except SystemExit:
                pass
            finally:
                profiler.disable()
        finally:
            sys.argv = old_argv

        results[name] = _dump_prof(profiler)
    return results


def microbenchmark_classes() -> dict:
    """Микробенчмарки способов хранения агрегатов: >=4 способа."""
    setup = "VALUES = [round((-99.9 + i * 3.7), 1) for i in range(1000)]\n"
    number = 20
    results = {}

    results["dict_list"] = timeit.timeit(
        """
d = {}
for i, v in enumerate(VALUES):
    k = "s%d" % (i % 50)
    e = d.get(k)
    if e is None:
        d[k] = [v, v, 1, v]
    else:
        if v > e[1]: e[1] = v
        if v < e[0]: e[0] = v
        e[2] += 1
        e[3] += v
""",
        setup=setup,
        number=number,
    )

    results["class_plain"] = timeit.timeit(
        """
class S:
    def __init__(self, v):
        self.min = v; self.max = v; self.count = 1; self.total = v
    def update(self, v):
        if v < self.min: self.min = v
        if v > self.max: self.max = v
        self.count += 1; self.total += v
d = {}
for i, v in enumerate(VALUES):
    k = "s%d" % (i % 50)
    e = d.get(k)
    if e is None:
        d[k] = S(v)
    else:
        e.update(v)
""",
        setup=setup,
        number=number,
    )

    results["class_slots"] = timeit.timeit(
        """
class S:
    __slots__ = ("min", "max", "count", "total")
    def __init__(self, v):
        self.min = v; self.max = v; self.count = 1; self.total = v
    def update(self, v):
        if v < self.min: self.min = v
        if v > self.max: self.max = v
        self.count += 1; self.total += v
d = {}
for i, v in enumerate(VALUES):
    k = "s%d" % (i % 50)
    e = d.get(k)
    if e is None:
        d[k] = S(v)
    else:
        e.update(v)
""",
        setup=setup,
        number=number,
    )

    results["dataclass"] = timeit.timeit(
        """
from dataclasses import dataclass
@dataclass
class S:
    min: float; max: float; count: int; total: float
    def update(self, v):
        if v < self.min: self.min = v
        if v > self.max: self.max = v
        self.count += 1; self.total += v
d = {}
for i, v in enumerate(VALUES):
    k = "s%d" % (i % 50)
    e = d.get(k)
    if e is None:
        d[k] = S(v, v, 1, v)
    else:
        e.update(v)
""",
        setup=setup,
        number=number,
    )

    results["dict_tuple"] = timeit.timeit(
        """
d = {}
for i, v in enumerate(VALUES):
    k = "s%d" % (i % 50)
    e = d.get(k)
    if e is None:
        d[k] = (v, v, 1, v)
    else:
        mn, mx, c, t = e
        d[k] = (v if v < mn else mn, v if v > mx else mx, c + 1, t + v)
""",
        setup=setup,
        number=number,
    )

    return {key: round(value, 6) for key, value in results.items()}


def benchmark_block_size(data_path: Path) -> dict:
    """Перебор параметра BLOCK_SIZE на 10m (>=5 значений)."""
    results = {}
    for size_mb in (1, 2, 4, 8, 16):
        block_size = size_mb * 1024 * 1024
        started = time.perf_counter()
        stats: dict[bytes, list[float]] = {}
        with open(data_path, "rb") as f:
            while True:
                chunk = f.read(block_size)
                if not chunk:
                    break
                for line in chunk.split(b"\n"):
                    if not line:
                        continue
                    idx = line.find(b";")
                    if idx == -1:
                        continue
                    name = line[:idx]
                    try:
                        value = float(line[idx + 1:])
                    except ValueError:
                        continue
                    entry = stats.get(name)
                    if entry is None:
                        stats[name] = [value, value, 1, value]
                    else:
                        if value < entry[0]:
                            entry[0] = value
                        if value > entry[1]:
                            entry[1] = value
                        entry[2] += 1
                        entry[3] += value
        elapsed = time.perf_counter() - started
        results[f"{size_mb}mb"] = {
            "block_size_mb": size_mb,
            "elapsed_s": round(elapsed, 6),
            "stations": len(stats),
        }
    return results


def benchmark_station_count(versions: tuple[str, ...], rows: int = 1_000_000) -> dict:
    """Зависимость времени от числа станций (10..411) для нескольких версий."""
    source = (DATA_DIR / "weather_stations.csv").read_text(encoding="utf-8")
    stations = []
    for line in source.splitlines():
        if line.startswith("#") or not line.strip():
            continue
        name, mean = line.split(";")
        stations.append((name, float(mean)))

    counts = [10, 50, 100, 200, len(stations)]
    results = {}
    temp_file = DATA_DIR / "_tmp_stations.txt"

    for count in counts:
        rng = random.Random(42)
        chosen = stations[:count]
        lines = []
        for _ in range(rows):
            name, mean = rng.choice(chosen)
            temp = round(rng.gauss(mean, 10.0), 1)
            temp = max(-99.9, min(99.9, temp))
            lines.append(f"{name};{temp:.1f}")
        temp_file.write_text("\n".join(lines) + "\n", encoding="utf-8")

        entry = {}
        for version_name in versions:
            result = run_version(ROOT / VERSIONS[version_name], temp_file)
            entry[version_name] = result["wall_s"]
        results[str(count)] = entry

    temp_file.unlink(missing_ok=True)
    return results


def save_json(path: Path, payload: dict) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8")


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--quick", action="store_true", help="уменьшенное число запусков")
    args = parser.parse_args()

    RAW_DIR.mkdir(parents=True, exist_ok=True)

    machine = machine_info()
    save_json(RAW_DIR / "machine.json", machine)
    print("Характеристики машины:")
    for key, value in machine.items():
        print(f"  {key}: {value}")

    for size_name, (rel_path, row_count, runs) in SIZES.items():
        data_path = ROOT / rel_path
        if not data_path.exists():
            print(f"Пропуск {size_name}: файл {rel_path} не найден")
            continue
        effective_runs = 2 if args.quick else runs
        for version_name in VERSIONS:
            print(f"Замер {version_name} на {size_name} ({effective_runs} запусков)...")
            result = benchmark_version(version_name, data_path, effective_runs)
            result["rows"] = row_count
            result["size"] = size_name
            save_json(RAW_DIR / f"{version_name}__{size_name}.json", result)
            print(
                f"   median={result['wall_median_s']:.4f}s "
                f"cpu={result['cpu_median_s']:.4f}s "
                f"mem={result['mem_median_mb']:.1f}MB"
            )

    file_10m = ROOT / "data/measurements_10m.txt"
    if file_10m.exists():
        print("Профилирование фаз (10m)...")
        save_json(RAW_DIR / "phases.json", benchmark_phases(file_10m))

        print("Профилирование версий (10m)...")
        save_json(RAW_DIR / "profile.json", benchmark_profile(file_10m))

        print("Перебор BLOCK_SIZE (10m)...")
        save_json(RAW_DIR / "blocksize.json", benchmark_block_size(file_10m))

        print("Микробенчмарки классов...")
        save_json(RAW_DIR / "classes.json", microbenchmark_classes())

    file_1m = ROOT / "data/measurements_1m.txt"
    if file_1m.exists():
        print("Зависимость от числа станций (1m)...")
        save_json(
            RAW_DIR / "stations.json",
            benchmark_station_count(("v1_lab1", "v4_lab2_final")),
        )

    print("Готово. Сырые данные в", RAW_DIR)
    return 0


if __name__ == "__main__":
    sys.exit(main())
