# Arquitectura · Recepcionista de hotel que optimiza su propio prompt

> Documento de referencia antes de programar. Resume **qué tecnologías** usamos, **para qué** sirve cada una y **cómo se comunican** las piezas.
> El detalle funcional está en [docs/especificacion.md](docs/especificacion.md) y el orden de construcción en [docs/plan.md](docs/plan.md).

---

## 1. La idea en una frase

Un programa en **Python** que se ejecuta en tu ordenador, lee correos de prueba desde **ficheros JSON**, se los manda a un modelo de **OpenAI** con un *system prompt*, puntúa lo que contesta y le pide a **otro uso del mismo modelo** que reescriba el prompt para que lo haga mejor. Todo queda guardado en **ficheros** (JSON, CSV, TXT, PNG).

No hay servidor web, ni base de datos, ni interfaz gráfica: es un **programa de consola** que hace llamadas HTTP a una API externa.

---

## 2. Tecnologías y para qué sirve cada una

| Tecnología | Qué es | Para qué la usamos | Dónde aparece |
|---|---|---|---|
| **Python 3** | Lenguaje de programación | Todo el programa | Todos los `.py` |
| **venv** (`.venv/`) | Entorno virtual de Python | Que las librerías del proyecto no se mezclen con las del sistema | Carpeta `.venv/` (ya creada) |
| **pip + `requirements.txt`** | Gestor de paquetes y lista de dependencias | Instalar siempre las mismas librerías con un comando | `requirements.txt` |
| **API de OpenAI** (modelo `gpt-5-nano`) | Servicio en la nube al que se le manda texto y devuelve texto | Hace los **3 papeles con IA**: recepcionista, juez y generador | Solo a través de `llm.py` |
| **Librería `openai`** | SDK oficial en Python para hablar con esa API | Evita montar las peticiones HTTP a mano | `llm.py` |
| **Structured outputs + JSON Schema** | Función de la API que **obliga** al modelo a responder con un JSON de una forma concreta | Que el recepcionista y el juez **siempre** devuelvan un JSON válido (nunca texto suelto) | `esquemas.py` + `llm.py` |
| **Parámetro de razonamiento** (`reasoning_effort`) | Cuánto "piensa" el modelo antes de responder | `minimal` para el recepcionista (rápido y barato), `medium` para el juez, `high` para el generador | `.env` → `config.py` → `llm.py` |
| **`.env` + `python-dotenv`** | Fichero de variables secretas y la librería que lo lee | Guardar la **clave de API** y los modelos **fuera del código** (y fuera de git) | `.env` → `config.py` |
| **JSON** (módulo `json`, de serie) | Formato de texto para datos estructurados | Casos de prueba (entrada) y resultados de cada evaluación (salida) | `casos/`, `ejecuciones/` |
| **CSV + `pandas`** | Tabla en texto y librería para manejar tablas | `historial.csv` con la nota por ronda; leerlo cómodamente para las gráficas | `resultados.py`, `graficas.py` |
| **`matplotlib`** | Librería de gráficas | Las 3 gráficas PNG para la memoria | `graficas.py` |
| **Ficheros `.txt`** | Texto plano | Los prompts (v1, juez, generador y cada prompt nuevo) | `prompts/`, `ejecuciones/.../prompt.txt` |
| **Git** | Control de versiones | Historial del código; `.gitignore` deja fuera `.env`, `.venv` y `ejecuciones/` | Repositorio |

> **Una sola tecnología externa de verdad:** la API de OpenAI. Todo lo demás corre en tu máquina.

---

## 3. Esquema general

```
                          ┌───────────────────────────┐
                          │          .env             │  clave de API, modelos,
                          │  (secreto, fuera de git)  │  nivel de razonamiento
                          └─────────────┬─────────────┘
                                        │ python-dotenv
                                        ▼
┌──────────────┐               ┌─────────────────┐
│   Usuario    │  comandos     │    main.py      │  punto de entrada
│  (terminal)  │ ────────────▶ │  ping/responder │  (lee los argumentos
└──────────────┘               │  evaluar/ronda/ │   y llama al módulo
       ▲                       │  graficas/(todo)│   que toca)
       │ texto por consola     └────────┬────────┘
       └────────────────────────────────┤
                                        ▼
                               ┌─────────────────┐       ┌──────────────┐
                               │ orquestador.py  │──────▶│  config.py   │ umbral 90, +2,
                               │ (bucle de       │       │              │ 3 sin mejora,
                               │  rondas)        │       └──────────────┘ máx. 5 rondas
                               └──┬───┬───┬───┬──┘
          ┌───────────────────────┘   │   │   └───────────────────────┐
          ▼                           ▼   ▼                           ▼
┌──────────────────┐   ┌──────────────────┐   ┌──────────────┐   ┌──────────────┐
│ recepcionista.py │   │   evaluador.py   │   │analizador.py │   │ generador.py │
│ caso → JSON      │   │ código + juez    │   │ fallos →     │   │ prompt +     │
│                  │   │ → nota 0-100     │   │ análisis     │   │ análisis →   │
│ usa: hotel.py    │   │ usa: hotel.py    │   │ (sin IA)     │   │ prompt nuevo │
│      esquemas.py │   │      esquemas.py │   │              │   │              │
└────────┬─────────┘   └────────┬─────────┘   └──────────────┘   └──────┬───────┘
         │                      │ (solo la parte del juez)              │
         └──────────────────────┼───────────────────────────────────────┘
                                ▼
                       ┌─────────────────┐   HTTPS (JSON)   ┌──────────────────────┐
                       │     llm.py      │ ───────────────▶ │   API de OpenAI      │
                       │ única puerta a  │                  │   gpt-5-nano         │
                       │ la API +        │ ◀─────────────── │   (en la nube)       │
                       │ reintentos      │   respuesta      └──────────────────────┘
                       └─────────────────┘

        ┌──────────────────────── DISCO ─────────────────────────────────┐
        │  casos/*.json ──(lectura)──▶ main / orquestador                │
        │  prompts/*.txt ─(lectura)──▶ recepcionista, evaluador, generador│
        │  resultados.py ─(escritura)─▶ ejecuciones/<fecha_hora>/...      │
        │  ejecuciones/... ─(lectura)─▶ graficas.py ─▶ graficas/*.png     │
        └────────────────────────────────────────────────────────────────┘
```

---

## 4. Los módulos: qué hace cada uno y de quién depende

| Módulo | Responsabilidad (una sola cosa) | Usa | ¿Llama a la IA? |
|---|---|---|---|
| `main.py` | Leer el comando de la terminal y lanzar lo que toca | casi todos | No (indirectamente) |
| `config.py` | Cargar `.env` y definir los parámetros del bucle | `python-dotenv` | No |
| `llm.py` | **Única puerta** a OpenAI: construir la petición, pedir JSON con esquema, reintentar ante 429/5xx | `openai`, `config` | **Sí** (es el único) |
| `hotel.py` | Construir el **mensaje de usuario** (hoy, hotel, normas, ocupación + correo) | — | No |
| `esquemas.py` | Definir los **JSON Schema** de la salida del recepcionista y del juez | — | No |
| `recepcionista.py` | `responder(prompt, caso) → dict` | `hotel`, `esquemas`, `llm` | Sí, vía `llm` |
| `evaluador.py` | Dar la nota de un caso: **código** (acción 40 + datos 35) y **juez** (respuesta 25). También evaluar un conjunto entero | `hotel`, `esquemas`, `llm` | Solo el juez |
| `analizador.py` | Convertir los resultados de **entreno** en un resumen de fallos | — | No (es Python puro) |
| `generador.py` | `generar(prompt_actual, análisis) → texto del prompt nuevo` | `llm` | Sí, vía `llm` |
| `resultados.py` | Crear la carpeta de la ejecución y escribir/leer JSON, TXT y CSV | `json`, `csv`/`pandas` | No |
| `orquestador.py` | El **bucle**: evaluar, analizar, generar, aceptar o descartar, parar | todos los anteriores | No (indirectamente) |
| `graficas.py` | Leer una ejecución y dibujar las 3 gráficas | `pandas`, `matplotlib` | No |

**Regla de dependencias:** las flechas van siempre "hacia abajo" (de `main` hacia `llm`). Ningún módulo de abajo importa a uno de arriba. Así cada pieza se puede probar sola, que es justo lo que hace cada fase del plan.

```
main.py
  └── orquestador.py
        ├── recepcionista.py ──┬── hotel.py
        │                      ├── esquemas.py
        │                      └── llm.py ── config.py ── .env
        ├── evaluador.py ──────┬── hotel.py
        │                      ├── esquemas.py
        │                      └── llm.py
        ├── analizador.py
        ├── generador.py ───────── llm.py
        └── resultados.py
  └── graficas.py
```

---

## 5. Cómo se comunican las piezas

Hay **cuatro canales** de comunicación, y solo cuatro:

| Canal | Entre quién | Qué viaja | Ejemplo |
|---|---|---|---|
| **1. Llamadas a funciones de Python** | Módulos entre sí (mismo proceso) | Diccionarios (`dict`) y textos (`str`) | `salida = responder(prompt, caso)` |
| **2. HTTPS a la API de OpenAI** | `llm.py` ↔ OpenAI | Petición JSON con modelo, mensajes, razonamiento y esquema; respuesta JSON | ver sección 6 |
| **3. Ficheros en disco** | El programa ↔ `casos/`, `prompts/`, `ejecuciones/` | JSON, TXT, CSV, PNG | `ronda_1/resultados_entreno.json` |
| **4. Variables de entorno** | `.env` → `config.py` | Clave y configuración de modelos | `MODELO_JUEZ=gpt-5-nano` |

### 5.1 Los "contratos": qué forma tienen los datos que se pasan

Como todo son diccionarios, conviene fijar su forma desde el principio:

```
CASO (lo que hay en casos/*.json)
{ id, conjunto, correo: {de, asunto, cuerpo},
  ideal: {accion, datos: {...}, debe_mencionar: [...]} }

SALIDA DEL RECEPCIONISTA (forzada por esquemas.py)
{ accion, datos: {habitacion, entrada, salida, personas,
                  nombre, mascota, faltan, motivo},
  respuesta }

SALIDA DEL JUEZ (forzada por esquemas.py)
{ puntos: [{punto, cumplido}], inventa, explicacion }

RESULTADO DE UN CASO (lo crea evaluador.py, lo guarda resultados.py)
{ id, salida, nota, nota_accion, nota_datos, nota_respuesta,
  tipo_fallo, detalle, explicacion_juez }

ANÁLISIS (lo crea analizador.py, lo lee generador.py)
{ nota_media, fallos_por_tipo: [...], puntos_fuertes: [...],
  ejemplos: {tipo_fallo: [hasta 3 casos]} }
```

### 5.2 Flujo de una ronda de optimización (secuencia)

```
orquestador      recepcionista     evaluador        analizador     generador       llm → OpenAI
    │                  │               │                 │              │                │
    │── por cada caso de ENTRENO (22) ─┼─────────────────┼──────────────┼────────────────│
    │ responder(mejor, caso) ─▶│       │                 │              │                │
    │                  │── llamar(recepcionista, esquema) ────────────────────────────▶ │
    │                  │◀──────────────────────────────────────────────── JSON ─────────│
    │◀──── salida ─────│               │                 │              │                │
    │ evaluar(caso, salida) ──────────▶│ nota por código │              │                │
    │                  │               │── llamar(juez, esquema) ─────────────────────▶ │
    │                  │               │◀──────────────────────────────── JSON ─────────│
    │◀──────────── resultado ──────────│                 │              │                │
    │                                                    │              │                │
    │ analizar(resultados_entreno) ─────────────────────▶│              │                │
    │◀──────────────────────── análisis ─────────────────│              │                │
    │ generar(mejor, análisis) ─────────────────────────────────────────▶│               │
    │                                                                   │── llamar(generador, sin esquema) ▶│
    │◀──────────────────────────────────────────────── prompt nuevo ────│◀──── texto ────│
    │                                                                                    │
    │── por cada caso de VALIDACIÓN (16): igual que arriba con el prompt nuevo ──────────│
    │                                                                                    │
    │ ¿nota_nuevo ≥ nota_mejor + 2?  → sí: mejor = nuevo   /  no: sin_mejora += 1         │
    │ resultados.py guarda ronda_N/ y añade una fila a historial.csv                     │
```

> **Barrera importante:** el generador solo recibe el análisis de **entreno**. Los resultados de validación y test los ve el orquestador para decidir, pero **nunca** llegan al generador. Eso evita que el prompt "memorice" los casos con los que se le mide.

---

## 6. Por dentro de una llamada a la API (`llm.py`)

Es el punto más técnico, así que lo vemos de cerca. Los tres papeles usan la **misma función**; solo cambian el modelo, el razonamiento, los mensajes y si hay esquema o no.

```
              ┌──────────────── llm.llamar(...) ────────────────┐
 modelo ─────▶│                                                 │
 razonamiento▶│  petición = {                                   │
 system ─────▶│    model: "gpt-5-nano",                         │
 user ───────▶│    reasoning_effort: "minimal" | "medium" | ... │
 esquema? ───▶│    messages: [ {role: system, content: ...},    │
              │                {role: user,   content: ...} ],  │
              │    response_format: { type: "json_schema",      │──▶ OpenAI
              │       json_schema: { name, strict: true,        │
              │                      schema: {...} } }          │◀── respuesta
              │  }                                              │
              │                                                 │
              │  ¿error 429 / 5xx?  → esperar 1s, 2s, 4s, 8s,   │
              │                       16s y reintentar (máx. 5) │
              │  ¿otro error?       → se lanza; el evaluador    │
              │                       lo apunta como tipo error │
              │  ¿ok? → json.loads(texto) → dict  (o str si no  │
              │                              hay esquema)       │
              └─────────────────────────────────────────────────┘
```

| Papel | Modelo | Razonamiento | `system` | `user` | Esquema | Devuelve |
|---|---|---|---|---|---|---|
| Recepcionista | `gpt-5-nano` | `minimal` | el prompt que se optimiza | `hotel.py` + correo | sí (recepcionista) | `dict` |
| Juez | `gpt-5-nano` | `medium` | `prompts/juez.txt` | hotel + correo + acción ideal + `debe_mencionar` + respuesta | sí (juez) | `dict` |
| Generador | `gpt-5-nano` | `high` | `prompts/generador.txt` | prompt actual + análisis | no | `str` |

**Conceptos clave:**
- **System prompt vs mensaje de usuario:** el *system* dice **cómo comportarse** (es lo que optimizamos); el *user* trae **los datos** (hotel + correo) y es fijo. Por eso el generador no puede tocar las normas del hotel: ni siquiera están en el texto que reescribe.
- **Structured outputs con `strict: true`:** la API garantiza que la respuesta cumple el esquema (enums, `null` permitidos, sin campos extra). Si el modelo se equivoca, será en el **contenido** (acción o datos), nunca en el **formato**. Eso simplifica muchísimo el evaluador.
- **Espera exponencial (*backoff*):** un 429 significa "vas demasiado rápido"; un 5xx, "fallo del servidor". Reintentar al instante empeora el problema; esperar cada vez el doble lo resuelve. La librería `openai` ya reintenta 2 veces por su cuenta: la configuraremos con `max_retries=0` para que solo actúen **nuestros** reintentos y no se multipliquen.

---

## 7. Lo que se guarda en disco

```
casos/                     ← ENTRADA (solo lectura)
├── entreno.json      22 casos   → los ve el analizador/generador
├── validacion.json   16 casos   → deciden si un prompt se acepta
└── test.json         15 casos   → solo al final, con el prompt de partida y el mejor

prompts/                   ← ENTRADA (textos fijos)
├── recepcionista_v1.txt
├── juez.txt
└── generador.txt

ejecuciones/<fecha_hora>/  ← SALIDA (una carpeta por ejecución; ignorada por git)
├── ronda_0/   prompt.txt · resultados_validacion.json
├── ronda_N/   prompt.txt · resultados_entreno.json · analisis.json · resultados_validacion.json
├── historial.csv          ronda, nota_entreno, nota_validacion, aceptado
├── prompt_final.txt
├── resultados_test.json
└── graficas/  1_nota_por_ronda.png · 2_nota_por_accion.png · 3_fallos_por_ronda.png
```

Guardarlo todo tiene dos ventajas: puedes **revisar a mano** cualquier caso de cualquier ronda, y `graficas.py` puede **regenerar** las gráficas de una ejecución antigua sin volver a llamar a la API (sin gastar dinero).

---

## 8. Decisiones de diseño y por qué

| Decisión | Por qué |
|---|---|
| Un único módulo (`llm.py`) habla con OpenAI | Si cambia la API, el modelo o la forma de reintentar, se toca **un solo sitio** |
| Prompts en ficheros `.txt`, no dentro del código | Se leen y comparan fácilmente, y cada versión queda guardada por ronda |
| Datos del hotel en el mensaje de usuario, no en el *system* | El generador no puede cambiar las reglas del juego |
| Nota por código (75) + juez (25) | Lo objetivo (acción, fechas, nombre…) se comprueba con código exacto; solo lo subjetivo (la redacción) se deja al LLM |
| Tres conjuntos separados (entreno / validación / test) | Igual que en *machine learning*: aprender con uno, decidir con otro y medir el resultado final con uno que nunca se ha usado |
| Llamadas en secuencia, sin paralelo | Más fácil de entender y depurar; ~350 llamadas como máximo es asumible (el paralelo queda para después de la V1) |
| Sin base de datos ni servidor | No hacen falta: un correo → una llamada → un JSON, y los resultados caben en ficheros |
| `.env` fuera de git | La clave de API es un secreto; si se sube a un repositorio, cualquiera puede gastar con ella |

---

## 9. Qué módulos se construyen en cada fase

| Fase | Módulos nuevos | Canal de comunicación que se estrena |
|---|---|---|
| 1 | `config`, `llm`, `hotel`, `esquemas`, `recepcionista`, `main` | `.env`, HTTPS a OpenAI, structured outputs |
| 2 | `evaluador` (código), `resultados` | Escritura de JSON en `ejecuciones/` |
| 3 | `evaluador` (juez), `prompts/juez.txt` | Segundo papel del LLM con su propio esquema |
| 4 | `analizador`, `generador`, `prompts/generador.txt` | Tercer papel del LLM (texto libre, sin esquema) |
| 5 | `orquestador` | `historial.csv` y el bucle completo |
| 6 | `graficas` | Lectura de una ejecución guardada → PNG |
