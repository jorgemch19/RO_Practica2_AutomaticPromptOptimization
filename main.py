"""Punto de entrada del programa.

Uso:
    python main.py ping                     comprueba que la clave de API funciona
    python main.py responder E01            el recepcionista contesta el caso E01 (y el juez lo puntúa)
    python main.py evaluar validacion       nota del prompt v1 en validación
    python main.py evaluar entreno --prompt prompts/otro.txt
"""

import argparse
import json
import sys
from collections import Counter
from itertools import zip_longest
from pathlib import Path

import openai

import config
import evaluador
import llm
import recepcionista
import resultados


class CasoNoEncontradoError(LookupError):
    """El id pedido no está en ningún fichero de casos/."""


# --- Utilidades -----------------------------------------------------------

def buscar_caso(id_caso):
    """Busca un caso por su id (p. ej. "E01") en los tres ficheros de casos/."""
    id_caso = id_caso.upper()
    for conjunto in evaluador.CONJUNTOS:
        for caso in evaluador.cargar_conjunto(conjunto):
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

    mostrar_nota_con_juez(caso, salida)


def mostrar_nota_con_juez(caso, salida):
    """Llama al juez (si hace falta) e imprime su veredicto y la nota del caso."""
    ideal = caso["ideal"]
    codigo = evaluador.nota_codigo(salida, ideal)

    if salida["accion"] != ideal["accion"]:
        print("\nSin juez: la acción es incorrecta, el caso vale 0.")
        return
    if not evaluador.necesita_juez(salida, ideal):
        respuesta = evaluador.PUNTOS_RESPUESTA
        print("\nSin juez: en `ignorar` no se contesta, la respuesta vale 25 directos.")
    else:
        print(f"\nLlamando al juez ({config.MODELO_JUEZ}, "
              f"razonamiento {config.RAZONAMIENTO_JUEZ})...\n")
        veredicto = evaluador.llamar_juez(caso, salida)
        respuesta, tipo, detalle = evaluador.nota_respuesta(
            veredicto, len(ideal["debe_mencionar"]))

        print("VEREDICTO DEL JUEZ")
        print("------------------")
        for punto in veredicto["puntos"]:
            print(f"{'✅' if punto['cumplido'] else '❌'} {punto['punto']}")
        print(f"{'❌ Inventa algo' if veredicto['inventa'] else '✅ No inventa nada'}")
        if veredicto["explicacion"]:
            print(f"Explicación: {veredicto['explicacion']}")
        print(f"Respuesta: {tipo}" + (f" ({detalle})" if detalle else ""))

    nota = codigo["nota_accion"] + codigo["nota_datos"] + respuesta
    print(f"\nNota del caso: {nota:.1f} = acción {codigo['nota_accion']:g} "
          f"+ datos {codigo['nota_datos']:g} + respuesta {respuesta:.2f}")
    if codigo["tipo_fallo"] != "ok":
        print(f"Datos: {codigo['tipo_fallo']} ({codigo['detalle']})")


def comando_evaluar(args):
    ruta_prompt = Path(args.prompt) if args.prompt else recepcionista.PROMPT_V1
    prompt = recepcionista.cargar_prompt(ruta_prompt)

    print(f"Evaluando '{ruta_prompt.name}' en {args.conjunto} con "
          f"{config.MODELO_RECEPCIONISTA} (razonamiento "
          f"{config.RAZONAMIENTO_RECEPCIONISTA})...\n")
    evaluados = evaluador.evaluar_conjunto(prompt, args.conjunto)
    media = evaluador.nota_media(evaluados)

    # La carpeta se crea al final: si algo falla antes, no quedan carpetas vacías.
    carpeta = resultados.crear_carpeta_ejecucion()
    resultados.guardar_prompt(carpeta, prompt)
    resultados.guardar_resultados(carpeta, args.conjunto, evaluados, media)

    por_tipo = Counter(r["tipo_fallo"] for r in evaluados)
    print("\n" + " · ".join(f"{tipo}: {n}" for tipo, n in por_tipo.most_common()))
    print(f"Media ({args.conjunto}): {media:.1f}   "
          f"(respuesta: {evaluador.PUNTOS_RESPUESTA} provisionales hasta la fase 3)")
    print(f"Guardado en {carpeta.relative_to(config.RAIZ)}")


# --- Línea de comandos ----------------------------------------------------

def crear_parser():
    parser = argparse.ArgumentParser(
        description="Recepcionista de hotel que optimiza su propio prompt."
    )
    subcomandos = parser.add_subparsers(dest="comando", required=True)

    p_ping = subcomandos.add_parser("ping", help="comprueba la conexión con OpenAI")
    p_ping.set_defaults(funcion=comando_ping)

    p_responder = subcomandos.add_parser(
        "responder", help="el recepcionista contesta un caso (con el prompt v1) y el juez lo puntúa"
    )
    p_responder.add_argument("id", help="id del caso, p. ej. E01, V03, T02")
    p_responder.set_defaults(funcion=comando_responder)

    p_evaluar = subcomandos.add_parser(
        "evaluar", help="nota de un prompt sobre un conjunto de casos"
    )
    p_evaluar.add_argument("conjunto", choices=evaluador.CONJUNTOS,
                           help="conjunto de casos a evaluar")
    p_evaluar.add_argument("--prompt", metavar="FICHERO",
                           help="fichero con el system prompt (por defecto, el v1)")
    p_evaluar.set_defaults(funcion=comando_evaluar)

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
    except FileNotFoundError as error:
        print(f"❌ No existe el fichero: {error.filename}")
        sys.exit(1)
    except openai.AuthenticationError:
        print("❌ OpenAI rechaza la clave. Revisa OPENAI_API_KEY en el fichero .env")
        sys.exit(1)
    except openai.APIError as error:
        # Errores que afectarían a todos los casos (sin saldo, modelo inexistente...).
        print(f"❌ Error de OpenAI ({type(error).__name__}): {error}")
        sys.exit(1)


if __name__ == "__main__":
    main()
