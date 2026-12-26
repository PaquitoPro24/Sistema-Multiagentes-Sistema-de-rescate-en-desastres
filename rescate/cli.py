"""Interfaz de línea de comandos."""

from __future__ import annotations

import argparse
from collections.abc import Sequence
from pathlib import Path

from .environment import Environment
from .replay import ReplayRecorder
from .simulation import Outcome, Simulation, SimulationConfig, SimulationMetrics, Strategy

OUTCOME_TEXT = {
    Outcome.ALL_RESCUED: "todas las víctimas rescatadas",
    Outcome.NOTHING_LEFT: "no queda nada accesible por explorar",
    Outcome.STEP_LIMIT: "límite de pasos alcanzado",
}


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="rescate",
        description="Simulación de coordinación de drones para rescate en desastres",
    )
    terrain = parser.add_argument_group("mapa")
    terrain.add_argument("--width", type=int, default=10, help="ancho del mapa (%(default)s)")
    terrain.add_argument("--height", type=int, default=10, help="alto del mapa (%(default)s)")
    terrain.add_argument("--victims", type=int, default=4, help="víctimas a rescatar (%(default)s)")
    terrain.add_argument("--obstacles", type=int, default=10, help="obstáculos aleatorios (%(default)s)")
    terrain.add_argument(
        "--map",
        type=Path,
        metavar="ARCHIVO",
        help="lee el mapa de un archivo de texto e ignora las cuatro opciones anteriores",
    )

    team = parser.add_argument_group("equipo")
    team.add_argument("--agents", type=int, default=3, help="número de drones (%(default)s)")
    team.add_argument("--sensor", type=int, default=2, help="alcance del sensor en celdas (%(default)s)")
    team.add_argument("--comm-range", type=float, help="alcance de la radio en celdas (ilimitado)")
    team.add_argument("--battery", type=int, help="movimientos por carga de batería (ilimitada)")
    team.add_argument(
        "--strategy",
        choices=[s.value for s in Strategy],
        default=Strategy.AUCTION.value,
        help="auction: se reparten las tareas; independent: cada dron va por su cuenta (%(default)s)",
    )

    run = parser.add_argument_group("ejecución")
    run.add_argument("--steps", type=int, default=50, help="límite de pasos (%(default)s)")
    run.add_argument("--seed", type=int, help="semilla para poder repetir la misma simulación")
    run.add_argument("--replay", type=Path, metavar="ARCHIVO", help="guarda una repetición animada en HTML")
    return parser


def report(metrics: SimulationMetrics) -> list[str]:
    unreachable = metrics.victims - metrics.reachable_victims
    note = f" ({unreachable} inaccesibles)" if unreachable else ""
    lines = [
        f"Fin de la misión: {OUTCOME_TEXT[metrics.outcome]}",
        f"Pasos ejecutados: {metrics.steps}",
        f"Víctimas rescatadas: {metrics.rescued}/{metrics.victims}{note}",
        f"Víctimas detectadas: {metrics.detected}/{metrics.victims}",
        f"Cobertura del área accesible: {metrics.coverage:.2%}",
        f"Distancia total recorrida: {metrics.distance} celdas",
    ]
    if metrics.mean_rescue_step is not None:
        lines.append(f"Tiempo medio hasta el rescate: {metrics.mean_rescue_step:.1f} pasos")
    if metrics.recharges:
        lines.append(f"Recargas de batería: {metrics.recharges}")
    return lines


def main(argv: Sequence[str] | None = None) -> None:
    parser = build_parser()
    args = parser.parse_args(argv)
    try:
        if args.map:
            environment = Environment.from_text(args.map.read_text(encoding="utf-8"))
        else:
            environment = Environment.generate_random(
                width=args.width,
                height=args.height,
                num_victims=args.victims,
                num_obstacles=args.obstacles,
                seed=args.seed,
            )
        config = SimulationConfig(
            drones=args.agents,
            step_limit=args.steps,
            sensor_radius=args.sensor,
            comm_range=args.comm_range,
            battery=args.battery,
            strategy=Strategy(args.strategy),
            seed=args.seed,
        )
    except (ValueError, OSError) as error:
        parser.error(str(error))

    recorder = ReplayRecorder() if args.replay else None
    metrics = Simulation(environment, config).run(on_step=recorder)

    print("Mapa inicial:")
    print("\n".join(environment.describe()))
    print("\nResultados de la simulación:")
    print("\n".join(report(metrics)))

    if recorder:
        try:
            args.replay.write_text(recorder.to_html(metrics), encoding="utf-8")
        except OSError as error:
            parser.error(f"No se pudo guardar la repetición: {error}")
        print(f"\nRepetición guardada en {args.replay}")
