"""Evaluador: pone nota a la salida del recepcionista comparándola con la ideal.

Nota de un caso, de 0 a 100 (especificación, sección 7):
  - Acción    (40): la acción es igual a la ideal.
  - Datos     (35): los campos que cuentan para esa acción son iguales.
  - Respuesta (25): la pondrá el juez LLM en la fase 3. De momento, 25 fijos.
Si la acción es incorrecta, el caso vale 0 entero.

Ejecutar este fichero (`python evaluador.py`) lanza una autocomprobación que
no llama a la API: sirve para verificar que las fórmulas están bien.
"""

import copy
import json
import unicodedata

import config

PUNTOS_ACCION = 40
PUNTOS_DATOS = 35
PUNTOS_RESPUESTA = 25  # provisional hasta la fase 3 (juez)

# Campos que se comparan cuando la acción es `reservar`.
CAMPOS_RESERVA = ["habitacion", "entrada", "salida", "personas", "nombre", "mascota"]


# --- Casos ----------------------------------------------------------------

def cargar_conjunto(nombre):
    """Lee los casos de casos/<nombre>.json (entreno, validacion o test)."""
    ruta = config.CARPETA_CASOS / f"{nombre}.json"
    with open(ruta, encoding="utf-8") as fichero:
        return json.load(fichero)


# --- Comparación de datos -------------------------------------------------

def normalizar_nombre(texto):
    """Minúsculas, sin tildes y sin espacios sobrantes.

    "  José   PÉREZ " → "jose perez"
    """
    if texto is None:
        return None
    # NFD separa cada letra de su tilde: "é" pasa a ser "e" + "´".
    descompuesto = unicodedata.normalize("NFD", texto)
    # Nos quedamos solo con los caracteres que no son marcas (tildes, diéresis...).
    sin_tildes = "".join(c for c in descompuesto if not unicodedata.combining(c))
    # split() sin argumentos corta por cualquier espacio y descarta los vacíos.
    return " ".join(sin_tildes.lower().split())


def _campo_igual(campo, valor_modelo, valor_ideal):
    """¿Coincide un campo de `reservar`? El nombre se normaliza; el resto, tal cual."""
    if campo == "nombre":
        return normalizar_nombre(valor_modelo) == normalizar_nombre(valor_ideal)
    return valor_modelo == valor_ideal


def nota_datos(accion, datos_modelo, datos_ideal):
    """Puntos de datos (0 a 35) y lista de campos que fallan.

    Solo se llama cuando la acción del modelo ya es la correcta.
    """
    if accion == "reservar":
        fallan = [
            campo for campo in CAMPOS_RESERVA
            if not _campo_igual(campo, datos_modelo.get(campo), datos_ideal.get(campo))
        ]
        aciertos = len(CAMPOS_RESERVA) - len(fallan)
        return PUNTOS_DATOS * aciertos / len(CAMPOS_RESERVA), fallan

    if accion == "pedir_datos":
        # Como conjuntos: el orden no importa y no hay repetidos.
        ideal = set(datos_ideal.get("faltan") or [])
        modelo = set(datos_modelo.get("faltan") or [])
        union = ideal | modelo
        if not union:
            return PUNTOS_DATOS, []
        # Índice de Jaccard: comunes / todos los mencionados por alguno.
        puntos = PUNTOS_DATOS * len(ideal & modelo) / len(union)
        return puntos, ([] if ideal == modelo else ["faltan"])

    if accion in ("rechazar", "pasar_a_humano"):
        if datos_modelo.get("motivo") == datos_ideal.get("motivo"):
            return PUNTOS_DATOS, []
        return 0, ["motivo"]

    # ignorar: no hay datos que comprobar.
    return PUNTOS_DATOS, []


# --- Nota de un caso ------------------------------------------------------

def _resultado(nota_accion, nota_datos_, nota_respuesta, tipo_fallo, detalle):
    """Junta las notas parciales en un dict (redondeadas a 2 decimales)."""
    return {
        "nota_accion": round(nota_accion, 2),
        "nota_datos": round(nota_datos_, 2),
        "nota_respuesta": round(nota_respuesta, 2),
        "nota": round(nota_accion + nota_datos_ + nota_respuesta, 2),
        "tipo_fallo": tipo_fallo,
        "detalle": detalle,
    }


def nota_codigo(salida, ideal):
    """Nota de un caso comparando la salida del modelo con la ideal.

    - salida: el JSON del recepcionista (dict con accion, datos, respuesta)
    - ideal: el campo "ideal" del caso (accion, datos, debe_mencionar)

    Devuelve un dict con nota_accion, nota_datos, nota_respuesta, nota,
    tipo_fallo ("ok", "accion_incorrecta" o "datos_incorrectos") y detalle.
    """
    if salida["accion"] != ideal["accion"]:
        # Con la acción equivocada, el caso vale 0 entero.
        return _resultado(0, 0, 0, "accion_incorrecta",
                          f"{ideal['accion']}→{salida['accion']}")

    puntos, fallan = nota_datos(ideal["accion"], salida["datos"], ideal["datos"])
    tipo = "datos_incorrectos" if fallan else "ok"
    return _resultado(PUNTOS_ACCION, puntos, PUNTOS_RESPUESTA, tipo, ", ".join(fallan))


# --- Autocomprobación (python evaluador.py) -------------------------------

def _salida_perfecta(ideal):
    """Construye la salida que daría un modelo que acierta todo.

    El ideal solo trae los campos que cuentan; el modelo, en cambio, siempre
    devuelve todos (los que no aplican a null o lista vacía).
    """
    datos = {campo: None for campo in CAMPOS_RESERVA + ["motivo"]}
    datos["faltan"] = []
    # deepcopy: copia también las listas de dentro, para que trucar la salida
    # en las pruebas no modifique el caso original.
    datos.update(copy.deepcopy(ideal["datos"]))
    return {"accion": ideal["accion"], "datos": datos, "respuesta": ""}


def _autocomprobacion():
    import sys

    sys.stdout.reconfigure(encoding="utf-8")
    fallos = 0

    def comprobar(descripcion, obtenido, esperado):
        nonlocal fallos
        # Con decimales no se compara con ==: 94.17 y 94.1666... son "iguales".
        bien = abs(obtenido - esperado) < 0.01
        fallos += not bien
        if isinstance(esperado, float):
            esperado = round(esperado, 2)
        print(f"{'✅' if bien else '❌'} {descripcion}: {obtenido} (esperado {esperado})")

    # 1. Un modelo perfecto saca 100 en los 40 casos.
    todos = [caso for nombre in ("entreno", "validacion", "test")
             for caso in cargar_conjunto(nombre)]
    no_perfectos = [
        caso["id"] for caso in todos
        if nota_codigo(_salida_perfecta(caso["ideal"]), caso["ideal"])["nota"] != 100
    ]
    comprobar(f"Salida perfecta en los {len(todos)} casos (casos sin 100)",
              len(no_perfectos), 0)
    if no_perfectos:
        print(f"   No sacan 100: {no_perfectos}")

    def buscar(condicion):
        return next(caso for caso in todos if condicion(caso["ideal"]))

    # 2. Casos trucados a mano.
    reserva = buscar(lambda i: i["accion"] == "reservar")
    ideal = reserva["ideal"]

    salida = _salida_perfecta(ideal)
    salida["accion"] = "pedir_datos"
    r = nota_codigo(salida, ideal)
    comprobar(f"{reserva['id']} acción cambiada", r["nota"], 0)
    print(f"   tipo: {r['tipo_fallo']} ({r['detalle']})")

    salida = _salida_perfecta(ideal)
    salida["datos"]["nombre"] = "  " + ideal["datos"]["nombre"].upper() + "  "
    comprobar(f"{reserva['id']} nombre en mayúsculas y con espacios",
              nota_codigo(salida, ideal)["nota"], 100)

    comprobar("normalizar_nombre('  José   PÉREZ  Núñez ') == 'jose perez nunez'",
              normalizar_nombre("  José   PÉREZ  Núñez ") == "jose perez nunez", True)

    salida = _salida_perfecta(ideal)
    salida["datos"]["entrada"] = "2026-12-31"
    r = nota_codigo(salida, ideal)
    comprobar(f"{reserva['id']} una fecha mal (100 − 35/6)", r["nota"], 100 - 35 / 6)
    print(f"   tipo: {r['tipo_fallo']} ({r['detalle']})")

    salida = _salida_perfecta(ideal)
    salida["datos"]["mascota"] = None
    comprobar(f"{reserva['id']} mascota null en vez de false (100 − 35/6)",
              nota_codigo(salida, ideal)["nota"], 100 - 35 / 6)

    pedir = buscar(lambda i: i["accion"] == "pedir_datos" and len(i["datos"]["faltan"]) == 2)
    ideal = pedir["ideal"]
    faltan = ideal["datos"]["faltan"]

    salida = _salida_perfecta(ideal)
    salida["datos"]["faltan"] = list(reversed(faltan))
    comprobar(f"{pedir['id']} faltan en otro orden", nota_codigo(salida, ideal)["nota"], 100)

    salida = _salida_perfecta(ideal)
    salida["datos"]["faltan"] = faltan[:1]
    comprobar(f"{pedir['id']} faltan con 1 de 2 (40 + 35·1/2 + 25)",
              nota_codigo(salida, ideal)["nota"], 82.5)

    salida = _salida_perfecta(ideal)
    sobra = next(c for c in ("entrada", "salida", "personas", "nombre") if c not in faltan)
    salida["datos"]["faltan"] = faltan + [sobra]
    comprobar(f"{pedir['id']} faltan con uno de más (40 + 35·2/3 + 25)",
              nota_codigo(salida, ideal)["nota"], 40 + 35 * 2 / 3 + 25)

    rechazo = buscar(lambda i: i["accion"] == "rechazar")
    ideal = rechazo["ideal"]
    salida = _salida_perfecta(ideal)
    salida["datos"]["motivo"] = "otro"
    comprobar(f"{rechazo['id']} motivo equivocado (40 + 0 + 25)",
              nota_codigo(salida, ideal)["nota"], 65)

    print()
    if fallos:
        print(f"❌ {fallos} comprobación(es) fallida(s)")
        sys.exit(1)
    print("✅ Todas las comprobaciones correctas")


if __name__ == "__main__":
    _autocomprobacion()
