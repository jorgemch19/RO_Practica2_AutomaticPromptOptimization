"""Configuración del proyecto.

Lee las variables del fichero .env (clave de API, modelos y razonamiento de
cada papel) y define los parámetros fijos del bucle de optimización.
El resto de módulos importan de aquí: así la configuración vive en un solo sitio.
"""

import os
from pathlib import Path

from dotenv import load_dotenv

# Carpeta donde está este fichero = raíz del proyecto.
# Usarla como base hace que las rutas funcionen ejecutes desde donde ejecutes.
RAIZ = Path(__file__).resolve().parent

# Carga .env en las variables de entorno del proceso (si existe).
load_dotenv(RAIZ / ".env")

# --- Clave de API ---------------------------------------------------------
OPENAI_API_KEY = os.getenv("OPENAI_API_KEY", "").strip()

# --- Modelo y razonamiento de cada papel ----------------------------------
MODELO_RECEPCIONISTA = os.getenv("MODELO_RECEPCIONISTA", "gpt-5-nano")
MODELO_JUEZ = os.getenv("MODELO_JUEZ", "gpt-5-nano")
MODELO_GENERADOR = os.getenv("MODELO_GENERADOR", "gpt-5-mini")

RAZONAMIENTO_RECEPCIONISTA = os.getenv("RAZONAMIENTO_RECEPCIONISTA", "minimal")
RAZONAMIENTO_JUEZ = os.getenv("RAZONAMIENTO_JUEZ", "medium")
RAZONAMIENTO_GENERADOR = os.getenv("RAZONAMIENTO_GENERADOR", "high")

# --- Parámetros del bucle de optimización (especificación, sección 10) ----
UMBRAL = 90                 # nota media en validación para terminar
MEJORA_MINIMA = 2           # puntos sobre el mejor para aceptar un prompt nuevo
MAX_RONDAS_SIN_MEJORA = 3   # rondas seguidas sin mejora para parar
MAX_RONDAS = 5              # rondas como máximo

# --- Longitud de los prompts generados (especificación, sección 9) --------
PALABRAS_PEDIDAS = 400      # lo que se le pide al generador (si se pasa, solo aviso)
MAX_PALABRAS_PROMPT = 500   # límite duro: por encima, se pide otra versión
INTENTOS_GENERADOR = 3      # versiones como máximo; si ninguna cabe, se descarta

# --- Carpetas -------------------------------------------------------------
CARPETA_CASOS = RAIZ / "casos"
CARPETA_PROMPTS = RAIZ / "prompts"
CARPETA_EJECUCIONES = RAIZ / "ejecuciones"
