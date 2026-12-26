import json
import re

import pytest

from rescate.benchmark import main as benchmark
from rescate.cli import main


def test_muestra_mapa_y_resultados(capsys):
    command = "--agents 4 --width 12 --height 12 --victims 5 --obstacles 15 --steps 80 --seed 42"
    main(command.split())
    output = capsys.readouterr().out
    assert output.startswith("Mapa inicial:\nB . . .")
    assert "Víctimas rescatadas: 5/5" in output


def test_lee_un_mapa_propio_y_avisa_de_las_victimas_inaccesibles(tmp_path, capsys):
    drawing = tmp_path / "mapa.txt"
    drawing.write_text("B . V # V\n. . . # #\n", encoding="utf-8")
    main(["--map", str(drawing)])
    assert "Víctimas rescatadas: 1/2 (1 inaccesibles)" in capsys.readouterr().out


@pytest.mark.parametrize(
    ("args", "message"),
    [
        ("--width 0", "al menos 1x1"),
        ("--width 3 --height 3 --victims 50", "No caben 50 víctimas"),
        ("--agents 0", "al menos un dron"),
        ("--map no-existe.txt", "no-existe.txt"),
        ("--replay no/existe/r.html", "No se pudo guardar la repetición"),
    ],
)
def test_los_errores_se_explican_sin_traza(args, message, capsys):
    with pytest.raises(SystemExit) as error:
        main(args.split())
    assert error.value.code == 2
    assert message in capsys.readouterr().err


def test_la_repeticion_cuenta_la_misma_mision_que_el_informe(tmp_path, capsys):
    page = tmp_path / "r.html"
    main(["--seed", "5", "--steps", "300", "--battery", "40", "--replay", str(page)])
    report = capsys.readouterr().out
    data = json.loads(re.search(r"const mission = (.*);\n", page.read_text(encoding="utf-8"))[1])

    frames = data["frames"]
    assert f"Pasos ejecutados: {len(frames) - 1}\n" in report
    assert f"rescatadas: {sum(len(f['rescued']) for f in frames)}/{len(data['victims'])}" in report
    assert all(d["at"] == data["base"] for d in frames[0]["drones"])
    seen = [cell for f in frames for cell in f["seen"]]
    assert len(seen) == len(set(seen)), "cada celda se descubre una sola vez"


def test_la_comparativa_imprime_una_tabla_por_escenario(capsys):
    benchmark(["--runs", "1"])
    output = capsys.readouterr().out
    assert output.count("### ") == 3
    assert "| 4 drones, subasta |" in output
