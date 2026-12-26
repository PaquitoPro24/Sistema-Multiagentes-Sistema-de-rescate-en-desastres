"""Compara estrategias y configuraciones sobre los mismos mapas aleatorios.

Uso: ``python -m rescate.benchmark --runs 100``
"""

from __future__ import annotations

import argparse
from collections.abc import Sequence
from concurrent.futures import ProcessPoolExecutor
from dataclasses import replace
from functools import partial
from statistics import mean

from .environment import Environment
from .simulation import Simulation, SimulationConfig, SimulationMetrics, Strategy

# Mapa de 24x24 con un 14 % de escombros: lo bastante grande para que repartirse importe.
MAP = {"width": 24, "height": 24, "num_victims": 10, "num_obstacles": 80}
BASE = SimulationConfig(drones=4, step_limit=2000)

STRATEGY_NAMES = {Strategy.AUCTION: "subasta", Strategy.INDEPENDENT: "independiente"}


def scenarios() -> list[tuple[str, dict[str, SimulationConfig]]]:
    teams = {"1 dron": replace(BASE, drones=1)}
    for drones in (2, 4, 8):
        for strategy, name in STRATEGY_NAMES.items():
            teams[f"{drones} drones, {name}"] = replace(BASE, drones=drones, strategy=strategy)

    radio = {"ilimitado": BASE}
    radio |= {f"{cells} celdas": replace(BASE, comm_range=cells) for cells in (12, 6, 3, 0)}

    battery = {"ilimitada": BASE}
    battery |= {f"{moves} movimientos": replace(BASE, battery=moves) for moves in (160, 120, 100)}

    return [
        ("Tamaño del equipo y estrategia", teams),
        ("Alcance de la radio (4 drones, subasta)", radio),
        ("Batería (4 drones, subasta)", battery),
    ]


def run_one(config: SimulationConfig, seed: int) -> SimulationMetrics:
    environment = Environment.generate_random(**MAP, seed=seed)
    return Simulation(environment, replace(config, seed=seed)).run()


def main(argv: Sequence[str] | None = None) -> None:
    parser = argparse.ArgumentParser(prog="rescate.benchmark", description="Comparativa de estrategias")
    parser.add_argument("--runs", type=int, default=100, help="mapas por configuración (%(default)s)")
    parser.add_argument("--jobs", type=int, help="procesos en paralelo (uno por núcleo)")
    args = parser.parse_args(argv)
    if args.runs < 1:
        parser.error("--runs debe ser al menos 1.")

    size = "{width}x{height}, {num_victims} víctimas y {num_obstacles} obstáculos".format(**MAP)
    print(f"{args.runs} mapas de {size}")
    with ProcessPoolExecutor(args.jobs) as pool:
        for title, rows in scenarios():
            print(f"\n### {title}\n")
            print("| Configuración | Rescatadas / accesibles | Pasos | Tiempo medio de rescate | Distancia |")
            print("|---|---|---|---|---|")
            for name, config in rows.items():
                results = list(pool.map(partial(run_one, config), range(args.runs), chunksize=5))
                rescue_steps = [m.mean_rescue_step for m in results if m.mean_rescue_step is not None]
                print(
                    f"| {name} "
                    f"| {sum(m.rescued for m in results)} / {sum(m.reachable_victims for m in results)} "
                    f"| {mean(m.steps for m in results):.1f} "
                    f"| {mean(rescue_steps) if rescue_steps else 0:.1f} "
                    f"| {mean(m.distance for m in results):.0f} |",
                    flush=True,
                )


if __name__ == "__main__":
    main()
