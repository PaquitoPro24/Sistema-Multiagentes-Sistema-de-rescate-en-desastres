# Sistema multiagente para rescate en desastres

Simulación educativa de un equipo de drones que explora una zona desconocida, localiza víctimas entre los escombros y las atiende. No hay un controlador central: cada dron construye su propio mapa, lo comparte con quien tenga al alcance de la radio y negocia con sus compañeros quién hace qué.

![Repetición de una misión: cuatro drones exploran un edificio derrumbado](docs/repeticion.png)

## Uso rápido

Requiere Python 3.10 o posterior y nada más.

```bash
python -m rescate --agents 4 --width 12 --height 12 --victims 5 --obstacles 15 --steps 80 --seed 42
```

```
Mapa inicial:
B . . . . . . . . # . V
. . . . . V # . . . . .
. . . . . . . . . . . .
... (líneas omitidas) ...

Resultados de la simulación:
Fin de la misión: todas las víctimas rescatadas
Pasos ejecutados: 25
Víctimas rescatadas: 5/5
Víctimas detectadas: 5/5
Cobertura del área accesible: 100.00%
Distancia total recorrida: 78 celdas
Tiempo medio hasta el rescate: 12.8 pasos
```

### Ver la misión

Con `--replay` se guarda una página HTML que se abre en cualquier navegador y permite recorrer la misión paso a paso. La de la imagen se genera así:

```bash
python -m rescate --map mapas/edificio.txt --agents 4 --battery 100 --comm-range 10 --steps 500 --seed 1 --replay mision.html
```

Lo azul es lo que el equipo aún no ha visto. La casilla «Mostrar lo que aún no han descubierto» enseña el mapa real, para comparar lo que hay con lo que los drones saben.

### Opciones

| Opción | Qué hace | Por defecto |
|---|---|---|
| `--width`, `--height` | Tamaño del mapa aleatorio | 10 × 10 |
| `--victims`, `--obstacles` | Víctimas y obstáculos aleatorios | 4 y 10 |
| `--map ARCHIVO` | Usa un mapa propio en lugar de uno aleatorio | |
| `--agents` | Número de drones | 3 |
| `--sensor` | Alcance del sensor, en celdas | 2 |
| `--comm-range` | Alcance de la radio, en celdas | ilimitado |
| `--battery` | Movimientos por carga; se recarga en la base | ilimitada |
| `--strategy` | `auction` (se reparten las tareas) o `independent` (cada uno por su cuenta) | `auction` |
| `--steps` | Límite de pasos | 50 |
| `--seed` | Semilla para repetir la misma simulación | aleatoria |
| `--replay ARCHIVO` | Guarda la repetición en HTML | |

Los mapas propios son archivos de texto con `B` (base), `V` (víctima), `#` (obstáculo) y `.` (libre). Los espacios se ignoran. Hay un ejemplo en [`mapas/edificio.txt`](mapas/edificio.txt).

## Cómo funciona

En cada paso, todos los drones hacen lo mismo:

1. **Comunicarse.** Los que están al alcance de la radio, directamente o a través de otros, fusionan sus mapas. Lo que un dron sabe solo puede crecer, así que fusionar es unir conjuntos: no importa el orden ni si un mensaje se repite.
2. **Decidir.** Cada grupo en contacto reparte las tareas con una **subasta secuencial**. Los drones pujan con los pasos que les costaría llegar y gana la mejor puja. Primero van las víctimas detectadas y después la exploración.
3. **Moverse.** Avanzan una celda por la ruta más corta que conocen, calculada con **A\*** y heurística Manhattan.
4. **Observar.** El sensor ve las celdas cercanas. Los escombros se ven, pero tapan lo que hay detrás.

Tres detalles que hacen que funcione:

- **Exploración por fronteras.** Los drones van a celdas conocidas que tocan terreno desconocido. Entre ellas eligen las que están cerca y revelan más, sin contar lo que ya va a descubrir un compañero. Eso los dispersa.
- **Compromiso con relevo.** Un dron no abandona su tarea salvo que aparezca una víctima o lo releve un compañero libre que esté más cerca. Así no oscila entre dos objetivos.
- **Reserva de batería.** Un dron solo acepta una tarea si puede llegar y volver a la base. Si no le alcanza, recarga antes. Nunca se queda tirado.

Con esas reglas, si no se agota el límite de pasos, el equipo rescata a todas las víctimas a las que se puede llegar. Las pruebas lo comprueban sobre decenas de mapas aleatorios con distintas configuraciones.

### Simplificaciones

- Los drones vuelan a distinta altura, así que varios pueden compartir celda.
- Rescatar a una víctima consiste en llegar hasta ella; no hay que trasladarla.
- La recarga en la base es inmediata y quedarse quieto no gasta batería.
- El terreno no cambia durante la misión.

## ¿Sirve de algo coordinarse?

Sí, y más cuanto mayor es el equipo. Medias sobre 100 mapas aleatorios de 24×24 con 10 víctimas y 80 obstáculos. En todos los casos se rescató a todas las víctimas accesibles.

| Drones | Pasos con subasta | Pasos sin coordinarse | Ahorro |
|---|---|---|---|
| 1 | 209,6 | | |
| 2 | 111,3 | 136,9 | 19 % |
| 4 | 63,5 | 99,3 | 36 % |
| 8 | 45,5 | 84,3 | 46 % |

La versión sin coordinar también comparte el mapa: la diferencia se debe solo al reparto de tareas.

La radio puede ser bastante corta sin que se note. Con 4 drones:

| Alcance de la radio | Pasos |
|---|---|
| Ilimitado | 63,5 |
| 12 celdas | 64,6 |
| 6 celdas | 66,7 |
| 3 celdas | 81,7 |
| Sin radio (solo al coincidir en una celda) | 108,5 |

Para repetir las medidas, que tardan alrededor de un minuto:

```bash
python -m rescate.benchmark --runs 100
```

## Estructura del código

| Archivo | Contenido |
|---|---|
| `rescate/environment.py` | El mapa real, la línea de visión y la geometría de la cuadrícula |
| `rescate/knowledge.py` | El mapa parcial de cada dron |
| `rescate/planning.py` | A\* |
| `rescate/agents.py` | El dron: percepción, costes de viaje, batería y movimiento |
| `rescate/coordination.py` | Comunicación y subasta de tareas |
| `rescate/simulation.py` | Bucle de simulación y métricas |
| `rescate/replay.py`, `replay.html` | Grabación y visor de misiones |
| `rescate/benchmark.py` | Comparativa de configuraciones |
| `rescate/cli.py` | Línea de comandos |

Un dron no tiene ninguna referencia al mapa real: solo recibe lo que ve su sensor. Es lo que garantiza que la simulación no haga trampa.

## Desarrollo

```bash
python -m venv .venv
source .venv/bin/activate    # En Windows: .venv\Scripts\activate
pip install -e ".[dev]"

pytest
ruff check . && ruff format --check .
mypy
```

Con el paquete instalado también está disponible el comando `rescate`.

## Ideas para seguir

- Derrumbes durante la misión, que obliguen a replanificar.
- Víctimas con distinta urgencia, para que la subasta tenga que priorizar.
- Equipos mixtos: drones rápidos que exploran y robots terrestres que trasladan.
