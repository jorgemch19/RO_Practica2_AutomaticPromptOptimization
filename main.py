"""Punto de entrada del programa.

Uso:
    python main.py ping     comprueba que la clave de API funciona
"""

import argparse
import sys

import openai

import config
import llm


def comando_ping(args):
    print(f"Llamando a {config.MODELO_RECEPCIONISTA} "
          f"(razonamiento: {config.RAZONAMIENTO_RECEPCIONISTA})...")
    texto = llm.llamar(
        modelo=config.MODELO_RECEPCIONISTA,
        razonamiento=config.RAZONAMIENTO_RECEPCIONISTA,
        system="Responde con una sola palabra.",
        user="Di 'pong'.",
    )
    print(f"Respuesta del modelo: {texto}")
    print("✅ La clave funciona y la API responde.")


def crear_parser():
    parser = argparse.ArgumentParser(
        description="Recepcionista de hotel que optimiza su propio prompt."
    )
    subcomandos = parser.add_subparsers(dest="comando", required=True)

    p_ping = subcomandos.add_parser("ping", help="comprueba la conexión con OpenAI")
    p_ping.set_defaults(funcion=comando_ping)

    return parser


def main():
    # La consola de Windows no usa UTF-8 por defecto: sin esto, tildes y
    # emojis pueden salir mal o dar error al imprimir.
    sys.stdout.reconfigure(encoding="utf-8")

    args = crear_parser().parse_args()
    try:
        args.funcion(args)
    except llm.FaltaClaveError as error:
        print(f"❌ {error}")
        sys.exit(1)
    except openai.AuthenticationError:
        print("❌ OpenAI rechaza la clave. Revisa OPENAI_API_KEY en el fichero .env")
        sys.exit(1)


if __name__ == "__main__":
    main()
