"""Punto de entrada del programa.

Uso:
    python main.py ping                     comprueba que la clave de API funciona
    python main.py responder E01            el recepcionista contesta el caso E01 (y el juez lo puntúa)
    python main.py evaluar validacion       nota del prompt v1 en validación
    python main.py evaluar entreno --prompt prompts/otro.txt
    python main.py analizar ejecuciones/<carpeta>/resultados_entreno.json
    python main.py ronda                    una ronda de optimización (v1 → v2)
"""

import argparse
import json
import sys
from collections import Counter
from itertools import zip_longest
from pathlib import Path

import openai

import analizador
import config
import evaluador
import generador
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
    """Puntúa el caso con `nota_caso` (código + juez) e imprime el veredicto."""
    ideal = caso["ideal"]
    if evaluador.necesita_juez(salida, ideal):
        print(f"\nLlamando al juez ({config.MODELO_JUEZ}, "
              f"razonamiento {config.RAZONAMIENTO_JUEZ})...")
    elif salida["accion"] != ideal["accion"]:
        print("\nSin juez: la acción es incorrecta, el caso vale 0.")
    else:
        print("\nSin juez: en `ignorar` no se contesta, la respuesta vale 25 directos.")

    r = evaluador.nota_caso(caso, salida)

    veredicto = r["juez"]
    if veredicto:
        print("\nVEREDICTO DEL JUEZ")
        print("------------------")
        for punto in veredicto["puntos"]:
            print(f"{'✅' if punto['cumplido'] else '❌'} {punto['punto']}")
        print(f"{'❌ Inventa algo' if veredicto['inventa'] else '✅ No inventa nada'}")
        if veredicto["explicacion"]:
            print(f"Explicación: {veredicto['explicacion']}")

    print(f"\nNota del caso: {r['nota']:.1f} = acción {r['nota_accion']:g} "
          f"+ datos {r['nota_datos']:g} + respuesta {r['nota_respuesta']:g}")
    print(f"Tipo de fallo: {evaluador.ICONOS[r['tipo_fallo']]} {r['tipo_fallo']}"
          + (f" ({r['detalle']})" if r["detalle"] else ""))

def comando_evaluar(args):
    ruta_prompt = Path(args.prompt) if args.prompt else recepcionista.PROMPT_V1
    prompt = recepcionista.cargar_prompt(ruta_prompt)

    print(f"Evaluando '{ruta_prompt.name}' en {args.conjunto} con "
          f"{config.MODELO_RECEPCIONISTA} (razonamiento "
          f"{config.RAZONAMIENTO_RECEPCIONISTA}) y juez {config.MODELO_JUEZ} "
          f"(razonamiento {config.RAZONAMIENTO_JUEZ})...\n")
    evaluados = evaluador.evaluar_conjunto(prompt, args.conjunto)
    media = evaluador.nota_media(evaluados)

    # La carpeta se crea al final: si algo falla antes, no quedan carpetas vacías.
    carpeta = resultados.crear_carpeta_ejecucion()
    resultados.guardar_prompt(carpeta, prompt)
    resultados.guardar_resultados(carpeta, args.conjunto, evaluados, media)

    por_tipo = Counter(r["tipo_fallo"] for r in evaluados)
    print("\n" + " · ".join(f"{tipo}: {n}" for tipo, n in por_tipo.most_common()))
    print(f"Media ({args.conjunto}): {media:.1f}")
    print(f"Guardado en {carpeta.relative_to(config.RAIZ)}")


def comando_analizar(args):
    """Muestra el informe que recibiría el generador (sin llamar a la API)."""
    with open(args.fichero, encoding="utf-8") as fichero:
        guardado = json.load(fichero)
    analisis = analizador.analizar(guardado["casos"])
    print(analizador.analisis_a_texto(analisis))


def se_acepta(nota_nueva, nota_mejor):
    """¿El prompt nuevo mejora lo bastante al mejor? (≥ +2 puntos, sección 10)"""
    return nota_nueva >= nota_mejor + config.MEJORA_MINIMA


def titulo(texto):
    print(f"\n=== {texto} " + "=" * max(0, 60 - len(texto)))


def evaluar_y_guardar(prompt, conjunto, carpeta):
    """Evalúa un prompt en un conjunto, guarda los resultados y devuelve (resultados, media)."""
    evaluados = evaluador.evaluar_conjunto(prompt, conjunto)
    media = evaluador.nota_media(evaluados)
    resultados.guardar_resultados(carpeta, conjunto, evaluados, media)
    print(f"Media ({conjunto}): {media:.1f}")
    return evaluados, media


def comando_ronda(args):
    ruta_prompt = Path(args.prompt) if args.prompt else recepcionista.PROMPT_V1
    mejor = recepcionista.cargar_prompt(ruta_prompt)

    # La carpeta se crea al principio: la ronda es larga y así lo que ya se ha
    # hecho queda guardado aunque algo falle después.
    carpeta = resultados.crear_carpeta_ejecucion()
    print(f"Guardando en {carpeta.relative_to(config.RAIZ)}")

    # Ronda 0: nota de referencia del prompt de partida.
    titulo(f"Ronda 0 · '{ruta_prompt.name}' en validación")
    ronda_0 = resultados.crear_carpeta_ronda(carpeta, 0)
    resultados.guardar_prompt(ronda_0, mejor)
    _, nota_mejor = evaluar_y_guardar(mejor, "validacion", ronda_0)

    # Ronda 1: entreno → análisis → prompt nuevo → validación.
    ronda_1 = resultados.crear_carpeta_ronda(carpeta, 1)
    titulo("Ronda 1 · 1/3 · prompt de partida en entrenamiento")
    entreno, nota_entreno = evaluar_y_guardar(mejor, "entreno", ronda_1)
    analisis = analizador.analizar(entreno)
    resultados.guardar_analisis(ronda_1, analisis)
    print()
    print(analizador.analisis_a_texto(analisis, con_ejemplos=False))

    titulo(f"Ronda 1 · 2/3 · generador ({config.MODELO_GENERADOR}, "
           f"razonamiento {config.RAZONAMIENTO_GENERADOR})")
    print("Escribiendo el prompt nuevo (puede tardar un minuto)...")
    demasiado_largo = False
    try:
        nuevo = generador.generar(mejor, analisis)
    except generador.PromptLargoError as error:
        # Se guarda igualmente para poder leerlo, pero no se evalúa.
        nuevo, demasiado_largo = error.prompt, True
    avisos = generador.revisar_prompt(nuevo)
    resultados.guardar_prompt(ronda_1, nuevo)
    print(f"\nPROMPT NUEVO ({generador.contar_palabras(nuevo)} palabras)")
    print("-" * 70)
    print(nuevo)
    print("-" * 70)
    for aviso in avisos:
        print(f"⚠️  {aviso}")

    if demasiado_largo:
        print(f"\n❌ Ninguna versión baja de {config.MAX_PALABRAS_PROMPT} palabras: "
              f"se descarta sin evaluarlo en validación.")
        nota_nuevo, diferencia, aceptado = None, None, False
    else:
        titulo("Ronda 1 · 3/3 · prompt nuevo en validación")
        _, nota_nuevo = evaluar_y_guardar(nuevo, "validacion", ronda_1)
        aceptado = se_acepta(nota_nuevo, nota_mejor)
        diferencia = round(nota_nuevo - nota_mejor, 2)

    resultados.guardar_decision(ronda_1, {
        "nota_entreno": nota_entreno,          # del prompt de partida
        "nota_validacion_mejor": nota_mejor,   # del prompt de partida
        "nota_validacion": nota_nuevo,         # del prompt nuevo (None si no se evaluó)
        "diferencia": diferencia,
        "aceptado": aceptado,
        "demasiado_largo": demasiado_largo,
        "avisos": avisos,
    })

    titulo("Resultado")
    print(f"Ronda 0 ({ruta_prompt.stem})  validación: {nota_mejor:.1f}")
    hueco = " " * (len(ruta_prompt.stem) + 2)
    if demasiado_largo:
        print(f"Ronda 1{hueco}  validación:   —   ❌ descartado "
              f"(más de {config.MAX_PALABRAS_PROMPT} palabras)")
    else:
        veredicto = "✅ aceptado" if aceptado else "❌ descartado"
        print(f"Ronda 1{hueco}  validación: {nota_nuevo:.1f}  "
              f"{veredicto} ({diferencia:+.1f}; hace falta {config.MEJORA_MINIMA:+g})")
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

    p_analizar = subcomandos.add_parser(
        "analizar", help="informe de fallos de un resultados_entreno.json guardado (sin API)"
    )
    p_analizar.add_argument("fichero", help="ruta a un resultados_entreno.json")
    p_analizar.set_defaults(funcion=comando_analizar)

    p_ronda = subcomandos.add_parser(
        "ronda", help="una ronda de optimización: genera un prompt nuevo y decide si se acepta"
    )
    p_ronda.add_argument("--prompt", metavar="FICHERO",
                         help="prompt de partida (por defecto, el v1)")
    p_ronda.set_defaults(funcion=comando_ronda)

    return parser


def main():
    # La consola de Windows no usa UTF-8 por defecto: sin esto, tildes y
    # emojis pueden salir mal o dar error al imprimir.
    sys.stdout.reconfigure(encoding="utf-8")

    args = crear_parser().parse_args()
    try:
        args.funcion(args)
    except (llm.FaltaClaveError, CasoNoEncontradoError,
            analizador.FugaDeDatosError, generador.GeneradorError) as error:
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
