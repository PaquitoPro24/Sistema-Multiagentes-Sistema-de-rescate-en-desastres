from pathlib import Path

import pytest

from rescate.environment import Environment, manhattan
from rescate.simulation import Outcome, Simulation, SimulationConfig, Strategy

CONFIGS = {
    "subasta": {},
    "independiente": {"strategy": Strategy.INDEPENDENT},
    "un dron": {"drones": 1},
    "sensor minimo": {"sensor_radius": 1},
    "radio corta": {"comm_range": 4},
    "sin radio": {"comm_range": 0},
    "bateria justa": {"battery": 30},
    "bateria y radio cortas": {"battery": 36, "comm_range": 3},
}


@pytest.mark.parametrize("options", CONFIGS.values(), ids=CONFIGS.keys())
@pytest.mark.parametrize("seed", range(12))
def test_invariantes_de_la_mision(options, seed):
    """Reglas que deben cumplirse en cada paso, sea cual sea el mapa y la configuración."""
    # Un 25 % de escombros deja pasillos estrechos y zonas incomunicadas.
    env = Environment.generate_random(14, 14, num_victims=6, num_obstacles=49, seed=seed)
    config = SimulationConfig(**{"drones": 4, "step_limit": 4000, "seed": seed, **options})
    before = {}

    def check(sim):
        for drone in sim.drones:
            assert drone.position not in env.obstacles
            assert manhattan(before.get(drone.index, env.base), drone.position) <= 1
            before[drone.index] = drone.position
            assert drone.battery is None or drone.battery >= 0
            # Nadie "sabe" nada falso.
            known = drone.knowledge
            assert known.obstacles <= env.obstacles
            assert not known.free & env.obstacles
            assert known.victims <= env.victims
            assert known.rescued <= set(sim.rescued)

    metrics = Simulation(env, config).run(on_step=check)

    # La misión acaba por sí sola, sin dejar atrás a nadie a quien se pudiera llegar.
    assert metrics.outcome is not Outcome.STEP_LIMIT
    assert metrics.rescued == metrics.reachable_victims
    assert metrics.detected >= metrics.rescued
    if metrics.outcome is Outcome.NOTHING_LEFT:
        assert metrics.coverage == 1


def test_el_ejemplo_del_readme_rescata_a_todos():
    env = Environment.generate_random(12, 12, num_victims=5, num_obstacles=15, seed=42)
    metrics = Simulation(env, SimulationConfig(drones=4, step_limit=80, seed=42)).run()
    assert metrics.rescued == 5


def test_en_el_mapa_de_ejemplo_se_llega_a_todas_las_habitaciones():
    drawing = Path(__file__).parents[1] / "mapas" / "edificio.txt"
    env = Environment.from_text(drawing.read_text(encoding="utf-8"))
    metrics = Simulation(env, SimulationConfig(drones=4, step_limit=1000, battery=100, seed=1)).run()
    assert metrics.rescued == metrics.victims == 7


def test_los_rescates_se_acumulan_aunque_el_dron_siga_su_camino():
    env = Environment.from_text("V . B . . . . V")
    metrics = Simulation(env, SimulationConfig(drones=1, step_limit=100)).run()
    assert metrics.rescued == 2
    assert metrics.outcome is Outcome.ALL_RESCUED
    assert metrics.rescue_steps == (2, 9)
    assert metrics.mean_rescue_step == 5.5


def test_una_victima_incomunicada_no_alarga_la_mision():
    env = Environment.from_text("B . . # V\n. . . # #")
    metrics = Simulation(env, SimulationConfig(drones=2, step_limit=1000)).run()
    assert metrics.outcome is Outcome.NOTHING_LEFT
    assert (metrics.rescued, metrics.reachable_victims, metrics.victims) == (0, 0, 1)
    assert metrics.mean_rescue_step is None
    assert metrics.steps < 10


def test_sin_victimas_se_explora_todo_el_mapa():
    env = Environment.generate_random(8, 8, num_victims=0, num_obstacles=8, seed=1)
    metrics = Simulation(env, SimulationConfig(step_limit=500)).run()
    assert metrics.outcome is Outcome.NOTHING_LEFT
    assert metrics.coverage == 1


def test_respeta_el_limite_de_pasos():
    env = Environment.from_text("B" + "." * 30 + "V")
    metrics = Simulation(env, SimulationConfig(step_limit=5)).run()
    assert (metrics.outcome, metrics.steps) == (Outcome.STEP_LIMIT, 5)


def test_la_misma_semilla_repite_la_mision_paso_a_paso():
    env = Environment.generate_random(15, 15, num_victims=5, num_obstacles=30, seed=8)

    def trace():
        positions = []
        config = SimulationConfig(drones=4, step_limit=500, seed=8, comm_range=5)
        Simulation(env, config).run(lambda sim: positions.append([d.position for d in sim.drones]))
        return positions

    assert trace() == trace()


def test_repartirse_el_trabajo_es_mas_rapido_que_ir_cada_uno_por_su_cuenta():
    def total_steps(strategy):
        return sum(
            Simulation(
                Environment.generate_random(20, 20, num_victims=8, num_obstacles=50, seed=seed),
                SimulationConfig(drones=4, step_limit=2000, strategy=strategy, seed=seed),
            )
            .run()
            .steps
            for seed in range(15)
        )

    assert total_steps(Strategy.AUCTION) < 0.85 * total_steps(Strategy.INDEPENDENT)


@pytest.mark.parametrize(
    "options",
    [{"drones": 0}, {"step_limit": -1}, {"sensor_radius": 0}, {"comm_range": -1}, {"battery": 1}],
)
def test_rechaza_configuraciones_sin_sentido(options):
    with pytest.raises(ValueError):
        SimulationConfig(**options)
