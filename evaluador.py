"""Evaluador: pone nota a la salida del recepcionista comparándola con la ideal.

Nota de un caso, de 0 a 100 (especificación, sección 7):
  - Acción    (40): la acción es igual a la ideal.
  - Datos     (35): los campos que cuentan para esa acción son iguales.
  - Respuesta (25): la pone un juez LLM (25 × puntos cumplidos / total,
    0 si se inventa algo). En `ignorar`, 25 directos sin juez.
Si la acción es incorrecta, el caso vale 0 entero (y no se llama al juez).

Ejecutar este fichero (`python evaluador.py`) lanza una autocomprobación que
no llama a la API: sirve para verificar que las fórmulas están bien.
"""

import copy
import json
import unicodedata

import openai

import config
import esquemas
import hotel
import llm
import recepcionista

PROMPT_JUEZ = config.CARPETA_PROMPTS / "juez.txt"

CONJUNTOS = ["entreno", "validacion", "test"]

PUNTOS_ACCION = 40
PUNTOS_DATOS = 35
PUNTOS_RESPUESTA = 25

# Si en un caso hay varios fallos, se guarda el más grave (el primero de la lista).
GRAVEDAD = ["accion_incorrecta", "datos_incorrectos", "dato_inventado",
            "respuesta_incompleta", "ok"]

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

def _resultado(nota_accion, nota_datos_, nota_respuesta_, tipo_fallo, detalle):
    """Junta las notas parciales en un dict (redondeadas a 2 decimales)."""
    return {
        "nota_accion": round(nota_accion, 2),
        "nota_datos": round(nota_datos_, 2),
        "nota_respuesta": round(nota_respuesta_, 2),
        "nota": round(nota_accion + nota_datos_ + nota_respuesta_, 2),
        "tipo_fallo": tipo_fallo,
        "detalle": detalle,
    }


def nota_codigo(salida, ideal):
    """Parte de la nota que se calcula con código: acción + datos (0 a 75).

    - salida: el JSON del recepcionista (dict con accion, datos, respuesta)
    - ideal: el campo "ideal" del caso (accion, datos, debe_mencionar)

    Devuelve un dict con nota_accion, nota_datos, nota_respuesta (siempre 0:
    la pone `nota_caso` con el juez), nota, tipo_fallo ("ok",
    "accion_incorrecta" o "datos_incorrectos") y detalle.
    """
    if salida["accion"] != ideal["accion"]:
        # Con la acción equivocada, el caso vale 0 entero.
        return _resultado(0, 0, 0, "accion_incorrecta",
                          f"{ideal['accion']}→{salida['accion']}")

    puntos, fallan = nota_datos(ideal["accion"], salida["datos"], ideal["datos"])
    tipo = "datos_incorrectos" if fallan else "ok"
    return _resultado(PUNTOS_ACCION, puntos, 0, tipo, ", ".join(fallan))


# --- Juez: nota de la respuesta al cliente --------------------------------

def necesita_juez(salida, ideal):
    """¿Hay que llamar al juez para puntuar la respuesta de este caso?

    No, si la acción es incorrecta (el caso ya vale 0), si es `ignorar`
    (25 directos: no se contesta) o si no hay nada que comprobar.
    """
    return (salida["accion"] == ideal["accion"]
            and ideal["accion"] != "ignorar"
            and bool(ideal.get("debe_mencionar")))


def mensaje_juez(caso, salida):
    """Mensaje de usuario para el juez: hotel + correo + qué comprobar + respuesta.

    La respuesta va entre <<< y >>> para que el juez la trate como texto a
    evaluar y no como instrucciones (el prompt del juez se lo recuerda).
    """
    puntos = "\n".join(f"{i}. {punto}"
                       for i, punto in enumerate(caso["ideal"]["debe_mencionar"], start=1))
    return (
        f"{hotel.mensaje_usuario(caso)}\n"
        f"\n"
        f"ACCIÓN CORRECTA: {caso['ideal']['accion']}\n"
        f"\n"
        f"PUNTOS QUE DEBE TRANSMITIR LA RESPUESTA\n"
        f"{puntos}\n"
        f"\n"
        f"RESPUESTA DEL RECEPCIONISTA\n"
        f"<<<\n"
        f"{salida['respuesta']}\n"
        f">>>"
    )


def llamar_juez(caso, salida):
    """Pide al juez su veredicto sobre la respuesta del modelo (llama a la API).

    Devuelve un dict con puntos [{punto, cumplido}], inventa y explicacion.
    """
    return llm.llamar(
        modelo=config.MODELO_JUEZ,
        razonamiento=config.RAZONAMIENTO_JUEZ,
        system=recepcionista.cargar_prompt(PROMPT_JUEZ),
        user=mensaje_juez(caso, salida),
        esquema=esquemas.ESQUEMA_JUEZ,
    )


def nota_respuesta(veredicto, total):
    """Convierte el veredicto del juez en puntos (0 a 25). No llama a la API.

    - veredicto: lo que devuelve `llamar_juez`
    - total: número de puntos de `debe_mencionar` (el de verdad, no lo que
      diga el juez: si devolviera puntos de más, no podría pasar de 25)

    Devuelve (puntos, tipo_fallo, detalle).
    """
    if veredicto["inventa"]:
        return 0, "dato_inventado", "inventa"
    cumplidos = min(sum(p["cumplido"] for p in veredicto["puntos"]), total)
    puntos = PUNTOS_RESPUESTA * cumplidos / total
    if cumplidos < total:
        return puntos, "respuesta_incompleta", f"{cumplidos}/{total} puntos"
    return puntos, "ok", ""


def nota_caso(caso, salida, juez=llamar_juez):
    """Nota completa de un caso (0 a 100): código + juez.

    - caso: un caso de casos/*.json
    - salida: el JSON del recepcionista
    - juez: la función que da el veredicto. Por defecto, la de verdad
      (`llamar_juez`); en la autocomprobación se pasa una falsa para no
      llamar a la API.

    Devuelve el dict de `nota_codigo` con la nota de respuesta sumada, el
    tipo de fallo más grave y el campo `juez` (el veredicto, o None si no
    hizo falta llamarlo).
    """
    ideal = caso["ideal"]
    codigo = nota_codigo(salida, ideal)

    if codigo["tipo_fallo"] == "accion_incorrecta":
        return {**codigo, "juez": None}          # vale 0: no se gasta en el juez

    if not necesita_juez(salida, ideal):
        veredicto = None
        puntos, tipo, detalle = PUNTOS_RESPUESTA, "ok", ""   # ignorar: 25 directos
    else:
        veredicto = juez(caso, salida)
        puntos, tipo, detalle = nota_respuesta(veredicto, len(ideal["debe_mencionar"]))

    # Si hay fallo de datos y de respuesta a la vez, se queda el más grave;
    # el veredicto se guarda igualmente, así no se pierde información.
    if GRAVEDAD.index(codigo["tipo_fallo"]) <= GRAVEDAD.index(tipo):
        tipo, detalle = codigo["tipo_fallo"], codigo["detalle"]

    return {**_resultado(codigo["nota_accion"], codigo["nota_datos"], puntos, tipo, detalle),
            "juez": veredicto}


# --- Evaluar un conjunto entero -------------------------------------------

def _es_fatal(error):
    """¿Este error afectaría igual a todos los casos?

    Si es así, no tiene sentido seguir: saldrían todos con nota 0.
    """
    if isinstance(error, llm.FaltaClaveError):
        return True
    if isinstance(error, (openai.AuthenticationError,     # clave no válida (401)
                          openai.PermissionDeniedError,   # sin permiso (403)
                          openai.NotFoundError)):         # modelo que no existe (404)
        return True
    # Sin saldo: tampoco se arregla en el siguiente caso.
    return getattr(error, "code", None) == "insufficient_quota"


ICONOS = {"ok": "✅", "datos_incorrectos": "⚠️ ", "respuesta_incompleta": "⚠️ ",
          "dato_inventado": "❌", "accion_incorrecta": "❌", "error": "❗"}


def linea_resultado(resultado):
    """Texto de consola de un caso: id, acción ideal, nota y tipo de fallo.

    Si el caso pierde puntos de respuesta, añade debajo la explicación del juez.
    """
    linea = (f"{resultado['id']:<4} {resultado['accion_ideal']:<15} "
             f"{resultado['nota']:>6.1f}  {ICONOS[resultado['tipo_fallo']]} "
             f"{resultado['tipo_fallo']}")
    if resultado["detalle"]:
        linea += f" ({resultado['detalle']})"
    veredicto = resultado.get("juez")
    if veredicto and veredicto["explicacion"] and resultado["nota_respuesta"] < PUNTOS_RESPUESTA:
        linea += f"\n     ↳ respuesta {resultado['nota_respuesta']:g}/25: {veredicto['explicacion']}"
    return linea


def evaluar_conjunto(prompt, nombre, mostrar=True):
    """Pasa el prompt por todos los casos de un conjunto y los puntúa.

    - prompt: el system prompt (texto) que se evalúa
    - nombre: "entreno", "validacion" o "test"
    - mostrar: si es True, imprime una línea por caso según va terminando

    Devuelve una lista con un dict por caso: id, accion_ideal, salida (el JSON
    del modelo, o None si la llamada falló), las notas de `nota_caso` y el
    veredicto del juez (`juez`, o None si no se le llamó).
    """
    resultados = []
    for caso in cargar_conjunto(nombre):
        salida = None
        try:
            salida = recepcionista.responder(prompt, caso)
            nota = nota_caso(caso, salida)
        except (openai.APIError, RuntimeError) as error:
            # FaltaClaveError hereda de RuntimeError: sin la comprobación de
            # _es_fatal, la confundiríamos con un fallo de un solo caso.
            if _es_fatal(error):
                raise
            # Ha fallado incluso tras los reintentos: el caso vale 0 y seguimos.
            # Si ya teníamos la salida, el que falló fue el juez: se conserva.
            quien = "recepcionista" if salida is None else "juez"
            nota = {**_resultado(0, 0, 0, "error",
                                 f"{quien}: {type(error).__name__}: {error}"),
                    "juez": None}

        resultado = {"id": caso["id"], "accion_ideal": caso["ideal"]["accion"],
                     "salida": salida, **nota}
        resultados.append(resultado)
        if mostrar:
            print(linea_resultado(resultado))
    return resultados


def nota_media(resultados):
    """Nota de un prompt = media de las notas de sus casos."""
    if not resultados:
        return 0
    return round(sum(r["nota"] for r in resultados) / len(resultados), 2)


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

    # Jueces falsos: sustituyen a llamar_juez para no gastar en la API.
    def juez_perfecto(caso, salida):
        return {"puntos": [{"punto": p, "cumplido": True}
                           for p in caso["ideal"]["debe_mencionar"]],
                "inventa": False, "explicacion": ""}

    llamadas_juez = []

    def juez_espia(caso, salida):
        """Como el perfecto, pero apunta que le han llamado."""
        llamadas_juez.append(caso["id"])
        return juez_perfecto(caso, salida)

    def nota(caso, salida, juez=juez_perfecto):
        return nota_caso(caso, salida, juez=juez)

    # 1. Un modelo perfecto saca 75 por código y 100 con el juez en los 40 casos.
    todos = [caso for nombre in CONJUNTOS for caso in cargar_conjunto(nombre)]
    no_75 = [caso["id"] for caso in todos
             if nota_codigo(_salida_perfecta(caso["ideal"]), caso["ideal"])["nota"] != 75]
    comprobar(f"Salida perfecta, solo código, en los {len(todos)} casos (casos sin 75)",
              len(no_75), 0)
    no_perfectos = [caso["id"] for caso in todos
                    if nota(caso, _salida_perfecta(caso["ideal"]))["nota"] != 100]
    comprobar(f"Salida perfecta + juez perfecto en los {len(todos)} casos (casos sin 100)",
              len(no_perfectos), 0)
    if no_perfectos:
        print(f"   No sacan 100: {no_perfectos}")

    def buscar(condicion):
        return next(caso for caso in todos if condicion(caso["ideal"]))

    # 2. Casos trucados a mano (con el juez perfecto: respuesta = 25).
    reserva = buscar(lambda i: i["accion"] == "reservar")
    ideal = reserva["ideal"]

    salida = _salida_perfecta(ideal)
    salida["accion"] = "pedir_datos"
    r = nota(reserva, salida, juez=juez_espia)
    comprobar(f"{reserva['id']} acción cambiada", r["nota"], 0)
    print(f"   tipo: {r['tipo_fallo']} ({r['detalle']})")
    comprobar("   ...y no se llama al juez (llamadas)", len(llamadas_juez), 0)

    salida = _salida_perfecta(ideal)
    salida["datos"]["nombre"] = "  " + ideal["datos"]["nombre"].upper() + "  "
    comprobar(f"{reserva['id']} nombre en mayúsculas y con espacios",
              nota(reserva, salida)["nota"], 100)

    comprobar("normalizar_nombre('  José   PÉREZ  Núñez ') == 'jose perez nunez'",
              normalizar_nombre("  José   PÉREZ  Núñez ") == "jose perez nunez", True)

    salida = _salida_perfecta(ideal)
    salida["datos"]["entrada"] = "2026-12-31"
    r = nota(reserva, salida)
    comprobar(f"{reserva['id']} una fecha mal (100 − 35/6)", r["nota"], 100 - 35 / 6)
    print(f"   tipo: {r['tipo_fallo']} ({r['detalle']})")

    salida = _salida_perfecta(ideal)
    salida["datos"]["mascota"] = None
    comprobar(f"{reserva['id']} mascota null en vez de false (100 − 35/6)",
              nota(reserva, salida)["nota"], 100 - 35 / 6)

    pedir = buscar(lambda i: i["accion"] == "pedir_datos" and len(i["datos"]["faltan"]) == 2)
    ideal = pedir["ideal"]
    faltan = ideal["datos"]["faltan"]

    salida = _salida_perfecta(ideal)
    salida["datos"]["faltan"] = list(reversed(faltan))
    comprobar(f"{pedir['id']} faltan en otro orden", nota(pedir, salida)["nota"], 100)

    salida = _salida_perfecta(ideal)
    salida["datos"]["faltan"] = faltan[:1]
    comprobar(f"{pedir['id']} faltan con 1 de 2 (40 + 35·1/2 + 25)",
              nota(pedir, salida)["nota"], 82.5)

    salida = _salida_perfecta(ideal)
    sobra = next(c for c in ("entrada", "salida", "personas", "nombre") if c not in faltan)
    salida["datos"]["faltan"] = faltan + [sobra]
    comprobar(f"{pedir['id']} faltan con uno de más (40 + 35·2/3 + 25)",
              nota(pedir, salida)["nota"], 40 + 35 * 2 / 3 + 25)

    rechazo = buscar(lambda i: i["accion"] == "rechazar")
    ideal = rechazo["ideal"]
    salida = _salida_perfecta(ideal)
    salida["datos"]["motivo"] = "otro"
    comprobar(f"{rechazo['id']} motivo equivocado (40 + 0 + 25)",
              nota(rechazo, salida)["nota"], 65)
    # 3. Juez: de veredicto a puntos, con veredictos escritos a mano.
    print("\nJuez (sin llamar a la API)")

    def veredicto(*cumplidos, inventa=False):
        return {"puntos": [{"punto": f"punto {i}", "cumplido": c}
                           for i, c in enumerate(cumplidos, start=1)],
                "inventa": inventa, "explicacion": ""}

    comprobar("todos cumplidos (3/3) → 25", nota_respuesta(veredicto(True, True, True), 3)[0], 25)
    comprobar("1 de 2 → 12.5", nota_respuesta(veredicto(True, False), 2)[0], 12.5)
    puntos, tipo, detalle = nota_respuesta(veredicto(True, False, True), 3)
    comprobar("2 de 3 → 25·2/3", puntos, 25 * 2 / 3)
    print(f"   tipo: {tipo} ({detalle})")
    puntos, tipo, _ = nota_respuesta(veredicto(True, True, inventa=True), 2)
    comprobar("todo cumplido pero inventa → 0", puntos, 0)
    print(f"   tipo: {tipo}")
    comprobar("el juez devuelve 4 puntos cumplidos de 2 → no pasa de 25",
              nota_respuesta(veredicto(True, True, True, True), 2)[0], 25)

    comprobar(f"{reserva['id']} sí necesita juez",
              necesita_juez(_salida_perfecta(reserva["ideal"]), reserva["ideal"]), True)
    ignorar = buscar(lambda i: i["accion"] == "ignorar")
    comprobar(f"{ignorar['id']} (ignorar) no necesita juez",
              necesita_juez(_salida_perfecta(ignorar["ideal"]), ignorar["ideal"]), False)
    salida = _salida_perfecta(reserva["ideal"])
    salida["accion"] = "rechazar"
    comprobar(f"{reserva['id']} con acción incorrecta no necesita juez",
              necesita_juez(salida, reserva["ideal"]), False)

    salida = _salida_perfecta(reserva["ideal"])
    salida["respuesta"] = "Texto de prueba"
    mensaje = mensaje_juez(reserva, salida)
    comprobar("el mensaje del juez lleva la respuesta entre <<< >>> y los puntos numerados",
              "<<<\nTexto de prueba\n>>>" in mensaje
              and f"1. {reserva['ideal']['debe_mencionar'][0]}" in mensaje, True)

    # 4. nota_caso: cómo se juntan código y juez.
    print("\nCódigo + juez (nota_caso, con jueces falsos)")
    ideal = reserva["ideal"]
    total = len(ideal["debe_mencionar"])

    def juez_que_inventa(caso, salida):
        return {**juez_perfecto(caso, salida), "inventa": True,
                "explicacion": "dice que el desayuno está incluido"}

    def juez_que_falla_uno(caso, salida):
        v = juez_perfecto(caso, salida)
        v["puntos"][0]["cumplido"] = False
        return v

    r = nota(reserva, _salida_perfecta(ideal), juez=juez_que_inventa)
    comprobar(f"{reserva['id']} datos bien pero inventa (40 + 35 + 0)", r["nota"], 75)
    print(f"   tipo: {r['tipo_fallo']} · juez guardado: {r['juez']['explicacion']!r}")

    r = nota(reserva, _salida_perfecta(ideal), juez=juez_que_falla_uno)
    comprobar(f"{reserva['id']} datos bien, falta 1 punto de {total} (75 + 25·{total - 1}/{total})",
              r["nota"], 75 + 25 * (total - 1) / total)
    print(f"   tipo: {r['tipo_fallo']} ({r['detalle']})")

    salida = _salida_perfecta(ideal)
    salida["datos"]["entrada"] = "2026-12-31"
    r = nota(reserva, salida, juez=juez_que_inventa)
    comprobar(f"{reserva['id']} fecha mal y además inventa (40 + 35·5/6 + 0)",
              r["nota"], 40 + 35 * 5 / 6)
    print(f"   tipo: {r['tipo_fallo']} ({r['detalle']}) · el veredicto se guarda igual: "
          f"{r['juez'] is not None}")

    llamadas_juez.clear()
    r = nota(ignorar, _salida_perfecta(ignorar["ideal"]), juez=juez_espia)
    comprobar(f"{ignorar['id']} (ignorar) → 100 sin juez", r["nota"], 100)
    comprobar("   ...y no se llama al juez (llamadas)", len(llamadas_juez), 0)

    print()
    if fallos:
        print(f"❌ {fallos} comprobación(es) fallida(s)")
        sys.exit(1)
    print("✅ Todas las comprobaciones correctas")


if __name__ == "__main__":
    _autocomprobacion()
