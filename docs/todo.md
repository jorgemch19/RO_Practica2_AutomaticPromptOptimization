# TODO · Versión 1

> Marca cada casilla cambiando `[ ]` por `[x]`. El detalle de cada tarea está en `plan.md`.

## Fase 1 · Un correo → un JSON (versión mínima que funciona)
- [x] Crear la carpeta del proyecto y el entorno virtual
- [x] `requirements.txt` (openai, python-dotenv, pandas, matplotlib) e instalarlo
- [x] `.env` con la clave y los modelos/razonamiento de cada papel
- [x] `.gitignore` con `.env` y `ejecuciones/`
- [x] `config.py`: leer `.env` y parámetros del bucle
- [x] `llm.py`: función `llamar()` básica
- [x] `main.py ping` (comprobar que la clave funciona)
- [x] Copiar la carpeta `casos/` al proyecto
- [x] `hotel.py`: construir el mensaje de usuario a partir de un caso
- [x] `esquemas.py`: JSON Schema formal de la salida del recepcionista
- [x] `llm.py`: structured outputs (`strict: true`)
- [x] `llm.py`: reintentos con espera creciente ante 429/5xx (máx. 5)
- [x] `prompts/recepcionista_v1.txt`
- [x] `recepcionista.py`: `responder(prompt, caso)`
- [x] `main.py responder <id>`: correo, JSON del modelo y JSON ideal
- [x] ✅ Probar: `responder E01`, `E15` y `E19` devuelven un JSON válido

## Fase 2 · Evaluación por código
- [x] `evaluador.py`: acción incorrecta → 0
- [x] `evaluador.py`: 40 acción + 35 datos según la acción
- [x] `evaluador.py`: normalización de nombre y `faltan` sin orden
- [x] `evaluador.py`: tipos de fallo `ok`, `accion_incorrecta`, `datos_incorrectos`
- [x] Respuesta con 25 puntos provisionales
- [x] ✅ Probar (2A): `python evaluador.py` pasa todas las autocomprobaciones sin llamar a la API
- [x] Llamada fallida → nota 0 y tipo `error`
- [x] `resultados.py`: carpeta `ejecuciones/<fecha_hora>/` y `resultados_<conjunto>.json`
- [x] `main.py evaluar <conjunto> [--prompt fichero]`
- [x] ✅ Probar: `evaluar validacion` da 15 notas y la media; revisar 2-3 casos a mano

## Fase 3 · Juez LLM
- [x] `prompts/juez.txt`
- [x] `esquemas.py`: esquema del juez
- [x] `evaluador.py`: `llamar_juez()` + `nota_respuesta()` (25 × cumplidos / total, 0 si inventa)
- [x] ✅ Probar (3A): `python evaluador.py` en ✅ y `responder V02/V06/V09/V15` muestran el veredicto del juez
- [x] Sin juez si la acción es incorrecta o es `ignorar` (`nota_caso` usa `necesita_juez`)
- [x] Tipos de fallo `respuesta_incompleta` y `dato_inventado` + explicación guardada
- [x] ✅ Probar: `evaluar validacion` con nota completa (25,6); revisadas las 3 explicaciones (V02, V10, V12)

## Fase 4 · Una ronda de optimización
- [x] `analizador.py`: media, fallos por tipo, puntos fuertes y ejemplos
- [x] `main.py analizar <resultados_entreno.json>`: ver el informe sin gastar
- [x] ✅ Probar (4A): `python analizador.py` en ✅ y `analizar` sobre `evaluar entreno` (32,7) cuadra con sus líneas
- [x] `prompts/generador.txt` con las 5 reglas
- [x] `generador.py`: `generar(prompt_actual, analisis)` + `revisar_prompt` (avisos) + autocomprobación
- [x] `main.py ronda`: v1 en validación → v1 en entreno → análisis → v2 → v2 en validación → aceptar/descartar
- [x] Guardar `ronda_0/` y `ronda_1/` (prompt, resultados, análisis, `decision.json`)
- [x] ✅ Probar: `python main.py ronda` dos veces (una ✅ aceptado +9,6 y otra ❌ descartado −2,3). El v2 es general y sin casos concretos, pero a veces pasa de 400 palabras (queda avisado)
- [x] Decidido: el ruido de la nota se deja como está; generador con `gpt-5-mini`
- [x] Límite duro de 500 palabras (se le piden 400): hasta 3 versiones; si ninguna cabe, se descarta sin evaluar

## Fase 5 · Bucle completo
- [x] Decidido: si una ronda se descarta, se reutiliza el entreno del mejor (no se vuelve a evaluar)
- [x] `orquestador.py`: bucle desde el mejor, aceptar con ≥ +2
- [x] Condiciones de parada: umbral 90, 3 rondas sin mejora, máximo 5 rondas
- [x] Carpeta por ronda y `historial.csv`
- [x] Test final, `resultados_test.json` y `prompt_final.txt` (+ `resumen.json`)
- [x] ✅ Probar (5A): `python orquestador.py` en ✅ (24 comprobaciones con evaluador y generador falsos, sin API)
- [x] Salida por consola con ✅/❌ y línea final
- [x] `python main.py` sin argumentos lanza el bucle (y `python main.py optimizar [--prompt]`)
- [x] `main.py ronda` reutiliza `orquestador.ejecutar_ronda` (sin código repetido)
- [x] ✅ Probar: `python main.py` llega al final y deja todos los ficheros en `ejecuciones/` (`2026-12-07_18-15`: 19,2 → 37,1 en validación, para por máximo de rondas, test 60,9)

## Fase 6 · Gráficas y cierre
### 6A · Gráficas sin gastar
- [x] `graficas.py`: leer `historial.csv` (pandas) y los resultados de validación de cada ronda
- [x] Gráfica 1: nota en validación por ronda (aceptados/descartados)
- [x] Gráfica 2: nota por tipo de acción, v1 frente al mejor
- [x] Gráfica 3: fallos por tipo en cada ronda
- [x] `python main.py graficas <carpeta>` (con error claro si no hay `historial.csv`)
- [x] ✅ Probar (6A): `python graficas.py` en ✅ (18 comprobaciones con una ejecución inventada, sin API)
- [x] ✅ Probar: `graficas ejecuciones/2026-12-07_18-15` → 3 PNG que cuadran con `historial.csv`

### 6B · Cierre
- [x] Generar las gráficas automáticamente al final del bucle (`orquestador.optimizar`); si fallan, solo avisa
- [x] `graficas.py` aguanta resultados vacíos (lo necesitan los falsos del orquestador)
- [x] `README.md`: instalación, `.env`, comandos, autocomprobaciones y dónde mirar los resultados
- [ ] Ejecución completa de principio a fin, copiada a `resultados_memoria/`
- [x] ✅ Probar: `python orquestador.py` sigue en ✅ y la ejecución nueva trae `graficas/` con las 3 PNG

### 6C · Mejoras tras analizar `2026-12-08_09-03` (21,0 → 30,8)
- [x] Diagnóstico: `reservar` no acierta en ninguna ronda; el recepcionista lee OCUPACIÓN como "noches libres" y el generador no puede verlo (no conoce los datos del hotel)
- [x] El generador recibe `hotel.DATOS_HOTEL`; regla 5: no copiar valores, sí explicar cómo leer cada sección; leer la `respuesta` del modelo
- [x] Test también del prompt de partida (`ronda_0/resultados_test.json`, `nota_test_inicial`)
- [x] Gráfica 1: etiquetas de los descartados debajo del punto
- [x] ✅ Probar (6C-A): autocomprobaciones de generador, orquestador, gráficas, analizador y evaluador en ✅
- [x] ✅ Probar: `python main.py ronda` (`2026-12-08_09-54`: 23,0 → 26,6 ✅). El generador SÍ descubre cómo leer OCUPACIÓN, pero `reservar` sigue en 0 de 5: el recepcionista (`minimal`) no razona con coherencia
- [x] Decidir: ¿razonamiento del recepcionista `low`? Experimento en validación: v1 23,0 → **55,7** y prompt de la ronda 26,6 → **78,7** (`2026-12-08_10-04` y `10-06`) → sí, `low`

## Fase 7 · Un generador de prompts profesional
- [x] Recepcionista con razonamiento `low` y generador `gpt-5` (`config.py`, `.env.example`; el `.env` lo cambia el usuario)
- [x] `prompts/generador.txt` reescrito: estructura obligatoria de 7 secciones, técnicas de prompt engineering, diagnóstico por tipo de causa, conservar lo que funciona
- [x] Límite de palabras 600/800, leído de `config.py` (marca `{PALABRAS_PEDIDAS}`)
- [x] `revisar_prompt`: avisa si faltan secciones o van en otro orden
- [x] ✅ Probar (7A): autocomprobaciones en ✅ (`generador.py` con 7 comprobaciones nuevas de estructura)
- [x] ✅ Probar: `python main.py ronda` (`2026-12-08_10-23`): v1 59,8 → **84,7** ✅ (+24,8). Prompt con las 7 secciones, definiciones operativas y ejemplos con marcadores; 778 palabras (aviso, bajo el límite duro)
- [x] Decidido: se piden 800 palabras y SIN límite duro (si se pasa, solo aviso; no se piden versiones más cortas). `MAX_PALABRAS_PROMPT = None`
- [x] Ejecución completa `2026-12-08_10-54`: validación 56,3 → 81,8 → **96,6** (para por umbral en la ronda 2), pero test v1 97,1 → mejor 60,0
- [x] Diagnóstico del test: motivo `otro` solo en test (T04 → `ignorar`), T01 pide el nombre con la firma en la misma línea, y 5 casos = 20 puntos por caso
- [x] Casos: E21, E22 (`otro`) en entreno y V16 (`otro`) en validación; test de 5 a 15 casos (T06–T15). Comprobados con código (ids, reparto, disponibilidad)
- [x] `analizador.py`: la autocomprobación lee el nº de casos de entreno en vez de tener 20 fijo
- [x] Gráfica 1: el texto del umbral, a la izquierda (chocaba con la línea al pasar de 90)
- [ ] El usuario revisa los casos nuevos
- [ ] Ejecución completa final (la lanza el usuario), copiada a `resultados_memoria/`

## Fase 8 · Arreglos tras revisar `2026-12-08_11-31`
- [x] `hotel.py` (y sección 3.2 de la especificación): cada tipo dice cuántas habitaciones hay y la capacidad de cada una. Antes "Familiar (2 habitaciones)" se leía como "una familiar = 2 habitaciones" → `grupo` en 7 casos
- [x] `generador.py`: el generador recibe los nombres válidos de acciones y motivos y las reglas que incumple el prompt actual (`incumplimientos`)
- [x] `revisar_prompt`: avisa de valores del hotel copiados y de acciones o motivos inexistentes
- [x] `prompts/generador.txt`: los ejemplos tampoco pueden copiar valores del hotel; solo nombres válidos
- [x] ✅ Probar: las 5 autocomprobaciones en ✅ (`generador.py` con 8 comprobaciones nuevas)
- [x] Ejecución completa nueva `2026-12-09_12-43`: validación 79,5 → **98,0** (para por umbral en la ronda 1), test v1 78,9 → mejor 85,1

## Fase 9 · Validación que discrimina y generador sin convenciones inventadas
- [x] Diagnóstico de `2026-12-09_12-43`: el v1 saca 56,6 en entreno y 79,5 en validación (validación más fácil); con 16 casos, una ronda llega al umbral y el bucle para con fallos claros (98,0 en validación, 85,1 en test)
- [x] Diagnóstico: el generador se inventa «mascota: null si no se menciona» (la convención es `false`) → −5,8 en V02, V04, T08, T09
- [x] `casos/validacion.json`: V17–V28 (de 16 a 28 casos), tipos difíciles de entreno, reparto proporcional. Comprobados con código
- [x] `prompts/generador.txt`: regla 6, las convenciones de los campos deben coincidir con las salidas ideales del informe
- [x] `llm.py`: JSON cortado (`finish_reason == "length"`) o no válido → `RuntimeError` (el caso vale 0 y el bucle sigue)
- [x] Especificación (secciones 6, 9 y 10) y README (número de llamadas) actualizados
- [x] ✅ Probar: las 5 autocomprobaciones en ✅ (65 casos con salida perfecta = 100); `llm.llamar` probado con un cliente falso
- [ ] El usuario revisa V17–V28
- [ ] Ejecución completa nueva (la lanza el usuario) y comparar con `2026-12-09_12-43`
- [ ] Copiar la ejecución final a `resultados_memoria/`
