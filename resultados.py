"""Todo lo que el programa guarda en disco, dentro de ejecuciones/.

Cada ejecución tiene su propia carpeta con la fecha y la hora, así nunca se
pisa una ejecución anterior (especificación, sección 12).
"""

import csv
import json
from datetime import datetime

import config

# Columnas de historial.csv. Las 4 primeras son las de la especificación
# (sección 12); nota_mejor y entreno_reutilizado ayudan a leerlo y a la gráfica 1.
COLUMNAS_HISTORIAL = ["ronda", "nota_entreno", "nota_validacion", "aceptado",
                      "nota_mejor", "entreno_reutilizado"]


def crear_carpeta_ejecucion():
    """Crea ejecuciones/AAAA-MM-DD_HH-MM/ y la devuelve (como Path).

    Si ya existe (dos ejecuciones en el mismo minuto), añade los segundos
    para no sobrescribir la anterior.
    """
    ahora = datetime.now()
    carpeta = config.CARPETA_EJECUCIONES / ahora.strftime("%Y-%m-%d_%H-%M")
    if carpeta.exists():
        carpeta = config.CARPETA_EJECUCIONES / ahora.strftime("%Y-%m-%d_%H-%M-%S")
    # parents=True: crea también ejecuciones/ si aún no existe.
    carpeta.mkdir(parents=True, exist_ok=True)
    return carpeta


def crear_carpeta_ronda(carpeta, numero):
    """Crea <carpeta>/ronda_<numero>/ y la devuelve (especificación, sección 12)."""
    ronda = carpeta / f"ronda_{numero}"
    ronda.mkdir(exist_ok=True)
    return ronda


def guardar_json(ruta, datos):
    """Escribe un JSON legible: con sangría y con las tildes tal cual."""
    with open(ruta, "w", encoding="utf-8") as fichero:
        json.dump(datos, fichero, indent=2, ensure_ascii=False)


def guardar_resultados(carpeta, conjunto, resultados, nota_media):
    """Guarda resultados_<conjunto>.json con la nota media y un bloque por caso."""
    ruta = carpeta / f"resultados_{conjunto}.json"
    guardar_json(ruta, {"conjunto": conjunto, "nota_media": nota_media,
                        "casos": resultados})
    return ruta


def guardar_analisis(carpeta, analisis):
    """Guarda analisis.json: el informe de fallos que recibió el generador."""
    ruta = carpeta / "analisis.json"
    guardar_json(ruta, analisis)
    return ruta


def guardar_decision(carpeta, decision):
    """Guarda decision.json: notas, si se acepta el prompt y los avisos."""
    ruta = carpeta / "decision.json"
    guardar_json(ruta, decision)
    return ruta


def guardar_prompt(carpeta, prompt, nombre="prompt.txt"):
    """Guarda prompt.txt: el prompt con el que se sacaron esas notas."""
    ruta = carpeta / nombre
    ruta.write_text(prompt + "\n", encoding="utf-8")
    return ruta


def guardar_prompt_final(carpeta, prompt):
    """Guarda prompt_final.txt: el mejor prompt del bucle."""
    return guardar_prompt(carpeta, prompt, "prompt_final.txt")


def guardar_resumen(carpeta, resumen):
    """Guarda resumen.json: motivo de parada, mejor ronda y nota de test."""
    ruta = carpeta / "resumen.json"
    guardar_json(ruta, resumen)
    return ruta


def guardar_fila_historial(carpeta, fila):
    """Añade una fila a historial.csv (y la cabecera, si el fichero es nuevo).

    Se escribe fila a fila, al terminar cada ronda: si el bucle se corta a
    la mitad, lo que ya se ha hecho queda en disco. Un None se escribe como
    celda vacía (p. ej. la nota de validación de un prompt que no se evaluó).
    """
    ruta = carpeta / "historial.csv"
    nuevo = not ruta.exists()
    # newline="": el módulo csv pone él mismo los saltos de línea; sin esto,
    # en Windows saldría una línea en blanco entre fila y fila.
    with open(ruta, "a", encoding="utf-8", newline="") as fichero:
        escritor = csv.DictWriter(fichero, fieldnames=COLUMNAS_HISTORIAL)
        if nuevo:
            escritor.writeheader()
        escritor.writerow({columna: fila.get(columna) for columna in COLUMNAS_HISTORIAL})
    return ruta
