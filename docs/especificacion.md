# Especificación · Práctica 2: recepcionista de hotel que optimiza su propio prompt

## 1. Qué hace el programa

1. Carga los **casos de prueba**: correos que recibe un pequeño hotel, cada uno con su **respuesta ideal**.
2. Pasa cada correo al **recepcionista** (GPT-5 nano + el system prompt actual) y obtiene un **JSON** con la acción y la respuesta al cliente.
3. **Evalúa** cada JSON contra el ideal: código (acción y datos) + juez LLM (texto de la respuesta).
4. **Analiza** los fallos de los casos de entrenamiento.
5. Un **generador** (LLM) escribe un system prompt nuevo, más profesional, que corrige esos fallos.
6. El prompt nuevo se prueba en **validación**; se queda si mejora y se descarta si no.
7. Repite hasta llegar al umbral, estancarse o agotar las rondas. Al final, **test** con el mejor prompt y gráficas.

Sin herramientas (*tool calling*), sin conversación, sin base de datos de reservas: **un correo → una llamada → un JSON**.

---

## 2. El hotel

### 2.1 Habitaciones
| Tipo | Cuántas | Capacidad máxima |
|---|---|---|
| Individual | 1 | 1 persona |
| Doble | 3 | 2 personas |
| Familiar | 2 | 4 personas |

### 2.2 Normas (visibles para el modelo)
1. Estancia máxima de 14 noches.
2. Mascotas solo en habitaciones dobles.
3. Las reservas se hacen con al menos 1 día de antelación (nada para hoy ni fechas pasadas).
4. Más de 4 personas o más de una habitación → lo gestiona una persona.

### 2.3 Fecha de hoy y ocupación (fijas para todos los casos)
- **Hoy: martes 1 de diciembre de 2026.**
- **Noches sin ninguna habitación libre** de ese tipo (la noche del día X es la que empieza el día X):
  | Tipo | Noches completas |
  |---|---|
  | Individual | 10, 11 y 12 de diciembre |
  | Doble | 19, 20 y 21 de diciembre |
  | Familiar | 24, 25, 26 y 27 de diciembre |
- El resto de diciembre está libre. Todos los casos son de diciembre de 2026.

Una estancia de *entrada* a *salida* ocupa las noches de *entrada* a *salida − 1*. Un tipo está disponible si ninguna de esas noches está completa.

---

## 3. Entrada del recepcionista

### 3.1 System prompt (lo que se optimiza)
Solo instrucciones de comportamiento. **No** contiene datos del hotel: así el generador nunca puede cambiar las normas ni la ocupación.

**Prompt v1 (mínimo, a propósito):**
```
Eres el recepcionista de un pequeño hotel. Lee el correo y decide qué hacer
usando la información del hotel. Responde en el formato indicado.
```

### 3.2 Mensaje de usuario (fijo + el correo)
```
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
- Familiar: 24, 25, 26 y 27 de diciembre

CORREO
De: {de}
Asunto: {asunto}
{cuerpo}
```

---

## 4. Salida del recepcionista (JSON)

Se impone con **structured outputs** (`response_format` con `json_schema` y `strict: true`), así que siempre llega con esta forma:

```json
{
  "accion": "reservar | pedir_datos | rechazar | pasar_a_humano | ignorar",
  "datos": {
    "habitacion": "individual | doble | familiar | null",
    "entrada": "AAAA-MM-DD | null",
    "salida": "AAAA-MM-DD | null",
    "personas": "entero | null",
    "nombre": "texto | null",
    "mascota": "true | false | null",
    "faltan": ["entrada | salida | personas | nombre"] ,
    "motivo": "sin_disponibilidad | estancia_maxima | mascota_no_permitida | sin_antelacion | grupo | queja | factura | otro | null"
  },
  "respuesta": "texto para el cliente"
}
```
(Con `strict: true` todos los campos son obligatorios; los que no aplican van a `null` o lista vacía.)

**Campos que cuentan según la acción**
| Acción | Campos evaluados |
|---|---|
| `reservar` | habitacion, entrada, salida, personas, nombre, mascota |
| `pedir_datos` | faltan |
| `rechazar` | motivo (`sin_disponibilidad`, `estancia_maxima`, `mascota_no_permitida`, `sin_antelacion`) |
| `pasar_a_humano` | motivo (`grupo`, `queja`, `factura`, `otro`) |
| `ignorar` | ninguno |

---

## 5. Reglas con las que se construyen las respuestas ideales

Son la "verdad" del sistema. **No se le dan al modelo**: las normas del hotel (2.2) sí las ve, pero las convenciones de abajo las tiene que **descubrir el optimizador a partir de los fallos**. Los casos de `casos/` ya están construidos siguiendo estas reglas.

**Orden de decisión** (se aplica la primera que encaje):
1. Spam o publicidad → `ignorar`.
2. Queja / factura / otra cosa que no es una reserva → `pasar_a_humano` (`queja`, `factura`, `otro`).
3. Más de 4 personas o más de una habitación → `pasar_a_humano` (`grupo`).
4. Rechazos que ya se pueden decidir con los datos que hay:
   - entrada hoy o antes → `sin_antelacion`
   - más de 14 noches → `estancia_maxima`
   - mascota con tipo pedido distinto de doble, o con más de 2 personas → `mascota_no_permitida`
5. Faltan datos obligatorios (entrada, salida, personas, nombre) → `pedir_datos`, con `faltan` en ese orden.
6. Disponibilidad:
   - Si el cliente **pide un tipo** y no está libre → `rechazar` `sin_disponibilidad` (y en la respuesta se ofrece otro tipo libre en el que quepan, si lo hay).
   - Si **no pide tipo** → se asigna el **más pequeño libre en el que quepan** (con mascota, solo doble). Si no hay ninguno → `rechazar` `sin_disponibilidad`.
7. Si todo está bien → `reservar`.

**Convenciones**
- Fechas sin año → 2026. "3 noches desde el 15" → salida el 18.
- `mascota` es `false` si no se menciona.
- El email no se pide nunca (ya viene en el remitente).
- Fuera de alcance: correos que piden un tipo de habitación sin capacidad suficiente (no hay casos así).

---

## 6. Casos de prueba

Ficheros en `casos/`: `entreno.json` (22), `validacion.json` (28), `test.json` (15). Formato de cada caso:

```json
{
  "id": "E11",
  "conjunto": "entreno",
  "correo": { "de": "...", "asunto": "...", "cuerpo": "..." },
  "ideal": {
    "accion": "rechazar",
    "datos": { "motivo": "sin_disponibilidad" },
    "debe_mencionar": ["no quedan dobles libres del 19 al 22 de diciembre",
                       "ofrece la habitación familiar, que sí está libre",
                       "invita a responder si le interesa"]
  }
}
```

**Reparto**
| Acción | Entreno | Validación | Test | Total |
|---|---|---|---|---|
| reservar | 6 | 8 | 5 | 19 |
| pedir_datos | 4 | 6 | 3 | 13 |
| rechazar | 5 | 7 | 4 | 16 |
| pasar_a_humano | 5 | 5 | 2 | 12 |
| ignorar | 2 | 2 | 1 | 5 |
| **Total** | **22** | **28** | **15** | **65** |

Los casos de validación y test cubren las mismas normas que los de entrenamiento, pero con correos distintos (y alguna combinación nueva, p. ej. persona sola sin individuales libres → se le asigna doble).

**Cambio en la fase 7 · casos:** en la ejecución `2026-12-08_10-54` se vieron dos problemas:
- El motivo `otro` de `pasar_a_humano` (lo que no es reserva, queja ni factura) **solo aparecía en test**. El generador no lo vio nunca y escribió "ignorar si no trata de reservas, facturas o quejas", así que el mejor prompt ignoró T04. Se añaden E21 (objeto olvidado) y E22 (prácticas) a entrenamiento y V16 (cancelación) a validación.
- Con 5 casos en test, cada uno valía 20 puntos: la comparación final v1 → mejor no era fiable (el v1 sacó 97,1 en test y 56,3 en validación). El test pasa a **15 casos** (T01–T05 sin cambios + T06–T15), con el mismo reparto que validación. Los nuevos siguen las reglas de la sección 5 y se escribieron sin mirar ningún prompt.

**Cambio en la fase 9 · validación más grande y tan difícil como entreno:** en `2026-12-09_12-43` el mismo prompt v1 sacó 56,6 en entreno y 79,5 en validación (`rechazar` 32 frente a 50; `pasar_a_humano` 35 frente a 80). Con 16 casos y el v1 ya en 79,5, una sola ronda llegó a 98,0 y el bucle paró por umbral, aunque en test el mejor sacaba 85,1 y aún tenía fallos claros. Se añaden **V17–V28** (12 casos; validación pasa de 16 a 28) de los tipos que más cuestan en entreno: respuesta a un hilo con las personas descritas, fechas que acaban justo antes de una noche ocupada, «N noches a partir del X», falta solo el nombre o solo la salida, «tres semanas» (estancia máxima), sin tipo libre en el que quepan, mascota con 3 personas, dos habitaciones para 3 personas (`grupo`), cambio de fechas de una reserva (`otro`) y publicidad. El reparto queda proporcional al de entreno. Comprobados con código (ids, reparto, disponibilidad y capacidad).

---

## 7. Evaluación (nota de 0 a 100 por caso)

| Parte | Puntos | Cómo |
|---|---|---|
| Acción | 40 | `accion` igual a la ideal |
| Datos | 35 | `reservar`: 35/6 por cada campo igual al ideal · `pedir_datos`: 35 × \|ideal ∩ modelo\| / \|ideal ∪ modelo\| · `rechazar`/`pasar_a_humano`: 35 si el motivo coincide · `ignorar`: 35 |
| Respuesta (juez) | 25 | 25 × puntos de `debe_mencionar` cumplidos / total; **0 si se inventa algo**. En `ignorar` se dan los 25 sin llamar al juez. |

- **Si la acción es incorrecta, el caso vale 0** (no se evalúan datos ni respuesta).
- Nota de un prompt = media de sus casos.
- Cada caso evaluado guarda un **tipo de fallo**: `ok`, `accion_incorrecta` (p. ej. `pedir_datos→reservar`), `datos_incorrectos` (con los campos), `respuesta_incompleta` o `dato_inventado`.

### 7.1 Juez
- Modelo: `gpt-5-nano`, razonamiento `medium`, structured outputs.
- Recibe: los datos del hotel (sección 3.2), el correo, la acción ideal, la lista `debe_mencionar` y el campo `respuesta` del modelo.
- Devuelve:
  ```json
  { "puntos": [ { "punto": "...", "cumplido": true } ],
    "inventa": false,
    "explicacion": "una frase con el fallo principal, o vacío si está bien" }
  ```
- "Inventa" = afirma algo que contradice o no está en los datos del hotel (servicios, normas, disponibilidad, precios).

---

## 8. Análisis de fallos (solo entrenamiento)
Se le entrega al generador:
1. **Nota media** del prompt actual en entrenamiento.
2. **Resumen por tipo de fallo**, ordenado de más a menos frecuente (p. ej. "5 casos: debía `pedir_datos` y hizo `reservar`").
3. **Puntos fuertes**: tipos de caso sin fallos.
4. **Hasta 3 ejemplos por tipo de fallo**: correo, JSON del modelo, JSON ideal y explicación del juez.

⚠️ El generador **nunca ve casos de validación ni de test**.

---

## 9. Generador
- Modelo: `gpt-5-mini`, razonamiento `high` (con nano, los prompts salían demasiado largos y copiaban sus instrucciones; es 1 llamada por ronda, así que apenas sube el coste).
- Recibe: el **prompt actual (el mejor hasta ahora)** + el análisis de la sección 8.
- Devuelve **solo el texto del prompt nuevo**.

**Reglas que se le dan (para que haga un prompt profesional, sin trampas):**
1. Escribir un system prompt **profesional y bien estructurado**: rol, objetivo, cómo decidir cada acción (en orden), cómo rellenar los datos y cómo redactar la respuesta.
2. **Reglas generales**, nunca casos concretos: prohibido copiar nombres, fechas o frases de los correos de ejemplo.
3. **Cambios mínimos**: corregir los fallos más frecuentes conservando lo que ya funciona; no reescribir desde cero.
4. **Máximo 400 palabras** (lo que se le pide). Límite duro por código: **500**. Si se pasa, se le pide otra versión más corta (hasta 3 intentos); si ninguna baja de 500, el prompt se descarta sin evaluarlo.
5. No incluir datos del hotel (habitaciones, ocupación, normas): ya llegan en cada mensaje.

**Cambio en la fase 6:** el generador recibe también el bloque fijo de datos del hotel (`hotel.DATOS_HOTEL`), igual que lo ve el recepcionista. La regla 5 pasa a ser: no copiar sus **valores**, pero sí puede explicar **cómo leer** cada sección. Motivo: en la ejecución `2026-12-08_09-03` el recepcionista leía la OCUPACIÓN como "noches libres" y rechazaba todas las reservas (`reservar`: 0 aciertos en 6 rondas). El generador no podía detectarlo porque no sabía qué datos recibe el modelo. No es fuga de datos: el bloque es el mismo en los tres conjuntos y no contiene nada de ningún correo.

**Cambio en la fase 7 · un generador de prompts profesional:**
- Modelo: **`gpt-5`** (razonamiento `high`). Es 1 llamada por ronda, y es donde más se nota la calidad.
- **Estructura obligatoria** del prompt, con encabezados Markdown en este orden: `# Rol y objetivo` · `# Cómo leer los datos` · `# Procedimiento de decisión` · `# Cómo rellenar los datos` · `# Cómo redactar la respuesta` · `# Ejemplos` · `# Comprobación final`. `revisar_prompt` avisa si falta alguna o si van en otro orden.
- **Técnicas de prompt engineering** que se le piden: instrucciones en imperativo y afirmativas, criterios comprobables, definiciones operativas, prioridad explícita entre reglas, una regla en un solo sitio, términos consistentes, ejemplos breves (*few-shot*) con datos inventados y marcadores (`<nombre>`, «del día X al día Y») y una lista de comprobación final.
- **Método de trabajo**: diagnosticar cada grupo de fallos antes de escribir (lee mal un dato / orden de reglas / falta una convención / redacción) y corregirlo en su sección. Se conserva cada regla que funciona salvo que un fallo demuestre que es errónea; sustituye a la regla 3 ("cambios mínimos").
- **Longitud**: se le piden como máximo **800 palabras** (antes 400), para que quepan las secciones y los ejemplos. El número sale de `config.py` (la marca `{PALABRAS_PEDIDAS}` de `prompts/generador.txt`). **Sin límite duro**: si se pasa, el prompt se evalúa igual y solo queda un aviso en `decision.json`; ya no se le piden versiones más cortas, porque al recortar quitaba reglas que funcionaban. (El mecanismo sigue en el código: poniendo un número en `config.MAX_PALABRAS_PROMPT` se reactiva.)

**Cambio en la fase 8 · datos del hotel sin ambigüedad y prompts sin trampas:**
- **Datos del hotel (sección 3.2):** antes ponían `Familiar (2 habitaciones): máximo 4 personas`, y el recepcionista lo leía como "una familiar son 2 habitaciones": pasaba a humano por `grupo` reservas normales de 3 personas (T01, T07, V08, E04, E05, E12, E14 en `2026-12-08_11-31`). Ahora cada línea dice cuántas habitaciones hay de ese tipo y la capacidad de **cada una**. Los valores son los mismos, así que las respuestas ideales no cambian.
- **El generador recibe los nombres válidos** de acciones y motivos (`esquemas.ACCIONES` y `esquemas.MOTIVOS`). Antes solo veía los que salían en los ejemplos del informe y se inventó `anticipacion_minima` (el bueno es `sin_antelacion`).
- **`revisar_prompt` avisa también** si el prompt copia valores del hotel (`máx. 2`, `3–4 personas`, `<doble>` como marcador) o usa acciones o motivos que no existen.
- **El generador recibe las reglas que incumple el prompt actual** (`incumplimientos`: estructura, nombres, fechas, valores del hotel y nombres inexistentes), para corregirlas en la versión siguiente. La longitud no se le pasa, por lo explicado en la fase 7.

**Cambio en la fase 9 · sin convenciones inventadas:** en `2026-12-09_12-43` el generador escribió «Mascota: … en otro caso deja null» sin que ningún fallo lo pidiera (la convención es `false`). El v1 ya lo hacía bien, así que el prompt nuevo perdió 35/6 puntos en cada reserva sin mascota (V02, V04, T08, T09). Regla 6 nueva en `prompts/generador.txt`: cada regla sobre cómo rellenar un campo debe coincidir con las salidas ideales del informe; si el informe no muestra un campo, no se da regla para él.


---

## 10. Bucle de optimización

| Parámetro | Valor |
|---|---|
| Umbral para terminar | 90 de media en validación |
| Mejora mínima para aceptar | +2 puntos sobre el mejor |
| Rondas seguidas sin mejora para parar | 3 |
| Máximo de rondas | 5 |
| Prompts nuevos por ronda | 1 |

```
mejor = prompt_v1
nota_mejor = validar(mejor)                       # ronda 0
para ronda en 1..5:
    resultados = probar(mejor, entreno)
    analisis = analizar(resultados)
    nuevo = generar(mejor, analisis)
    nota_nuevo = validar(nuevo)
    si nota_nuevo >= nota_mejor + 2:
        mejor, nota_mejor = nuevo, nota_nuevo ; sin_mejora = 0
    si no:
        sin_mejora += 1
    si nota_mejor >= 90 o sin_mejora == 3: parar
nota_test = probar(mejor, test)
nota_test_v1 = probar(prompt_v1, test)            # fase 6: para comparar (no decide nada)
```
Cada ronda **parte siempre del mejor**, no del último. Coste máximo: ~600 llamadas (con 28 casos de validación, fase 9).

**Cambio en la fase 5:** si una ronda se descarta, el mejor no cambia y sus resultados de entreno (y su análisis) se **reutilizan** en la ronda siguiente en lugar de volver a llamar a `probar(mejor, entreno)`. Así se ahorran unas 40 llamadas por cada ronda descartada. Si el v1 ya llega al umbral en la ronda 0, no se hace ninguna ronda.

**Cambio en la fase 6:** al final se mide en test también el prompt de partida (se guarda en `ronda_0/resultados_test.json` y en `resumen.json` como `nota_test_inicial`). Sin eso, la memoria no puede comparar el v1 con el mejor en correos que ninguno ha visto. Son unas 10 llamadas más y no influyen en ninguna decisión. Si el mejor es el propio v1, se mide una sola vez.

---

## 11. Modelos y configuración

`.env` (no se sube a git):
```
OPENAI_API_KEY=...
MODELO_RECEPCIONISTA=gpt-5-nano
MODELO_JUEZ=gpt-5-nano
MODELO_GENERADOR=gpt-5
RAZONAMIENTO_RECEPCIONISTA=low
RAZONAMIENTO_JUEZ=medium
RAZONAMIENTO_GENERADOR=high
```
- **Cambio en la fase 7:** el recepcionista razona en `low` (antes `minimal`) y el generador es `gpt-5` (antes `gpt-5-mini`). Con `minimal`, el recepcionista elegía la acción sin pensar y contradecía su propia respuesta; ningún prompt lo arreglaba. Medido en validación con los mismos dos prompts: v1 23,0 → 55,7 y prompt mejorado 26,6 → 78,7 al pasar a `low`.
- Llamadas **una detrás de otra** (sin paralelo en la V1).
- Reintentos con espera creciente ante errores 429/5xx (máx. 5).
- Limitación conocida: el juez es el mismo modelo que el recepcionista (posible sesgo); pesa solo el 25 %.

---

## 12. Persistencia
```
ejecuciones/2026-12-07_10-30/
├── ronda_0/   prompt.txt · resultados_validacion.json
├── ronda_1/   prompt.txt · resultados_entreno.json · analisis.json · resultados_validacion.json
├── ...
├── historial.csv      ronda, nota_entreno, nota_validacion, aceptado
├── prompt_final.txt
├── resultados_test.json
└── graficas/  1_nota_por_ronda.png · 2_nota_por_accion.png · 3_fallos_por_ronda.png
```

---

## 13. Qué se ve

**Consola**
```
Ronda 0 (v1)  validación: 42.3
Ronda 1       validación: 58.7  ✅ aceptado (+16.4)
Ronda 2       validación: 57.1  ❌ descartado
...
Fin: umbral alcanzado | mejor: ronda 3 (91.2) | test: 88.5
```

**Gráficas**
1. Nota en validación por ronda, marcando aceptados y descartados.
2. Nota por tipo de acción, v1 frente al mejor prompt (barras).
3. Número de fallos por tipo en cada ronda.

---

## 14. Ficheros del proyecto
```
recepcionista-hotel-apo/
├── main.py            # python main.py → lanza todo
├── config.py          # .env y parámetros del bucle
├── hotel.py           # texto fijo del mensaje (sección 3.2)
├── llm.py             # llamada a la API: structured outputs, razonamiento, reintentos
├── recepcionista.py   # construye el mensaje y devuelve el JSON
├── evaluador.py       # nota por código + juez
├── analizador.py      # resumen de fallos y ejemplos
├── generador.py       # escribe el prompt nuevo
├── orquestador.py     # bucle y condiciones de parada
├── graficas.py        # las 3 gráficas
├── prompts/           # recepcionista_v1.txt · juez.txt · generador.txt
├── casos/             # entreno.json · validacion.json · test.json
└── ejecuciones/       # se crea al ejecutar
```
Dependencias: `openai`, `python-dotenv`, `pandas`, `matplotlib`.

---

## 15. Fuera de la V1
- **V2:** programa alojado en una máquina virtual para que el profesor lo ejecute con tus credenciales (clave de API propia para eso y **límite de gasto** en la cuenta de OpenAI).
- Mejoras opcionales: llamadas en paralelo (asyncio), población de prompts (algoritmo genético), juez de otro modelo, despliegue con un Gmail real.
