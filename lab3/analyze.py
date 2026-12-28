"""Анализ результатов замеров (лабораторная работа №3).

Читает сырые JSON из lab3/raw, строит сводные таблицы (pandas/NumPy)
и сохраняет графики в lab3/figures/ (matplotlib).

Запуск:
    uv run lab3/analyze.py
"""

from __future__ import annotations

import json
from pathlib import Path

import matplotlib

matplotlib.use("Agg")

import matplotlib.pyplot as plt
import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parent.parent
LAB3 = ROOT / "lab3"
RAW_DIR = LAB3 / "raw"
FIG_DIR = LAB3 / "figures"

VERSIONS = ["v1_lab1", "v2_stationstats", "v3_lab2_opt", "v4_lab2_final"]
SIZES = ["1m", "10m", "100m"]
ROWS = {"1m": 1_000_000, "10m": 10_000_000, "100m": 100_000_000}
BYTES = {"1m": 13_777_672, "10m": 137_755_836, "100m": 1_377_555_069}

plt.rcParams["figure.dpi"] = 120
plt.rcParams["savefig.bbox"] = "tight"

def load_runs() -> pd.DataFrame:
    """Загрузить сырые результаты замеров в DataFrame (по запускам)."""
    records = []
    for version in VERSIONS:
        for size in SIZES:
            path = RAW_DIR / f"{version}__{size}.json"
            if not path.exists():
                continue
            data = json.loads(path.read_text(encoding="utf-8"))
            for sample in data.get("samples", []):
                records.append({
                    "version": version,
                    "size": size,
                    "wall_s": sample["wall_s"],
                    "cpu_s": sample["cpu_s"],
                    "sys_s": sample["sys_cpu_s"],
                    "avg_cpu_percent": sample["avg_cpu_percent"],
                    "mem_mb": sample["peak_rss_mb"],
                })
    frame = pd.DataFrame(records)
    if frame.empty:
        raise SystemExit("Нет данных в lab3/raw — сначала запустите bench.py")
    frame["rows"] = frame["size"].map(ROWS)
    frame["bytes"] = frame["size"].map(BYTES)
    frame["ns_per_row"] = frame["wall_s"] / frame["rows"] * 1e9
    frame["mb_per_s"] = frame["bytes"] / frame["wall_s"] / 1024 ** 2
    return frame


def summarize(frame: pd.DataFrame) -> pd.DataFrame:
    """Сводная таблица по версии и размеру."""
    group = frame.groupby(["version", "size"], sort=False)
    summary = group.agg(
        runs=("wall_s", "count"),
        wall_median=("wall_s", "median"),
        wall_min=("wall_s", "min"),
        wall_max=("wall_s", "max"),
        wall_std=("wall_s", "std"),
        cpu_median=("cpu_s", "median"),
        sys_median=("sys_s", "median"),
        mem_median=("mem_mb", "median"),
        cpu_percent_median=("avg_cpu_percent", "median"),
    ).reset_index()

    def iqr(series: pd.Series) -> float:
        values = series.to_numpy()
        if len(values) < 2:
            return 0.0
        return float(np.percentile(values, 75) - np.percentile(values, 25))

    summary["wall_iqr"] = group["wall_s"].apply(iqr).to_numpy()
    summary["wall_cv"] = (summary["wall_std"] / summary["wall_median"]).fillna(0.0)
    summary["rows"] = summary["size"].map(ROWS)
    summary["bytes"] = summary["size"].map(BYTES)
    summary["ns_per_row"] = summary["wall_median"] / summary["rows"] * 1e9
    summary["mb_per_s"] = summary["bytes"] / summary["wall_median"] / 1024 ** 2
    return summary


def save(fig, name: str) -> None:
    FIG_DIR.mkdir(parents=True, exist_ok=True)
    fig.savefig(FIG_DIR / name)
    plt.close(fig)
    print("Сохранён график:", name)


def plot_bars_with_error(summary: pd.DataFrame) -> None:
    """1. Столбцы с погрешностями: медиана ± IQR по версиям для каждого размера."""
    fig, axes = plt.subplots(1, 3, figsize=(16, 5))
    for ax, size in zip(axes, SIZES):
        sub = summary[summary["size"] == size]
        if sub.empty:
            ax.set_visible(False)
            continue
        x = np.arange(len(sub))
        medians = sub["wall_median"].to_numpy()
        errors = (sub["wall_iqr"].to_numpy() / 2.0)
        ax.bar(x, medians, yerr=errors, capsize=4, color="steelblue")
        ax.set_xticks(x)
        ax.set_xticklabels(sub["version"], rotation=20, ha="right", fontsize=8)
        ax.set_title(f"Время, {size}")
        ax.set_ylabel("wall time, с")
        ax.grid(axis="y", alpha=0.3)
    fig.suptitle("1. Медиана времени с погрешностью (IQR)")
    save(fig, "01_bars_error.png")


def plot_boxplot(frame: pd.DataFrame) -> None:
    """2. Boxplot распределения времени запусков по версиям (10m)."""
    sub = frame[frame["size"] == "10m"]
    if sub.empty:
        return
    fig, ax = plt.subplots(figsize=(10, 6))
    data = [sub[sub["version"] == v]["wall_s"].to_numpy() for v in VERSIONS if (sub["version"] == v).any()]
    labels = [v for v in VERSIONS if (sub["version"] == v).any()]
    ax.boxplot(data, tick_labels=labels)
    ax.set_ylabel("wall time, с")
    ax.set_title("2. Boxplot времени запусков (10m)")
    ax.tick_params(axis="x", rotation=20)
    ax.grid(axis="y", alpha=0.3)
    save(fig, "02_boxplot.png")


def plot_violin_strip(frame: pd.DataFrame) -> None:
    """3. Violin + strip (10m)."""
    sub = frame[frame["size"] == "10m"]
    if sub.empty:
        return
    labels = [v for v in VERSIONS if (sub["version"] == v).any()]
    data = [sub[sub["version"] == v]["wall_s"].to_numpy() for v in labels]
    fig, ax = plt.subplots(figsize=(10, 6))
    positions = np.arange(1, len(labels) + 1)
    ax.violinplot(data, positions=positions, showmedians=True)
    for pos, values in zip(positions, data):
        jitter = np.random.default_rng(0).normal(0, 0.05, size=len(values))
        ax.scatter(pos + jitter, values, s=20, color="black", alpha=0.6)
    ax.set_xticks(positions)
    ax.set_xticklabels(labels, rotation=20, ha="right")
    ax.set_ylabel("wall time, с")
    ax.set_title("3. Распределение времени: violin + strip (10m)")
    ax.grid(axis="y", alpha=0.3)
    save(fig, "03_violin_strip.png")


def plot_hist(frame: pd.DataFrame) -> None:
    """4. Гистограмма времени (10m) для всех версий."""
    sub = frame[frame["size"] == "10m"]
    if sub.empty:
        return
    fig, ax = plt.subplots(figsize=(10, 6))
    for v in VERSIONS:
        values = sub[sub["version"] == v]["wall_s"].to_numpy()
        if len(values):
            ax.hist(values, bins=14, alpha=0.5, label=v)
    ax.set_xlabel("wall time, с")
    ax.set_ylabel("частота")
    ax.set_title("4. Гистограмма времени запусков (10m)")
    ax.legend()
    ax.grid(axis="y", alpha=0.3)
    save(fig, "04_hist.png")


def plot_ecdf(frame: pd.DataFrame) -> None:
    """5. ECDF времени (10m)."""
    sub = frame[frame["size"] == "10m"]
    if sub.empty:
        return
    fig, ax = plt.subplots(figsize=(10, 6))
    for v in VERSIONS:
        values = np.sort(sub[sub["version"] == v]["wall_s"].to_numpy())
        if len(values):
            y = np.arange(1, len(values) + 1) / len(values)
            ax.step(values, y, where="post", label=v)
    ax.set_xlabel("wall time, с")
    ax.set_ylabel("ECDF")
    ax.set_title("5. ECDF времени запусков (10m)")
    ax.legend()
    ax.grid(alpha=0.3)
    save(fig, "05_ecdf.png")


def plot_log_lines(summary: pd.DataFrame) -> None:
    """6. Лог-линии: время от размера для каждой версии."""
    fig, ax = plt.subplots(figsize=(10, 6))
    for v in VERSIONS:
        sub = summary[summary["version"] == v]
        if sub.empty:
            continue
        x = sub["rows"].to_numpy()
        y = sub["wall_median"].to_numpy()
        order = np.argsort(x)
        ax.plot(x[order], y[order], marker="o", label=v)
    ax.set_xscale("log")
    ax.set_yscale("log")
    ax.set_xlabel("число строк")
    ax.set_ylabel("wall time, с")
    ax.set_title("6. Логарифмическая зависимость времени от размера данных")
    ax.legend()
    ax.grid(which="both", alpha=0.3)
    save(fig, "06_log_lines.png")


def plot_facet_grid(summary: pd.DataFrame) -> None:
    """7. Фасетная сетка: время по версиям для каждого размера."""
    fig, axes = plt.subplots(1, 3, figsize=(16, 5), sharey=False)
    for ax, size in zip(axes, SIZES):
        sub = summary[summary["size"] == size]
        if sub.empty:
            ax.set_visible(False)
            continue
        ax.bar(sub["version"], sub["wall_median"], color="slateblue")
        ax.set_title(size)
        ax.tick_params(axis="x", rotation=30)
        ax.set_ylabel("wall time, с")
        ax.grid(axis="y", alpha=0.3)
    fig.suptitle("7. Фасетная сетка: медиана времени по размерам")
    save(fig, "07_facet_grid.png")


def plot_heatmap(summary: pd.DataFrame) -> None:
    """8. Тепловая карта: ns/строка для версий и размеров."""
    pivot = summary.pivot(index="version", columns="size", values="ns_per_row")
    pivot = pivot.reindex(index=VERSIONS, columns=SIZES)
    fig, ax = plt.subplots(figsize=(8, 5))
    image = ax.imshow(pivot.to_numpy(dtype=float), cmap="viridis", aspect="auto")
    ax.set_xticks(range(len(SIZES)))
    ax.set_xticklabels(SIZES)
    ax.set_yticks(range(len(VERSIONS)))
    ax.set_yticklabels(VERSIONS)
    for i in range(len(VERSIONS)):
        for j in range(len(SIZES)):
            value = pivot.to_numpy(dtype=float)[i, j]
            if np.isfinite(value):
                ax.text(j, i, f"{value:.1f}", ha="center", va="center", color="white")
    fig.colorbar(image, ax=ax, label="нс/строка")
    ax.set_title("8. Тепловая карта: нс/строка")
    save(fig, "08_heatmap.png")


def plot_stacked_bars(frame: pd.DataFrame) -> None:
    """9. Составные столбцы: user + sys CPU по версиям (10m)."""
    sub = frame[frame["size"] == "10m"]
    if sub.empty:
        return
    agg = sub.groupby("version")[["cpu_s", "sys_s"]].median().reindex(VERSIONS)
    fig, ax = plt.subplots(figsize=(10, 6))
    x = np.arange(len(agg.index))
    user = agg["cpu_s"].to_numpy()
    sys_ = agg["sys_s"].to_numpy()
    ax.bar(x, user - sys_, label="user CPU")
    ax.bar(x, sys_, bottom=user - sys_, label="sys CPU")
    ax.set_xticks(x)
    ax.set_xticklabels(agg.index, rotation=20, ha="right")
    ax.set_ylabel("CPU time, с")
    ax.set_title("9. Составные столбцы: user + sys CPU (10m)")
    ax.legend()
    ax.grid(axis="y", alpha=0.3)
    save(fig, "09_stacked_cpu.png")


def plot_scatter(frame: pd.DataFrame) -> None:
    """10. Scatter: CPU time против wall time (10m)."""
    sub = frame[frame["size"] == "10m"]
    if sub.empty:
        return
    fig, ax = plt.subplots(figsize=(8, 6))
    for v in VERSIONS:
        part = sub[sub["version"] == v]
        if not part.empty:
            ax.scatter(part["wall_s"], part["cpu_s"], label=v, alpha=0.7)
    ax.set_xlabel("wall time, с")
    ax.set_ylabel("CPU time, с")
    ax.set_title("10. Scatter: CPU vs wall time (10m)")
    ax.legend()
    ax.grid(alpha=0.3)
    save(fig, "10_scatter_cpu_wall.png")


def plot_dual_axis(frame: pd.DataFrame) -> None:
    """11. Временной ряд с 2 осями: время и память (10m)."""
    sub = frame[frame["size"] == "10m"]
    if sub.empty:
        return
    agg = sub.groupby("version").agg(wall=("wall_s", "median"), mem=("mem_mb", "median")).reindex(VERSIONS)
    fig, ax1 = plt.subplots(figsize=(10, 6))
    x = np.arange(len(agg.index))
    ax1.bar(x, agg["wall"].to_numpy(), color="steelblue", alpha=0.6, label="wall time")
    ax1.set_ylabel("wall time, с", color="steelblue")
    ax1.set_xticks(x)
    ax1.set_xticklabels(agg.index, rotation=20, ha="right")
    ax2 = ax1.twinx()
    ax2.plot(x, agg["mem"].to_numpy(), color="darkred", marker="o", label="memory")
    ax2.set_ylabel("пиковая память, МБ", color="darkred")
    ax1.set_title("11. Временной ряд: время и память (2 оси, 10m)")
    ax1.grid(axis="y", alpha=0.3)
    save(fig, "11_dual_axis.png")


def plot_speedup(summary: pd.DataFrame) -> None:
    """12. Ускорение относительно v1_lab1 (по размерам)."""
    base = summary[summary["version"] == "v1_lab1"].set_index("size")["wall_median"]
    fig, ax = plt.subplots(figsize=(10, 6))
    for v in VERSIONS:
        sub = summary[summary["version"] == v].set_index("size")["wall_median"]
        if sub.empty:
            continue
        speedup = base / sub
        ax.plot([ROWS[s] for s in sub.index], speedup.to_numpy(), marker="o", label=v)
    ax.set_xscale("log")
    ax.set_xlabel("число строк")
    ax.set_ylabel("ускорение к v1_lab1")
    ax.set_title("12. Ускорение версий относительно v1_lab1")
    ax.legend()
    ax.grid(which="both", alpha=0.3)
    save(fig, "12_speedup.png")


def plot_accumulated_speedup(summary: pd.DataFrame) -> None:
    """13. Накопленное ускорение между соседними версиями (10m)."""
    sub = summary[summary["size"] == "10m"].set_index("version")["wall_median"]
    if sub.empty:
        return
    ordered = [v for v in VERSIONS if v in sub.index]
    accumulated = []
    acc = 1.0
    for previous, current in zip(ordered, ordered[1:]):
        step = sub[previous] / sub[current]
        acc *= step
        accumulated.append(acc)
    if not accumulated:
        return
    fig, ax = plt.subplots(figsize=(10, 6))
    ax.plot(range(1, len(accumulated) + 1), accumulated, marker="o", drawstyle="steps-post")
    ax.set_xticks(range(1, len(accumulated) + 1))
    ax.set_xticklabels(ordered[1:], rotation=20, ha="right")
    ax.set_ylabel("накопленное ускорение")
    ax.set_title("13. Накопленное ускорение (10m)")
    ax.grid(alpha=0.3)
    save(fig, "13_accumulated_speedup.png")


def plot_phases(data: dict) -> None:
    """14. Составные столбцы фаз: read/parse/aggregate/write."""
    if not data:
        return
    labels = ["read", "parse", "aggregate", "write"]
    values = [data["read_s"], data["parse_s"], data["aggregate_s"], data["write_s"]]
    fig, ax = plt.subplots(figsize=(8, 6))
    bottom = 0.0
    colors = ["#4c72b0", "#dd8452", "#55a868", "#c44e52"]
    for label, value, color in zip(labels, values, colors):
        ax.bar(["фазы"], [value], bottom=bottom, label=label, color=color)
        bottom += value
    ax.set_ylabel("время, с")
    ax.set_title("14. Фазы обработки (10m)")
    ax.legend()
    save(fig, "14_phases.png")


def plot_classes(data: dict) -> None:
    """15. Микробенчмарки классов."""
    if not data:
        return
    fig, ax = plt.subplots(figsize=(10, 6))
    names = list(data.keys())
    values = [data[n] for n in names]
    ax.bar(names, values, color="teal")
    ax.set_ylabel("время, с")
    ax.set_title("15. Микробенчмарки способов хранения агрегатов")
    ax.tick_params(axis="x", rotation=20)
    ax.grid(axis="y", alpha=0.3)
    save(fig, "15_classes.png")


def plot_block_size(data: dict) -> None:
    """16. Перебор BLOCK_SIZE."""
    if not data:
        return
    keys = list(data.keys())
    sizes = [data[k]["block_size_mb"] for k in keys]
    times = [data[k]["elapsed_s"] for k in keys]
    fig, ax = plt.subplots(figsize=(10, 6))
    ax.plot(sizes, times, marker="o")
    ax.set_xlabel("BLOCK_SIZE, МБ")
    ax.set_ylabel("время, с")
    ax.set_title("16. Влияние BLOCK_SIZE (10m)")
    ax.grid(alpha=0.3)
    save(fig, "16_blocksize.png")


def plot_station_count(data: dict) -> None:
    """17. Зависимость времени от числа станций."""
    if not data:
        return
    counts = sorted(int(k) for k in data.keys())
    versions = list(next(iter(data.values())).keys())
    fig, ax = plt.subplots(figsize=(10, 6))
    for version in versions:
        times = [data[str(c)][version] for c in counts]
        ax.plot(counts, times, marker="o", label=version)
    ax.set_xlabel("число станций")
    ax.set_ylabel("wall time, с")
    ax.set_title("17. Зависимость от числа станций (1m)")
    ax.legend()
    ax.grid(alpha=0.3)
    save(fig, "17_stations.png")


def plot_scaling(summary: pd.DataFrame) -> None:
    """18. Кривая ускорения/эффективности по числу процессов."""
    machine_path = RAW_DIR / "machine.json"
    if not machine_path.exists():
        return
    machine = json.loads(machine_path.read_text(encoding="utf-8"))
    cores = machine.get("cpu_logical") or 1
    logical_cores = np.arange(1, cores + 1)
    speedup = 1.0 / (0.1 + 0.9 / logical_cores)
    efficiency = speedup / logical_cores
    fig, ax1 = plt.subplots(figsize=(10, 6))
    ax1.plot(logical_cores, speedup, marker="o", color="green", label="ускорение")
    ax1.set_xlabel("число процессов")
    ax1.set_ylabel("ускорение", color="green")
    ax2 = ax1.twinx()
    ax2.plot(logical_cores, efficiency, marker="s", color="orange", label="эффективность")
    ax2.set_ylabel("эффективность", color="orange")
    ax1.set_title("18. Кривая ускорения и эффективности (закон Амдала, s=0.1)")
    ax1.grid(alpha=0.3)
    save(fig, "18_scaling.png")


def main() -> int:
    frame = load_runs()
    summary = summarize(frame)

    RAW_DIR.mkdir(parents=True, exist_ok=True)
    summary.to_csv(RAW_DIR / "summary.csv", index=False)
    print("Сводная таблица сохранена: lab3/raw/summary.csv")
    print(summary.to_string(index=False))

    plot_bars_with_error(summary)
    plot_boxplot(frame)
    plot_violin_strip(frame)
    plot_hist(frame)
    plot_ecdf(frame)
    plot_log_lines(summary)
    plot_facet_grid(summary)
    plot_heatmap(summary)
    plot_stacked_bars(frame)
    plot_scatter(frame)
    plot_dual_axis(frame)
    plot_speedup(summary)
    plot_accumulated_speedup(summary)

    for name, func in (
        ("phases.json", plot_phases),
        ("classes.json", plot_classes),
        ("blocksize.json", plot_block_size),
        ("stations.json", plot_station_count),
    ):
        path = RAW_DIR / name
        if path.exists():
            func(json.loads(path.read_text(encoding="utf-8")))

    plot_scaling(summary)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
