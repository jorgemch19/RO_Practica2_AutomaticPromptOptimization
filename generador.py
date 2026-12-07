"""Generador: escribe un system prompt nuevo a partir del actual y de sus fallos.

Especificación, sección 9. Recibe el prompt actual (el mejor hasta ahora) y
el análisis de `analizador.py` (solo casos de entrenamiento) y devuelve el
texto del prompt nuevo.

Longitud: al generador se le piden como máximo 400 palabras, pero el límite
duro es 500 (config.MAX_PALABRAS_PROMPT). Si se pasa, se le pide otra versión
más corta, hasta config.INTENTOS_GENERADOR veces; si ninguna cabe, lanza
`PromptLargoError` y el prompt se descarta sin evaluarlo.

`revisar_prompt` comprueba con código el resto de reglas que se pueden
comprobar (más de 400 palabras, nombres o fechas copiados de los correos). No
bloquea: devuelve avisos para que una persona decida.

Ejecutar este fichero (`python generador.py`) lanza una autocomprobación que
no llama a la API.
"""

import re

import analizador
import config
import evaluador
import llm
import recepcionista

PROMPT_GENERADOR = config.CARPETA_PROMPTS / "generador.txt"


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
    """Mensaje de usuario del generador: el prompt actual entre marcas + el informe.

    Si es un reintento, palabras_anterior dice cuánto ocupaba la versión
    rechazada, y se le pide una más corta.
    """
    mensaje = (
        f"PROMPT ACTUAL\n"
        f"<<<\n"
        f"{prompt_actual}\n"
        f">>>\n"
        f"\n"
        f"{analizador.analisis_a_texto(analisis)}"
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
            system=recepcionista.cargar_prompt(PROMPT_GENERADOR),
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
    """Pide al generador un prompt nuevo que quepa en el límite duro de palabras.

    - pedir: la función que hace cada llamada. Por defecto, la de verdad; en
      la autocomprobación se pasa una falsa para no llamar a la API.

    Devuelve el texto del prompt. Si ninguna versión cabe, lanza PromptLargoError.
    """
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


def _textos_de_entreno(casos):
    """Nombres y correos de los casos de entrenamiento (lo que no se puede copiar)."""
    textos = set()
    for caso in casos:
        textos.add(caso["correo"]["de"])
        nombre = caso["ideal"]["datos"].get("nombre")
        if nombre:
            textos.add(nombre)
    return textos


def revisar_prompt(prompt, casos=None):
    """Avisos sobre un prompt generado: longitud, nombres, correos y fechas copiados."""
    if casos is None:
        casos = evaluador.cargar_conjunto(analizador.CONJUNTO)
    avisos = []

    palabras = contar_palabras(prompt)
    if palabras > config.PALABRAS_PEDIDAS:
        avisos.append(f"Tiene {palabras} palabras (se pidieron como máximo "
                      f"{config.PALABRAS_PEDIDAS}; límite duro {config.MAX_PALABRAS_PROMPT})")

    normalizado = evaluador.normalizar_nombre(prompt)
    copiados = sorted(t for t in _textos_de_entreno(casos)
                      if evaluador.normalizar_nombre(t) in normalizado)
    if copiados:
        avisos.append(f"Copia nombres o correos de entrenamiento: {', '.join(copiados)}")

    fechas = sorted({m.group(0) for m in _FECHA.finditer(prompt)})
    if fechas:
        avisos.append(f"Contiene fechas concretas: {', '.join(fechas)}")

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

    comprobar("un prompt correcto no da avisos",
              revisar_prompt("Eres el recepcionista. Decide la acción en orden.", casos), [])
    comprobar("más de 400 palabras → aviso",
              len(revisar_prompt("palabra " * 401, casos)), 1)
    avisos = revisar_prompt(f"Si escribe {nombre.upper()}, reserva.", casos)
    comprobar("copia un nombre de entreno (en mayúsculas) → aviso",
              len(avisos) == 1 and nombre in avisos[0], True)
    comprobar("fechas concretas → aviso",
              revisar_prompt("Del 15 de diciembre al 2026-12-18.", casos),
              ["Contiene fechas concretas: 15 de diciembre, 2026-12-18"])

    analisis = analizador.analizar([], casos)
    mensaje = mensaje_generador("PROMPT DE PRUEBA", analisis)
    comprobar("el mensaje lleva el prompt entre <<< >>> y el informe",
              "<<<\nPROMPT DE PRUEBA\n>>>" in mensaje and "INFORME DE FALLOS" in mensaje, True)
    comprobar("el primer mensaje no lleva aviso de longitud", "AVISO" in mensaje, False)

    # Límite duro de palabras, con generadores falsos (sin API).
    print("\nLímite duro de palabras (generadores falsos)")
    largo = "palabra " * (config.MAX_PALABRAS_PROMPT + 1)
    justo = "palabra " * config.MAX_PALABRAS_PROMPT
    llamadas = []

    def generador_falso(respuestas):
        def pedir(prompt_actual, analisis, palabras_anterior):
            llamadas.append(palabras_anterior)
            return respuestas[len(llamadas) - 1].strip()
        return pedir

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

    print()
    if fallos:
        print(f"❌ {fallos} comprobación(es) fallida(s)")
        sys.exit(1)
    print("✅ Todas las comprobaciones correctas")


if __name__ == "__main__":
    _autocomprobacion()
