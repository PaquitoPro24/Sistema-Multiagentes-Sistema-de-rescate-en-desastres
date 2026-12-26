import pytest

from rescate.environment import Environment, distances_from, manhattan
from rescate.planning import a_star


@pytest.mark.parametrize("seed", range(10))
def test_a_estrella_encuentra_siempre_la_ruta_mas_corta(seed):
    env = Environment.generate_random(10, 10, num_victims=0, num_obstacles=30, seed=seed)
    free = set(env.cells()) - env.obstacles
    shortest = distances_from(env.base, free)
    for goal in free:
        path = a_star(env.base, goal, free)
        if goal == env.base or goal not in shortest:
            assert path == []
            continue
        assert len(path) == shortest[goal]
        assert path[-1] == goal
        assert set(path) <= free
        assert all(manhattan(a, b) == 1 for a, b in zip([env.base, *path], path, strict=False))
