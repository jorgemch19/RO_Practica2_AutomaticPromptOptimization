"""JSON Schema de las salidas que obligamos a devolver al modelo.

Se usan con *structured outputs* (`strict: true`): la API garantiza que la
respuesta cumple el esquema. Reglas del modo estricto:
  - todos los campos van en `required` (los que no aplican, a null o lista vacía);
  - `additionalProperties: false` en cada objeto (no se admiten campos extra);
  - un campo que puede faltar se declara como `["tipo", "null"]`.
"""

ACCIONES = ["reservar", "pedir_datos", "rechazar", "pasar_a_humano", "ignorar"]
HABITACIONES = ["individual", "doble", "familiar"]
CAMPOS_FALTAN = ["entrada", "salida", "personas", "nombre"]
MOTIVOS = [
    # para rechazar
    "sin_disponibilidad", "estancia_maxima", "mascota_no_permitida", "sin_antelacion",
    # para pasar_a_humano
    "grupo", "queja", "factura", "otro",
]

ESQUEMA_RECEPCIONISTA = {
    "name": "respuesta_recepcionista",
    "strict": True,
    "schema": {
        "type": "object",
        "properties": {
            "accion": {
                "type": "string",
                "enum": ACCIONES,
            },
            "datos": {
                "type": "object",
                "properties": {
                    "habitacion": {
                        "type": ["string", "null"],
                        "enum": HABITACIONES + [None],
                    },
                    "entrada": {
                        "type": ["string", "null"],
                        "description": "Fecha de entrada en formato AAAA-MM-DD",
                    },
                    "salida": {
                        "type": ["string", "null"],
                        "description": "Fecha de salida en formato AAAA-MM-DD",
                    },
                    "personas": {"type": ["integer", "null"]},
                    "nombre": {"type": ["string", "null"]},
                    "mascota": {"type": ["boolean", "null"]},
                    "faltan": {
                        "type": "array",
                        "items": {"type": "string", "enum": CAMPOS_FALTAN},
                    },
                    "motivo": {
                        "type": ["string", "null"],
                        "enum": MOTIVOS + [None],
                    },
                },
                "required": [
                    "habitacion", "entrada", "salida", "personas",
                    "nombre", "mascota", "faltan", "motivo",
                ],
                "additionalProperties": False,
            },
            "respuesta": {
                "type": "string",
                "description": "Texto del correo de respuesta para el cliente",
            },
        },
        "required": ["accion", "datos", "respuesta"],
        "additionalProperties": False,
    },
}
