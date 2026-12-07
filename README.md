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

(se irá completando en cada fase)
