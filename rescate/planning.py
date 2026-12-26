"""Planificación de rutas con A*."""

from __future__ import annotations

import heapq
from collections.abc import Collection

from .environment import Coordinate, manhattan, neighbors


def a_star(start: Coordinate, goal: Coordinate, passable: Collection[Coordinate]) -> list[Coordinate]:
    """Ruta más corta de ``start`` a ``goal`` usando solo celdas de ``passable``.

    La ruta excluye el origen e incluye el destino. Devuelve una lista vacía si ya se
    está en el destino o si no hay camino.

    La heurística Manhattan nunca sobrestima en una cuadrícula de cuatro direcciones, así
    que la ruta encontrada es óptima.
    """
    # A igualdad de coste estimado se prefiere la celda más cercana al destino: evita
    # expandir en abanico todas las rutas equivalentes de un espacio abierto.
    open_set = [(manhattan(start, goal), 0, start)]
    came_from: dict[Coordinate, Coordinate] = {}
    cost = {start: 0}

    while open_set:
        _, _, current = heapq.heappop(open_set)
        if current == goal:
            path = []
            while current != start:
                path.append(current)
                current = came_from[current]
            return path[::-1]

        for cell in neighbors(current):
            if cell not in passable:
                continue
            new_cost = cost[current] + 1
            if cell not in cost or new_cost < cost[cell]:
                cost[cell] = new_cost
                came_from[cell] = current
                remaining = manhattan(cell, goal)
                heapq.heappush(open_set, (new_cost + remaining, remaining, cell))
    return []
