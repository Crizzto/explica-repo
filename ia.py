"""Proveedores de IA para explica-repo: Claude, Gemini y Ollama (local).

Todos exponen la misma interfaz:
    p.iniciar(contexto, peticion) -> str    # primera respuesta (se imprime en streaming)
    p.seguir(pregunta) -> str               # preguntas de seguimiento, con historial
"""

from __future__ import annotations

import json
import os
import re
import sys
import urllib.error
import urllib.request

from escaneo import Escaneo, arbol, conteo_lenguajes

# ---------------------------------------------------------------------------
# Prompt y contexto (comunes a todos los proveedores)
# ---------------------------------------------------------------------------

SISTEMA = """Eres un ingeniero senior y un excelente mentor. Tu trabajo es explicar \
repositorios de código a alguien que acaba de llegar al proyecto, en español claro y \
directo, sin relleno. Basa todo en el código que se te muestra: cita rutas de archivos \
reales (en `backticks`) y no inventes funciones ni archivos. Si algo no se puede saber \
con lo que ves, dilo."""

PETICION_EXPLICACION = """Explícame este repositorio. Usa exactamente esta estructura en Markdown:

# 📦 <nombre del proyecto>: resumen
Qué es y qué problema resuelve, en 2-4 frases. Para quién es.

## 🧰 Tecnologías
Lenguajes, frameworks, librerías y herramientas clave, cada una con para qué se usa aquí.

## 🗺️ Mapa del proyecto
El árbol de carpetas importante (no todo), con una línea por carpeta o archivo explicando su papel.

## 🔍 Archivos clave
Los archivos más importantes (entre 5 y 15, según el tamaño del proyecto). Para cada uno: qué hace, \
qué funciones o clases destacan y con qué otros archivos se conecta.

## 🔄 Cómo fluye
Qué pasa paso a paso cuando el programa se ejecuta o cuando el usuario hace la acción principal. \
Si ayuda, incluye un diagrama sencillo en texto o en mermaid.

## 📖 Por dónde empezar a leer
Una ruta de lectura ordenada (1, 2, 3...) para entender el proyecto lo más rápido posible, \
diciendo qué buscar en cada archivo.

## ▶️ Cómo ejecutarlo
Los comandos para instalar y correr el proyecto, sacados de los archivos (package.json, README, etc.). \
Si no queda claro, dilo.

## 💡 Observaciones
Hasta 5 puntos concretos: posibles bugs, riesgos de seguridad, deuda técnica o mejoras fáciles, \
cada uno con el archivo donde está."""


def contexto_repo(esc: Escaneo, analisis_estatico: str | None = None) -> str:
    lenguajes = "\n".join(f"- {l}: {n} archivos, {lin} líneas" for l, n, lin in conteo_lenguajes(esc)[:12])
    bloques = [
        f"# Repositorio: {esc.nombre}",
        f"Total de archivos: {len(esc.archivos)} · con contenido incluido: {len(esc.incluidos)}",
        "\n## Lenguajes detectados\n" + (lenguajes or "- (ninguno conocido)"),
        "\n## Árbol de archivos\n```\n" + arbol(esc) + "\n```",
    ]
    if analisis_estatico:
        bloques.append("\n## Análisis estático previo (hecho por una herramienta, úsalo como pista)\n"
                       + analisis_estatico)
    no_leidos = [a for a in esc.archivos if not a.incluido]
    if no_leidos:
        lista = "\n".join(f"- {a.ruta} ({a.motivo_omitido or 'fuera del límite de tamaño'})"
                          for a in no_leidos[:300])
        mas = f"\n- ... y {len(no_leidos) - 300} más" if len(no_leidos) > 300 else ""
        bloques.append(
            "\n## Archivos cuyo contenido NO se incluyó\n"
            "Aparecen en el árbol pero no puedes ver su contenido; no inventes lo que hacen, "
            "dedúcelo solo por nombre y contexto, y dilo cuando lo hagas.\n" + lista + mas
        )
    bloques.append("\n## Contenido de los archivos")
    for a in esc.incluidos:
        bloques.append(f'\n<archivo ruta="{a.ruta}">\n{a.contenido}\n</archivo>')
    return "\n".join(bloques)


class ErrorIA(Exception):
    """Error con un mensaje listo para mostrar al usuario."""


def _limpiar_linea_estado():
    print("\r" + " " * 40 + "\r", end="", file=sys.stderr, flush=True)


# ---------------------------------------------------------------------------
# Claude (Anthropic)
# ---------------------------------------------------------------------------

class Claude:
    nombre = "Claude"
    MODELO = "claude-opus-5-5"
    max_chars_default = 400_000

    def __init__(self, modelo: str | None = None, esfuerzo: str = "medium"):
        try:
            import anthropic
        except ImportError:
            raise ErrorIA("Falta la librería de Claude. Instálala con:  pip install anthropic")
        self.anthropic = anthropic
        self.modelo = modelo or self.MODELO
        self.esfuerzo = esfuerzo
        self.mensajes: list = []
        try:
            self.client = anthropic.Anthropic()
        except Exception as e:
            raise ErrorIA(f"No se pudo crear el cliente de Claude: {e}")

    @staticmethod
    def disponible() -> bool:
        return bool(os.environ.get("ANTHROPIC_API_KEY") or os.environ.get("ANTHROPIC_AUTH_TOKEN"))

    @staticmethod
    def _para_reenviar(contenido: list) -> list:
        """Tras un cambio de modelo (bloque `fallback`), los bloques thinking/tool_use
        anteriores al último `fallback` no se reenvían, según la documentación de la API."""
        tipos = [getattr(b, "type", None) for b in contenido]
        if "fallback" not in tipos:
            return list(contenido)
        ultimo = len(tipos) - 1 - tipos[::-1].index("fallback")
        quitar = {"thinking", "redacted_thinking", "tool_use"}
        return [b for i, b in enumerate(contenido) if i >= ultimo or tipos[i] not in quitar]

    def _enviar(self) -> str:
        a = self.anthropic
        partes: list[str] = []
        try:
            with self.client.beta.messages.stream(
                model=self.modelo,
                max_tokens=64000,
                system=SISTEMA,
                messages=self.mensajes,
                thinking={"type": "adaptive"},
                output_config={"effort": self.esfuerzo},
                cache_control={"type": "ephemeral"},      # el repo queda en caché
                betas=["server-side-fallback-2026-07-01"],
                fallbacks="default",                       # si el modelo se niega, otro responde
            ) as stream:
                print("🤔 Analizando con Claude...", end="", file=sys.stderr, flush=True)
                primero = True
                for texto in stream.text_stream:
                    if primero:
                        _limpiar_linea_estado()
                        primero = False
                    print(texto, end="", flush=True)
                    partes.append(texto)
                final = stream.get_final_message()
        except a.AuthenticationError:
            raise ErrorIA("La API key de Anthropic no es válida. Revisa ANTHROPIC_API_KEY.")
        except a.PermissionDeniedError as e:
            raise ErrorIA(f"Tu cuenta no tiene permiso para esto: {e.message}")
        except a.RateLimitError:
            raise ErrorIA("Límite de uso de Claude alcanzado. Espera un poco y vuelve a intentar.")
        except a.BadRequestError as e:
            raise ErrorIA(f"Petición inválida: {e.message}")
        except a.APIStatusError as e:
            raise ErrorIA(f"Error de la API de Claude ({e.status_code}): {e.message}")
        except a.APIConnectionError:
            raise ErrorIA("No hay conexión con la API de Claude. Revisa tu internet.")
        except TypeError as e:
            if "authentication" not in str(e):
                raise
            raise ErrorIA("No encontré tu API key de Anthropic (ANTHROPIC_API_KEY).")

        print()
        if final.stop_reason == "refusal":
            print("\n⚠️ El modelo se negó a responder esta petición.", file=sys.stderr)
        elif final.stop_reason == "max_tokens":
            print("\n⚠️ La respuesta se cortó por longitud.", file=sys.stderr)
        u = final.usage
        leidos = getattr(u, "cache_read_input_tokens", 0) or 0
        escritos = getattr(u, "cache_creation_input_tokens", 0) or 0
        print(f"\n📊 Tokens: {u.input_tokens + leidos + escritos:,} de entrada "
              f"({leidos:,} desde caché) · {u.output_tokens:,} de salida", file=sys.stderr)
        self.mensajes.append({"role": "assistant", "content": self._para_reenviar(final.content)})
        return "".join(partes)

    def iniciar(self, contexto: str, peticion: str) -> str:
        self.mensajes = [{"role": "user", "content": [
            {"type": "text", "text": contexto},
            {"type": "text", "text": peticion},
        ]}]
        return self._enviar()

    def seguir(self, pregunta: str) -> str:
        self.mensajes.append({"role": "user", "content": pregunta})
        return self._enviar()


# ---------------------------------------------------------------------------
# HTTP sencillo (para Gemini y Ollama, sin librerías extra)
# ---------------------------------------------------------------------------

def _peticion(url: str, datos: dict | None = None, headers: dict | None = None, timeout: float = 30):
    cuerpo = json.dumps(datos).encode("utf-8") if datos is not None else None
    req = urllib.request.Request(url, data=cuerpo, headers={"Content-Type": "application/json", **(headers or {})},
                                 method="POST" if cuerpo else "GET")
    return urllib.request.urlopen(req, timeout=timeout)


def _mensaje_http(e: urllib.error.HTTPError) -> str:
    try:
        return json.loads(e.read().decode("utf-8")).get("error", {}).get("message", "") or str(e)
    except Exception:
        return str(e)


# ---------------------------------------------------------------------------
# Gemini (Google) — tiene capa gratuita
# ---------------------------------------------------------------------------

class Gemini:
    nombre = "Gemini"
    BASE = "https://generativelanguage.googleapis.com/v1beta"
    RESPALDO = ["gemini-3.5-flash", "gemini-2.5-flash"]
    max_chars_default = 400_000

    def __init__(self, modelo: str | None = None, esfuerzo: str = "medium"):
        self.key = os.environ.get("GEMINI_API_KEY") or os.environ.get("GOOGLE_API_KEY")
        if not self.key:
            raise ErrorIA(
                "No encontré tu API key de Gemini.\n"
                "   1. Créala gratis en https://aistudio.google.com/apikey\n"
                "   2. En PowerShell:  setx GEMINI_API_KEY \"AIza...\"\n"
                "   3. Cierra y abre la terminal."
            )
        self.preferido = modelo
        self.contents: list = []
        self._cadena: list[str] | None = None
        self.modelo_usado: str | None = None

    @staticmethod
    def disponible() -> bool:
        return bool(os.environ.get("GEMINI_API_KEY") or os.environ.get("GOOGLE_API_KEY"))

    def _cadena_modelos(self) -> list[str]:
        """Igual que en mascota-ia: Flash más nuevo primero, luego Flash-Lite, luego Pro."""
        if self._cadena is not None:
            return self._cadena
        nombres = []
        try:
            with _peticion(f"{self.BASE}/models?pageSize=200", headers={"x-goog-api-key": self.key}, timeout=15) as r:
                for m in json.loads(r.read().decode("utf-8")).get("models", []):
                    if "generateContent" in m.get("supportedGenerationMethods", []):
                        nombres.append(m["name"].removeprefix("models/"))
        except urllib.error.HTTPError as e:
            if e.code in (400, 401, 403):
                raise ErrorIA(f"Gemini rechazó la API key: {_mensaje_http(e)}")
        except (urllib.error.URLError, TimeoutError, OSError):
            pass
        rankeados = []
        for n in nombres:
            m = re.fullmatch(r"gemini-(\d+(?:\.\d+)?)-(flash|pro)(-lite)?", n)
            if m:
                tier = 2 if m.group(2) == "pro" else 1 if m.group(3) else 0
                rankeados.append((tier, -float(m.group(1)), n))
        cadena = [n for _, _, n in sorted(rankeados)]
        if self.preferido:
            cadena = [self.preferido] + [c for c in cadena if c != self.preferido]
        self._cadena = (cadena or self.RESPALDO)[:5]
        return self._cadena

    def _enviar(self) -> str:
        cuerpo = {
            "systemInstruction": {"parts": [{"text": SISTEMA}]},
            "contents": self.contents,
            "generationConfig": {"maxOutputTokens": 32768},
        }
        ultimo_error = None
        for modelo in ([self.modelo_usado] if self.modelo_usado else self._cadena_modelos()):
            print(f"🤔 Analizando con {modelo}...", end="", file=sys.stderr, flush=True)
            partes: list[str] = []
            uso, fin = {}, None
            try:
                url = f"{self.BASE}/models/{modelo}:streamGenerateContent?alt=sse"
                with _peticion(url, cuerpo, headers={"x-goog-api-key": self.key}, timeout=120) as r:
                    for crudo in r:
                        linea = crudo.decode("utf-8", "replace").strip()
                        if not linea.startswith("data:"):
                            continue
                        obj = json.loads(linea[5:])
                        uso = obj.get("usageMetadata", uso)
                        for cand in obj.get("candidates", [])[:1]:
                            fin = cand.get("finishReason", fin)
                            for p in cand.get("content", {}).get("parts", []):
                                if p.get("thought") or not p.get("text"):
                                    continue
                                if not partes:
                                    _limpiar_linea_estado()
                                print(p["text"], end="", flush=True)
                                partes.append(p["text"])
            except urllib.error.HTTPError as e:
                _limpiar_linea_estado()
                msg = _mensaje_http(e)
                if e.code in (400, 401, 403) and "key" in msg.lower():
                    raise ErrorIA(f"Gemini rechazó la API key: {msg}")
                if partes or e.code not in (404, 429, 500, 502, 503, 504):
                    raise ErrorIA(f"Error de Gemini ({e.code}): {msg}")
                razon = {429: "agotó su cuota", 503: "está saturado", 404: "no está disponible"}.get(e.code, "falló")
                print(f"⚠️ {modelo} {razon}, probando otro modelo...", file=sys.stderr)
                ultimo_error = f"{e.code}: {msg}"
                continue
            except (urllib.error.URLError, TimeoutError, OSError) as e:
                _limpiar_linea_estado()
                if partes:
                    raise ErrorIA(f"Se cortó la conexión con Gemini: {e}")
                print(f"⚠️ {modelo} no responde, probando otro modelo...", file=sys.stderr)
                ultimo_error = str(e)
                continue

            if not partes:
                _limpiar_linea_estado()
                if fin in ("SAFETY", "PROHIBITED_CONTENT", "BLOCKLIST"):
                    raise ErrorIA("Gemini bloqueó la respuesta por sus filtros de seguridad.")
                ultimo_error = f"respuesta vacía (finishReason={fin})"
                continue

            print()
            if fin == "MAX_TOKENS":
                print("\n⚠️ La respuesta se cortó por longitud.", file=sys.stderr)
            print(f"\n📊 {modelo} · tokens: {uso.get('promptTokenCount', 0):,} de entrada · "
                  f"{uso.get('candidatesTokenCount', 0):,} de salida", file=sys.stderr)
            self.modelo_usado = modelo   # en el chat seguimos con el mismo
            texto = "".join(partes)
            self.contents.append({"role": "model", "parts": [{"text": texto}]})
            return texto
        raise ErrorIA(f"Ningún modelo de Gemini respondió. Último error: {ultimo_error}")

    def iniciar(self, contexto: str, peticion: str) -> str:
        self.contents = [{"role": "user", "parts": [{"text": contexto}, {"text": peticion}]}]
        return self._enviar()

    def seguir(self, pregunta: str) -> str:
        self.contents.append({"role": "user", "parts": [{"text": pregunta}]})
        return self._enviar()


# ---------------------------------------------------------------------------
# Ollama — modelos en tu propia PC, gratis y sin internet
# ---------------------------------------------------------------------------

class Ollama:
    nombre = "Ollama"
    max_chars_default = 60_000   # los modelos locales tienen menos memoria de contexto

    def __init__(self, modelo: str | None = None, esfuerzo: str = "medium"):
        self.base = os.environ.get("OLLAMA_HOST", "http://localhost:11434").rstrip("/")
        if not self.base.startswith("http"):
            self.base = "http://" + self.base
        modelos = self.listar(self.base)
        if modelos is None:
            raise ErrorIA(
                "Ollama no está corriendo.\n"
                "   1. Instálalo desde https://ollama.com/download\n"
                "   2. Descarga un modelo:  ollama pull qwen2.5-coder:7b\n"
                "   3. Vuelve a correr explica-repo con --motor ollama"
            )
        if not modelos:
            raise ErrorIA("Ollama está corriendo pero no tienes modelos. Prueba:  ollama pull qwen2.5-coder:7b")
        if modelo and modelo not in modelos and modelo + ":latest" not in modelos:
            raise ErrorIA(f"No tienes el modelo «{modelo}». Tus modelos: {', '.join(modelos)}")
        preferidos = [m for m in modelos if re.search(r"coder|qwen|llama|gemma|mistral|deepseek", m)]
        self.modelo = modelo or (preferidos or modelos)[0]
        self.mensajes: list = []

    @staticmethod
    def listar(base: str | None = None) -> list[str] | None:
        base = (base or os.environ.get("OLLAMA_HOST", "http://localhost:11434")).rstrip("/")
        if not base.startswith("http"):
            base = "http://" + base
        try:
            with _peticion(f"{base}/api/tags", timeout=2) as r:
                return [m["name"] for m in json.loads(r.read().decode("utf-8")).get("models", [])]
        except Exception:
            return None

    @classmethod
    def disponible(cls) -> bool:
        return bool(cls.listar())

    def _enviar(self) -> str:
        total_chars = sum(len(m["content"]) for m in self.mensajes) + len(SISTEMA)
        num_ctx = min(131072, max(8192, int(total_chars / 3.5) + 8192))
        cuerpo = {
            "model": self.modelo,
            "messages": [{"role": "system", "content": SISTEMA}] + self.mensajes,
            "stream": True,
            "options": {"num_ctx": num_ctx},
        }
        print(f"🤔 Analizando con {self.modelo} (en tu PC, puede tardar)...", end="", file=sys.stderr, flush=True)
        partes: list[str] = []
        final = {}
        try:
            with _peticion(f"{self.base}/api/chat", cuerpo, timeout=600) as r:
                for crudo in r:
                    if not crudo.strip():
                        continue
                    obj = json.loads(crudo.decode("utf-8"))
                    if obj.get("error"):
                        raise ErrorIA(f"Ollama: {obj['error']}")
                    trozo = obj.get("message", {}).get("content", "")
                    if trozo:
                        if not partes:
                            _limpiar_linea_estado()
                        print(trozo, end="", flush=True)
                        partes.append(trozo)
                    if obj.get("done"):
                        final = obj
        except urllib.error.HTTPError as e:
            _limpiar_linea_estado()
            raise ErrorIA(f"Error de Ollama ({e.code}): {_mensaje_http(e)}")
        except (urllib.error.URLError, TimeoutError, OSError) as e:
            _limpiar_linea_estado()
            raise ErrorIA(f"Se perdió la conexión con Ollama: {e}")
        print()
        print(f"\n📊 {self.modelo} · tokens: {final.get('prompt_eval_count', 0):,} de entrada · "
              f"{final.get('eval_count', 0):,} de salida · contexto {num_ctx:,}", file=sys.stderr)
        texto = "".join(partes)
        self.mensajes.append({"role": "assistant", "content": texto})
        return texto

    def iniciar(self, contexto: str, peticion: str) -> str:
        self.mensajes = [{"role": "user", "content": contexto + "\n\n" + peticion}]
        return self._enviar()

    def seguir(self, pregunta: str) -> str:
        self.mensajes.append({"role": "user", "content": pregunta})
        return self._enviar()


PROVEEDORES = {"claude": Claude, "gemini": Gemini, "ollama": Ollama}
