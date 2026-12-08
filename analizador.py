"""Analizador: resume los fallos de un prompt en entrenamiento (especificación, sección 8).

Recibe los resultados de `evaluador.evaluar_conjunto(prompt, "entreno")` y
prepara el informe que leerá el generador:
  1. nota media del prompt,
  2. fallos agrupados por tipo, de más a menos frecuentes,
  3. puntos fuertes: acciones en las que no falla ningún caso,
  4. hasta 3 ejemplos por grupo (correo, JSON del modelo, JSON ideal y juez).

Todo es cálculo puro: aquí no se llama a la API. Ejecutar este fichero
(`python analizador.py`) lanza una autocomprobación con resultados inventados.

⚠️ El generador nunca debe ver casos de validación ni de test: si llega uno,
`analizar` lanza `FugaDeDatosError`.
"""

import json

import esquemas
import evaluador

CONJUNTO = "entreno"   # el único conjunto que se puede analizar
MAX_EJEMPLOS = 3       # ejemplos por grupo de fallos


class FugaDeDatosError(ValueError):
    """Se ha intentado analizar un caso que no es de entrenamiento."""


# --- Agrupar los fallos ---------------------------------------------------

def _clave_grupo(resultado):
    """Qué fallos se consideran "el mismo": devuelve (tipo_fallo, detalle).

    - accion_incorrecta: por el cambio de acción ("pedir_datos→reservar").
    - datos_incorrectos: por la acción y los campos ("reservar: habitacion").
    - dato_inventado / respuesta_incompleta: solo por el tipo (su detalle,
      p. ej. "2/3 puntos", cambia en cada caso y no sirve para agrupar).
    """
    tipo = resultado["tipo_fallo"]
    if tipo == "accion_incorrecta":
        return tipo, resultado["detalle"]
    if tipo == "datos_incorrectos":
        return tipo, f"{resultado['accion_ideal']}: {resultado['detalle']}"
    return tipo, ""


def describir_grupo(tipo, detalle, n):
    """Frase legible de un grupo de fallos, p. ej.
    "5 casos: debía `pedir_datos` y hizo `reservar`"."""
    casos = f"{n} caso" + ("" if n == 1 else "s")
    if tipo == "accion_incorrecta":
        ideal, modelo = detalle.split("→")
        return f"{casos}: debía `{ideal}` y hizo `{modelo}`"
    if tipo == "datos_incorrectos":
        accion, campos = detalle.split(": ", 1)
        return f"{casos}: acción `{accion}` correcta, pero con datos mal ({campos})"
    if tipo == "dato_inventado":
        return (f"{casos}: la respuesta al cliente afirma algo que no está en los "
                f"datos del hotel o los contradice")
    if tipo == "respuesta_incompleta":
        return f"{casos}: la respuesta al cliente no dice todo lo que debería"
    return f"{casos}: {tipo} {detalle}".strip()


def _ejemplo(resultado, caso):
    """Un ejemplo para el generador: correo, salida del modelo, ideal y juez."""
    veredicto = resultado.get("juez")
    return {
        "id": caso["id"],
        "correo": caso["correo"],
        "salida_modelo": resultado["salida"],
        "ideal": caso["ideal"],
        "explicacion_juez": veredicto["explicacion"] if veredicto else "",
        "puntos_no_cumplidos": ([p["punto"] for p in veredicto["puntos"] if not p["cumplido"]]
                                if veredicto else []),
    }


# --- Análisis -------------------------------------------------------------

def analizar(resultados, casos=None):
    """Resume los resultados de un prompt en entrenamiento.

    - resultados: lo que devuelve `evaluador.evaluar_conjunto(prompt, "entreno")`
      (o el campo "casos" de un resultados_entreno.json guardado)
    - casos: los casos de entrenamiento; por defecto se leen de casos/entreno.json.
      Hacen falta porque los resultados solo guardan el id, no el correo.

    Devuelve un dict (se puede guardar tal cual como JSON) con nota_media,
    total_casos, por_accion, puntos_fuertes, fallos (grupos ordenados, cada
    uno con sus ejemplos) y errores (ids que no se pudieron evaluar).
    """
    if casos is None:
        casos = evaluador.cargar_conjunto(CONJUNTO)
    casos_por_id = {caso["id"]: caso for caso in casos}

    # Salvaguarda: ni un solo caso de validación o test puede llegar al generador.
    ajenos = [r["id"] for r in resultados if r["id"] not in casos_por_id]
    if ajenos:
        raise FugaDeDatosError(
            f"Casos que no son de {CONJUNTO}: {', '.join(ajenos)}. "
            f"El generador solo puede ver casos de {CONJUNTO}."
        )

    # Los errores de la API no son culpa del prompt: se cuentan aparte.
    errores = [r["id"] for r in resultados if r["tipo_fallo"] == "error"]
    evaluados = [r for r in resultados if r["tipo_fallo"] != "error"]

    # Aciertos por acción ideal, en el orden de esquemas.ACCIONES.
    por_accion = {}
    for accion in esquemas.ACCIONES:
        de_esta = [r for r in evaluados if r["accion_ideal"] == accion]
        if de_esta:
            por_accion[accion] = {
                "casos": len(de_esta),
                "ok": sum(r["tipo_fallo"] == "ok" for r in de_esta),
                "nota_media": evaluador.nota_media(de_esta),
            }
    puntos_fuertes = [accion for accion, d in por_accion.items() if d["ok"] == d["casos"]]

    # Agrupar los fallos. Un dict conserva el orden en que se insertan las claves.
    grupos = {}
    for r in evaluados:
        if r["tipo_fallo"] != "ok":
            grupos.setdefault(_clave_grupo(r), []).append(r)

    # De más a menos frecuente; si empatan, primero el más grave.
    ordenados = sorted(
        grupos.items(),
        key=lambda item: (-len(item[1]), evaluador.GRAVEDAD.index(item[0][0])),
    )
    fallos = []
    for (tipo, detalle), del_grupo in ordenados:
        fallos.append({
            "tipo_fallo": tipo,
            "detalle": detalle,
            "n": len(del_grupo),
            "descripcion": describir_grupo(tipo, detalle, len(del_grupo)),
            "ids": [r["id"] for r in del_grupo],
            "ejemplos": [_ejemplo(r, casos_por_id[r["id"]])
                         for r in del_grupo[:MAX_EJEMPLOS]],
        })

    return {
        "conjunto": CONJUNTO,
        "total_casos": len(resultados),
        "nota_media": evaluador.nota_media(resultados),
        "por_accion": por_accion,
        "puntos_fuertes": puntos_fuertes,
        "fallos": fallos,
        "errores": errores,
    }


# --- Informe en texto (el mensaje que leerá el generador) -----------------

def _json(objeto):
    return json.dumps(objeto, indent=2, ensure_ascii=False)


def _texto_ejemplo(numero, ejemplo):
    correo = ejemplo["correo"]
    salida = ejemplo["salida_modelo"]
    ideal = ejemplo["ideal"]
    lineas = [
        f"Ejemplo {numero} ({ejemplo['id']})",
        "CORREO",
        f"De: {correo['de']}",
        f"Asunto: {correo['asunto']}",
        correo["cuerpo"],
        "",
        "SALIDA DEL MODELO",
        _json(salida),
        "",
        "SALIDA IDEAL",
        _json({"accion": ideal["accion"], "datos": ideal["datos"]}),
    ]
    if ideal["debe_mencionar"]:
        lineas += ["La respuesta al cliente debía transmitir:"]
        lineas += [f"- {punto}" for punto in ideal["debe_mencionar"]]
    if ejemplo["puntos_no_cumplidos"]:
        lineas += ["Según el juez, NO transmite:"]
        lineas += [f"- {punto}" for punto in ejemplo["puntos_no_cumplidos"]]
    if ejemplo["explicacion_juez"]:
        lineas += [f"Explicación del juez: {ejemplo['explicacion_juez']}"]
    return "\n".join(lineas)


def analisis_a_texto(analisis, con_ejemplos=True):
    """Convierte el análisis en un informe de texto plano para el generador.

    Con con_ejemplos=False, solo el resumen (para mostrarlo en consola).
    """
    lineas = [
        f"INFORME DE FALLOS EN {analisis['conjunto'].upper()} "
        f"({analisis['total_casos']} casos)",
        f"Nota media: {analisis['nota_media']:.1f} / 100",
        "",
        "ACIERTOS POR ACCIÓN CORRECTA (casos sin ningún fallo / total)",
    ]
    for accion, d in analisis["por_accion"].items():
        lineas.append(f"- {accion}: {d['ok']} de {d['casos']} "
                      f"(nota media {d['nota_media']:.1f})")
    fuertes = ", ".join(f"`{a}`" for a in analisis["puntos_fuertes"]) or "ninguno"
    lineas += ["", f"PUNTOS FUERTES (acciones sin ningún fallo, hay que conservarlas): {fuertes}"]

    lineas += ["", "FALLOS, DE MÁS A MENOS FRECUENTES"]
    if not analisis["fallos"]:
        lineas.append("Ninguno.")
    for i, grupo in enumerate(analisis["fallos"], start=1):
        lineas.append(f"{i}. {grupo['descripcion']} ({', '.join(grupo['ids'])})")

    if analisis["errores"]:
        lineas += ["", f"No se pudieron evaluar por un error de la API (no se analizan): "
                       f"{', '.join(analisis['errores'])}"]

    if not con_ejemplos:
        return "\n".join(lineas)

    for i, grupo in enumerate(analisis["fallos"], start=1):
        lineas += ["", "=" * 70, f"FALLO {i}: {grupo['descripcion']}", "=" * 70]
        for numero, ejemplo in enumerate(grupo["ejemplos"], start=1):
            lineas += ["", _texto_ejemplo(numero, ejemplo)]

    return "\n".join(lineas)


# --- Autocomprobación (python analizador.py) ------------------------------

def _autocomprobacion():
    import sys

    sys.stdout.reconfigure(encoding="utf-8")
    fallos_test = 0

    def comprobar(descripcion, obtenido, esperado):
        nonlocal fallos_test
        bien = obtenido == esperado
        fallos_test += not bien
        print(f"{'✅' if bien else '❌'} {descripcion}: {obtenido!r}"
              + ("" if bien else f" (esperado {esperado!r})"))

    casos = evaluador.cargar_conjunto(CONJUNTO)

    def de_accion(accion):
        return [c for c in casos if c["ideal"]["accion"] == accion]

    def resultado(caso, tipo="ok", detalle="", nota=100, juez=None, accion=None):
        """Un resultado inventado, con la misma forma que los de evaluar_conjunto."""
        salida = None if tipo == "error" else evaluador._salida_perfecta(caso["ideal"])
        if salida and accion:
            salida["accion"] = accion
        return {"id": caso["id"], "accion_ideal": caso["ideal"]["accion"],
                "salida": salida, "nota_accion": 0, "nota_datos": 0,
                "nota_respuesta": 0, "nota": nota, "tipo_fallo": tipo,
                "detalle": detalle, "juez": juez}

    def veredicto(caso, fallan=0, inventa=False, explicacion=""):
        puntos = [{"punto": p, "cumplido": i >= fallan}
                  for i, p in enumerate(caso["ideal"]["debe_mencionar"])]
        return {"puntos": puntos, "inventa": inventa, "explicacion": explicacion}

    # Reparto de entreno: 6 reservar, 4 pedir_datos, 5 rechazar, 5 pasar_a_humano, 2 ignorar.
    reservar, pedir = de_accion("reservar"), de_accion("pedir_datos")
    rechazar = de_accion("rechazar")
    resultados = (
        # 4 pedir_datos → reservar (el grupo más grande)
        [resultado(c, "accion_incorrecta", "pedir_datos→reservar", 0, accion="reservar")
         for c in pedir]
        # reservar: 2 con la habitación mal, 1 error de la API y 3 bien
        + [resultado(c, "datos_incorrectos", "habitacion", 94.17) for c in reservar[:2]]
        + [resultado(reservar[2], "error", "recepcionista: APITimeoutError", 0)]
        + [resultado(c) for c in reservar[3:]]
        # rechazar: 1 inventa, 2 respuesta incompleta y 2 bien
        + [resultado(rechazar[0], "dato_inventado", "inventa", 75,
                     veredicto(rechazar[0], inventa=True, explicacion="ofrece desayuno"))]
        + [resultado(c, "respuesta_incompleta", "2/3 puntos", 91.67, veredicto(c, fallan=1))
           for c in rechazar[1:3]]
        + [resultado(c) for c in rechazar[3:]]
        # pasar_a_humano e ignorar: todo bien
        + [resultado(c) for c in de_accion("pasar_a_humano") + de_accion("ignorar")]
    )

    a = analizar(resultados)
    comprobar("total de casos (todos los de entreno)", a["total_casos"],
              len(evaluador.cargar_conjunto(CONJUNTO)))
    comprobar("nota media (igual que evaluador.nota_media)",
              a["nota_media"], evaluador.nota_media(resultados))
    comprobar("grupos de fallos, de más a menos frecuentes (empate → el más grave)",
              [(g["tipo_fallo"], g["n"]) for g in a["fallos"]],
              [("accion_incorrecta", 4), ("datos_incorrectos", 2),
               ("respuesta_incompleta", 2), ("dato_inventado", 1)])
    comprobar("descripción del grupo más frecuente", a["fallos"][0]["descripcion"],
              "4 casos: debía `pedir_datos` y hizo `reservar`")
    comprobar("como máximo 3 ejemplos por grupo (el de 4 casos)",
              len(a["fallos"][0]["ejemplos"]), MAX_EJEMPLOS)
    comprobar("puntos fuertes", a["puntos_fuertes"], ["pasar_a_humano", "ignorar"])
    comprobar("reservar: aciertos sin contar el error",
              (a["por_accion"]["reservar"]["ok"], a["por_accion"]["reservar"]["casos"]), (3, 5))
    comprobar("el caso con error va aparte", a["errores"], [reservar[2]["id"]])
    comprobar("...y no aparece en ningún grupo",
              any(reservar[2]["id"] in g["ids"] for g in a["fallos"]), False)

    ejemplo = a["fallos"][2]["ejemplos"][0]
    comprobar("el ejemplo trae el correo y el ideal del caso",
              (ejemplo["correo"], ejemplo["ideal"]) == (rechazar[1]["correo"], rechazar[1]["ideal"]),
              True)
    comprobar("...y el punto que no cumple según el juez", ejemplo["puntos_no_cumplidos"],
              rechazar[1]["ideal"]["debe_mencionar"][:1])

    texto = analisis_a_texto(a)
    comprobar("el texto lleva el resumen y la explicación del juez",
              "debía `pedir_datos` y hizo `reservar`" in texto
              and "Explicación del juez: ofrece desayuno" in texto, True)
    comprobar("el análisis se puede guardar como JSON",
              isinstance(json.dumps(a, ensure_ascii=False), str), True)

    sin_fallos = analizar([resultado(c) for c in casos])
    comprobar("un prompt perfecto: sin grupos y todas las acciones son puntos fuertes",
              (sin_fallos["fallos"], sin_fallos["puntos_fuertes"]),
              ([], list(esquemas.ACCIONES)))

    validacion = evaluador.cargar_conjunto("validacion")
    try:
        analizar(resultados + [resultado(validacion[0])])
        comprobar("un caso de validación lanza FugaDeDatosError", "no lanza nada", "lanza")
    except FugaDeDatosError as error:
        comprobar("un caso de validación lanza FugaDeDatosError", "lanza", "lanza")
        print(f"   mensaje: {error}")

    print()
    if fallos_test:
        print(f"❌ {fallos_test} comprobación(es) fallida(s)")
        sys.exit(1)
    print("✅ Todas las comprobaciones correctas")


if __name__ == "__main__":
    _autocomprobacion()
