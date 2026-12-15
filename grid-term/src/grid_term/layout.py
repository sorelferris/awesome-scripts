"""Window positions use the desktop's coordinate system, including its origin."""

from __future__ import annotations

from math import ceil, sqrt

Rect = tuple[int, int, int, int]


def grid_columns(count: int, columns: int | None) -> int:
    return columns or ceil(sqrt(count))


def rectangles(area: Rect, count: int, columns: int | None) -> list[Rect]:
    """Tile each row completely, distributing rounding errors across the edges."""
    x, y, width, height = area
    cols = grid_columns(count, columns)
    rows = ceil(count / cols)
    result = []
    for row in range(rows):
        top = height * row // rows
        bottom = height * (row + 1) // rows
        n = min(cols, count - row * cols)
        for col in range(n):
            left = width * col // n
            right = width * (col + 1) // n
            result.append((x + left, y + top, right - left, bottom - top))
    return result


def automatic_zoom(width: int, height: int) -> float:
    """Keep the original 90% zoom at a logical resolution of 2560x1440."""
    ratio = min(width / 2560, height / 1440)
    return max(0.6, min(1.8, 0.9 * ratio))
