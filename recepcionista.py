"""El recepcionista: lee un caso y devuelve su decisión en JSON."""

import config
import esquemas
import hotel
import llm

PROMPT_V1 = config.CARPETA_PROMPTS / "recepcionista_v1.txt"


def cargar_prompt(ruta=PROMPT_V1):
    """Lee un system prompt de un fichero de texto."""
    return open(ruta, encoding="utf-8").read().strip()


def responder(prompt, caso):
    """Pasa el correo del caso al modelo y devuelve su JSON como dict.

    - prompt: el system prompt (texto), el que se va optimizando
    - caso: un caso de casos/*.json
    """
    return llm.llamar(
        modelo=config.MODELO_RECEPCIONISTA,
        razonamiento=config.RAZONAMIENTO_RECEPCIONISTA,
        system=prompt,
        user=hotel.mensaje_usuario(caso),
        esquema=esquemas.ESQUEMA_RECEPCIONISTA,
    )
