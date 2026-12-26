"""Bucle de simulación y métricas de la misión."""

from __future__ import annotations

import random
from collections.abc import Callable
from dataclasses import dataclass, field
from enum import Enum

from .agents import DroneAgent
from .coordination import auction, communication_groups, share_knowledge
from .environment import Coordinate, Environment
from .knowledge import Knowledge


class Strategy(str, Enum):
    AUCTION = "auction"
    """Los drones en contacto se reparten las tareas mediante una subasta."""

    INDEPENDENT = "independent"
    """Comparten el mapa, pero cada uno elige su tarea sin tener en cuenta a los demás."""


class Outcome(str, Enum):
    ALL_RESCUED = "all_rescued"
    """No quedan víctimas por rescatar en el mapa."""

    NOTHING_LEFT = "nothing_left"
    """Ningún dron tiene ya nada accesible que explorar o rescatar."""

    STEP_LIMIT = "step_limit"
    """Se agotó el tiempo."""


@dataclass(frozen=True)
class SimulationConfig:
    drones: int = 3
    step_limit: int = 50
    sensor_radius: int = 2
    comm_range: float | None = None
    """Alcance de la radio en celdas; ``None`` es ilimitado."""
    battery: int | None = None
    """Movimientos por carga; ``None`` es ilimitada."""
    strategy: Strategy = Strategy.AUCTION
    seed: int | None = None
    """Semilla para los desempates entre opciones equivalentes."""

    def __post_init__(self) -> None:
        if self.drones < 1:
            raise ValueError("Hace falta al menos un dron.")
        if self.step_limit < 0:
            raise ValueError("El límite de pasos no puede ser negativo.")
        if self.sensor_radius < 1:
            raise ValueError("El alcance del sensor debe ser de al menos 1 celda.")
        if self.comm_range is not None and self.comm_range < 0:
            raise ValueError("El alcance de comunicación no puede ser negativo.")
        if self.battery is not None and self.battery < 2:
            raise ValueError("La batería debe permitir al menos 2 movimientos (ida y vuelta).")


@dataclass(frozen=True)
class SimulationMetrics:
    outcome: Outcome
    steps: int
    victims: int
    reachable_victims: int
    """Víctimas con un camino libre desde la base y dentro del alcance de la batería."""
    detected: int
    rescued: int
    coverage: float
    """Fracción del terreno accesible que el equipo ha llegado a observar."""
    distance: int
    recharges: int
    rescue_steps: tuple[int, ...]
    """Paso en el que se rescató a cada víctima, en orden."""

    @property
    def mean_rescue_step(self) -> float | None:
        return sum(self.rescue_steps) / len(self.rescue_steps) if self.rescue_steps else None


@dataclass
class Simulation:
    environment: Environment
    config: SimulationConfig = field(default_factory=SimulationConfig)

    def __post_init__(self) -> None:
        env = self.environment
        self.step_count = 0
        self.rescued: dict[Coordinate, int] = {}
        self.drones = [
            DroneAgent(index, env.base, Knowledge(env.width, env.height), self.config.battery)
            for index in range(self.config.drones)
        ]
        self._reachable = env.reachable_cells(self.config.battery)
        self._rng = random.Random(self.config.seed)
        self._sense()

    @property
    def outcome(self) -> Outcome | None:
        """Motivo por el que terminó la misión, o ``None`` si sigue en marcha."""
        victims = self.environment.victims
        if victims and len(self.rescued) == len(victims):
            return Outcome.ALL_RESCUED
        if self.step_count and all(drone.task is None for drone in self.drones):
            return Outcome.NOTHING_LEFT
        if self.step_count >= self.config.step_limit:
            return Outcome.STEP_LIMIT
        return None

    def run(self, on_step: Callable[[Simulation], None] | None = None) -> SimulationMetrics:
        """Ejecuta la misión completa. ``on_step`` se llama en el estado inicial y tras cada paso."""
        if on_step:
            on_step(self)
        while self.outcome is None:
            self.step()
            if on_step:
                on_step(self)
        return self.metrics()

    def step(self) -> None:
        """Un paso: hablar, decidir, moverse todos a la vez y observar."""
        for group in communication_groups(self.drones, self.config.comm_range):
            share_knowledge(group)
            if self.config.strategy is Strategy.AUCTION:
                auction(group, self.config.sensor_radius, self._rng)
            else:
                for drone in group:
                    auction([drone], self.config.sensor_radius, self._rng)

        self.step_count += 1
        for drone in self.drones:
            drone.move()
            if self.environment.is_victim(drone.position):
                self.rescued.setdefault(drone.position, self.step_count)
        self._sense()

    def team_knowledge(self) -> Knowledge:
        """Todo lo que sabe el equipo en conjunto, aunque no todos lo hayan compartido aún."""
        total = Knowledge(self.environment.width, self.environment.height)
        for drone in self.drones:
            total.merge(drone.knowledge)
        return total

    def metrics(self) -> SimulationMetrics:
        known = self.team_knowledge()
        return SimulationMetrics(
            outcome=self.outcome or Outcome.STEP_LIMIT,
            steps=self.step_count,
            victims=len(self.environment.victims),
            reachable_victims=len(self.environment.victims & self._reachable),
            detected=len(known.victims),
            rescued=len(self.rescued),
            coverage=len(known.free & self._reachable) / len(self._reachable),
            distance=sum(drone.distance for drone in self.drones),
            recharges=sum(drone.recharges for drone in self.drones),
            rescue_steps=tuple(sorted(self.rescued.values())),
        )

    def _sense(self) -> None:
        rescued = set(self.rescued)
        for drone in self.drones:
            drone.perceive(self.environment, self.config.sensor_radius, rescued)
