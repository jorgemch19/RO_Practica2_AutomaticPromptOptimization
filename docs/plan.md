# Plan de construcción · Versión 1

> Basado en `especificacion.md`. Cada fase termina en algo que **puedes ejecutar y comprobar**, y se construye sobre la anterior sin dejar piezas sueltas.
> El seguimiento de tareas está en `todo.md`.

**Resumen de fases**
| Fase | Resultado que puedes probar | Comando |
|---|---|---|
| 1 | **Versión mínima que funciona:** proyecto montado y el recepcionista contesta un correo con un JSON válido | `python main.py responder E01` |
| 2 | Nota por código de un prompt sobre un conjunto, guardada en disco | `python main.py evaluar validacion` |
| 3 | Nota completa (código + juez) con explicación de cada fallo | `python main.py evaluar validacion` |
| 4 | Una ronda de optimización: análisis → prompt nuevo → ¿aceptado? | `python main.py ronda` |
| 5 | El bucle completo con condiciones de parada y test final | `python main.py` |
| 6 | Gráficas y prompt final listos para la memoria | `python main.py` (o `python main.py graficas <carpeta>`) |

---

## Fase 1 · Versión mínima que funciona: un correo → un JSON

**Objetivo:** montar el proyecto y conseguir que el recepcionista lea un caso y devuelva el JSON de la especificación, siempre con la forma correcta.

**Ficheros:** `requirements.txt`, `.env`, `.gitignore`, `config.py`, `llm.py`, `hotel.py`, `esquemas.py`, `prompts/recepcionista_v1.txt`, `recepcionista.py`, `main.py`.

**Tareas · preparación**
1. Crear la carpeta del proyecto y un entorno virtual. Copiar dentro la carpeta `casos/`.
2. `requirements.txt` con `openai`, `python-dotenv`, `pandas`, `matplotlib`, e instalarlo.
3. `.env` con la clave y los modelos/razonamiento de cada papel (sección 11 de la especificación). `.gitignore` con `.env` y `ejecuciones/`.
4. `config.py`: lee el `.env` y define los parámetros del bucle (umbral 90, mejora mínima 2, 3 rondas sin mejora, máximo 5).
5. `llm.py`: función `llamar(modelo, razonamiento, system, user)` básica.
6. `main.py ping`: una llamada sencilla al modelo para comprobar que la clave funciona.

**Tareas · recepcionista**
1. `hotel.py`: función que construye el **mensaje de usuario** (sección 3.2) a partir de un caso: hoy, hotel, normas, ocupación y el correo.
2. `esquemas.py`: **JSON Schema formal** de la salida del recepcionista (enums de `accion`, `habitacion`, `motivo`, `faltan`; campos que pueden ser `null`; `additionalProperties: false`; todos los campos en `required`).
3. `llm.py`: añadir llamadas con **structured outputs** (`json_schema`, `strict: true`) y **reintentos** con espera creciente ante 429/5xx (máx. 5). Devuelve el JSON ya convertido en diccionario.
4. `prompts/recepcionista_v1.txt` con el prompt mínimo de la especificación.
5. `recepcionista.py`: `responder(prompt, caso) -> dict` (usa el modelo y razonamiento del recepcionista).
6. `main.py responder <id>`: busca el caso en los tres ficheros, llama al recepcionista e imprime el correo, el JSON del modelo y el JSON ideal uno al lado del otro.

**Cómo probarlo:** `python main.py ping` responde sin errores. Después, `python main.py responder E01`, `... E15`, `... E19` → los tres devuelven un JSON válido con la forma del esquema (aunque la decisión no sea la correcta todavía).

---

## Fase 2 · Evaluación por código sobre un conjunto

**Objetivo:** pasar un prompt por un conjunto de casos y obtener su nota (parte de código: 75 puntos), guardando los resultados.

**Ficheros:** `evaluador.py`, `resultados.py`, cambios en `main.py`.

**Tareas**
1. `evaluador.py` · `nota_codigo(salida, ideal)`:
   - Acción incorrecta → 0 en todo el caso.
   - Acción correcta → 40 + datos (35) según la tabla de la sección 7.
   - Normalización: nombre sin mayúsculas, sin tildes y sin espacios sobrantes; `faltan` sin importar el orden; resto de campos tal cual.
   - Tipo de fallo: `ok`, `accion_incorrecta` (con "ideal→modelo"), `datos_incorrectos` (con los campos que fallan).
2. Si la llamada al modelo falla tras los reintentos → caso con nota 0 y tipo `error`, guardando el mensaje.
3. De momento la respuesta (25 puntos) se puntúa siempre con 25 (provisional hasta la fase 3) para que la nota ya sea sobre 100.
4. `resultados.py`: crea `ejecuciones/<fecha_hora>/` y guarda `resultados_<conjunto>.json` (por caso: id, salida del modelo, nota, tipo de fallo).
5. `main.py evaluar <conjunto> [--prompt fichero]`: evalúa con el prompt v1 (o el indicado), muestra una línea por caso y la media.

**Cómo probarlo:** `python main.py evaluar validacion` → 15 líneas con la nota de cada caso, la media del v1 y una carpeta en `ejecuciones/` con el JSON de resultados. Comprobar a mano 2-3 casos para ver que la nota cuadra.

---

## Fase 3 · Juez LLM: nota completa

**Objetivo:** sustituir los 25 puntos provisionales por la nota real del juez.

**Ficheros:** `prompts/juez.txt`, cambios en `esquemas.py` y `evaluador.py`.

**Tareas**
1. `prompts/juez.txt`: instrucciones del juez (qué recibe, cómo decide si cada punto está cumplido, qué cuenta como "inventa", formato de salida).
2. `esquemas.py`: esquema del juez (`puntos[{punto, cumplido}]`, `inventa`, `explicacion`).
3. `evaluador.py` · `nota_juez(caso, salida)`: llama al juez con los datos del hotel, el correo, la acción ideal, `debe_mencionar` y la `respuesta` del modelo. Calcula 25 × cumplidos / total, o 0 si inventa.
4. No llamar al juez si la acción es incorrecta (el caso ya vale 0) ni en `ignorar` (25 directos).
5. Añadir los tipos de fallo `respuesta_incompleta` y `dato_inventado`, y guardar la explicación del juez en los resultados.

**Cómo probarlo:** `python main.py evaluar validacion` → nota completa por caso, con la explicación del juez en los que pierden puntos de respuesta. Leer 2-3 explicaciones para ver que tienen sentido.

---

## Fase 4 · Una ronda de optimización

**Objetivo:** a partir del prompt v1, generar un prompt nuevo con los fallos de entrenamiento y decidir si se acepta.

**Ficheros:** `analizador.py`, `prompts/generador.txt`, `generador.py`, cambios en `main.py` y `resultados.py`.

**Tareas**
1. `analizador.py` · `analizar(resultados_entreno)`: nota media, resumen de fallos por tipo (de más a menos frecuente), puntos fuertes y hasta 3 ejemplos por tipo de fallo (sección 8).
2. `prompts/generador.txt`: instrucciones del generador con sus 5 reglas (sección 9).
3. `generador.py` · `generar(prompt_actual, analisis) -> str`: devuelve el texto del prompt nuevo (modelo y razonamiento del generador).
4. `main.py ronda`:
   - evalúa el v1 en validación (ronda 0),
   - evalúa el v1 en entrenamiento, analiza y genera el v2,
   - evalúa el v2 en validación y dice si se acepta (≥ +2) o se descarta.
5. Guardar en `ejecuciones/<fecha_hora>/ronda_0/` y `ronda_1/`: `prompt.txt`, resultados, `analisis.json`.

**Cómo probarlo:** `python main.py ronda` → muestra el análisis, el prompt v2 completo y su nota en validación comparada con la del v1. Leer el v2: debe ser un prompt profesional, con normas generales y sin nombres ni fechas de los correos.

---

## Fase 5 · Bucle completo

**Objetivo:** repetir rondas automáticamente hasta cumplir una condición de parada y medir el mejor prompt en test.

**Ficheros:** `orquestador.py`, cambios en `main.py` y `resultados.py`.

**Tareas**
1. `orquestador.py`: el bucle de la sección 10 (parte siempre del mejor; acepta con ≥ +2; para con umbral 90, 3 rondas sin mejora o 5 rondas).
2. Una carpeta `ronda_N/` por ronda y `historial.csv` (ronda, nota_entreno, nota_validacion, aceptado).
3. Al terminar: evaluar el mejor prompt en **test**, guardar `resultados_test.json` y `prompt_final.txt`.
4. Salida por consola como en la sección 13 (una línea por ronda con ✅/❌ y la línea final con el motivo de parada, la mejor ronda y la nota de test).
5. `main.py` sin argumentos lanza el bucle completo.

**Cómo probarlo:** `python main.py` → se ve la evolución ronda a ronda hasta que para, con el motivo. En `ejecuciones/` quedan todas las rondas, el historial, el prompt final y el resultado de test.

---

## Fase 6 · Gráficas y cierre

**Objetivo:** dejar los resultados listos para la memoria.

**Ficheros:** `graficas.py`, `README.md`, cambios en `main.py`.

**Tareas**
1. `graficas.py` con las 3 gráficas de la sección 13, leyendo `historial.csv` y los resultados de cada ronda:
   1. nota en validación por ronda (aceptados y descartados),
   2. nota por tipo de acción, v1 frente al mejor prompt,
   3. número de fallos por tipo en cada ronda.
2. Generarlas automáticamente al final del bucle y también con `python main.py graficas <carpeta>` para una ejecución anterior.
3. `README.md`: instalación, `.env`, comandos y dónde mirar los resultados.
4. Ejecución completa de principio a fin y guardar esa carpeta como resultado para la memoria.

**Cómo probarlo:** `python main.py graficas ejecuciones/<carpeta>` → aparecen las 3 PNG en `graficas/`. Abrirlas y comprobar que cuadran con el `historial.csv`.

---

## Después de la V1 (fuera de este plan)
- **V2:** alojar el programa en una máquina virtual para que el profesor lo ejecute con tus credenciales (clave de API propia para eso y límite de gasto).
- Mejoras opcionales: llamadas en paralelo, población de prompts, juez de otro modelo.
