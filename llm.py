"""Única puerta de entrada a la API de OpenAI.

Ningún otro módulo habla con OpenAI directamente: todos llaman a `llamar()`.
Así, si cambia el modelo, la API o la forma de reintentar, se toca solo aquí.
"""

import json
import time

import openai
from openai import OpenAI

import config

MAX_REINTENTOS = 5  # esperas: 1, 2, 4, 8 y 16 segundos


class FaltaClaveError(RuntimeError):
    """No hay clave de API en el fichero .env."""


_cliente = None  # se crea la primera vez que hace falta y se reutiliza


def _obtener_cliente():
    global _cliente
    if _cliente is None:
        if not config.OPENAI_API_KEY:
            raise FaltaClaveError(
                "Falta la clave de API. Rellena OPENAI_API_KEY en el fichero .env"
            )
        # max_retries=0: la librería no reintenta por su cuenta; solo actúan
        # nuestros reintentos (si no, se multiplicarían: 3 × 6 intentos).
        _cliente = OpenAI(api_key=config.OPENAI_API_KEY, max_retries=0)
    return _cliente


def _es_reintentable(error):
    """¿Merece la pena volver a intentarlo tras este error?"""
    if isinstance(error, openai.RateLimitError):
        # Un 429 por "sin saldo" no se arregla esperando.
        return getattr(error, "code", None) != "insufficient_quota"
    # 5xx (fallo del servidor) y problemas de red / tiempo agotado.
    return isinstance(error, (openai.InternalServerError, openai.APIConnectionError))


def llamar(modelo, razonamiento, system, user, esquema=None):
    """Manda un mensaje al modelo y devuelve su respuesta.

    - modelo: p. ej. "gpt-6-luna"
    - razonamiento: cuánto "piensa" antes de responder ("low", "medium"
      o "high"; los valores admitidos dependen del modelo)
    - system: instrucciones de comportamiento (el prompt que optimizamos)
    - user: los datos concretos de esta llamada (hotel + correo)
    - esquema: si se pasa (ver esquemas.py), se obliga al modelo a responder
      con un JSON que lo cumple y se devuelve ya convertido en dict.
      Si no, se devuelve el texto tal cual (str).
    """
    peticion = {
        "model": modelo,
        "reasoning_effort": razonamiento,
        "messages": [
            {"role": "system", "content": system},
            {"role": "user", "content": user},
        ],
    }
    if esquema is not None:
        peticion["response_format"] = {"type": "json_schema", "json_schema": esquema}

    cliente = _obtener_cliente()
    for intento in range(MAX_REINTENTOS + 1):
        try:
            respuesta = cliente.chat.completions.create(**peticion)
            break
        except openai.APIError as error:
            if intento == MAX_REINTENTOS or not _es_reintentable(error):
                raise
            espera = 2 ** intento  # 1, 2, 4, 8, 16
            print(f"   ⚠️  {type(error).__name__}: reintento {intento + 1}/"
                  f"{MAX_REINTENTOS} en {espera} s...")
            time.sleep(espera)

    mensaje = respuesta.choices[0].message
    if mensaje.content is None:
        # El modelo se ha negado a responder o se ha quedado sin espacio.
        motivo = mensaje.refusal or respuesta.choices[0].finish_reason
        raise RuntimeError(f"El modelo no devolvió contenido ({motivo})")

    if esquema is None:
        return mensaje.content
    # Si se queda sin espacio a mitad de respuesta, el JSON llega cortado.
    # Se convierte en RuntimeError para que el evaluador lo trate como un
    # fallo de ese caso (nota 0) y no pare toda la ejecución.
    if respuesta.choices[0].finish_reason == "length":
        raise RuntimeError("El modelo se quedó sin espacio y el JSON está incompleto")
    try:
        return json.loads(mensaje.content)
    except json.JSONDecodeError as error:
        raise RuntimeError(f"El modelo devolvió un JSON no válido ({error})") from error
