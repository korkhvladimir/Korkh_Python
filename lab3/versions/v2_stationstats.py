import os
import sys

from stats import StationStats

Stats = dict[bytes, StationStats]


def process_file(path: str) -> Stats:
    """Последовательно читает файл и собирает статистику по станциям."""
    stats: Stats = {}

    with open(path, "rb") as f:
        for line in f:
            line = line.rstrip(b"\n")
            if not line:
                continue

            name, sep, temp = line.partition(b";")
            if not sep:
                continue

            value = int(float(temp) * 10)  # температура в десятых

            entry = stats.get(name)
            if entry is None:
                stats[name] = StationStats(value)
            else:
                entry.update(value)

    return stats


def solve(path: str) -> str:
    total = process_file(path)

    named = {name.decode("utf-8"): s for name, s in total.items()}
    lines = []
    for name in sorted(named):
        lines.append(f"{name};{named[name]!r}")
    return "\n".join(lines) + "\n" if lines else ""


def main() -> int:
    if len(sys.argv) != 2:
        print("Использование: python main.py <путь к файлу>", file=sys.stderr)
        return 2

    path = sys.argv[1]
    if not os.path.isfile(path):
        print(f"Ошибка: файл не найден: {path}", file=sys.stderr)
        return 1

    try:
        result = solve(path)
    except (OSError, ValueError) as e:
        print(f"Ошибка при обработке файла: {e}", file=sys.stderr)
        return 1

    sys.stdout.buffer.write(result.encode("utf-8"))
    sys.stdout.buffer.flush()
    return 0


if __name__ == "__main__":
    sys.exit(main())