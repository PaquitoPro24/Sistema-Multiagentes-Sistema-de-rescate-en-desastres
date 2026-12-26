"""Grabación de una misión y exportación a una página HTML animada."""

from __future__ import annotations

import json
from collections.abc import Iterable
from importlib.resources import files
from typing import Any

from .environment import Coordinate
from .simulation import Simulation, SimulationMetrics


class ReplayRecorder:
    """Se pasa como ``on_step`` a :meth:`Simulation.run` y guarda lo que cambia en cada paso."""

    def __init__(self) -> None:
        self.frames: list[dict[str, Any]] = []
        self._known: set[Coordinate] = set()
        self._scene: dict[str, Any] = {}

    def __call__(self, simulation: Simulation) -> None:
        env = simulation.environment
        self._width = env.width
        if not self.frames:
            self._scene = {
                "width": env.width,
                "height": env.height,
                "base": self._id(env.base),
                "obstacles": self._ids(env.obstacles),
                "victims": self._ids(env.victims),
                "reachable": self._ids(env.reachable_cells(simulation.config.battery)),
                "battery": simulation.config.battery,
                "strategy": simulation.config.strategy.value,
            }
        knowledge = simulation.team_knowledge()
        known = knowledge.free | knowledge.obstacles
        self.frames.append(
            {
                "seen": self._ids(known - self._known),
                "rescued": self._ids(
                    p for p, step in simulation.rescued.items() if step == simulation.step_count
                ),
                "drones": [
                    {
                        "at": self._id(drone.position),
                        "status": drone.status,
                        "battery": drone.battery,
                        "route": [self._id(p) for p in drone.route],
                    }
                    for drone in simulation.drones
                ],
            }
        )
        self._known = known

    def to_html(self, metrics: SimulationMetrics) -> str:
        data = {**self._scene, "outcome": metrics.outcome.value, "frames": self.frames}
        # "<" escapado para que ningún texto pueda cerrar la etiqueta <script>.
        payload = json.dumps(data, separators=(",", ":")).replace("<", "\\u003c")
        template = files(__package__).joinpath("replay.html").read_text(encoding="utf-8")
        return template.replace("/*REPLAY_DATA*/null", payload)

    def _id(self, pos: Coordinate) -> int:
        return pos[1] * self._width + pos[0]

    def _ids(self, cells: Iterable[Coordinate]) -> list[int]:
        return sorted(self._id(p) for p in cells)
