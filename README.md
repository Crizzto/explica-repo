# 📦 explica-repo

Le pasas una carpeta o un link de GitHub y te explica el proyecto: qué hace, con qué
tecnologías está hecho, qué hace cada archivo importante, cómo fluye el código
y **por dónde empezar a leer**.

## Motores

| Motor | Costo | Necesita | Qué tan profundo |
|---|---|---|---|
| `local` | Gratis, sin internet | Nada | Análisis estático: estructura, dependencias, orden de lectura, alertas |
| `gemini` | Gratis (capa gratuita) | `GEMINI_API_KEY` ([sácala aquí](https://aistudio.google.com/apikey)) | Explicación con IA |
| `ollama` | Gratis, en tu PC | [Ollama](https://ollama.com/download) + `ollama pull qwen2.5-coder:7b` | Explicación con IA (depende de tu PC) |
| `claude` | De pago (~$0.20 por repo mediano) | `ANTHROPIC_API_KEY` | Explicación con IA, la más precisa |

Con `--motor auto` (por defecto) usa la primera IA que tengas configurada; si no hay ninguna, usa `local`.
Si una IA falla, te ofrece el motor local como respaldo.

## Uso

```powershell
python explica.py .                                   # explica la carpeta actual
python explica.py https://github.com/usuario/repo     # clona temporalmente y explica
python explica.py . -m local                          # fuerza el motor propio
python explica.py . -m gemini -i                      # Gemini + chat de seguimiento
python explica.py . -p "¿Dónde se guarda la configuración?"
python explica.py . -m claude --simular               # qué se enviaría y costo aprox.
```

| Opción | Qué hace |
|---|---|
| `-m, --motor` | `auto` · `local` · `gemini` · `ollama` · `claude` |
| `--modelo` | Modelo específico (ej. `gemini-2.5-flash`, `qwen2.5-coder:7b`) |
| `-p, --pregunta` | Pregunta concreta (en `local` hace una búsqueda inteligente en el código) |
| `-i, --interactivo` | Sigue preguntando después de la primera respuesta |
| `-o, --salida` | Dónde guardar (por defecto `EXPLICACION.md`; `-` para no guardar) |
| `--max-chars` | Cuánto código enviar a la IA (por defecto 400k; 60k en Ollama) |
| `--simular` | No llama a la IA |
| `--esfuerzo` | Solo Claude: `low` · `medium` · `high` · `xhigh` · `max` |

## Cómo funciona el motor local

1. **Escaneo** (`escaneo.py`): usa `git ls-files` (respeta `.gitignore`) o recorre la carpeta
   ignorando `node_modules`, `venv`, `dist`, binarios, etc.
2. **Extracción** (`local.py`): de cada archivo saca imports, funciones, clases y su comentario o
   docstring inicial. Soporta Python, JS/TS, HTML y, de forma básica, Java, C#, Go, Rust, C/C++, PHP, Ruby, Lua y GDScript.
3. **Grafo de dependencias**: resuelve qué imports apuntan a otros archivos del repo (incluye
   `<script src>` en HTML y archivos cargados por nombre, como `loadFile("pet.html")` en Electron).
4. **Importancia**: los archivos que más se usan y los puntos de entrada (`main`, `scripts` de
   `package.json`, `if __name__ == "__main__"`...) suben en la lista.
5. **Ruta de lectura**: recorre el grafo desde los puntos de entrada (BFS).
6. **Alertas**: secretos en el código, `.env` subido, `eval`, `innerHTML`, `nodeIntegration: true`,
   `shell=True`, archivos gigantes, código que nadie importa, falta de README o pruebas.

Cuando usas una IA, este análisis también se le envía como pista, así que incluso modelos pequeños
(Ollama) entienden mejor la estructura.

## Archivos

- `explica.py`: línea de comandos
- `escaneo.py`: lectura de archivos del repo
- `local.py`: motor propio (análisis estático y búsqueda)
- `ia.py`: proveedores Claude, Gemini y Ollama (Gemini y Ollama sin librerías extra)
