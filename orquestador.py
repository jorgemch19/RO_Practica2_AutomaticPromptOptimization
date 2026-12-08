"""Orquestador: el bucle completo de optimización (especificación, sección 10).

    mejor = v1 ; nota_mejor = validar(v1)                    # ronda 0
    mientras no haya motivo para parar:
        entreno del mejor → análisis → prompt nuevo → validación
        si nota_nuevo >= nota_mejor + 2 → pasa a ser el mejor
    test del mejor

- Cada ronda parte siempre del **mejor**, no del último.
- Se para con 90 de media en validación, 3 rondas seguidas sin mejora o 5 rondas.
- Si una ronda se descarta, el mejor no cambia y sus resultados de entreno se
  **reutilizan** en la ronda siguiente en vez de volver a evaluarlo (decisión
  de la fase 5: ahorra unas 40 llamadas por ronda descartada).

Ejecutar este fichero (`python orquestador.py`) lanza una autocomprobación
que no llama a la API: un evaluador y un generador falsos con notas inventadas.
"""

import openai

import analizador
import config
import evaluador
import generador
import graficas
import resultados


# --- Piezas sueltas (también las usa `main.py ronda`) ---------------------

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


def motivo_parada(nota_mejor, sin_mejora, ronda):
    """Motivo para terminar el bucle después de `ronda`, o None si se sigue."""
    if nota_mejor >= config.UMBRAL:
        return "umbral alcanzado"
    if sin_mejora >= config.MAX_RONDAS_SIN_MEJORA:
        return f"{config.MAX_RONDAS_SIN_MEJORA} rondas sin mejora"
    if ronda >= config.MAX_RONDAS:
        return "máximo de rondas"
    return None


# --- Una ronda ------------------------------------------------------------

def ejecutar_ronda(numero, mejor, nota_mejor, carpeta, entreno_previo=None,
                   evaluar=evaluar_y_guardar, generar=generador.generar):
    """Una ronda: entreno del mejor → análisis → prompt nuevo → validación → decisión.

    - entreno_previo: (resultados, nota, ronda_origen) si el mejor no ha
      cambiado desde que se evaluó en entreno; None para evaluarlo ahora.
    - evaluar, generar: las piezas que llaman a la API. En la
      autocomprobación se pasan unas falsas.

    Guarda todo en <carpeta>/ronda_<numero>/ y devuelve un dict con lo que
    necesita el bucle (prompt nuevo, notas, si se acepta y el entreno usado).
    """
    ronda = resultados.crear_carpeta_ronda(carpeta, numero)

    # 1/3 · El mejor en entrenamiento (o el que ya teníamos).
    if entreno_previo is None:
        titulo(f"Ronda {numero} · 1/3 · mejor prompt en entrenamiento")
        evaluados, nota_entreno = evaluar(mejor, "entreno", ronda)
        origen = numero
    else:
        evaluados, nota_entreno, origen = entreno_previo
        titulo(f"Ronda {numero} · 1/3 · entrenamiento: se reutiliza el de la ronda {origen}")
        # Se guarda otra vez aquí para que cada carpeta de ronda esté completa.
        resultados.guardar_resultados(ronda, "entreno", evaluados, nota_entreno)
        print(f"Media (entreno): {nota_entreno:.1f}  (el mejor prompt no ha cambiado)")

    analisis = analizador.analizar(evaluados)
    resultados.guardar_analisis(ronda, analisis)
    print()
    print(analizador.analisis_a_texto(analisis, con_ejemplos=False))

    # 2/3 · Prompt nuevo.
    titulo(f"Ronda {numero} · 2/3 · generador ({config.MODELO_GENERADOR}, "
           f"razonamiento {config.RAZONAMIENTO_GENERADOR})")
    print("Escribiendo el prompt nuevo (puede tardar un minuto)...")
    nuevo, demasiado_largo, error = None, False, None
    try:
        nuevo = generar(mejor, analisis)
    except generador.PromptLargoError as e:
        # Se guarda igualmente para poder leerlo, pero no se evalúa.
        nuevo, demasiado_largo = e.prompt, True
    except (generador.GeneradorError, openai.APIError) as e:
        # Un fallo del generador estropea esta ronda, no todo el bucle: se
        # cuenta como descartada y se sigue. Salvo que afecte a todo (sin
        # clave, sin saldo...): entonces se para.
        if evaluador._es_fatal(e):
            raise
        error = f"{type(e).__name__}: {e}"

    avisos = []
    if nuevo is not None:
        avisos = generador.revisar_prompt(nuevo)
        resultados.guardar_prompt(ronda, nuevo)
        print(f"\nPROMPT NUEVO ({generador.contar_palabras(nuevo)} palabras)")
        print("-" * 70)
        print(nuevo)
        print("-" * 70)
        for aviso in avisos:
            print(f"⚠️  {aviso}")

    # 3/3 · El nuevo en validación (si se puede) y decisión.
    nota_nuevo = None
    if error:
        print(f"\n❌ El generador ha fallado ({error}): la ronda se descarta.")
    elif demasiado_largo:
        print(f"\n❌ Ninguna versión baja de {config.MAX_PALABRAS_PROMPT} palabras: "
              f"se descarta sin evaluarlo en validación.")
    else:
        titulo(f"Ronda {numero} · 3/3 · prompt nuevo en validación")
        _, nota_nuevo = evaluar(nuevo, "validacion", ronda)

    aceptado = nota_nuevo is not None and se_acepta(nota_nuevo, nota_mejor)
    diferencia = None if nota_nuevo is None else round(nota_nuevo - nota_mejor, 2)

    resultados.guardar_decision(ronda, {
        "nota_entreno": nota_entreno,          # del mejor (el prompt de partida)
        "entreno_reutilizado_de": None if origen == numero else f"ronda_{origen}",
        "nota_validacion_mejor": nota_mejor,   # del mejor
        "nota_validacion": nota_nuevo,         # del nuevo (None si no se evaluó)
        "diferencia": diferencia,
        "aceptado": aceptado,
        "demasiado_largo": demasiado_largo,
        "error": error,
        "avisos": avisos,
    })

    return {
        "ronda": numero,
        "prompt": nuevo,
        "nota_entreno": nota_entreno,
        "nota_validacion": nota_nuevo,
        "diferencia": diferencia,
        "aceptado": aceptado,
        "demasiado_largo": demasiado_largo,
        "error": error,
        "entreno_reutilizado": origen != numero,
        "entreno": (evaluados, nota_entreno, origen),
    }


def linea_ronda(r, ancho):
    """Una línea del resumen, como en la sección 13 de la especificación."""
    etiqueta = f"{r['etiqueta']:<{ancho}}"
    if r["ronda"] == 0:
        return f"{etiqueta}validación: {r['nota_validacion']:.1f}"
    if r["error"]:
        return f"{etiqueta}validación:   —   ❌ descartado (falló el generador)"
    if r["demasiado_largo"]:
        return (f"{etiqueta}validación:   —   ❌ descartado "
                f"(más de {config.MAX_PALABRAS_PROMPT} palabras)")
    veredicto = "✅ aceptado" if r["aceptado"] else "❌ descartado"
    return f"{etiqueta}validación: {r['nota_validacion']:.1f}  {veredicto} ({r['diferencia']:+.1f})"


# --- El bucle completo ----------------------------------------------------

def optimizar(prompt_inicial, carpeta, nombre="v1",
              evaluar=evaluar_y_guardar, generar=generador.generar):
    """Bucle de la sección 10 + test final. Devuelve el resumen (también en resumen.json).

    - prompt_inicial: texto del prompt de partida; nombre: cómo se llama en
      la consola (p. ej. "v1").
    - carpeta: la carpeta de la ejecución (ejecuciones/<fecha_hora>/).
    """
    ancho = max(len(f"Ronda 0 ({nombre})"), len(f"Ronda {config.MAX_RONDAS}")) + 2
    filas = []

    def apuntar(r, nota_mejor):
        """Guarda la fila en historial.csv, la imprime y la recuerda para el final."""
        resultados.guardar_fila_historial(carpeta, {**r, "nota_mejor": nota_mejor})
        filas.append(r)
        print(f"\n➡️  {linea_ronda(r, ancho)}")

    # Ronda 0: nota de referencia del prompt de partida.
    ronda_0 = resultados.crear_carpeta_ronda(carpeta, 0)
    resultados.guardar_prompt(ronda_0, prompt_inicial)
    titulo(f"Ronda 0 · '{nombre}' en validación")
    _, nota_mejor = evaluar(prompt_inicial, "validacion", ronda_0)
    mejor, ronda_mejor = prompt_inicial, 0
    apuntar({"ronda": 0, "etiqueta": f"Ronda 0 ({nombre})", "nota_entreno": None,
             "nota_validacion": nota_mejor, "aceptado": True,
             "entreno_reutilizado": False, "error": None, "demasiado_largo": False},
            nota_mejor)

    sin_mejora, entreno, numero = 0, None, 0
    motivo = motivo_parada(nota_mejor, sin_mejora, numero)
    while motivo is None:
        numero += 1
        r = ejecutar_ronda(numero, mejor, nota_mejor, carpeta, entreno,
                           evaluar=evaluar, generar=generar)
        if r["aceptado"]:
            mejor, nota_mejor, ronda_mejor = r["prompt"], r["nota_validacion"], numero
            sin_mejora = 0
            entreno = None          # el mejor ha cambiado: hay que evaluarlo otra vez
        else:
            sin_mejora += 1
            entreno = r["entreno"]  # el mejor es el mismo: se reutiliza
        apuntar({**r, "etiqueta": f"Ronda {numero}"}, nota_mejor)
        motivo = motivo_parada(nota_mejor, sin_mejora, numero)

    # Test: solo ahora, cuando ya no se va a decidir nada más. Se mide también
    # el prompt de partida para poder comparar los dos con correos que ninguno
    # ha visto (se guarda en ronda_0/). Si el mejor ES el de partida, basta una vez.
    if ronda_mejor != 0:
        titulo(f"Test · prompt de partida ('{nombre}'), para comparar")
        _, nota_test_inicial = evaluar(prompt_inicial, "test", ronda_0)
    titulo(f"Test · mejor prompt (ronda {ronda_mejor})")
    _, nota_test = evaluar(mejor, "test", carpeta)
    if ronda_mejor == 0:
        nota_test_inicial = nota_test
    resultados.guardar_prompt_final(carpeta, mejor)

    resumen = {
        "motivo_parada": motivo,
        "rondas": numero,
        "mejor_ronda": ronda_mejor,
        "nota_validacion_inicial": filas[0]["nota_validacion"],
        "nota_validacion_mejor": nota_mejor,
        "nota_test_inicial": nota_test_inicial,
        "nota_test": nota_test,
        "aceptadas": [r["ronda"] for r in filas[1:] if r["aceptado"]],
    }
    resultados.guardar_resumen(carpeta, resumen)

    titulo("Resultado")
    for r in filas:
        print(linea_ronda(r, ancho))
    print(f"Fin: {motivo} | mejor: ronda {ronda_mejor} ({nota_mejor:.1f}) "
          f"| test: {nombre} {nota_test_inicial:.1f} → mejor {nota_test:.1f}")

    # Las 3 gráficas (fase 6). Van al final y "protegidas": si algo falla al
    # dibujar, el bucle ya está guardado y no se pierde nada; basta con
    # repetirlas luego con `python main.py graficas <carpeta>`. Por eso aquí
    # sí se captura cualquier excepción (Exception) y no solo unas concretas.
    try:
        rutas = graficas.generar_graficas(carpeta)
        print(f"📊 Gráficas: {', '.join(ruta.name for ruta in rutas)} (en {rutas[0].parent})")
    except Exception as error:
        print(f"⚠️  No se pudieron generar las gráficas ({type(error).__name__}: {error}). "
              f"Repítelas con: python main.py graficas {carpeta}")
    return resumen


# --- Autocomprobación (python orquestador.py) -----------------------------

class _Falsos:
    """Evaluador y generador falsos: notas inventadas, sin API.

    - notas: nota en validación de cada prompt, por orden de creación
      (notas[0] = v1, notas[1] = P1, ...). None para los que no se evalúan.
    - largos / con_error: números de los prompts que el generador "escribe"
      demasiado largos o con los que falla.
    """

    def __init__(self, notas, largos=(), con_error=(), nota_test=77, nota_test_v1=33):
        self.notas, self.largos, self.con_error = notas, largos, con_error
        self.nota_test, self.nota_test_v1 = nota_test, nota_test_v1
        self.evaluados = []   # (prompt, conjunto) de cada llamada a evaluar
        self.desde = []       # prompt del que parte cada generación

    def evaluar(self, prompt, conjunto, carpeta):
        self.evaluados.append((prompt, conjunto))
        if conjunto == "validacion":
            nota = self.notas[0 if prompt == "v1" else int(prompt[1:])]
        elif conjunto == "entreno":
            nota = 50
        else:
            nota = self.nota_test_v1 if prompt == "v1" else self.nota_test
        resultados.guardar_resultados(carpeta, conjunto, [], nota)
        return [], nota

    def generar(self, prompt, analisis):
        self.desde.append(prompt)
        n = len(self.desde)
        if n in self.con_error:
            raise generador.GeneradorError("El generador devolvió un prompt vacío")
        if n in self.largos:
            raise generador.PromptLargoError(f"P{n}", config.PALABRAS_PEDIDAS + 100)
        return f"P{n}"


def _autocomprobacion():
    import contextlib
    import csv
    import io
    import json
    import sys
    import tempfile
    from pathlib import Path

    sys.stdout.reconfigure(encoding="utf-8")
    fallos = 0

    def comprobar(descripcion, obtenido, esperado):
        nonlocal fallos
        bien = obtenido == esperado
        fallos += not bien
        print(f"{'✅' if bien else '❌'} {descripcion}: {obtenido!r}"
              + ("" if bien else f" (esperado {esperado!r})"))

    def ejecutar(falsos):
        """Lanza el bucle en una carpeta temporal, sin imprimir nada."""
        tmp = tempfile.TemporaryDirectory()
        carpeta = Path(tmp.name)
        with contextlib.redirect_stdout(io.StringIO()):
            resumen = optimizar("v1", carpeta, evaluar=falsos.evaluar,
                                generar=falsos.generar)
        return resumen, carpeta, tmp

    def cuantas(falsos, prompt, conjunto):
        return falsos.evaluados.count((prompt, conjunto))

    print("Condiciones de parada")
    f = _Falsos([40, 92])
    resumen, _, tmp = ejecutar(f)
    comprobar("40 → 92: para por umbral en la ronda 1",
              (resumen["motivo_parada"], resumen["rondas"], resumen["mejor_ronda"]),
              ("umbral alcanzado", 1, 1))
    tmp.cleanup()

    f = _Falsos([40, 41, 39, 41.9])
    resumen, _, tmp = ejecutar(f)
    comprobar("40 → 41 → 39 → 41,9: para en la ronda 3 sin cambiar el mejor",
              (resumen["motivo_parada"], resumen["rondas"], resumen["mejor_ronda"]),
              ("3 rondas sin mejora", 3, 0))
    comprobar("...el entreno del v1 se evalúa una sola vez (se reutiliza)",
              cuantas(f, "v1", "entreno"), 1)
    tmp.cleanup()

    f = _Falsos([10, 13, 16, 19, 22, 25])
    resumen, _, tmp = ejecutar(f)
    comprobar("+3 en cada ronda: para por el máximo en la ronda 5",
              (resumen["motivo_parada"], resumen["rondas"], resumen["mejor_ronda"]),
              ("máximo de rondas", config.MAX_RONDAS, config.MAX_RONDAS))
    comprobar("...cada mejor nuevo se evalúa en entreno (v1, P1..P4)",
              [p for p, c in f.evaluados if c == "entreno"], ["v1", "P1", "P2", "P3", "P4"])
    tmp.cleanup()

    f = _Falsos([95])
    resumen, carpeta, tmp = ejecutar(f)
    comprobar("el v1 ya saca 95: ninguna ronda, directo a test",
              (resumen["motivo_parada"], resumen["rondas"], len(f.desde), f.evaluados[-1]),
              ("umbral alcanzado", 0, 0, ("v1", "test")))
    comprobar("...y el test del v1 se hace una sola vez (es también el mejor)",
              (cuantas(f, "v1", "test"), resumen["nota_test_inicial"] == resumen["nota_test"]),
              (1, True))
    tmp.cleanup()

    print("\nParte siempre del mejor")
    f = _Falsos([40, 50, 45, 46, 47])
    resumen, carpeta, tmp = ejecutar(f)
    comprobar("40 → 50 ✅ → 45 ❌ → 46 ❌ → 47 ❌: cada ronda parte de...",
              f.desde, ["v1", "P1", "P1", "P1"])
    comprobar("...el entreno se evalúa solo cuando cambia el mejor",
              [p for p, c in f.evaluados if c == "entreno"], ["v1", "P1"])
    comprobar("...y el test se hace con el mejor (P1)", f.evaluados[-1], ("P1", "test"))
    comprobar("...y también, una vez, con el de partida (v1), para comparar",
              [p for p, c in f.evaluados if c == "test"], ["v1", "P1"])
    comprobar("...guardado en ronda_0/resultados_test.json",
              (carpeta / "ronda_0" / "resultados_test.json").exists(), True)
    decision = json.loads((carpeta / "ronda_3" / "decision.json").read_text(encoding="utf-8"))
    comprobar("...ronda_3/decision.json dice de dónde sale el entreno",
              decision["entreno_reutilizado_de"], "ronda_2")
    comprobar("...y ronda_3/ tiene su copia de resultados_entreno.json",
              (carpeta / "ronda_3" / "resultados_entreno.json").exists(), True)

    print("\nFicheros")
    with open(carpeta / "historial.csv", encoding="utf-8", newline="") as fichero:
        filas = list(csv.DictReader(fichero))
    comprobar("historial.csv: una fila por ronda (0 a 4)",
              [fila["ronda"] for fila in filas], ["0", "1", "2", "3", "4"])
    comprobar("...con las notas de validación de cada prompt",
              [fila["nota_validacion"] for fila in filas], ["40", "50", "45", "46", "47"])
    comprobar("...si se aceptó",
              [fila["aceptado"] for fila in filas], ["True", "True", "False", "False", "False"])
    comprobar("...la nota del mejor en cada momento",
              [fila["nota_mejor"] for fila in filas], ["40", "50", "50", "50", "50"])
    comprobar("...y si el entreno se reutilizó",
              [fila["entreno_reutilizado"] for fila in filas],
              ["False", "False", "False", "True", "True"])
    comprobar("prompt_final.txt es el mejor",
              (carpeta / "prompt_final.txt").read_text(encoding="utf-8"), "P1\n")
    comprobar("resultados_test.json en la carpeta de la ejecución",
              (carpeta / "resultados_test.json").exists(), True)
    comprobar("las 3 gráficas se generan al terminar el bucle",
              sorted(p.name for p in (carpeta / "graficas").glob("*.png")),
              graficas.NOMBRES_FICHEROS)
    guardado = json.loads((carpeta / "resumen.json").read_text(encoding="utf-8"))
    comprobar("resumen.json",
              guardado, {"motivo_parada": "3 rondas sin mejora", "rondas": 4,
                         "mejor_ronda": 1, "nota_validacion_inicial": 40,
                         "nota_validacion_mejor": 50, "nota_test_inicial": 33,
                         "nota_test": 77, "aceptadas": [1]})
    tmp.cleanup()

    print("\nCasos límite")
    f = _Falsos([40, 42, 43, 43.9, 42])
    resumen, _, tmp = ejecutar(f)
    comprobar("+2 justos se acepta; +1 y +1,9 no",
              (resumen["aceptadas"], resumen["mejor_ronda"]), ([1], 1))
    tmp.cleanup()

    f = _Falsos([40, None, 41, 39], largos={1})
    resumen, carpeta, tmp = ejecutar(f)
    comprobar("prompt demasiado largo: no se evalúa en validación",
              cuantas(f, "P1", "validacion"), 0)
    comprobar("...pero cuenta como ronda sin mejora (para en la 3)",
              (resumen["motivo_parada"], resumen["rondas"]), ("3 rondas sin mejora", 3))
    comprobar("...y su prompt se guarda para poder leerlo",
              (carpeta / "ronda_1" / "prompt.txt").read_text(encoding="utf-8"), "P1\n")
    tmp.cleanup()

    f = _Falsos([40, None, 45, 0, 0, 0], con_error={1})
    resumen, carpeta, tmp = ejecutar(f)
    decision = json.loads((carpeta / "ronda_1" / "decision.json").read_text(encoding="utf-8"))
    comprobar("el generador falla en la ronda 1: se descarta y el bucle sigue",
              (decision["aceptado"], bool(decision["error"]), resumen["mejor_ronda"]),
              (False, True, 2))
    tmp.cleanup()

    print()
    if fallos:
        print(f"❌ {fallos} comprobación(es) fallida(s)")
        sys.exit(1)
    print("✅ Todas las comprobaciones correctas")


if __name__ == "__main__":
    _autocomprobacion()
