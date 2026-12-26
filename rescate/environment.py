"""Entorno real de la simulación: el mapa tal como es, no como lo ven los drones."""

from __future__ import annotations

import random
from collections import deque
from collections.abc import Collection, Iterator
from dataclasses import dataclass, field

Coordinate = tuple[int, int]

EMPTY = "."
OBSTACLE = "#"
VICTIM = "V"
BASE = "B"

TOO_SMALL = "El mapa debe medir al menos 1x1."


@dataclass(frozen=True)
class Environment:
    """Cuadrícula con una base, víctimas y obstáculos.

    Es inmutable, de modo que el mismo mapa puede usarse en varias simulaciones
    para comparar estrategias en igualdad de condiciones.
    """

    width: int
    height: int
    base: Coordinate
    victims: frozenset[Coordinate] = field(default_factory=frozenset)
    obstacles: frozenset[Coordinate] = field(default_factory=frozenset)

    def __post_init__(self) -> None:
        object.__setattr__(self, "victims", frozenset(self.victims))
        object.__setattr__(self, "obstacles", frozenset(self.obstacles))
        if self.width < 1 or self.height < 1:
            raise ValueError(TOO_SMALL)
        outside = [p for p in {self.base} | self.victims | self.obstacles if not self.in_bounds(p)]
        if outside:
            raise ValueError(f"Hay posiciones fuera del mapa: {sorted(outside)}")
        if self.base in self.obstacles or self.base in self.victims:
            raise ValueError("La base debe estar en una celda vacía.")
        if self.victims & self.obstacles:
            raise ValueError("Una víctima no puede ocupar la misma celda que un obstáculo.")

    # --- Construcción -----------------------------------------------------------------

    @classmethod
    def generate_random(
        cls,
        width: int,
        height: int,
        num_victims: int,
        num_obstacles: int,
        seed: int | None = None,
    ) -> Environment:
        """Genera un mapa aleatorio con la base en la esquina (0, 0)."""
        if width < 1 or height < 1:
            raise ValueError(TOO_SMALL)
        if num_victims < 0 or num_obstacles < 0:
            raise ValueError("El número de víctimas y de obstáculos no puede ser negativo.")
        available = width * height - 1
        if num_victims + num_obstacles > available:
            raise ValueError(
                f"No caben {num_victims} víctimas y {num_obstacles} obstáculos: un mapa de "
                f"{width}x{height} deja {available} celdas libres además de la base."
            )
        base = (0, 0)
        cells = [(x, y) for x in range(width) for y in range(height) if (x, y) != base]
        random.Random(seed).shuffle(cells)
        return cls(
            width=width,
            height=height,
            base=base,
            victims=frozenset(cells[:num_victims]),
            obstacles=frozenset(cells[num_victims : num_victims + num_obstacles]),
        )

    @classmethod
    def from_text(cls, text: str) -> Environment:
        """Lee un mapa dibujado con ``.`` (libre), ``#``, ``V`` y ``B``.

        Los espacios se ignoran, así que acepta la misma salida de :meth:`describe`.
        """
        rows = ["".join(line.split()) for line in text.splitlines()]
        rows = [row for row in rows if row]
        if not rows:
            raise ValueError("El mapa está vacío.")
        if len({len(row) for row in rows}) != 1:
            raise ValueError("Todas las filas del mapa deben tener el mismo ancho.")

        found: dict[str, set[Coordinate]] = {EMPTY: set(), OBSTACLE: set(), VICTIM: set(), BASE: set()}
        for y, row in enumerate(rows):
            for x, symbol in enumerate(row):
                if symbol not in found:
                    raise ValueError(f"Símbolo desconocido {symbol!r} en la fila {y + 1}, columna {x + 1}.")
                found[symbol].add((x, y))
        if len(found[BASE]) != 1:
            raise ValueError(f"El mapa debe tener exactamente una base (B); tiene {len(found[BASE])}.")
        return cls(
            width=len(rows[0]),
            height=len(rows),
            base=found[BASE].pop(),
            victims=frozenset(found[VICTIM]),
            obstacles=frozenset(found[OBSTACLE]),
        )

    # --- Consultas --------------------------------------------------------------------

    def in_bounds(self, pos: Coordinate) -> bool:
        x, y = pos
        return 0 <= x < self.width and 0 <= y < self.height

    def is_blocked(self, pos: Coordinate) -> bool:
        return pos in self.obstacles

    def is_victim(self, pos: Coordinate) -> bool:
        return pos in self.victims

    def cells(self) -> Iterator[Coordinate]:
        return ((x, y) for y in range(self.height) for x in range(self.width))

    def reachable_cells(self, battery: int | None = None) -> set[Coordinate]:
        """Celdas a las que se puede ir desde la base sin atravesar obstáculos.

        Con ``battery``, solo aquellas de las que además se puede volver con una carga.
        """
        free = {p for p in self.cells() if p not in self.obstacles}
        distances = distances_from(self.base, free)
        return {p for p, steps in distances.items() if battery is None or 2 * steps <= battery}

    def visible_cells(self, origin: Coordinate, radius: int) -> set[Coordinate]:
        """Celdas que ve un sensor de alcance ``radius`` situado en ``origin``.

        Los obstáculos se ven, pero tapan lo que tienen detrás.
        """
        ox, oy = origin
        visible = set()
        for x in range(max(0, ox - radius), min(self.width, ox + radius + 1)):
            for y in range(max(0, oy - radius), min(self.height, oy + radius + 1)):
                if (x - ox) ** 2 + (y - oy) ** 2 > radius**2:
                    continue
                if not any(p in self.obstacles for p in line_between(origin, (x, y))):
                    visible.add((x, y))
        return visible

    def describe(self) -> list[str]:
        """Devuelve el mapa como filas de texto."""

        def symbol(pos: Coordinate) -> str:
            if pos == self.base:
                return BASE
            if pos in self.victims:
                return VICTIM
            return OBSTACLE if pos in self.obstacles else EMPTY

        return [" ".join(symbol((x, y)) for x in range(self.width)) for y in range(self.height)]


# --- Geometría y búsqueda en la cuadrícula --------------------------------------------


def neighbors(pos: Coordinate) -> list[Coordinate]:
    """Las cuatro celdas contiguas, sin comprobar límites ni obstáculos."""
    x, y = pos
    return [(x + 1, y), (x - 1, y), (x, y + 1), (x, y - 1)]


def manhattan(a: Coordinate, b: Coordinate) -> int:
    return abs(a[0] - b[0]) + abs(a[1] - b[1])


def line_between(start: Coordinate, end: Coordinate) -> list[Coordinate]:
    """Celdas intermedias de la recta entre dos puntos (Bresenham), sin los extremos."""
    x, y = start
    x1, y1 = end
    dx, dy = abs(x1 - x), -abs(y1 - y)
    sx = 1 if x < x1 else -1
    sy = 1 if y < y1 else -1
    error = dx + dy
    cells = []
    while (x, y) != end:
        doubled = 2 * error
        if doubled >= dy:
            error += dy
            x += sx
        if doubled <= dx:
            error += dx
            y += sy
        cells.append((x, y))
    return cells[:-1]


def distances_from(start: Coordinate, passable: Collection[Coordinate]) -> dict[Coordinate, int]:
    """Distancia real (BFS) desde ``start`` a cada celda alcanzable de ``passable``."""
    distances = {start: 0}
    queue = deque([start])
    while queue:
        current = queue.popleft()
        for cell in neighbors(current):
            if cell in passable and cell not in distances:
                distances[cell] = distances[current] + 1
                queue.append(cell)
    return distances
