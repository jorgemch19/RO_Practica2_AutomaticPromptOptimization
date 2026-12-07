# Recepcionista de hotel que optimiza su propio prompt
Práctica 2 de Robótica: Práctica hecha para la asignatura Robítca. Consiste en robot software que mejora automáticamente el system prompt de un recepcionista con IA a partir de correos electrónicos de prueba.

## Instalación (Windows, PowerShell)
```powershell
python -m venv .venv
.venv\Scripts\Activate.ps1
pip install -r requirements.txt
copy .env.example .env
```
Después, abre `.env` y pega tu clave de OpenAI en `OPENAI_API_KEY=`.

> En Linux/macOS: `source .venv/bin/activate` y `cp .env.example .env`.
> Si PowerShell no deja activar el entorno, ejecuta una vez `Set-ExecutionPolicy -Scope CurrentUser RemoteSigned`, o usa `.venv\Scripts\python.exe` en lugar de `python`.

## Uso
| Comando | Qué hace |
|---|---|
| `python main.py ping` | Comprueba que la clave funciona y que la API responde |
| `python main.py responder E01` | El recepcionista (prompt v1) contesta un caso; muestra el correo, su JSON junto al ideal, su respuesta y el veredicto del juez con la nota del caso. Sirve cualquier id de `casos/` (E.., V.., T..) |
| `python main.py evaluar validacion` | Nota completa (código + juez LLM) del prompt v1 en un conjunto (`entreno`, `validacion` o `test`): una línea por caso, con la explicación del juez si pierde puntos de respuesta, y la media. Guarda `prompt.txt` y `resultados_<conjunto>.json` en `ejecuciones/<fecha_hora>/` |
| `python main.py evaluar entreno --prompt prompts/otro.txt` | Lo mismo con otro prompt |
| `python main.py analizar ejecuciones/<carpeta>/resultados_entreno.json` | Muestra el informe de fallos que leería el generador (sin llamar a la API). Solo acepta resultados de `entreno` |
| `python main.py ronda` | Una ronda de optimización (~90 llamadas, 10-15 min): v1 en validación (ronda 0) → v1 en entrenamiento → análisis de fallos → el generador escribe un prompt nuevo → prompt nuevo en validación → ✅ aceptado si mejora ≥ 2 puntos, ❌ descartado si no. Con `--prompt fichero` parte de otro prompt. Guarda `ronda_0/` y `ronda_1/` en `ejecuciones/<fecha_hora>/` |

Al generador (`gpt-5-mini`) se le piden como máximo 400 palabras; el límite duro es 500. Si se pasa, se le pide otra versión más corta (hasta 3); si ninguna cabe, el prompt se descarta sin evaluarlo.

Dentro de `ronda_1/`, `resultados_entreno.json` y `analisis.json` son del prompt **de partida**; `prompt.txt` (el prompt nuevo), `resultados_validacion.json` y `decision.json` (notas, aceptado y avisos) son del **nuevo**.

Autocomprobaciones sin gastar nada: `python evaluador.py`, `python analizador.py` y `python generador.py`.

(se irá completando en cada fase)
