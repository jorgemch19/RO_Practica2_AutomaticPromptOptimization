"""Única puerta de entrada a la API de OpenAI.

Ningún otro módulo habla con OpenAI directamente: todos llaman a `llamar()`.
Así, si cambia el modelo, la API o la forma de reintentar, se toca solo aquí.
"""

from openai import OpenAI

import config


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
        # max_retries=0: la librería no reintenta por su cuenta. En la fase 1B
        # añadiremos nuestros propios reintentos y así no se multiplican.
        _cliente = OpenAI(api_key=config.OPENAI_API_KEY, max_retries=0)
    return _cliente


def llamar(modelo, razonamiento, system, user):
    """Manda un mensaje al modelo y devuelve su respuesta como texto.

    - modelo: p. ej. "gpt-5-nano"
    - razonamiento: cuánto "piensa" antes de responder ("minimal", "low",
      "medium" o "high")
    - system: instrucciones de comportamiento (el prompt que optimizamos)
    - user: los datos concretos de esta llamada (hotel + correo)
    """
    respuesta = _obtener_cliente().chat.completions.create(
        model=modelo,
        reasoning_effort=razonamiento,
        messages=[
            {"role": "system", "content": system},
            {"role": "user", "content": user},
        ],
    )
    return respuesta.choices[0].message.content
