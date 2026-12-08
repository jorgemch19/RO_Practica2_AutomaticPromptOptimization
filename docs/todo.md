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
- [ ] ✅ Probar: `python orquestador.py` sigue en ✅ y la ejecución nueva trae `graficas/` con las 3 PNG
