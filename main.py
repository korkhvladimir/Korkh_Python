import os
import sys
from multiprocessing import Pool, cpu_count

from stats import StationStats

BLOCK_SIZE = 8 * 1024 * 1024
MIN_PARALLEL_SIZE = 4 * 1024 * 1024

Stats = dict[bytes, StationStats]


def process_chunk(args: tuple[str, int, int]) -> Stats:
    """Обрабатывает участок файла [start, end), начинающийся с начала строки."""
    path, start, end = args
    stats: Stats = {}

    def handle(lines: list[bytes]) -> None:
        for line in lines:
            if not line:
                continue
            idx = line.find(b';')
            if idx == -1:
                continue
            name = line[:idx]
            temp = line[idx + 1:]

            value = parse_temp(temp)

            entry = stats.get(name)
            if entry is None:
                stats[name] = StationStats(value)
            else:
                entry.update(value)

    with open(path, "rb") as f:
        f.seek(start)
        remaining = end - start
        tail = b""
        while remaining > 0:
            data = f.read(min(BLOCK_SIZE, remaining))
            if not data:
                break
            remaining -= len(data)
            lines = (tail + data).split(b"\n")
            tail = lines.pop()
            handle(lines)
        if tail:
            handle([tail])
    return stats


def split_file(path: str, size: int, parts: int) -> list[tuple[str, int, int]]:
    """Делит файл на участки, границы которых совпадают с началом строк."""
    offsets = [0]
    with open(path, "rb") as f:
        for i in range(1, parts):
            f.seek(size * i // parts)
            f.readline()
            offsets.append(min(f.tell(), size))
    offsets.append(size)

    return [
        (path, offsets[i], offsets[i + 1])
        for i in range(parts)
        if offsets[i] < offsets[i + 1]
    ]


def merge(total: Stats, part: Stats) -> None:
    for name, p in part.items():
        t = total.get(name)
        if t is None:
            total[name] = p
        else:
            t.merge(p)


def solve(path: str) -> str:
    size = os.path.getsize(path)
    workers = cpu_count() or 1
    total: Stats = {}

    if size < MIN_PARALLEL_SIZE or workers == 1:
        total = process_chunk((path, 0, size))
    else:
        chunks = split_file(path, size, workers * 4)
        with Pool(workers) as pool:
            for part in pool.imap_unordered(process_chunk, chunks):
                merge(total, part)

    named = {name.decode("utf-8"): s for name, s in total.items()}
    lines = []
    for name in sorted(named):
        lines.append(f"{name};{named[name]!r}")
    return "\n".join(lines) + "\n" if lines else ""

def parse_temp(temp: bytes) -> int:
    # Отбрасываем перевод строки/пробелы в конце, чтобы CRLF не попадал в разбор.
    temp = temp.strip()
    neg = temp[0] == 45  # '-'
    start = 1 if neg else 0
    dot = temp.find(b".", start)
    if dot == -1:
        dot = len(temp)
    whole = 0
    for i in range(start, dot):
        whole = whole * 10 + (temp[i] - 48)
    frac = temp[dot + 1] - 48 if dot < len(temp) else 0
    val = whole * 10 + frac
    return -val if neg else val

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