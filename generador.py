"""Generador: escribe un system prompt nuevo a partir del actual y de sus fallos.

Especificación, sección 9. Recibe el prompt actual (el mejor hasta ahora) y
el análisis de `analizador.py` (solo casos de entrenamiento) y devuelve el
texto del prompt nuevo.

Longitud: al generador se le piden como máximo config.PALABRAS_PEDIDAS
palabras. Desde la fase 7 no hay límite duro (config.MAX_PALABRAS_PROMPT =
None): si se pasa, solo queda un aviso. Si se vuelve a poner un número, se le
pide otra versión más corta, hasta config.INTENTOS_GENERADOR veces; si ninguna
cabe, lanza `PromptLargoError` y el prompt se descarta sin evaluarlo.

Estructura (fase 7): el prompt nuevo debe tener las secciones de SECCIONES,
como encabezados Markdown y en ese orden (lo pide prompts/generador.txt).

`revisar_prompt` comprueba con código el resto de reglas que se pueden
comprobar (palabras de más, secciones que faltan, nombres o fechas copiados
de los correos, valores del hotel copiados y acciones o motivos que no
existen). No bloquea: devuelve avisos para que una persona decida.

Fase 8: el generador recibe además la lista de acciones y motivos válidos y
las reglas que incumple el prompt actual (`incumplimientos`), para que las
corrija en la versión siguiente. La longitud no se le dice: al pedirle
prompts más cortos recortaba reglas que funcionaban (fase 7).

Ejecutar este fichero (`python generador.py`) lanza una autocomprobación que
no llama a la API.
"""

import re

import analizador
import config
import esquemas
import evaluador
import hotel
import llm
import recepcionista

PROMPT_GENERADOR = config.CARPETA_PROMPTS / "generador.txt"

# Encabezados obligatorios del prompt nuevo, en orden (los mismos que pide
# prompts/generador.txt; la autocomprobación vigila que coincidan).
SECCIONES = [
    "Rol y objetivo",
    "Cómo leer los datos",
    "Procedimiento de decisión",
    "Cómo rellenar los datos",
    "Cómo redactar la respuesta",
    "Ejemplos",
    "Comprobación final",
]


def instrucciones_generador():
    """System prompt del generador, con el límite de palabras de config.py.

    El fichero lleva la marca {PALABRAS_PEDIDAS}: así el número vive en un
    solo sitio (config.py) y no hay que acordarse de cambiarlo en dos.
    """
    texto = recepcionista.cargar_prompt(PROMPT_GENERADOR)
    return texto.replace("{PALABRAS_PEDIDAS}", str(config.PALABRAS_PEDIDAS))


# Una primera línea que solo dice "prompt nuevo" (con o sin ":" o #).
_TITULO = re.compile(r"^#*\s*\**prompt nuevo\**\s*:?\s*\**\s*\n", re.IGNORECASE)


class GeneradorError(RuntimeError):
    """El generador no ha devuelto un prompt utilizable."""


class PromptLargoError(GeneradorError):
    """Ninguna versión del generador cabe en el límite duro de palabras."""

    def __init__(self, prompt, palabras):
        super().__init__(
            f"Ninguna de las {config.INTENTOS_GENERADOR} versiones baja de "
            f"{config.MAX_PALABRAS_PROMPT} palabras (la última tenía {palabras})"
        )
        self.prompt = prompt   # la última versión, para guardarla y poder leerla
        self.palabras = palabras


def contar_palabras(texto):
    return len(texto.split())


def mensaje_generador(prompt_actual, analisis, palabras_anterior=None):
    """Mensaje de usuario del generador: datos del hotel, prompt actual e informe.

    Los datos del hotel son el mismo bloque fijo que recibe el recepcionista
    (hotel.DATOS_HOTEL). Sin ellos, el generador ve que el modelo se equivoca
    pero no puede saber si es porque lee mal esos datos. No es fuga de datos:
    son iguales en entreno, validación y test, y no dicen nada de ningún correo.

    También lleva los nombres válidos de acciones y motivos (sin ellos, el
    generador solo ve los que salen en los ejemplos del informe y se inventa
    otros, como `anticipacion_minima`) y las reglas que el prompt actual
    incumple según `incumplimientos`, para que las corrija.

    Si es un reintento, palabras_anterior dice cuánto ocupaba la versión
    rechazada, y se le pide una más corta.
    """
    problemas = incumplimientos(prompt_actual)
    mensaje = (
        f"DATOS DEL HOTEL (lo que recibe el recepcionista antes de cada correo)\n"
        f"<<<\n"
        f"{hotel.DATOS_HOTEL}\n"
        f">>>\n"
        f"\n"
        f"NOMBRES VÁLIDOS DEL JSON (usa solo estos, escritos exactamente así)\n"
        f"- accion: {', '.join(esquemas.ACCIONES)}\n"
        f"- motivo: {', '.join(esquemas.MOTIVOS)}\n"
        f"\n"
        f"PROMPT ACTUAL\n"
        f"<<<\n"
        f"{prompt_actual}\n"
        f">>>\n"
        f"\n"
        f"REGLAS QUE INCUMPLE EL PROMPT ACTUAL (comprobado con código; corrígelas)\n"
        + ("\n".join(f"- {p}" for p in problemas) if problemas else "Ninguna.")
        + f"\n\n{analizador.analisis_a_texto(analisis)}"
    )
    if palabras_anterior:
        mensaje += (f"\n\nAVISO: tu versión anterior tenía {palabras_anterior} palabras "
                    f"y no se puede usar. Escribe una versión más corta: máximo "
                    f"{config.PALABRAS_PEDIDAS} palabras.")
    return mensaje


def limpiar(texto):
    """Quita lo que el modelo a veces añade alrededor del prompt.

    Espacios sobrantes, un título suelto al principio ("PROMPT NUEVO",
    "Prompt nuevo:"), un bloque de código (```...```) o las marcas <<< >>>.
    """
    texto = _TITULO.sub("", texto.strip(), count=1)
    texto = texto.strip()
    if texto.startswith("```"):
        # Fuera la primera línea (``` o ```text) y el ``` del final.
        texto = texto.split("\n", 1)[1] if "\n" in texto else ""
        texto = texto.rstrip().removesuffix("```")
    texto = texto.strip()
    if texto.startswith("<<<") and texto.endswith(">>>"):
        texto = texto[3:-3]
    return texto.strip()


def pedir_version(prompt_actual, analisis, palabras_anterior=None):
    """Una llamada al generador (API): devuelve el texto del prompt, ya limpio."""
    try:
        texto = llm.llamar(
            modelo=config.MODELO_GENERADOR,
            razonamiento=config.RAZONAMIENTO_GENERADOR,
            system=instrucciones_generador(),
            user=mensaje_generador(prompt_actual, analisis, palabras_anterior),
        )
    except llm.FaltaClaveError:
        raise
    except RuntimeError as error:
        # p. ej. el modelo se queda sin espacio razonando y no devuelve texto.
        raise GeneradorError(f"El generador no devolvió nada ({error})") from error

    nuevo = limpiar(texto)
    if not nuevo:
        raise GeneradorError("El generador devolvió un prompt vacío")
    return nuevo


def generar(prompt_actual, analisis, pedir=pedir_version):
    """Pide al generador un prompt nuevo.

    - pedir: la función que hace cada llamada. Por defecto, la de verdad; en
      la autocomprobación se pasa una falsa para no llamar a la API.

    Sin límite duro (config.MAX_PALABRAS_PROMPT = None, desde la fase 7): una
    sola llamada y el prompt se usa tal cual, mida lo que mida; si se pasa de
    lo pedido, revisar_prompt deja un aviso.

    Con límite duro (un número): si se pasa, se le pide otra versión más
    corta; si ninguna cabe, lanza PromptLargoError.
    """
    if config.MAX_PALABRAS_PROMPT is None:
        return pedir(prompt_actual, analisis, None)

    palabras = None
    for intento in range(1, config.INTENTOS_GENERADOR + 1):
        nuevo = pedir(prompt_actual, analisis, palabras)
        palabras = contar_palabras(nuevo)
        if palabras <= config.MAX_PALABRAS_PROMPT:
            return nuevo
        print(f"   ⚠️  Versión {intento}/{config.INTENTOS_GENERADOR}: {palabras} palabras "
              f"(límite {config.MAX_PALABRAS_PROMPT})"
              + ("; pido otra más corta..." if intento < config.INTENTOS_GENERADOR else ""))
    raise PromptLargoError(nuevo, palabras)


# --- Comprobaciones con código (sin API) ----------------------------------

# "15 de diciembre", "2026-12-08", "8/12"...
_FECHA = re.compile(r"\b\d{1,2} de (diciembre|enero)\b|\b2026-\d{2}-\d{2}\b|\b\d{1,2}/\d{1,2}\b",
                    re.IGNORECASE)


# Valores del hotel copiados: "máx. 2", "máximo 4", "3–4 personas", "14 noches",
# "2 habitaciones"... y tipos de habitación usados como marcador ("<doble>").
_VALOR_HOTEL = re.compile(
    r"\bm[aá]x(?:imo|\.)?\s*\d+"
    r"|\b\d+(?:\s*[–-]\s*\d+)?\s+(?:personas?|noches?|habitaci[oó]n(?:es)?)\b"
    r"|<(?:individual|doble|familiar)>",
    re.IGNORECASE)

# Identificadores con guion bajo ("pasar_a_humano", "sin_antelacion"...): si
# no son una acción o un motivo del esquema, el prompt se los ha inventado.
_IDENTIFICADOR = re.compile(r"\b[a-z]+(?:_[a-z]+)+\b")
NOMBRES_VALIDOS = set(esquemas.ACCIONES) | set(esquemas.MOTIVOS)


def _textos_de_entreno(casos):
    """Nombres y correos de los casos de entrenamiento (lo que no se puede copiar)."""
    textos = set()
    for caso in casos:
        textos.add(caso["correo"]["de"])
        nombre = caso["ideal"]["datos"].get("nombre")
        if nombre:
            textos.add(nombre)
    return textos


def encabezados(prompt):
    """Encabezados Markdown del prompt ("# Ejemplos" → "ejemplos"), normalizados
    (sin tildes ni mayúsculas) para comparar sin que importe cómo se escriban."""
    return [evaluador.normalizar_nombre(linea.strip().lstrip("#"))
            for linea in prompt.splitlines() if linea.strip().startswith("#")]


def problemas_de_estructura(prompt):
    """Secciones obligatorias que faltan y si las que están van en otro orden."""
    presentes = encabezados(prompt)
    esperadas = [evaluador.normalizar_nombre(s) for s in SECCIONES]
    faltan = [s for s, n in zip(SECCIONES, esperadas) if n not in presentes]
    en_orden = [n for n in presentes if n in esperadas]
    desordenadas = en_orden != [n for n in esperadas if n in en_orden]
    return faltan, desordenadas


def revisar_prompt(prompt, casos=None):
    """Avisos sobre un prompt generado: longitud + `incumplimientos`."""
    avisos = []
    palabras = contar_palabras(prompt)
    if palabras > config.PALABRAS_PEDIDAS:
        limite_duro = (f"; límite duro {config.MAX_PALABRAS_PROMPT}"
                       if config.MAX_PALABRAS_PROMPT is not None else "")
        avisos.append(f"Tiene {palabras} palabras (se pidieron como máximo "
                      f"{config.PALABRAS_PEDIDAS}{limite_duro})")
    return avisos + incumplimientos(prompt, casos)


def incumplimientos(prompt, casos=None):
    """Reglas del generador que incumple un prompt, comprobadas con código.

    Estructura, nombres o correos de entreno, fechas concretas, valores del
    hotel y acciones o motivos que no existen. No incluye la longitud: esta
    lista también se le pasa al generador, y pedirle prompts más cortos le
    hacía quitar reglas que funcionaban.
    """
    if casos is None:
        casos = evaluador.cargar_conjunto(analizador.CONJUNTO)
    avisos = []

    faltan, desordenadas = problemas_de_estructura(prompt)
    if faltan:
        avisos.append(f"Le faltan secciones: {', '.join(faltan)}")
    if desordenadas:
        avisos.append("Las secciones no van en el orden pedido")

    normalizado = evaluador.normalizar_nombre(prompt)
    copiados = sorted(t for t in _textos_de_entreno(casos)
                      if evaluador.normalizar_nombre(t) in normalizado)
    if copiados:
        avisos.append(f"Copia nombres o correos de entrenamiento: {', '.join(copiados)}")

    fechas = sorted({m.group(0) for m in _FECHA.finditer(prompt)})
    if fechas:
        avisos.append(f"Contiene fechas concretas: {', '.join(fechas)}")

    valores = sorted({m.group(0) for m in _VALOR_HOTEL.finditer(prompt)})
    if valores:
        avisos.append(f"Copia valores del hotel (capacidades, umbrales o tipos en los "
                      f"ejemplos): {', '.join(valores)}")

    inventados = sorted({m.group(0) for m in _IDENTIFICADOR.finditer(prompt)}
                        - NOMBRES_VALIDOS)
    if inventados:
        avisos.append(f"Usa acciones o motivos que no existen: {', '.join(inventados)}")

    return avisos


# --- Autocomprobación (python generador.py) -------------------------------

def _autocomprobacion():
    import sys

    sys.stdout.reconfigure(encoding="utf-8")
    fallos = 0

    def comprobar(descripcion, obtenido, esperado):
        nonlocal fallos
        bien = obtenido == esperado
        fallos += not bien
        print(f"{'✅' if bien else '❌'} {descripcion}: {obtenido!r}"
              + ("" if bien else f" (esperado {esperado!r})"))

    comprobar("limpiar: espacios", limpiar("  Eres el recepcionista.\n\n"),
              "Eres el recepcionista.")
    comprobar("limpiar: bloque de código", limpiar("```text\nEres el recepcionista.\n```"),
              "Eres el recepcionista.")
    comprobar("limpiar: título 'PROMPT NUEVO' al principio",
              limpiar("PROMPT NUEVO\nEres el recepcionista."), "Eres el recepcionista.")
    comprobar("limpiar: no toca una primera frase normal",
              limpiar("Eres el recepcionista del prompt nuevo.\nDecide."),
              "Eres el recepcionista del prompt nuevo.\nDecide.")
    comprobar("limpiar: marcas <<< >>>", limpiar("<<<\nEres el recepcionista.\n>>>"),
              "Eres el recepcionista.")

    casos = evaluador.cargar_conjunto(analizador.CONJUNTO)
    con_nombre = next(c for c in casos if c["ideal"]["datos"].get("nombre"))
    nombre = con_nombre["ideal"]["datos"]["nombre"]

    # Un prompt bien estructurado: todas las secciones, en orden.
    bueno = "\n\n".join(f"# {seccion}\nTexto de la sección." for seccion in SECCIONES)
    comprobar("un prompt con todas las secciones no da avisos", revisar_prompt(bueno, casos), [])
    comprobar(f"más de {config.PALABRAS_PEDIDAS} palabras → aviso",
              revisar_prompt(bueno + " palabra" * config.PALABRAS_PEDIDAS, casos)[0].startswith("Tiene"),
              True)
    avisos = revisar_prompt(f"{bueno}\nSi escribe {nombre.upper()}, reserva.", casos)
    comprobar("copia un nombre de entreno (en mayúsculas) → aviso",
              len(avisos) == 1 and nombre in avisos[0], True)
    comprobar("fechas concretas → aviso",
              revisar_prompt(f"{bueno}\nDel 15 de diciembre al 2026-12-18.", casos),
              ["Contiene fechas concretas: 15 de diciembre, 2026-12-18"])

    print("\nValores del hotel y nombres del esquema (fase 8)")
    comprobar("capacidades, umbrales y tipos como marcador → aviso",
              revisar_prompt(f"{bueno}\nMascotas solo en <doble> (máx. 2). No pases a humano "
                             f"por 3–4 personas.", casos),
              ["Copia valores del hotel (capacidades, umbrales o tipos en los ejemplos): "
               "3–4 personas, <doble>, máx. 2"])
    comprobar("marcadores y fórmulas generales no dan aviso",
              revisar_prompt(f"{bueno}\n<tipo> para <N> personas, noches E, E+1, …, S−1; "
                             f"una sola habitación.", casos), [])
    comprobar("un motivo inventado → aviso",
              revisar_prompt(f"{bueno}\nrechazar (anticipacion_minima) o pasar_a_humano (grupo)",
                             casos),
              ["Usa acciones o motivos que no existen: anticipacion_minima"])
    comprobar("acciones y motivos válidos no dan aviso",
              revisar_prompt(f"{bueno}\n" + " ".join(sorted(NOMBRES_VALIDOS)), casos), [])
    comprobar("incumplimientos no habla de la longitud",
              incumplimientos(bueno + " palabra" * config.PALABRAS_PEDIDAS, casos), [])

    print("\nEstructura del prompt")
    sin_ejemplos = bueno.replace("# Ejemplos\n", "")
    comprobar("falta una sección → aviso con su nombre",
              revisar_prompt(sin_ejemplos, casos), ["Le faltan secciones: Ejemplos"])
    comprobar("encabezados sin tildes, en mayúsculas o con ## también valen",
              problemas_de_estructura(bueno.upper().replace("# ", "## ")
                                      .replace("Ó", "O").replace("É", "E")), ([], False))
    desordenado = "\n".join(f"# {s}" for s in reversed(SECCIONES))
    comprobar("secciones en otro orden → aviso",
              revisar_prompt(desordenado, casos), ["Las secciones no van en el orden pedido"])
    comprobar("un prompt sin estructura → faltan las 7",
              len(problemas_de_estructura("Eres el recepcionista.")[0]), len(SECCIONES))
    instrucciones = instrucciones_generador()
    comprobar("generador.txt pide exactamente estas secciones",
              all(f"`# {s}`" in instrucciones for s in SECCIONES), True)
    comprobar("...y lleva el límite de palabras de config.py (sin la marca)",
              (f"Máximo {config.PALABRAS_PEDIDAS} palabras" in instrucciones,
               "{PALABRAS_PEDIDAS}" in instrucciones), (True, False))
    print()

    analisis = analizador.analizar([], casos)
    mensaje = mensaje_generador("PROMPT DE PRUEBA", analisis)
    comprobar("el mensaje lleva el prompt entre <<< >>> y el informe",
              "<<<\nPROMPT DE PRUEBA\n>>>" in mensaje and "INFORME DE FALLOS" in mensaje, True)
    comprobar("...y los datos del hotel tal cual los ve el recepcionista, antes del prompt",
              0 <= mensaje.find(hotel.DATOS_HOTEL) < mensaje.find("PROMPT DE PRUEBA"), True)
    comprobar("el primer mensaje no lleva aviso de longitud", "AVISO" in mensaje, False)
    comprobar("...lleva todos los motivos válidos",
              all(m in mensaje for m in esquemas.MOTIVOS), True)
    comprobar("...y las reglas que incumple el prompt actual",
              "Le faltan secciones" in mensaje, True)
    comprobar("con un prompt que no incumple nada → 'Ninguna.'",
              "corrígelas)\nNinguna." in mensaje_generador(bueno, analisis), True)

    # Generadores falsos (sin API) que devuelven las respuestas indicadas.
    llamadas = []

    def generador_falso(respuestas):
        def pedir(prompt_actual, analisis, palabras_anterior):
            llamadas.append(palabras_anterior)
            return respuestas[len(llamadas) - 1].strip()
        return pedir

    print("\nSin límite duro (configuración actual)")
    limite_real = config.MAX_PALABRAS_PROMPT
    config.MAX_PALABRAS_PROMPT = None
    muy_largo = "palabra " * (config.PALABRAS_PEDIDAS * 2)
    nuevo = generar("P", analisis, pedir=generador_falso([muy_largo, "no se pide"]))
    comprobar("un prompt muy largo se usa tal cual: 1 llamada, sin pedir otro",
              (contar_palabras(nuevo), len(llamadas)), (config.PALABRAS_PEDIDAS * 2, 1))
    comprobar("...pero queda el aviso de que se ha pasado (sin hablar de límite duro)",
              revisar_prompt(bueno + " palabra" * config.PALABRAS_PEDIDAS, casos)[0].endswith(
                  f"como máximo {config.PALABRAS_PEDIDAS})"), True)

    # El límite duro se puede volver a activar poniendo un número en config.py.
    # Aquí se activa un momento (500) para comprobar que sigue funcionando.
    print("\nCon límite duro (si se vuelve a activar)")
    config.MAX_PALABRAS_PROMPT = 500
    largo = "palabra " * (config.MAX_PALABRAS_PROMPT + 1)
    justo = "palabra " * config.MAX_PALABRAS_PROMPT
    llamadas.clear()

    nuevo = generar("P", analisis, pedir=generador_falso([justo]))
    comprobar(f"{config.MAX_PALABRAS_PROMPT} palabras justas → se acepta a la primera",
              (contar_palabras(nuevo), len(llamadas)), (config.MAX_PALABRAS_PROMPT, 1))

    llamadas.clear()
    nuevo = generar("P", analisis, pedir=generador_falso([largo, "Prompt corto."]))
    comprobar("largo y luego corto → 2 llamadas y se queda el corto",
              (nuevo, len(llamadas)), ("Prompt corto.", 2))
    comprobar("...y el reintento sabe cuántas palabras tenía el anterior",
              llamadas, [None, config.MAX_PALABRAS_PROMPT + 1])
    comprobar("el mensaje del reintento lleva el aviso",
              "tenía 501 palabras" in mensaje_generador("P", analisis, 501), True)

    llamadas.clear()
    try:
        generar("P", analisis, pedir=generador_falso([largo] * config.INTENTOS_GENERADOR))
        comprobar("siempre largo → PromptLargoError", "no lanza nada", "lanza")
    except PromptLargoError as error:
        comprobar("siempre largo → PromptLargoError", "lanza", "lanza")
        comprobar("...tras todos los intentos y guardando la última versión",
                  (len(llamadas), contar_palabras(error.prompt)),
                  (config.INTENTOS_GENERADOR, config.MAX_PALABRAS_PROMPT + 1))
    config.MAX_PALABRAS_PROMPT = limite_real   # se deja como estaba

    print()
    if fallos:
        print(f"❌ {fallos} comprobación(es) fallida(s)")
        sys.exit(1)
    print("✅ Todas las comprobaciones correctas")


if __name__ == "__main__":
    _autocomprobacion()
