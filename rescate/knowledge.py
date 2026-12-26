"""Lo que un dron sabe del mundo."""

from __future__ import annotations

from collections.abc import Iterable
from dataclasses import dataclass, field

from .environment import Coordinate, Environment, neighbors


@dataclass
class Knowledge:
    """Mapa parcial construido con sensores y con lo que comparten otros drones.

    Los cuatro conjuntos solo crecen. Por eso fusionar dos mapas es una simple unión: da
    igual el orden, o repetir un mensaje, y nunca se pierde información.
    """

    width: int
    height: int
    free: set[Coordinate] = field(default_factory=set)
    obstacles: set[Coordinate] = field(default_factory=set)
    victims: set[Coordinate] = field(default_factory=set)
    rescued: set[Coordinate] = field(default_factory=set)

    @property
    def pending_victims(self) -> set[Coordinate]:
        return self.victims - self.rescued

    def observe(
        self, visible: Iterable[Coordinate], environment: Environment, rescued: set[Coordinate]
    ) -> None:
        """Incorpora una lectura del sensor."""
        for cell in visible:
            if environment.is_blocked(cell):
                self.obstacles.add(cell)
                continue
            self.free.add(cell)
            if environment.is_victim(cell):
                self.victims.add(cell)
                if cell in rescued:
                    self.rescued.add(cell)

    def merge(self, other: Knowledge) -> None:
        self.free |= other.free
        self.obstacles |= other.obstacles
        self.victims |= other.victims
        self.rescued |= other.rescued

    def is_unknown(self, pos: Coordinate) -> bool:
        x, y = pos
        inside = 0 <= x < self.width and 0 <= y < self.height
        return inside and pos not in self.free and pos not in self.obstacles

    def is_frontier(self, pos: Coordinate) -> bool:
        """Si ``pos`` es una celda libre conocida que toca alguna desconocida."""
        return pos in self.free and any(self.is_unknown(n) for n in neighbors(pos))

    def frontier(self) -> set[Coordinate]:
        return {cell for cell in self.free if self.is_frontier(cell)}
