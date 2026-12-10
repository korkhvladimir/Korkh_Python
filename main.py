import os
import sys
from multiprocessing import Pool, cpu_count


BLOCK_SIZE = 8 * 1024 * 1024 
MIN_PARALLEL_SIZE = 4 * 1024 * 1024 

# Станция -> [min, max, sum, count] 

BLOCK_SIZE = 8 * 1024 * 1024  # размер читаемого блока (8 МБ)
MIN_PARALLEL_SIZE = 4 * 1024 * 1024  # файлы меньше 4 МБ читаем в 1 поток

# Станция -> [min, max, sum, count] (значения храним в десятых долях)

Stats = dict[bytes, list[int]]

def process_chunk(args: tuple[str, int, int]) -> Stats:
    """Обрабатывает участок файла [start, end), начинающийся с начала строки."""
    path, start, end = args
    stats: Stats = {}

    def handle(lines: list[bytes]) -> None:
        for line in lines:
            if not line:
                continue
            # Разделяем по ';' (название станции ; температура)
            name, sep, temp = line.partition(b';')
            if not sep:
                continue
            
            # Преобразуем '12.3' -> 123 (целое число десятых)
            value = int(temp.replace(b'.', b''))
            
            entry = stats.get(name)
            if entry is None:
                stats[name] = [value, value, value, 1]
            else:
                if value < entry[0]:
                    entry[0] = value
                if value > entry[1]:
                    entry[1] = value
                entry[2] += value
                entry[3] += 1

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
            f.readline()  # Дочитываем текущую строку до конца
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
            t[0] = min(t[0], p[0])
            t[1] = max(t[1], p[1])
            t[2] += p[2]
            t[3] += p[3]


def format_tenths(value: int) -> str:
    """Целое число десятых (123) -> строка с одним знаком после точки (12.3)."""
    sign = "-" if value < 0 else ""
    value = abs(value)
    return f"{sign}{value // 10}.{value % 10}"


def mean_tenths(total: int, count: int) -> int:
    """Округление (floor(total / count + 0.5)) без плавающей арифметики."""
    return (2 * total + count) // (2 * count)


def solve(path: str) -> str:
    size = os.path.getsize(path)
    workers = cpu_count() or 1
    total: Stats = {}

    if size < MIN_PARALLEL_SIZE or workers == 1:
        total = process_chunk((path, 0, size))
    else:
        # Делим файл на куски, чтобы загрузить все ядра процессора
        chunks = split_file(path, size, workers * 4)
        with Pool(workers) as pool:
            for part in pool.imap_unordered(process_chunk, chunks):
                merge(total, part)

    named = {name.decode("utf-8"): s for name, s in total.items()}
    lines = []
    for name in sorted(named):
        lo, hi, acc, cnt = named[name]
        lines.append(
            f"{name};{format_tenths(lo)};"
            f"{format_tenths(mean_tenths(acc, cnt))};{format_tenths(hi)}"
        )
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