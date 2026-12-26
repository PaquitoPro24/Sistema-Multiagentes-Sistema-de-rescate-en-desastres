"""Comunicación y reparto de tareas entre drones."""

from __future__ import annotations

import math
import random
from collections.abc import Sequence

from .agents import DroneAgent, Task, TaskKind
from .environment import Coordinate, distances_from
from .knowledge import Knowledge


def communication_groups(drones: Sequence[DroneAgent], comm_range: float | None) -> list[list[DroneAgent]]:
    """Agrupa los drones que pueden hablar entre sí, directamente o a través de otros."""
    if comm_range is None:
        return [list(drones)] if drones else []
    pending = list(drones)
    groups = []
    while pending:
        group = [pending.pop(0)]
        for member in group:  # `group` crece mientras se recorre: es una cola.
            near = [d for d in pending if math.dist(member.position, d.position) <= comm_range]
            group.extend(near)
            pending = [d for d in pending if d not in near]
        groups.append(sorted(group, key=lambda d: d.index))
    return groups


def share_knowledge(group: Sequence[DroneAgent]) -> None:
    """Deja a todos los drones del grupo con la unión de sus mapas."""
    if len(group) < 2:
        return
    first, *others = group
    for drone in others:
        first.knowledge.merge(drone.knowledge)
    for drone in others:
        drone.knowledge.merge(first.knowledge)


def auction(group: Sequence[DroneAgent], sensor_radius: int, rng: random.Random) -> None:
    """Reparte tareas con una subasta secuencial entre drones que comparten el mismo mapa.

    Cada dron puja con su coste de viaje real y en cada ronda gana la mejor puja. Primero se
    subastan las víctimas pendientes y después los puntos de exploración.

    No hace falta un coordinador central: como todos parten de los mismos datos y las reglas
    son deterministas, cada dron llegaría por su cuenta al mismo reparto. Aquí se calcula una
    sola vez por grupo para no repetir trabajo.

    Un dron conserva su tarea hasta completarla o hasta que deja de tener sentido. Solo la
    interrumpe una víctima, o el relevo de un compañero libre que esté más cerca. Ese
    compromiso evita que oscile entre dos objetivos: lo que falta para completar cada tarea
    disminuye en cada paso, así que la misión siempre avanza.
    """
    knowledge = group[0].knowledge
    # La distancia a la base solo importa si hay que reservar batería para volver.
    limited = any(drone.battery is not None for drone in group)
    home = distances_from(group[0].base, knowledge.free) if limited else {}
    costs = Costs(group, home)

    _drop_stale_tasks(group, costs, knowledge)
    _assign_victims(group, costs, knowledge.pending_victims)
    _assign_exploration(group, costs, knowledge, sensor_radius, rng)
    while _relieve(group, costs):
        _assign_exploration(group, costs, knowledge, sensor_radius, rng)

    for drone in group:
        drone.plan(home)


class Costs(dict[int, dict[Coordinate, int]]):
    """Costes de viaje por dron, calculados solo para los drones que llegan a pujar."""

    def __init__(self, group: Sequence[DroneAgent], home: dict[Coordinate, int]) -> None:
        super().__init__()
        self._drones = {drone.index: drone for drone in group}
        self._home = home

    def __missing__(self, index: int) -> dict[Coordinate, int]:
        self[index] = self._drones[index].travel_costs(self._home)
        return self[index]


def _drop_stale_tasks(group: Sequence[DroneAgent], costs: Costs, knowledge: Knowledge) -> None:
    """Anula tareas ya resueltas y duplicadas (se queda con ellas el dron más cercano)."""
    holders: dict[Task, DroneAgent] = {}
    for drone in group:
        task = drone.task
        if task is None:
            continue
        if task.kind is TaskKind.RESCUE:
            useful = task.target in knowledge.pending_victims
        else:
            useful = knowledge.is_frontier(task.target)
        if not useful:
            drone.task = None
            continue
        rival = holders.get(task)
        if rival is None:
            holders[task] = drone
        elif costs[drone.index][task.target] < costs[rival.index][task.target]:
            rival.task = None
            holders[task] = drone
        else:
            drone.task = None


def _assign_victims(group: Sequence[DroneAgent], costs: Costs, victims: set[Coordinate]) -> None:
    claimed = {d.task.target for d in group if d.task and d.task.kind is TaskKind.RESCUE}
    drones = {d.index: d for d in group if d.task is None or d.task.kind is TaskKind.EXPLORE}
    bids = sorted(
        (costs[index][victim], index, victim)
        for victim in victims - claimed
        for index in drones
        if victim in costs[index]
    )
    for _, index, victim in bids:
        if index in drones and victim not in claimed:
            drones.pop(index).task = Task(TaskKind.RESCUE, victim)
            claimed.add(victim)


def _assign_exploration(
    group: Sequence[DroneAgent],
    costs: Costs,
    knowledge: Knowledge,
    sensor_radius: int,
    rng: random.Random,
) -> None:
    """Asigna fronteras valorando lo cerca que están y cuánto terreno nuevo revelarían.

    El terreno que ya va a descubrir un compañero no cuenta, y eso dispersa al equipo.
    """
    free_drones = [d for d in group if d.task is None]
    if not free_drones:
        return
    options = sorted(knowledge.frontier())
    reveals = {cell: _unknown_around(cell, knowledge, sensor_radius) for cell in options}
    promised: set[Coordinate] = set()
    for drone in group:
        if drone.task and drone.task.kind is TaskKind.EXPLORE:
            promised |= reveals[drone.task.target]

    # El orden aleatorio solo decide los empates.
    rng.shuffle(options)
    while free_drones:
        best: tuple[float, DroneAgent, Coordinate] | None = None
        for cell in options:
            gain = len(reveals[cell] - promised)
            if gain == 0:
                continue
            for drone in free_drones:
                cost = costs[drone.index].get(cell)
                if cost is not None and (best is None or cost - gain < best[0]):
                    best = (cost - gain, drone, cell)
        if best is None:
            return
        _, winner, target = best
        winner.task = Task(TaskKind.EXPLORE, target)
        promised |= reveals[target]
        free_drones.remove(winner)


def _relieve(group: Sequence[DroneAgent], costs: Costs) -> bool:
    """Un dron sin tarea releva al compañero al que más pasos ahorra, si ahorra alguno."""
    idle = [d for d in group if d.task is None]
    busy = [(d, d.task) for d in group if d.task is not None] if idle else []
    swaps = [
        (costs[holder.index][task.target] - costs[drone.index][task.target], drone, holder)
        for holder, task in busy
        for drone in idle
        if task.target in costs[drone.index]
    ]
    saving, drone, holder = max(swaps, key=lambda swap: swap[0], default=(0, None, None))
    if drone is None or holder is None or saving <= 0:
        return False
    drone.task, holder.task = holder.task, None
    return True


def _unknown_around(center: Coordinate, knowledge: Knowledge, radius: int) -> set[Coordinate]:
    cx, cy = center
    return {
        (x, y)
        for x in range(cx - radius, cx + radius + 1)
        for y in range(cy - radius, cy + radius + 1)
        if (x - cx) ** 2 + (y - cy) ** 2 <= radius**2 and knowledge.is_unknown((x, y))
    }
