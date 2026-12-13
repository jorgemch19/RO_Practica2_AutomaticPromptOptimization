# Recepcionista de hotel que optimiza su propio prompt
Práctica 2 de Robótica hecha por Jorge Moya Chamorro (Grupo CIT41). Es un robot software que mejora automáticamente el *system prompt* de un recepcionista con IA a partir de correos electrónicos de prueba (optimización automática de prompts, APO).

Cada ronda: el mejor prompt contesta los correos de **entrenamiento** → se analizan sus fallos → un modelo **generador** escribe un prompt nuevo → se puntúa en **validación** → se acepta si mejora al menos 2 puntos. Al terminar, el mejor prompt y el de partida se miden una sola vez en **test**, para compararlos con correos que ninguno ha visto.

## Instalación (Windows, PowerShell)
Hace falta **Python 3.11 o superior** (probado con 3.13) y una clave de API de OpenAI.
```powershell
python -m venv .venv
.venv\Scripts\Activate.ps1
pip install -r requirements.txt
copy .env.example .env
```
Después, abre `.env` y pega tu clave de OpenAI en `OPENAI_API_KEY=`.

> En Linux/macOS: `source .venv/bin/activate` y `cp .env.example .env`.
> Si PowerShell no deja activar el entorno, ejecuta una vez `Set-ExecutionPolicy -Scope CurrentUser RemoteSigned`, o usa `.venv\Scripts\python.exe` en lugar de `python`.

### El fichero `.env`
| Variable | Valor por defecto | Para qué |
|---|---|---|
| `OPENAI_API_KEY` | (vacío) | Tu clave. El fichero `.env` no se sube a git |
| `MODELO_RECEPCIONISTA` / `RAZONAMIENTO_RECEPCIONISTA` | `gpt-6-luna` / `low` | Contesta los correos con el prompt que se está probando |
| `MODELO_JUEZ` / `RAZONAMIENTO_JUEZ` | `gpt-6-luna` / `medium` | Puntúa la respuesta escrita al cliente (25 de los 100 puntos) |
| `MODELO_GENERADOR` / `RAZONAMIENTO_GENERADOR` | `gpt-6.2-sol` / `high` | Escribe el prompt nuevo en cada ronda |

> La ejecución de `ejecuciones/` se hizo con `gpt-5-nano` y `gpt-5`. OpenAI retiró esos modelos el 11/12/2026, así que los valores por defecto son ya sus sustitutos oficiales. Con ellos las notas pueden no coincidir exactamente con las de la memoria.

Los parámetros del bucle (umbral 90, mejora mínima +2, 3 rondas sin mejora, máximo 5 rondas) están en `config.py`.

## Uso
| Comando | Qué hace |
|---|---|
| `python main.py` | **Bucle completo**: ronda 0 (v1 en validación) y rondas de optimización hasta que se cumple una condición de parada (90 en validación, 3 rondas seguidas sin mejora o 5 rondas). Después, test del prompt de partida y del mejor, y las 3 gráficas. Hasta ~600 llamadas (entre 2 y 3 horas) |
| `python main.py optimizar --prompt prompts/otro.txt` | El mismo bucle, partiendo de otro prompt |
| `python main.py graficas ejecuciones/<carpeta>` | Vuelve a hacer las 3 gráficas de una ejecución del bucle (sin llamar a la API) |
| `python main.py ping` | Comprueba que la clave funciona y que la API responde |
| `python main.py responder E01` | El recepcionista (prompt v1) contesta un caso; muestra el correo, su JSON junto al ideal, su respuesta y el veredicto del juez con la nota del caso. Sirve cualquier id de `casos/` (E.., V.., T..) |
| `python main.py evaluar validacion` | Nota completa (código + juez LLM) del prompt v1 en un conjunto (`entreno`, `validacion` o `test`): una línea por caso, con la explicación del juez si pierde puntos de respuesta, y la media |
| `python main.py evaluar entreno --prompt prompts/otro.txt` | Lo mismo con otro prompt |
| `python main.py analizar ejecuciones/<carpeta>/resultados_entreno.json` | Muestra el informe de fallos que leería el generador (sin llamar a la API). Solo acepta resultados de `entreno` |
| `python main.py ronda` | Una sola ronda de optimización (~150 llamadas, 15-25 min): v1 en validación → v1 en entrenamiento → análisis → prompt nuevo → validación → ✅ aceptado o ❌ descartado. Con `--prompt fichero` parte de otro prompt |

### El generador
Escribe cada prompt nuevo con técnicas de *prompt engineering* y una estructura fija de 7 secciones: `# Rol y objetivo`, `# Cómo leer los datos`, `# Procedimiento de decisión`, `# Cómo rellenar los datos`, `# Cómo redactar la respuesta`, `# Ejemplos` y `# Comprobación final`. Ve los datos del hotel tal y como los recibe el recepcionista, pero no puede copiar sus valores ni nada de los correos de ejemplo.

Se le piden como máximo 800 palabras. No hay límite duro: si se pasa, el prompt se evalúa igualmente. Los avisos de cada prompt (palabras de más, secciones que faltan, nombres o fechas copiados, valores del hotel copiados, acciones o motivos que no existen) quedan en `decision.json`. Salvo el de longitud, también se le pasan al generador en la ronda siguiente para que los corrija.

**Ctrl+C** corta el bucle sin perder lo hecho: cada ronda se guarda al terminarla.

### Autocomprobaciones (sin API, gratis)
```powershell
python evaluador.py      # puntuación por código
python analizador.py     # informe de fallos
python generador.py      # límites de palabras y avisos del generador
python orquestador.py    # el bucle completo con un evaluador y un generador falsos
python graficas.py       # las 3 gráficas con una ejecución inventada
```

## Dónde mirar los resultados
Cada ejecución crea su carpeta con la fecha y la hora, `ejecuciones/AAAA-MM-DD_HH-MM/` (no se sube a git):
```
ejecuciones/2026-12-07_18-15/
├── ronda_0/      prompt.txt · resultados_validacion.json · resultados_test.json   (prompt de partida)
├── ronda_1/      prompt.txt · resultados_entreno.json · analisis.json
│                 resultados_validacion.json · decision.json
├── ...
├── historial.csv       una fila por ronda: notas, si se aceptó y la nota del mejor
├── prompt_final.txt    el mejor prompt
├── resultados_test.json   del mejor prompt
├── resumen.json        motivo de parada, mejor ronda y nota de test (de partida y del mejor)
└── graficas/           1_nota_por_ronda.png · 2_nota_por_accion.png · 3_fallos_por_ronda.png
```
- Para empezar: **`resumen.json`**, **`historial.csv`** y las **gráficas**.
- Dentro de `ronda_N/`, `resultados_entreno.json` y `analisis.json` son del prompt **de partida** de esa ronda (el mejor hasta entonces). `prompt.txt` (el prompt nuevo), `resultados_validacion.json` y `decision.json` (notas, si se acepta y avisos) son del **nuevo**.
- En cada `resultados_*.json` hay, por caso, el JSON del modelo, la nota desglosada (acción 40 + datos 35 + respuesta 25), el tipo de fallo y el veredicto del juez.

La ejecución final y usada en la memoria es la única ejecución de la carpeta ejecuciones

## Documentación
- `docs/especificacion.md`: Especificación del sistema hecha antes del desarrollo de la práctica
- `docs/plan.md` y `docs/todo.md`: plan de construcción por fases.
- `docs/ARQUITECTURA.md`: cómo encajan los módulos.
- `docs/APRENDIZAJE.md`: conceptos aprendidos en cada fase.
