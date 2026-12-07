# Aprendizaje

Conceptos nuevos que aparecen en cada fase, explicados con el código del proyecto.

---

## Fase 1A · Montaje y conexión con OpenAI

### Entorno virtual (`.venv`)
Es una copia aislada de Python, solo para este proyecto. Las librerías que se instalan en él no se mezclan con las de otros proyectos ni con el Python del sistema. Para usarlo hay dos opciones:
- **Activarlo** en PowerShell con `.venv\Scripts\Activate.ps1`. A partir de ahí, `python` y `pip` son los del entorno y aparece `(.venv)` al principio de la línea.
- **Llamarlo directamente**, sin activar: `.venv\Scripts\python.exe main.py ping`.

### `requirements.txt` y `pip`
Es la lista de librerías que necesita el proyecto. Con `pip install -r requirements.txt` se instalan todas de una vez, en cualquier ordenador. `openai>=1.99` significa "esta versión o una más nueva".

### Variables de entorno y `.env`
Una **variable de entorno** es un valor con nombre que el sistema operativo le pasa al programa (por ejemplo, `OPENAI_API_KEY`). El fichero `.env` las reúne en un solo sitio, y la librería `python-dotenv` las carga con `load_dotenv()`. Después se leen con `os.getenv("NOMBRE", valor_por_defecto)`.
- Así la clave secreta **no está en el código**, y `.env` está en `.gitignore`, de modo que nunca se sube a git.
- `.env.example` es la plantilla sin secretos, y esa sí se sube.
- Si una variable ya existe en el sistema, `load_dotenv()` no la sobrescribe. Así hicimos la prueba con una clave falsa sin tocar el `.env`.

### `config.py`: la configuración en un solo sitio
Los demás módulos hacen `import config` y usan `config.MODELO_JUEZ`, `config.UMBRAL`, etc. Si hay que cambiar un valor, se cambia solo aquí. Las rutas se calculan a partir de `Path(__file__).parent`, la carpeta del propio fichero, para que el programa funcione aunque lo lances desde otra carpeta.

### El cliente de la API (`llm.py`)
`OpenAI(api_key=...)` crea un **cliente**: el objeto que sabe hacer peticiones HTTPS a los servidores de OpenAI. Cada llamada es `client.chat.completions.create(...)` con:
- `model`: qué modelo responde (`gpt-5-nano`).
- `messages`: la conversación, que aquí son dos mensajes:
  - **`system`**: *cómo comportarse*. Es el prompt que vamos a optimizar.
  - **`user`**: *los datos de este caso* (hotel + correo). Es fijo.
- `reasoning_effort`: cuánto "piensa" el modelo antes de contestar (`minimal`, `low`, `medium` o `high`). Pensar más da mejores respuestas, pero es más lento y más caro.

La respuesta llega en `respuesta.choices[0].message.content`.

El cliente se crea **una sola vez** (variable `_cliente`) y se reutiliza. La guía baja inicial (`_`) indica "uso interno de este módulo".

### Errores propios y mensajes claros
`FaltaClaveError` es una excepción nuestra. `llm.py` la lanza si no hay clave, y `main.py` la captura con `try/except` para mostrar un mensaje en una línea en lugar de una traza larga. Hacemos lo mismo con `openai.AuthenticationError`, el error que da OpenAI cuando la clave no es válida (código HTTP 401).

### `argparse` y subcomandos
`argparse` lee lo que escribes después de `python main.py`. Cada **subcomando** (`ping`, y más adelante `responder`, `evaluar`...) tiene asociada su función con `set_defaults(funcion=...)`, y `main()` solo hace `args.funcion(args)`. Gratis: `python main.py -h` muestra la ayuda.

### UTF-8 en la consola de Windows
`sys.stdout.reconfigure(encoding="utf-8")` obliga a escribir en UTF-8, para que tildes, eñes y emojis (✅ ❌) no salgan rotos en la terminal de Windows.
