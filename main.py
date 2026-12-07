"""Punto de entrada del programa.

Uso:
    python main.py ping             comprueba que la clave de API funciona
    python main.py responder E01    el recepcionista contesta el caso E01
"""

import argparse
import json
import sys
from itertools import zip_longest

import openai

import config
import llm
import recepcionista

CONJUNTOS = ["entreno", "validacion", "test"]


class CasoNoEncontradoError(LookupError):
    """El id pedido no está en ningún fichero de casos/."""


# --- Utilidades -----------------------------------------------------------

def buscar_caso(id_caso):
    """Busca un caso por su id (p. ej. "E01") en los tres ficheros de casos/."""
    id_caso = id_caso.upper()
    for conjunto in CONJUNTOS:
        ruta = config.CARPETA_CASOS / f"{conjunto}.json"
        with open(ruta, encoding="utf-8") as fichero:
            for caso in json.load(fichero):
                if caso["id"] == id_caso:
                    return caso
    raise CasoNoEncontradoError(f"No hay ningún caso con id '{id_caso}' en casos/")


def a_lineas(objeto):
    """Convierte un dict en líneas de JSON bonito (con tildes legibles)."""
    return json.dumps(objeto, indent=2, ensure_ascii=False).splitlines()


def imprimir_en_columnas(titulo_izq, izq, titulo_der, der):
    """Imprime dos dicts uno al lado del otro."""
    lineas_izq, lineas_der = a_lineas(izq), a_lineas(der)
    ancho = max(len(titulo_izq), *(len(linea) for linea in lineas_izq)) + 4
    print(f"{titulo_izq:<{ancho}}{titulo_der}")
    print(f"{'-' * len(titulo_izq):<{ancho}}{'-' * len(titulo_der)}")
    for linea_izq, linea_der in zip_longest(lineas_izq, lineas_der, fillvalue=""):
        print(f"{linea_izq:<{ancho}}{linea_der}")


# --- Comandos -------------------------------------------------------------

def comando_ping(args):
    print(f"Llamando a {config.MODELO_RECEPCIONISTA} "
          f"(razonamiento: {config.RAZONAMIENTO_RECEPCIONISTA})...")
    texto = llm.llamar(
        modelo=config.MODELO_RECEPCIONISTA,
        razonamiento=config.RAZONAMIENTO_RECEPCIONISTA,
        system="Responde con una sola palabra.",
        user="Di 'pong'.",
    )
    print(f"Respuesta del modelo: {texto}")
    print("✅ La clave funciona y la API responde.")


def comando_responder(args):
    caso = buscar_caso(args.id)
    correo = caso["correo"]
    ideal = caso["ideal"]

    print(f"=== Caso {caso['id']} ({caso['conjunto']}) " + "=" * 40)
    print(f"De: {correo['de']}")
    print(f"Asunto: {correo['asunto']}")
    print(correo["cuerpo"])
    print()

    print(f"Llamando al recepcionista ({config.MODELO_RECEPCIONISTA}, "
          f"razonamiento {config.RAZONAMIENTO_RECEPCIONISTA})...\n")
    salida = recepcionista.responder(recepcionista.cargar_prompt(), caso)

    imprimir_en_columnas(
        "JSON DEL MODELO", {"accion": salida["accion"], "datos": salida["datos"]},
        "JSON IDEAL", {"accion": ideal["accion"], "datos": ideal["datos"]},
    )

    print("\nRESPUESTA DEL MODELO AL CLIENTE")
    print("-------------------------------")
    print(salida["respuesta"])

    print("\nLA RESPUESTA IDEAL DEBE MENCIONAR")
    print("---------------------------------")
    for punto in ideal["debe_mencionar"] or ["(nada: no se contesta)"]:
        print(f"- {punto}")

    acierto = "✅" if salida["accion"] == ideal["accion"] else "❌"
    print(f"\nAcción: modelo={salida['accion']} · ideal={ideal['accion']} {acierto}")


# --- Línea de comandos ----------------------------------------------------

def crear_parser():
    parser = argparse.ArgumentParser(
        description="Recepcionista de hotel que optimiza su propio prompt."
    )
    subcomandos = parser.add_subparsers(dest="comando", required=True)

    p_ping = subcomandos.add_parser("ping", help="comprueba la conexión con OpenAI")
    p_ping.set_defaults(funcion=comando_ping)

    p_responder = subcomandos.add_parser(
        "responder", help="el recepcionista contesta un caso (con el prompt v1)"
    )
    p_responder.add_argument("id", help="id del caso, p. ej. E01, V03, T02")
    p_responder.set_defaults(funcion=comando_responder)

    return parser


def main():
    # La consola de Windows no usa UTF-8 por defecto: sin esto, tildes y
    # emojis pueden salir mal o dar error al imprimir.
    sys.stdout.reconfigure(encoding="utf-8")

    args = crear_parser().parse_args()
    try:
        args.funcion(args)
    except (llm.FaltaClaveError, CasoNoEncontradoError) as error:
        print(f"❌ {error}")
        sys.exit(1)
    except openai.AuthenticationError:
        print("❌ OpenAI rechaza la clave. Revisa OPENAI_API_KEY en el fichero .env")
        sys.exit(1)


if __name__ == "__main__":
    main()
