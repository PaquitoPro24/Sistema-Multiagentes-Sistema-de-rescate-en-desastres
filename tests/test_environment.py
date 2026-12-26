import pytest

from rescate.environment import Environment, line_between


def test_un_mapa_dibujado_se_lee_y_se_escribe_igual():
    drawing = ["B . # .", ". V . #", "# . . V"]
    env = Environment.from_text("\n".join(drawing))
    assert (env.width, env.height, env.base) == (4, 3, (0, 0))
    assert env.victims == {(1, 1), (3, 2)}
    assert env.obstacles == {(2, 0), (3, 1), (0, 2)}
    assert env.describe() == drawing


@pytest.mark.parametrize(
    ("drawing", "message"),
    [
        ("", "vacío"),
        ("B..\n..", "mismo ancho"),
        ("...", "exactamente una base"),
        ("B.B", "exactamente una base"),
        ("B.x", "Símbolo desconocido 'x' en la fila 1, columna 3"),
    ],
)
def test_un_mapa_mal_dibujado_explica_el_error(drawing, message):
    with pytest.raises(ValueError, match=message):
        Environment.from_text(drawing)


def test_el_mapa_aleatorio_tiene_lo_pedido_y_es_reproducible():
    env = Environment.generate_random(12, 9, num_victims=5, num_obstacles=20, seed=3)
    assert len(env.victims) == 5
    assert len(env.obstacles) == 20
    assert env == Environment.generate_random(12, 9, num_victims=5, num_obstacles=20, seed=3)
    assert env != Environment.generate_random(12, 9, num_victims=5, num_obstacles=20, seed=4)


def test_se_puede_llenar_el_mapa_pero_no_desbordarlo():
    Environment.generate_random(3, 3, num_victims=4, num_obstacles=4)
    with pytest.raises(ValueError, match="No caben"):
        Environment.generate_random(3, 3, num_victims=5, num_obstacles=4)


@pytest.mark.parametrize("args", [(0, 5, 0, 0), (5, -1, 0, 0), (5, 5, -1, 0), (5, 5, 0, -1)])
def test_rechaza_dimensiones_y_cantidades_invalidas(args):
    with pytest.raises(ValueError):
        Environment.generate_random(*args)


@pytest.mark.parametrize(
    "contents",
    [
        {"base": (9, 9)},
        {"victims": {(3, 0)}},
        {"obstacles": {(0, 0)}},
        {"victims": {(0, 0)}},
        {"victims": {(1, 1)}, "obstacles": {(1, 1)}},
    ],
)
def test_rechaza_mapas_contradictorios(contents):
    with pytest.raises(ValueError):
        Environment(**{"width": 3, "height": 3, "base": (0, 0), **contents})


def test_los_obstaculos_se_ven_pero_tapan_lo_que_hay_detras():
    env = Environment.from_text("B . # . .")
    assert env.visible_cells((0, 0), radius=4) == {(0, 0), (1, 0), (2, 0)}


def test_el_sensor_respeta_su_alcance_y_los_bordes():
    env = Environment(5, 5, base=(0, 0))
    assert env.visible_cells((0, 0), radius=1) == {(0, 0), (1, 0), (0, 1)}
    assert len(env.visible_cells((2, 2), radius=2)) == 13


def test_la_linea_entre_dos_puntos_excluye_los_extremos():
    assert line_between((0, 0), (3, 0)) == [(1, 0), (2, 0)]
    assert line_between((0, 0), (1, 1)) == []
    assert line_between((2, 2), (2, 2)) == []


def test_celdas_accesibles_con_y_sin_limite_de_bateria():
    env = Environment.from_text("B . . . # .")
    assert env.reachable_cells() == {(0, 0), (1, 0), (2, 0), (3, 0)}
    assert env.reachable_cells(battery=5) == {(0, 0), (1, 0), (2, 0)}
