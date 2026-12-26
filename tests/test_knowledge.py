from copy import deepcopy

from rescate.environment import Environment
from rescate.knowledge import Knowledge


def seen_from(env, position, rescued=frozenset()):
    knowledge = Knowledge(env.width, env.height)
    knowledge.observe(env.visible_cells(position, radius=1), env, set(rescued))
    return knowledge


def test_observar_clasifica_lo_que_se_ve():
    env = Environment.from_text("B V\n# .")
    knowledge = seen_from(env, (0, 0))
    assert knowledge.free == {(0, 0), (1, 0)}
    assert knowledge.obstacles == {(0, 1)}
    assert knowledge.pending_victims == {(1, 0)}
    assert knowledge.is_unknown((1, 1))
    assert not knowledge.is_unknown((2, 0)), "fuera del mapa no hay nada que explorar"


def test_una_victima_ya_atendida_se_reconoce_al_verla():
    env = Environment.from_text("B V")
    assert seen_from(env, (0, 0), rescued={(1, 0)}).pending_victims == set()


def test_fusionar_no_depende_del_orden_ni_de_repetirse():
    env = Environment.from_text("B . # V\n. V . .\n# . . #")
    a, b = seen_from(env, (0, 0)), seen_from(env, (2, 1), rescued={(1, 1)})
    ab, ba = deepcopy(a), deepcopy(b)
    ab.merge(b)
    ba.merge(a)
    assert ab == ba
    again = deepcopy(ab)
    again.merge(b)
    assert again == ab
    assert ab.pending_victims == set(), "que ya está rescatada prevalece sobre un aviso antiguo"


def test_la_frontera_separa_lo_conocido_de_lo_desconocido():
    env = Environment.from_text("B . . .")
    assert seen_from(env, (0, 0)).frontier() == {(1, 0)}
    assert seen_from(env, (2, 0)).frontier() == {(1, 0)}
