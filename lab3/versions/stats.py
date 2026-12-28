from __future__ import annotations


def format_tenths(value: int) -> str:
    """Целое число десятых (123) -> строка '12.3'."""
    sign = "-" if value < 0 else ""
    value = abs(value)
    return f"{sign}{value // 10}.{value % 10}"


class StationStats:
    """Статистика одной станции: min, max, sum, count."""

    __slots__ = ("_min", "_max", "_sum", "_count")

    def __init__(self, value: int) -> None:
        self._min = value
        self._max = value
        self._sum = value
        self._count = 1

    def update(self, value: int) -> None:
        if value < self._min:
            self._min = value
        if value > self._max:
            self._max = value
        self._sum += value
        self._count += 1

    def merge(self, other: "StationStats") -> None:
        if other._min < self._min:
            self._min = other._min
        if other._max > self._max:
            self._max = other._max
        self._sum += other._sum
        self._count += other._count

    @property
    def min(self) -> int:
        return self._min

    @property
    def max(self) -> int:
        return self._max

    @property
    def count(self) -> int:
        return self._count

    @property
    def mean(self) -> int:
        return (2 * self._sum + self._count) // (2 * self._count)

    def __repr__(self) -> str:
        return (
            f"{format_tenths(self._min)};"
            f"{format_tenths(self.mean)};"
            f"{format_tenths(self._max)}"
        )