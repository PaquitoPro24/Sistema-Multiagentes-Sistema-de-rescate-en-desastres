import random

from rescate.agents import DroneAgent, Task, TaskKind
from rescate.coordination import auction, communication_groups, share_knowledge
from rescate.environment import Environment
from rescate.knowledge import Knowledge


def team_on(env, *positions, seen=None, battery=None):
    """Drones en ``positions`` que ya conocen las celdas ``seen`` (por defecto, todo el mapa)."""
    team = []
    for index, position in enumerate(positions):
        knowledge = Knowledge(env.width, env.height)
        knowledge.observe(env.cells() if seen is None else seen, env, set())
        drone = DroneAgent(index, env.base, knowledge, battery)
        drone.position = position
        team.append(drone)
    return team


def assign(team, radius=1):
    auction(team, radius, random.Random(0))
    return [drone.task and drone.task.target for drone in team]


def test_los_drones_se_comunican_a_traves_de_intermediarios():
    env = Environment(20, 1, base=(0, 0))
    team = team_on(env, (0, 0), (8, 0), (4, 0), (15, 0))
    groups = communication_groups(team, comm_range=4)
    assert [[d.index for d in g] for g in groups] == [[0, 1, 2], [3]]
    assert len(communication_groups(team, comm_range=None)) == 1


def test_compartir_iguala_los_mapas():
    env = Environment.from_text("B . V #")
    a, b, c = (team_on(env, (0, 0), seen=[cell])[0] for cell in [(0, 0), (2, 0), (3, 0)])
    share_knowledge([a, b, c])
    assert a.knowledge == b.knowledge == c.knowledge
    assert a.knowledge.victims == {(2, 0)}
    assert a.knowledge.obstacles == {(3, 0)}


def test_cada_victima_va_para_el_dron_mas_cercano_y_nunca_para_dos():
    env = Environment.from_text("V . . B . . . V")
    assert assign(team_on(env, (2, 0), (6, 0), (3, 0))) == [(0, 0), (7, 0), None]


def test_la_distancia_es_la_del_camino_real_y_no_en_linea_recta():
    env = Environment.from_text(
        """
        V # . .
        . # . .
        . # . .
        . . . B
        """
    )
    # El dron 0 está pegado a la víctima, pero al otro lado del muro.
    assert assign(team_on(env, (2, 0), (1, 3))) == [None, (0, 0)]


def test_una_victima_interrumpe_la_exploracion():
    env = Environment.from_text("B . . V .")
    (drone,) = team_on(env, (1, 0), seen=[(0, 0), (1, 0), (2, 0), (3, 0)])
    drone.task = Task(TaskKind.EXPLORE, (3, 0))
    assign([drone])
    assert drone.task == Task(TaskKind.RESCUE, (3, 0))


def test_dos_drones_que_se_encuentran_con_la_misma_tarea_no_la_duplican():
    env = Environment.from_text("B . . . . V")
    team = team_on(env, (1, 0), (3, 0))
    for drone in team:
        drone.task = Task(TaskKind.RESCUE, (5, 0))
    assert assign(team) == [None, (5, 0)]


def test_al_explorar_se_dispersan():
    env = Environment(9, 1, base=(4, 0))
    team = team_on(env, (4, 0), (4, 0), seen=[(3, 0), (4, 0), (5, 0)])
    assert sorted(assign(team)) == [(3, 0), (5, 0)]


def test_sin_bateria_suficiente_pasa_antes_por_la_base():
    env = Environment.from_text("V . . B . . . .")
    (drone,) = team_on(env, (5, 0), battery=6)
    drone.battery = 6
    assign([drone])
    assert drone.task == Task(TaskKind.RESCUE, (0, 0))
    assert drone.route[-1] == env.base, "5 pasos de ida y 3 de vuelta no caben en 6"
    assert drone.status == "recharge"


def test_ignora_objetivos_fuera_del_alcance_de_una_carga():
    env = Environment.from_text("B . . . V")
    assert assign(team_on(env, (0, 0), battery=7)) == [None]
    assert assign(team_on(env, (0, 0), battery=8)) == [(4, 0)]


def test_un_dron_libre_releva_al_que_va_desde_mas_lejos():
    env = Environment.from_text("B . . . . . . . .")
    # Solo queda una celda por explorar, en el extremo derecho.
    team = team_on(env, (0, 0), (6, 0), seen=[(x, 0) for x in range(8)])
    team[0].task = Task(TaskKind.EXPLORE, (7, 0))
    assert assign(team) == [None, (7, 0)]


def test_no_hay_relevo_si_no_ahorra_pasos():
    env = Environment.from_text("B . . . . . . . .")
    team = team_on(env, (5, 0), (5, 0), seen=[(x, 0) for x in range(8)])
    team[0].task = Task(TaskKind.EXPLORE, (7, 0))
    assert assign(team) == [(7, 0), None]
