"""Drones autónomos."""

from __future__ import annotations

from dataclasses import dataclass, field
from enum import Enum

from .environment import Coordinate, Environment, distances_from
from .knowledge import Knowledge
from .planning import a_star


class TaskKind(str, Enum):
    RESCUE = "rescue"
    EXPLORE = "explore"


@dataclass(frozen=True)
class Task:
    kind: TaskKind
    target: Coordinate


@dataclass
class DroneAgent:
    """Un dron que decide solo con su propio mapa.

    No guarda ninguna referencia al entorno real: este solo le llega a través de
    :meth:`perceive`. Así no puede "hacer trampa" consultando celdas que no ha visto.
    """

    index: int
    position: Coordinate
    knowledge: Knowledge
    battery_capacity: int | None = None
    task: Task | None = None
    route: list[Coordinate] = field(default_factory=list)
    distance: int = 0
    recharges: int = 0

    def __post_init__(self) -> None:
        self.base = self.position
        self.battery = self.battery_capacity

    @property
    def identifier(self) -> str:
        return f"drone-{self.index}"

    @property
    def status(self) -> str:
        """Qué está haciendo: ``rescue``, ``explore``, ``recharge`` o ``idle``."""
        if self.task is None:
            return "idle"
        if self.route and self.route[-1] == self.base != self.task.target:
            return "recharge"
        return self.task.kind.value

    # --- Percepción -------------------------------------------------------------------

    def perceive(self, environment: Environment, radius: int, rescued: set[Coordinate]) -> None:
        visible = environment.visible_cells(self.position, radius)
        self.knowledge.observe(visible, environment, rescued)

    # --- Decisión ---------------------------------------------------------------------

    def travel_costs(self, home: dict[Coordinate, int]) -> dict[Coordinate, int]:
        """Pasos hasta cada celda a la que el dron puede ir *y volver* con su batería.

        ``home`` es la distancia de cada celda conocida a la base. Si la carga actual no
        alcanza pero una batería llena sí, el coste incluye pasar antes por la base.
        """
        direct = distances_from(self.position, self.knowledge.free)
        if self.battery is None or self.battery_capacity is None:
            return direct
        costs = {}
        for cell, steps in direct.items():
            if steps + home[cell] <= self.battery:
                costs[cell] = steps
            elif 2 * home[cell] <= self.battery_capacity:
                costs[cell] = home[self.position] + home[cell]
        return costs

    def plan(self, home: dict[Coordinate, int]) -> None:
        """Calcula la ruta de la tarea actual, desviándose a la base si falta batería."""
        self.route = []
        if self.task is None:
            return
        route = a_star(self.position, self.task.target, self.knowledge.free)
        if self.battery is not None and len(route) + home[self.task.target] > self.battery:
            route = a_star(self.position, self.base, self.knowledge.free)
        self.route = route

    # --- Acción -----------------------------------------------------------------------

    def move(self) -> None:
        """Avanza una celda por la ruta planificada."""
        if not self.route:
            return
        self.position = self.route.pop(0)
        self.distance += 1
        if self.battery is not None:
            self.battery -= 1
            if self.position == self.base:
                self.battery = self.battery_capacity
                self.recharges += 1
