"""Construye el mensaje de usuario que recibe el recepcionista.

Es el texto fijo de la sección 3.2 de la especificación (hoy, hotel, normas
y ocupación) más el correo del caso. Va en el mensaje de *usuario*, no en el
system prompt: así el generador nunca puede cambiar las reglas del hotel.
"""

DATOS_HOTEL = """\
Hoy es martes 1 de diciembre de 2026.

HOTEL (tipos de habitación; cada habitación se reserva entera para un solo grupo)
- Individual: hay 1 habitación de este tipo. Capacidad de cada una: 1 persona.
- Doble: hay 3 habitaciones de este tipo. Capacidad de cada una: 2 personas. Admite mascotas.
- Familiar: hay 2 habitaciones de este tipo. Capacidad de cada una: 4 personas.
Normas:
- Estancia máxima de 14 noches.
- Mascotas solo en habitaciones dobles.
- Reservas con al menos 1 día de antelación.
- Más de 4 personas, o una petición de más de una habitación: lo gestiona una persona.

OCUPACIÓN (noches sin habitaciones libres de ese tipo; el resto de diciembre está libre)
- Individual: 10, 11 y 12 de diciembre
- Doble: 19, 20 y 21 de diciembre
- Familiar: 24, 25, 26 y 27 de diciembre"""


def mensaje_usuario(caso):
    """Devuelve el texto completo del mensaje de usuario para un caso."""
    correo = caso["correo"]
    return (
        f"{DATOS_HOTEL}\n"
        f"\n"
        f"CORREO\n"
        f"De: {correo['de']}\n"
        f"Asunto: {correo['asunto']}\n"
        f"{correo['cuerpo']}"
    )
