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

(se irá completando en cada fase)
