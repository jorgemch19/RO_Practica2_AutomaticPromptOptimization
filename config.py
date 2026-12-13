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
# Dic. 2026: OpenAI retiró la familia GPT-5 el 11/12/2026. Se usan sus
# sustitutos oficiales: gpt-5-nano → gpt-6-luna y gpt-5 → gpt-6.2-sol.
# Las ejecuciones guardadas en ejecuciones/ se hicieron con gpt-5-nano y gpt-5.
MODELO_RECEPCIONISTA = os.getenv("MODELO_RECEPCIONISTA", "gpt-6-luna")
MODELO_JUEZ = os.getenv("MODELO_JUEZ", "gpt-6-luna")
# Fase 7: el generador pasa de gpt-5-mini a gpt-5 (1 llamada por ronda: encarece
# poco y es donde más se nota la calidad del prompt).
MODELO_GENERADOR = os.getenv("MODELO_GENERADOR", "gpt-6.2-sol")

# Fase 7: "low" en vez de "minimal". Con "minimal" el recepcionista elige la
# acción casi sin pensar y ningún prompt lo arregla (v1 23,0 → prompt mejorado
# 26,6); con "low", 55,7 → 78,7 con los mismos dos prompts.
RAZONAMIENTO_RECEPCIONISTA = os.getenv("RAZONAMIENTO_RECEPCIONISTA", "low")
RAZONAMIENTO_JUEZ = os.getenv("RAZONAMIENTO_JUEZ", "medium")
RAZONAMIENTO_GENERADOR = os.getenv("RAZONAMIENTO_GENERADOR", "high")

# --- Parámetros del bucle de optimización (especificación, sección 10) ----
UMBRAL = 90                 # nota media en validación para terminar
MEJORA_MINIMA = 2           # puntos sobre el mejor para aceptar un prompt nuevo
MAX_RONDAS_SIN_MEJORA = 3   # rondas seguidas sin mejora para parar
MAX_RONDAS = 5              # rondas como máximo

# --- Longitud de los prompts generados (especificación, sección 9) --------
# Fase 7: se le piden como máximo 800 palabras (para que quepan las 7
# secciones y los ejemplos), pero SIN límite duro: si se pasa, el prompt se
# evalúa igual y solo queda un aviso en decision.json. Pedirle versiones más
# cortas le obligaba a recortar reglas que funcionaban.
PALABRAS_PEDIDAS = 800      # lo que se le pide al generador (si se pasa, solo aviso)
MAX_PALABRAS_PROMPT = None  # límite duro desactivado; con un número, se pide otra versión
INTENTOS_GENERADOR = 3      # solo con límite duro: versiones como máximo

# --- Carpetas -------------------------------------------------------------
CARPETA_CASOS = RAIZ / "casos"
CARPETA_PROMPTS = RAIZ / "prompts"
CARPETA_EJECUCIONES = RAIZ / "ejecuciones"
