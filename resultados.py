"""Todo lo que el programa guarda en disco, dentro de ejecuciones/.

Cada ejecución tiene su propia carpeta con la fecha y la hora, así nunca se
pisa una ejecución anterior (especificación, sección 12).
"""

import json
from datetime import datetime

import config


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


def guardar_prompt(carpeta, prompt):
    """Guarda prompt.txt: el prompt con el que se sacaron esas notas."""
    ruta = carpeta / "prompt.txt"
    ruta.write_text(prompt + "\n", encoding="utf-8")
    return ruta
