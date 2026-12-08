"""Las 3 gráficas para la memoria (especificación, sección 13).

Lee una carpeta de ejecución del bucle (ejecuciones/<fecha_hora>/) y deja en
<carpeta>/graficas/:

    1_nota_por_ronda.png    nota en validación de cada ronda (aceptados y descartados)
    2_nota_por_accion.png   nota por acción ideal: prompt de partida frente al mejor
    3_fallos_por_ronda.png  cuántos casos de validación fallan, y de qué tipo, en cada ronda

Solo lee ficheros que ya están en disco: no llama a la API. Sirve para una
ejecución antigua (`python main.py graficas <carpeta>`) y al final del bucle.

Ejecutar este fichero (`python graficas.py`) lanza una autocomprobación con
una ejecución inventada en una carpeta temporal.
"""

import json
from collections import Counter
from pathlib import Path

import matplotlib

# Backend "Agg": matplotlib dibuja en memoria y guarda en fichero, sin abrir
# ventanas. Tiene que elegirse ANTES de importar pyplot.
matplotlib.use("Agg")

import matplotlib.pyplot as plt  # noqa: E402  (va después de elegir el backend)
import pandas as pd  # noqa: E402
from matplotlib.ticker import MaxNLocator  # noqa: E402

import config  # noqa: E402
import esquemas  # noqa: E402
import evaluador  # noqa: E402

NOMBRES_FICHEROS = ["1_nota_por_ronda.png", "2_nota_por_accion.png",
                    "3_fallos_por_ronda.png"]

# Tipos de fallo que se cuentan en la gráfica 3, del más grave al más leve
# (el orden de evaluador.GRAVEDAD) y al final los errores de la API.
TIPOS_FALLO = [tipo for tipo in evaluador.GRAVEDAD if tipo != "ok"] + ["error"]

# --- Colores y estilo ------------------------------------------------------
# Paleta comprobada para daltonismo (las 5 primeras de una paleta categórica
# validada). Cada tipo de fallo tiene SIEMPRE el mismo color, aunque en una
# ejecución no aparezca alguno. Como varios colores tienen poco contraste con
# el fondo blanco, los valores se escriben con números visibles.
FONDO = "#ffffff"
TINTA = "#191919"          # texto principal y valores
TINTA_SUAVE = "#666666"    # ejes, leyendas, notas
REJILLA = "#e7e7e7"
EJE = "#c2c2c2"
SERIES = ["#257de0", "#f47230", "#00b894", "#f2a600", "#ee7fac"]
# azul, naranja, aguamarina, amarillo, rosa
TEXTO_DENTRO = {"#f2a600": "#0b0b0b"}   # sobre el amarillo, texto oscuro; en el resto, blanco
ACEPTADO = "#0aac23"       # verde de "bien"
DESCARTADO = "#dc3c3d"     # rojo de "mal"

# rc_context(ESTILO) aplica estos ajustes solo mientras se dibujan nuestras
# gráficas, sin cambiar la configuración global de matplotlib.
ESTILO = {
    "font.family": "sans-serif",
    "font.sans-serif": ["Segoe UI", "DejaVu Sans"],   # si no hay Segoe UI, la de matplotlib
    "font.size": 10,
    "figure.facecolor": FONDO,
    "axes.facecolor": FONDO,
    "axes.edgecolor": EJE,
    "axes.labelcolor": TINTA_SUAVE,
    "axes.titlecolor": TINTA,
    "axes.titlesize": 12,
    "axes.titleweight": "semibold",
    "axes.titlelocation": "left",
    "axes.titlepad": 12,
    "axes.spines.top": False,
    "axes.spines.right": False,
    "axes.spines.left": False,
    "axes.grid": True,
    "axes.grid.axis": "y",
    "axes.axisbelow": True,           # la rejilla, detrás de las barras
    "grid.color": REJILLA,
    "grid.linewidth": 0.8,
    "xtick.color": TINTA_SUAVE,
    "ytick.color": TINTA_SUAVE,
    "ytick.major.size": 0,
    "legend.frameon": False,
    "legend.labelcolor": TINTA_SUAVE,
    "savefig.dpi": 200,               # nítidas al pegarlas en la memoria
    "savefig.bbox": "tight",          # recorta el margen blanco sobrante
}


class SinHistorialError(Exception):
    """La carpeta no es una ejecución del bucle completo (no tiene historial.csv)."""


def numero(valor):
    """37.06 → "37,1": un decimal y coma, como en la memoria."""
    return f"{valor:.1f}".replace(".", ",")


# --- Leer los datos ---------------------------------------------------------

def cargar_historial(carpeta):
    """Lee historial.csv como una tabla de pandas (una fila por ronda).

    pandas convierte solo las columnas: "True"/"False" pasan a booleanos y
    las celdas vacías (prompt no evaluado) a NaN ("not a number" = sin dato).
    """
    carpeta = Path(carpeta)
    if not carpeta.is_dir():
        raise SinHistorialError(f"No existe la carpeta {carpeta}")
    ruta = carpeta / "historial.csv"
    if not ruta.exists():
        raise SinHistorialError(
            f"{carpeta} no tiene historial.csv. Las gráficas necesitan una "
            f"ejecución del bucle completo (`python main.py`); las de `evaluar` "
            f"y `ronda` no lo tienen.")
    return pd.read_csv(ruta)


def cargar_validacion(carpeta, ronda):
    """Casos de ronda_<ronda>/resultados_validacion.json, o None si esa ronda
    no se evaluó (prompt demasiado largo o fallo del generador)."""
    ruta = Path(carpeta) / f"ronda_{ronda}" / "resultados_validacion.json"
    if not ruta.exists():
        return None
    with open(ruta, encoding="utf-8") as fichero:
        return json.load(fichero)["casos"]


def ronda_mejor(historial):
    """Ronda del mejor prompt: la última aceptada (la ronda 0 cuenta como aceptada).

    No usa resumen.json: así funciona también si el bucle se cortó a la mitad.
    """
    aceptadas = historial.loc[historial["aceptado"], "ronda"]
    return int(aceptadas.iloc[-1])


def estado_ronda(fila):
    """Cómo acabó una ronda, en una palabra (para los ejes)."""
    if fila["ronda"] == 0:
        return "partida"
    if pd.isna(fila["nota_validacion"]):
        return "sin evaluar"
    return "aceptada" if fila["aceptado"] else "descartada"


def notas_por_accion(casos):
    """Tabla con la nota media y el número de casos por acción ideal.

    groupby agrupa las filas por acción y .agg calcula, en cada grupo, la
    media y el recuento. reindex deja las acciones en el orden de
    esquemas.ACCIONES (y NaN si alguna no aparece).
    """
    # columns=...: así la tabla tiene sus columnas aunque no haya ningún caso.
    tabla = pd.DataFrame([{"accion": c["accion_ideal"], "nota": c["nota"]} for c in casos],
                         columns=["accion", "nota"])
    return (tabla.groupby("accion")["nota"].agg(["mean", "count"])
            .reindex(esquemas.ACCIONES))


def fallos_por_ronda(historial, carpeta):
    """Tabla ronda × tipo de fallo con el número de casos de validación.

    Una ronda sin evaluar se queda con NaN en todas las columnas (no es lo
    mismo que 0 fallos).
    """
    conteos = {}
    for ronda in historial["ronda"]:
        casos = cargar_validacion(carpeta, ronda)
        if casos is not None:
            conteos[int(ronda)] = Counter(c["tipo_fallo"] for c in casos)
    tabla = pd.DataFrame.from_dict(conteos, orient="index")
    tabla = tabla.reindex(columns=TIPOS_FALLO + ["ok"], fill_value=0)
    return tabla.reindex(index=[int(r) for r in historial["ronda"]])


# --- Gráfica 1 ---------------------------------------------------------------

def grafica_nota_por_ronda(historial, ruta):
    """Nota en validación de cada ronda, con aceptados y descartados."""
    fig, ax = plt.subplots(figsize=(7.5, 4.2))
    rondas = historial["ronda"]

    # La nota del mejor prompt en cada momento: una escalera que solo sube
    # cuando se acepta un prompt. where="post": el valor de la ronda N se
    # mantiene hasta la ronda N+1.
    ax.step(rondas, historial["nota_mejor"], where="post", color=SERIES[0],
            linewidth=2, label="mejor prompt hasta ese momento", zorder=2)

    # Línea del umbral: discontinua, porque no es un dato sino un objetivo.
    ax.axhline(config.UMBRAL, color=TINTA_SUAVE, linewidth=1, linestyle=(0, (4, 3)), zorder=1)
    # El texto va a la izquierda: a la derecha están las últimas rondas, que
    # son las que pueden pasar del umbral y chocarían con él.
    ax.text(rondas.min(), config.UMBRAL + 1.5, f"umbral para terminar ({config.UMBRAL})",
            ha="left", va="bottom", color=TINTA_SUAVE, fontsize=9)

    # Un punto por prompt evaluado. El borde blanco (linewidths=2) separa el
    # punto de la línea cuando se cruzan.
    # Forma y color a la vez: se distinguen aunque se imprima en blanco y negro.
    grupos = [("partida", TINTA_SUAVE, "D", 75, "prompt de partida"),
              ("aceptada", ACEPTADO, "o", 75, "aceptado (mejora ≥ +2)"),
              ("descartada", DESCARTADO, "X", 130, "descartado")]
    estados = historial.apply(estado_ronda, axis=1)
    for estado, color, marca, tamano, etiqueta in grupos:
        filas = historial[estados == estado]
        if filas.empty:
            continue
        ax.scatter(filas["ronda"], filas["nota_validacion"], color=color, marker=marca,
                   s=tamano, edgecolors=FONDO, linewidths=1.5, zorder=3, label=etiqueta)

    # El valor de cada punto (son pocos y en una imagen no hay ratón). Encima,
    # salvo en los descartados: esos quedan cerca de la línea del mejor, así
    # que su número va debajo para no chocar con ella.
    for (_, fila), estado in zip(historial.iterrows(), estados):
        if pd.isna(fila["nota_validacion"]):
            ax.text(fila["ronda"], 3, "sin\nevaluar", ha="center", va="bottom",
                    color=TINTA_SUAVE, fontsize=8)
        else:
            debajo = estado == "descartada"
            ax.annotate(numero(fila["nota_validacion"]),
                        (fila["ronda"], fila["nota_validacion"]),
                        textcoords="offset points", xytext=(0, -10 if debajo else 9),
                        ha="center", va="top" if debajo else "bottom",
                        color=TINTA, fontsize=9)

    ax.set_title("Nota en validación por ronda")
    ax.set_xlabel("Ronda")
    ax.set_ylabel("Nota media en validación (0-100)")
    ax.set_ylim(0, 100)
    ax.set_xticks(rondas)
    ax.legend(loc="upper center", bbox_to_anchor=(0.5, -0.16), ncol=4, fontsize=9)
    guardar(fig, ruta)


# --- Gráfica 2 ---------------------------------------------------------------

def grafica_nota_por_accion(casos_partida, casos_mejor, mejor, ruta):
    """Barras agrupadas: nota media por acción ideal, partida frente al mejor."""
    partida = notas_por_accion(casos_partida)
    series = [("prompt de partida (ronda 0)", partida, SERIES[0])]
    if mejor != 0:
        series.append((f"mejor prompt (ronda {mejor})", notas_por_accion(casos_mejor), SERIES[1]))

    fig, ax = plt.subplots(figsize=(8, 4.2))
    posiciones = range(len(esquemas.ACCIONES))
    ancho = 0.38 if len(series) == 2 else 0.5
    for i, (etiqueta, tabla, color) in enumerate(series):
        # Con 2 series, una a cada lado del centro de la acción.
        desplazamiento = (i - (len(series) - 1) / 2) * ancho
        x = [p + desplazamiento for p in posiciones]
        barras = ax.bar(x, tabla["mean"].fillna(0), width=ancho, color=color,
                        edgecolor=FONDO, linewidth=1.5, label=etiqueta)
        ax.bar_label(barras, labels=["" if pd.isna(v) else numero(v) for v in tabla["mean"]],
                     padding=2, color=TINTA, fontsize=8)

    # Debajo de cada acción, cuántos casos de validación tiene.
    ax.set_xticks(list(posiciones))
    casos = [0 if pd.isna(n) else int(n) for n in partida["count"]]
    ax.set_xticklabels([f"{accion}\n({n} caso{'' if n == 1 else 's'})"
                        for accion, n in zip(esquemas.ACCIONES, casos)])
    ax.set_title("Nota en validación por acción ideal"
                 + ("" if mejor != 0 else " (el mejor es el de partida)"))
    ax.set_ylabel("Nota media (0-100)")
    ax.set_ylim(0, 105)
    if len(series) > 1:
        ax.legend(loc="upper center", bbox_to_anchor=(0.5, -0.2), ncol=2, fontsize=9)
    guardar(fig, ruta)


# --- Gráfica 3 ---------------------------------------------------------------

def grafica_fallos_por_ronda(historial, carpeta, ruta):
    """Barras apiladas: en cada ronda, casos de validación con cada tipo de fallo."""
    tabla = fallos_por_ronda(historial, carpeta)
    # Altura del eje: el nº de casos de validación (al menos 1, para que el eje
    # no tenga altura 0 si no hay datos).
    total_casos = max(1, int(tabla.sum(axis=1).max())) if tabla.notna().any().any() else 1

    fig, ax = plt.subplots(figsize=(7.5, 4.4))
    x = list(range(len(tabla)))
    base = [0] * len(tabla)
    for i, tipo in enumerate(TIPOS_FALLO):
        valores = tabla[tipo].fillna(0).astype(int).tolist()
        if sum(valores) == 0:
            continue   # no sale en la leyenda, pero el color de cada tipo no cambia
        # edgecolor blanco = 2 px de hueco entre trozos de la pila.
        barras = ax.bar(x, valores, bottom=base, width=0.55, color=SERIES[i],
                        edgecolor=FONDO, linewidth=2, label=tipo)
        ax.bar_label(barras, labels=[str(v) if v else "" for v in valores],
                     label_type="center", color=TEXTO_DENTRO.get(SERIES[i], "#ffffff"),
                     fontsize=8, fontweight="semibold")
        base = [b + v for b, v in zip(base, valores)]

    # Encima de cada barra, el total de fallos; si la ronda no se evaluó, se dice.
    for xi, (ronda, fila) in zip(x, tabla.iterrows()):
        if fila.isna().all():
            texto = "sin evaluar"
        else:
            texto = f"{int(base[xi])} de {int(fila.sum())}"
        ax.text(xi, base[xi] + total_casos * 0.015, texto, ha="center", va="bottom",
                color=TINTA, fontsize=9)

    ax.set_xticks(x)
    ax.set_xticklabels([f"Ronda {int(f['ronda'])}\n{estado_ronda(f)}"
                        for _, f in historial.iterrows()])
    ax.set_title("Fallos por tipo en validación, ronda a ronda")
    ax.set_ylabel("Casos de validación con fallo")
    ax.set_ylim(0, total_casos * 1.08)
    ax.yaxis.set_major_locator(MaxNLocator(integer=True))   # 0, 2, 4... sin decimales
    # Toda la leyenda en una fila, en el mismo orden que la pila (de abajo arriba).
    tipos_presentes = len(ax.get_legend_handles_labels()[0])
    if tipos_presentes:   # sin ningún fallo no hay nada que explicar
        ax.legend(loc="upper center", bbox_to_anchor=(0.5, -0.2),
                  ncol=tipos_presentes, fontsize=9, handlelength=1.2, columnspacing=1.2)
    guardar(fig, ruta)


def guardar(fig, ruta):
    """Guarda la figura en PNG y la cierra (si no, se acumulan en memoria)."""
    fig.savefig(ruta)
    plt.close(fig)


# --- Todo junto ----------------------------------------------------------------

def generar_graficas(carpeta):
    """Genera las 3 PNG en <carpeta>/graficas/ y devuelve sus rutas."""
    carpeta = Path(carpeta)
    historial = cargar_historial(carpeta)
    mejor = ronda_mejor(historial)

    salida = carpeta / "graficas"
    salida.mkdir(exist_ok=True)
    rutas = [salida / nombre for nombre in NOMBRES_FICHEROS]

    with plt.rc_context(ESTILO):
        grafica_nota_por_ronda(historial, rutas[0])
        grafica_nota_por_accion(cargar_validacion(carpeta, 0),
                                cargar_validacion(carpeta, mejor), mejor, rutas[1])
        grafica_fallos_por_ronda(historial, carpeta, rutas[2])
    return rutas


# --- Autocomprobación (python graficas.py) ---------------------------------------

def _caso(id_caso, accion, nota, tipo):
    """Un caso de resultados_validacion.json con solo lo que usan las gráficas."""
    return {"id": id_caso, "accion_ideal": accion, "nota": nota, "tipo_fallo": tipo}


def _ejecucion_falsa(carpeta):
    """Escribe una ejecución inventada de 4 rondas con las funciones de resultados.py.

    Ronda 0: 55 · ronda 1: 70 ✅ · ronda 2: sin evaluar · ronda 3: 60 ❌ → mejor = ronda 1.
    """
    import resultados

    rondas = {
        0: [_caso("V01", "reservar", 0, "accion_incorrecta"),
            _caso("V02", "pedir_datos", 75, "respuesta_incompleta"),
            _caso("V03", "rechazar", 100, "ok"),
            _caso("V04", "pasar_a_humano", 0, "accion_incorrecta"),
            _caso("V05", "ignorar", 100, "ok")],
        1: [_caso("V01", "reservar", 100, "ok"),
            _caso("V02", "pedir_datos", 50, "datos_incorrectos"),
            _caso("V03", "rechazar", 100, "ok"),
            _caso("V04", "pasar_a_humano", 0, "accion_incorrecta"),
            _caso("V05", "ignorar", 100, "ok")],
        3: [_caso("V01", "reservar", 100, "ok"),
            _caso("V02", "pedir_datos", 0, "error"),
            _caso("V03", "rechazar", 100, "ok"),
            _caso("V04", "pasar_a_humano", 0, "accion_incorrecta"),
            _caso("V05", "ignorar", 100, "ok")],
    }
    for numero_ronda, casos in rondas.items():
        ronda = resultados.crear_carpeta_ronda(carpeta, numero_ronda)
        resultados.guardar_resultados(ronda, "validacion", casos,
                                      evaluador.nota_media(casos))
    resultados.crear_carpeta_ronda(carpeta, 2)   # existe, pero sin validación

    filas = [(0, None, 55, True, 55), (1, 40, 70, True, 70),
             (2, 50, None, False, 70), (3, 50, 60, False, 70)]
    for ronda, entreno, validacion, aceptado, mejor in filas:
        resultados.guardar_fila_historial(carpeta, {
            "ronda": ronda, "nota_entreno": entreno, "nota_validacion": validacion,
            "aceptado": aceptado, "nota_mejor": mejor, "entreno_reutilizado": False})


def _autocomprobacion():
    import sys
    import tempfile

    sys.stdout.reconfigure(encoding="utf-8")
    fallos = 0

    def comprobar(descripcion, obtenido, esperado):
        nonlocal fallos
        bien = obtenido == esperado
        fallos += not bien
        print(f"{'✅' if bien else '❌'} {descripcion}: {obtenido!r}"
              + ("" if bien else f" (esperado {esperado!r})"))

    with tempfile.TemporaryDirectory() as tmp:
        carpeta = Path(tmp)
        _ejecucion_falsa(carpeta)

        print("Lectura de datos")
        historial = cargar_historial(carpeta)
        comprobar("historial.csv: 4 rondas", historial["ronda"].tolist(), [0, 1, 2, 3])
        comprobar("...'True'/'False' pasan a booleanos",
                  historial["aceptado"].tolist(), [True, True, False, False])
        comprobar("...la ronda sin evaluar tiene NaN",
                  bool(pd.isna(historial.loc[2, "nota_validacion"])), True)
        comprobar("ronda_mejor: la última aceptada", ronda_mejor(historial), 1)
        comprobar("estado de cada ronda",
                  historial.apply(estado_ronda, axis=1).tolist(),
                  ["partida", "aceptada", "sin evaluar", "descartada"])
        comprobar("cargar_validacion de una ronda sin evaluar",
                  cargar_validacion(carpeta, 2), None)

        print("\nGráfica 2 · nota por acción")
        partida = notas_por_accion(cargar_validacion(carpeta, 0))
        mejor = notas_por_accion(cargar_validacion(carpeta, 1))
        comprobar("acciones en el orden de esquemas.ACCIONES",
                  partida.index.tolist(), esquemas.ACCIONES)
        comprobar("partida: nota media por acción", partida["mean"].tolist(),
                  [0, 75, 100, 0, 100])
        comprobar("mejor: nota media por acción", mejor["mean"].tolist(),
                  [100, 50, 100, 0, 100])
        comprobar("casos por acción", partida["count"].tolist(), [1, 1, 1, 1, 1])
        comprobar("sin casos: tabla vacía en vez de error",
                  notas_por_accion([])["mean"].isna().all(), True)

        print("\nGráfica 3 · fallos por ronda")
        tabla = fallos_por_ronda(historial, carpeta)
        comprobar("ronda 0: 2 acciones incorrectas y 1 respuesta incompleta",
                  (tabla.loc[0, "accion_incorrecta"], tabla.loc[0, "respuesta_incompleta"]),
                  (2, 1))
        comprobar("ronda 1: 1 acción incorrecta y 1 con datos incorrectos",
                  (tabla.loc[1, "accion_incorrecta"], tabla.loc[1, "datos_incorrectos"]),
                  (1, 1))
        comprobar("ronda 2 (sin evaluar): todo NaN, no ceros",
                  bool(tabla.loc[2].isna().all()), True)
        comprobar("ronda 3: el error de la API se cuenta aparte",
                  tabla.loc[3, "error"], 1)
        comprobar("cada ronda evaluada suma sus 5 casos (con los ok)",
                  tabla.drop(index=2).sum(axis=1).tolist(), [5, 5, 5])

        print("\nFicheros")
        rutas = generar_graficas(carpeta)
        comprobar("3 PNG en graficas/", [r.name for r in rutas if r.stat().st_size > 0],
                  NOMBRES_FICHEROS)
        comprobar("...dentro de la carpeta de la ejecución",
                  {r.parent for r in rutas}, {carpeta / "graficas"})

    with tempfile.TemporaryDirectory() as tmp:
        try:
            cargar_historial(tmp)
            obtenido = "sin error"
        except SinHistorialError:
            obtenido = "SinHistorialError"
        comprobar("carpeta sin historial.csv → error claro", obtenido, "SinHistorialError")

    print()
    if fallos:
        print(f"❌ {fallos} comprobación(es) fallida(s)")
        sys.exit(1)
    print("✅ Todas las comprobaciones correctas")


if __name__ == "__main__":
    _autocomprobacion()
