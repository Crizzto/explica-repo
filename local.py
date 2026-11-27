"""
Motor propio de explicación: análisis estático, sin IA, gratis y sin internet.

Qué hace:
  1. Extrae de cada archivo sus imports, funciones, clases y comentario inicial.
  2. Resuelve qué imports apuntan a otros archivos del repo → grafo de dependencias.
  3. Detecta tecnologías (package.json, requirements, imports) y el tipo de proyecto.
  4. Encuentra los puntos de entrada y calcula qué archivos son más importantes.
  5. Arma la ruta de lectura recorriendo el grafo desde los puntos de entrada.
  6. Busca problemas comunes: secretos en el código, eval, nodeIntegration, etc.
"""

from __future__ import annotations

import json
import math
import posixpath
import re
import sys
import unicodedata
from collections import Counter, defaultdict
from dataclasses import dataclass, field

from escaneo import CODIGO, ENTRADAS, Archivo, Escaneo, arbol, conteo_lenguajes

try:
    import tomllib
except ImportError:  # Python < 3.11
    tomllib = None

# ---------------------------------------------------------------------------
# Base de conocimiento: tecnologías populares y para qué sirven
# ---------------------------------------------------------------------------

TECNOLOGIAS = {
    # --- JavaScript / TypeScript ---
    "react": "librería para construir interfaces con componentes",
    "react-dom": "renderiza los componentes de React en el navegador",
    "next": "framework de React con rutas, SSR y API integradas",
    "vue": "framework para interfaces reactivas",
    "nuxt": "framework de Vue con SSR y rutas",
    "svelte": "framework de interfaces que compila a JS puro",
    "@angular/core": "framework completo para aplicaciones web",
    "express": "servidor web / API minimalista para Node.js",
    "fastify": "servidor web rápido para Node.js",
    "koa": "servidor web minimalista para Node.js",
    "@nestjs/core": "framework de backend estructurado para Node.js",
    "electron": "crea apps de escritorio con HTML, CSS y JS",
    "vite": "servidor de desarrollo y empaquetador rápido",
    "webpack": "empaquetador de módulos JS",
    "typescript": "JavaScript con tipos",
    "tailwindcss": "framework de CSS con clases utilitarias",
    "prisma": "ORM para trabajar con bases de datos",
    "@prisma/client": "cliente del ORM Prisma",
    "mongoose": "modelado de datos para MongoDB",
    "sequelize": "ORM para bases de datos SQL",
    "socket.io": "comunicación en tiempo real (WebSockets)",
    "ws": "WebSockets para Node.js",
    "axios": "cliente HTTP para hacer peticiones",
    "jest": "framework de pruebas",
    "vitest": "framework de pruebas (estilo Vite)",
    "mocha": "framework de pruebas",
    "eslint": "revisa el estilo y errores comunes del código",
    "prettier": "formateador automático de código",
    "three": "gráficos 3D en el navegador (WebGL)",
    "phaser": "motor de videojuegos 2D para el navegador",
    "discord.js": "crear bots de Discord",
    "@anthropic-ai/sdk": "SDK oficial para usar la IA Claude",
    "openai": "SDK para usar modelos de OpenAI",
    "@google/genai": "SDK para usar la IA Gemini de Google",
    "@google/generative-ai": "SDK (anterior) para usar Gemini",
    "zod": "valida datos y define esquemas con tipos",
    "dotenv": "carga variables de entorno desde un archivo .env",
    "jsonwebtoken": "crea y verifica tokens JWT (autenticación)",
    "bcrypt": "cifra contraseñas de forma segura",
    "bcryptjs": "cifra contraseñas de forma segura",
    "cors": "permite peticiones desde otros dominios",
    "firebase": "backend como servicio de Google (auth, base de datos)",
    "@supabase/supabase-js": "backend como servicio (Postgres, auth)",
    "redux": "manejo de estado global",
    "@reduxjs/toolkit": "manejo de estado global (Redux moderno)",
    "zustand": "manejo de estado global sencillo",
    "react-router-dom": "rutas/páginas en aplicaciones React",
    "chart.js": "gráficas en el navegador",
    "d3": "visualización de datos a medida",
    "puppeteer": "controla Chrome de forma automática",
    "playwright": "automatiza navegadores (pruebas, scraping)",
    "sqlite3": "base de datos SQLite",
    "better-sqlite3": "base de datos SQLite (rápida y síncrona)",
    "pg": "cliente de PostgreSQL",
    "mysql2": "cliente de MySQL",
    "mongodb": "cliente de MongoDB",
    "electron-store": "guarda configuración local en apps Electron",
    "electron-builder": "empaqueta apps Electron en instaladores",
    "nodemon": "reinicia el servidor al guardar cambios",
    "jquery": "manipulación del DOM (clásico)",
    "bootstrap": "framework de CSS con componentes listos",
    "multer": "manejo de subida de archivos",
    "nodemailer": "envío de correos",
    "lodash": "utilidades para arreglos y objetos",
    "date-fns": "manejo de fechas",
    "dayjs": "manejo de fechas",
    "uuid": "genera identificadores únicos",
    # --- Python ---
    "flask": "framework web ligero",
    "django": "framework web completo (ORM, admin, auth)",
    "fastapi": "framework para APIs rápidas con tipos",
    "uvicorn": "servidor para apps ASGI (FastAPI)",
    "requests": "hacer peticiones HTTP",
    "httpx": "peticiones HTTP (también asíncronas)",
    "numpy": "cálculo numérico con arreglos",
    "pandas": "análisis y manipulación de datos en tablas",
    "matplotlib": "gráficas",
    "seaborn": "gráficas estadísticas",
    "plotly": "gráficas interactivas",
    "scikit-learn": "machine learning clásico",
    "tensorflow": "deep learning",
    "torch": "deep learning (PyTorch)",
    "keras": "deep learning de alto nivel",
    "opencv-python": "visión por computadora",
    "pillow": "manipulación de imágenes",
    "pygame": "videojuegos 2D",
    "tkinter": "interfaces gráficas de escritorio",
    "pyqt5": "interfaces gráficas de escritorio (Qt)",
    "pyqt6": "interfaces gráficas de escritorio (Qt)",
    "pyside6": "interfaces gráficas de escritorio (Qt)",
    "customtkinter": "interfaces de escritorio modernas sobre tkinter",
    "kivy": "apps multiplataforma con interfaz táctil",
    "streamlit": "apps web de datos en pocas líneas",
    "gradio": "interfaces web para demos de IA",
    "sqlalchemy": "ORM y acceso a bases de datos SQL",
    "pydantic": "validación de datos con tipos",
    "pytest": "framework de pruebas",
    "beautifulsoup4": "extraer datos de HTML (scraping)",
    "selenium": "automatizar navegadores",
    "scrapy": "framework de scraping",
    "anthropic": "SDK oficial para usar la IA Claude",
    "google-genai": "SDK para usar la IA Gemini",
    "langchain": "framework para apps con modelos de lenguaje",
    "discord.py": "crear bots de Discord",
    "python-telegram-bot": "crear bots de Telegram",
    "click": "crear herramientas de línea de comandos",
    "typer": "crear herramientas de línea de comandos con tipos",
    "rich": "texto con colores y tablas en la terminal",
    "python-dotenv": "carga variables de entorno desde .env",
    "jinja2": "plantillas HTML",
    "celery": "tareas en segundo plano",
    "redis": "base de datos en memoria / caché",
    "psycopg2": "cliente de PostgreSQL",
    "pymongo": "cliente de MongoDB",
    "scapy": "crear y analizar paquetes de red",
    "paramiko": "conexiones SSH",
    "netmiko": "automatizar equipos de red por SSH (Cisco, etc.)",
    "napalm": "automatización de redes multi-fabricante",
    "nmap": "escaneo de redes (python-nmap)",
    "networkx": "grafos y redes",
    "dash": "dashboards web con Python",
    "pyyaml": "leer y escribir YAML",
    "werkzeug": "utilidades WSGI: peticiones y respuestas HTTP (base de Flask)",
    "itsdangerous": "firma datos de forma segura (cookies, tokens)",
    "markupsafe": "escapa texto para insertarlo en HTML de forma segura",
    "blinker": "señales/eventos entre partes del código",
    "typing_extensions": "tipos nuevos para versiones viejas de Python",
    "gevent": "concurrencia con corrutinas",
    "cryptography": "criptografía (cifrado, certificados)",
    "colorama": "colores en la terminal",
    "tqdm": "barras de progreso",
    "openpyxl": "leer y escribir Excel",
    "argparse": "argumentos de línea de comandos",
    "sqlite3": "base de datos SQLite",
    "asyncio": "programación asíncrona",
    "socket": "conexiones de red de bajo nivel",
    "threading": "hilos de ejecución",
    "subprocess": "ejecutar otros programas",
}

# Nombre con el que se importa → nombre del paquete
ALIAS_PY = {
    "cv2": "opencv-python", "PIL": "pillow", "sklearn": "scikit-learn",
    "bs4": "beautifulsoup4", "yaml": "pyyaml", "dotenv": "python-dotenv",
    "discord": "discord.py", "telegram": "python-telegram-bot",
    "PyQt5": "pyqt5", "PyQt6": "pyqt6", "PySide6": "pyside6",
    "google": "google-genai",
}

# Módulos estándar que vale la pena mencionar como tecnología
STDLIB_RELEVANTES = {"tkinter", "sqlite3", "asyncio", "socket", "argparse", "threading", "subprocess"}

NODE_BUILTINS = {
    "fs", "path", "os", "http", "https", "url", "crypto", "events", "util", "stream",
    "child_process", "readline", "net", "dns", "zlib", "buffer", "assert", "cluster",
    "worker_threads", "querystring", "timers", "tty", "dgram", "process", "module", "v8", "vm",
}

STDLIB_PY = set(getattr(sys, "stdlib_module_names", ())) | {"__future__"}

EXT_JS = {".js", ".mjs", ".cjs", ".jsx", ".ts", ".tsx", ".vue", ".svelte"}
SUFIJOS_JS = ["", ".js", ".ts", ".jsx", ".tsx", ".mjs", ".cjs", ".vue", ".svelte", ".json",
              "/index.js", "/index.ts", "/index.jsx", "/index.tsx"]

# ---------------------------------------------------------------------------
# Estructuras
# ---------------------------------------------------------------------------


@dataclass(eq=False)
class Info:
    archivo: Archivo
    imports_crudos: list[str] = field(default_factory=list)
    internos: list[str] = field(default_factory=list)       # rutas de otros archivos del repo
    externos: list[str] = field(default_factory=list)       # paquetes externos
    funciones: list[str] = field(default_factory=list)
    clases: list[str] = field(default_factory=list)
    descripcion: str | None = None
    tiene_main: bool = False
    importado_por: list[str] = field(default_factory=list)
    es_entrada: bool = False
    rol: str = ""
    puntaje: float = 0.0

    @property
    def ruta(self) -> str:
        return self.archivo.ruta


@dataclass
class Analisis:
    esc: Escaneo
    info: dict[str, Info]
    pkg: dict
    deps_declaradas: dict[str, str]          # paquete → "npm" / "pip"
    tecnologias: list[tuple[str, str]]       # (nombre, descripción)
    otras_deps: list[str]
    tipo: str
    descripcion: str | None
    entradas: list[str]
    clave: list[str]
    orden_lectura: list[tuple[str, str]]     # (ruta, qué buscar)
    comandos: list[str]
    observaciones: list[str]


# ---------------------------------------------------------------------------
# Utilidades de texto
# ---------------------------------------------------------------------------

def limpiar_descripcion(texto: str) -> str | None:
    texto = re.sub(r"^\s*[*#/!\-]+\s?", "", texto, flags=re.M)     # marcas de comentario
    parrafo = re.split(r"\n\s*\n", texto.strip())[0]
    parrafo = re.sub(r"\s+", " ", parrafo).strip()
    ignorar = ("eslint", "@ts-", "use strict", "-*-", "prettier", "jshint", "type:", "@flow")
    if len(parrafo) < 8 or any(x in parrafo.lower() for x in ignorar):
        return None
    if len(parrafo) > 220:
        corte = parrafo[:220].rsplit(". ", 1)[0]
        parrafo = (corte if len(corte) > 60 else parrafo[:217]) + "…"
    return parrafo


def comentario_inicial(texto: str, ext: str) -> str | None:
    t = texto.lstrip("﻿")
    t = re.sub(r"^#!.*\n", "", t)
    if ext == ".py":
        m = re.match(r'\s*(?:#[^\n]*\n\s*)*[rRuU]?("""|\'\'\')(.*?)\1', t, re.S)
        if m:
            return limpiar_descripcion(m.group(2))
        m = re.match(r"\s*((?:#[^\n]*\n)+)", t)
        return limpiar_descripcion(m.group(1)) if m else None
    if ext in (".html", ".vue", ".svelte", ".xml", ".md"):
        m = re.search(r"<!--(.*?)-->", t[:2000], re.S)
        return limpiar_descripcion(m.group(1)) if m else None
    m = re.match(r'\s*(?:["\']use strict["\'];?\s*)?/\*(.*?)\*/', t, re.S)
    if m:
        return limpiar_descripcion(m.group(1))
    m = re.match(r'\s*(?:["\']use strict["\'];?\s*)?((?:(?://|#|--)[^\n]*\n)+)', t)
    return limpiar_descripcion(m.group(1)) if m else None


def sin_acentos(s: str) -> str:
    return "".join(c for c in unicodedata.normalize("NFD", s) if unicodedata.category(c) != "Mn")


def unicos(seq):
    vistos, out = set(), []
    for x in seq:
        if x not in vistos:
            vistos.add(x)
            out.append(x)
    return out


# ---------------------------------------------------------------------------
# Extracción por lenguaje
# ---------------------------------------------------------------------------

def sin_cadenas_largas(t: str) -> str:
    """Quita los textos entre triple comilla (docstrings), conservando los saltos de línea,
    para no confundir ejemplos dentro de la documentación con imports reales."""
    return re.sub(r'("""|\'\'\')(.*?)\1', lambda m: "\n" * m.group(0).count("\n"), t, flags=re.S)


def doc_de_simbolo(t: str, ext: str) -> str | None:
    """Si el archivo no tiene comentario inicial, usa la documentación de su
    primera clase o función pública."""
    if ext == ".py":
        m = re.search(r'^(?:class|def|async def)[ \t]+([A-Za-z]\w*)[^\n]*:[ \t]*\n[ \t]+[rRuU]?("""|\'\'\')(.*?)\2',
                      t, re.M | re.S)
        if m:
            desc = limpiar_descripcion(m.group(3))
            return f"`{m.group(1)}`: {desc}" if desc else None
    elif ext in EXT_JS:
        m = re.search(r"/\*\*(.*?)\*/\s*(?:export\s+)?(?:default\s+)?(?:async\s+)?(?:class|function)\s+([A-Za-z_$][\w$]*)",
                      t, re.S)
        if m:
            desc = limpiar_descripcion(re.sub(r"@\w+.*", "", m.group(1)))
            return f"`{m.group(2)}`: {desc}" if desc else None
    return None


def extraer_python(t: str, inf: Info):
    t = sin_cadenas_largas(t)
    for m in re.finditer(r"^[ \t]*import[ \t]+([^\n#;]+)", t, re.M):
        for parte in m.group(1).split(","):
            nombre = parte.strip().split()[0] if parte.strip() else ""
            if re.fullmatch(r"[\w\.]+", nombre):
                inf.imports_crudos.append(nombre)
    for m in re.finditer(r"^[ \t]*from[ \t]+(\.*[\w\.]*)[ \t]+import[ \t]+\(?([^\n#)]*)", t, re.M):
        mod, nombres = m.group(1), m.group(2)
        subs = [n.strip().split()[0] for n in nombres.split(",") if n.strip() and n.strip() != "*"]
        inf.imports_crudos.append(mod + "|" + ",".join(subs))
    inf.funciones = re.findall(r"^(?:async[ \t]+)?def[ \t]+(\w+)", t, re.M)
    inf.clases = re.findall(r"^class[ \t]+(\w+)", t, re.M)
    inf.tiene_main = bool(re.search(r"""if\s+__name__\s*==\s*['"]__main__['"]""", t))


def extraer_js(t: str, inf: Info):
    patrones = [
        r"""\bimport\s+(?:[\w*{}\s,$]+?\s+from\s+)?['"]([^'"\n]+)['"]""",
        r"""\bexport\s+(?:\*|\{[^}]*\})\s+from\s+['"]([^'"\n]+)['"]""",
        r"""\brequire\(\s*['"]([^'"\n]+)['"]\s*\)""",
        r"""\bimport\(\s*['"]([^'"\n]+)['"]\s*\)""",
    ]
    for p in patrones:
        inf.imports_crudos += re.findall(p, t)
    inf.funciones = unicos(
        re.findall(r"^[ \t]{0,2}(?:export\s+)?(?:default\s+)?(?:async\s+)?function\s*\*?\s+([A-Za-z_$][\w$]*)", t, re.M)
        + re.findall(r"^[ \t]{0,2}(?:export\s+)?(?:const|let|var)\s+([A-Za-z_$][\w$]*)\s*=\s*(?:async\s+)?"
                     r"(?:function\b|\([^)]*\)\s*=>|[A-Za-z_$][\w$]*\s*=>)", t, re.M)
    )
    inf.clases = re.findall(r"^[ \t]{0,2}(?:export\s+)?(?:default\s+)?class\s+([A-Za-z_$][\w$]*)", t, re.M)
    # Archivos cargados por nombre (Electron loadFile, preload, sendFile, etc.)
    for lit in re.findall(r"""['"`]([\w\-./]+\.(?:html|js|py))['"`]""", t):
        if lit not in inf.imports_crudos:
            inf.imports_crudos.append("carga:" + lit)
    if re.search(r"""\bpath\.join\([^)]*['"]([\w\-]+)['"]\s*,\s*['"]([\w\-]+\.html)['"]""", t):
        for d, f in re.findall(r"""path\.join\([^)]*['"]([\w\-]+)['"]\s*,\s*['"]([\w\-]+\.html)['"]""", t):
            inf.imports_crudos.append(f"carga:{d}/{f}")


def extraer_html(t: str, inf: Info):
    inf.imports_crudos += re.findall(r"""<script[^>]+src=["']([^"']+)["']""", t, re.I)
    inf.imports_crudos += re.findall(r"""<link[^>]+href=["']([^"']+\.css[^"']*)["']""", t, re.I)
    titulo = re.search(r"<title>(.*?)</title>", t, re.I | re.S)
    if titulo and titulo.group(1).strip():
        inf.descripcion = inf.descripcion or f"Página «{titulo.group(1).strip()}»"
    # JS embebido en <script> sin src
    for bloque in re.findall(r"<script(?![^>]*src)[^>]*>(.*?)</script>", t, re.I | re.S):
        sub = Info(archivo=inf.archivo)
        extraer_js(bloque, sub)
        inf.imports_crudos += sub.imports_crudos
        inf.funciones += sub.funciones


GENERICO = {
    # ext: (funciones, clases, imports internos, main)
    (".java", ".kt", ".cs"): (
        r"^\s*(?:public|private|protected|internal|static|override|suspend|fun|\s)*\s*(?:fun\s+|[\w<>\[\],\s]+\s+)(\w+)\s*\([^;]*\)\s*(?:\{|=|:)",
        r"\b(?:class|interface|enum|record|object)\s+(\w+)",
        None,
        r"static\s+void\s+[Mm]ain\s*\(|fun\s+main\s*\(",
    ),
    (".go",): (r"^func\s+(?:\([^)]*\)\s*)?(\w+)", r"^type\s+(\w+)\s+(?:struct|interface)", None, r"func\s+main\s*\("),
    (".rs",): (r"^\s*(?:pub(?:\([^)]*\))?\s+)?(?:async\s+)?fn\s+(\w+)", r"^\s*(?:pub\s+)?(?:struct|enum|trait)\s+(\w+)",
               r"^\s*(?:pub\s+)?mod\s+(\w+)\s*;", r"fn\s+main\s*\("),
    (".c", ".h", ".cpp", ".hpp"): (
        r"^(?!\s*(?:if|for|while|switch|return|else)\b)[A-Za-z_][\w\s\*&:<>,]*?\b([A-Za-z_]\w*)\s*\([^;{]*\)\s*\{",
        r"^\s*(?:class|struct)\s+(\w+)\s*[:{]", r'#include\s+"([^"]+)"', r"\bint\s+main\s*\(",
    ),
    (".php",): (r"function\s+(\w+)", r"\bclass\s+(\w+)", r"""(?:require|include)(?:_once)?\s*\(?\s*['"]([^'"]+)['"]""", None),
    (".rb",): (r"^\s*def\s+([\w?!.]+)", r"^\s*class\s+(\w+)", r"""require_relative\s+['"]([^'"]+)['"]""", None),
    (".lua",): (r"function\s+([\w.:]+)", None, r"""require\s*\(?\s*['"]([^'"]+)['"]""", None),
    (".gd",): (r"^func\s+(\w+)", r"^class_name\s+(\w+)", r"""(?:pre)?load\(\s*["']res://([^"']+)["']""", None),
    (".sh", ".ps1", ".bat"): (r"^\s*function\s+([\w-]+)|^(\w+)\s*\(\)\s*\{", None, None, None),
}


def extraer_generico(t: str, inf: Info):
    for exts, (fun, cla, imp, main) in GENERICO.items():
        if inf.archivo.ext in exts:
            if fun:
                inf.funciones = unicos(x if isinstance(x, str) else next(filter(None, x), "")
                                       for x in re.findall(fun, t, re.M))[:40]
            if cla:
                inf.clases = unicos(re.findall(cla, t, re.M))
            if imp:
                inf.imports_crudos = re.findall(imp, t, re.M)
            if main:
                inf.tiene_main = bool(re.search(main, t))
            return


# ---------------------------------------------------------------------------
# Resolución de imports a archivos del repo
# ---------------------------------------------------------------------------

class Resolutor:
    def __init__(self, esc: Escaneo):
        self.rutas = {a.ruta for a in esc.archivos}
        self.por_nombre = defaultdict(list)
        for r in self.rutas:
            self.por_nombre[r.rsplit("/", 1)[-1]].append(r)
        self.dirs_top = {r.split("/")[0] for r in self.rutas if "/" in r} | \
                        {r[:-3] for r in self.rutas if r.endswith(".py") and "/" not in r}

    def _primero(self, candidatos):
        return next((c for c in candidatos if c in self.rutas), None)

    def js(self, desde: str, spec: str) -> tuple[str | None, str | None]:
        """Devuelve (ruta_interna, paquete_externo)."""
        spec = spec.split("?")[0].split("#")[0]
        if spec.startswith("carga:"):
            lit = spec[6:]
            directo = posixpath.normpath(posixpath.join(posixpath.dirname(desde), lit))
            if directo in self.rutas:
                return directo, None
            for cand in self.rutas:
                if cand.endswith("/" + lit) or cand == lit:
                    return cand, None
            nombre = lit.rsplit("/", 1)[-1]
            opciones = self.por_nombre.get(nombre, [])
            return (opciones[0] if len(opciones) == 1 else None), None
        if spec.startswith(("http://", "https://", "//")):
            return None, None
        if spec.startswith("."):
            base = posixpath.normpath(posixpath.join(posixpath.dirname(desde), spec))
        elif spec.startswith("/"):
            base = spec.lstrip("/")
            encontrado = self._primero(base + s for s in SUFIJOS_JS) or \
                self._primero(f"public/{base}" + s for s in SUFIJOS_JS)
            return encontrado, None
        elif spec.startswith(("@/", "~/")):
            base = "src/" + spec[2:]
        else:
            if spec.startswith("node:"):
                return None, None
            partes = spec.split("/")
            paquete = "/".join(partes[:2]) if spec.startswith("@") else partes[0]
            if paquete in NODE_BUILTINS:
                return None, None
            if posixpath.dirname(desde) == "" or paquete not in self.dirs_top:
                return None, paquete
            base = spec
        encontrado = self._primero(base + s for s in SUFIJOS_JS)
        if not encontrado and re.search(r"\.jsx?$", base):
            encontrado = self._primero(re.sub(r"\.jsx?$", e, base) for e in (".ts", ".tsx"))
        return encontrado, None

    def py(self, desde: str, crudo: str) -> list[tuple[str | None, str | None]]:
        mod, _, subs = crudo.partition("|")
        nombres = [s for s in subs.split(",") if s] if subs else []
        dir_desde = posixpath.dirname(desde)

        if mod.startswith("."):
            nivel = len(mod) - len(mod.lstrip("."))
            base = dir_desde
            for _ in range(nivel - 1):
                base = posixpath.dirname(base)
            resto = mod.lstrip(".").replace(".", "/")
            bases = [posixpath.join(base, resto) if resto else base]
        else:
            rel = mod.replace(".", "/")
            bases = [rel] + [posixpath.join(p, rel) for p in (dir_desde, "src", "lib", "app") if p]

        res = []
        for b in bases:
            # from paquete import modulo → intenta paquete/modulo.py
            sub_hits = [self._primero([f"{b}/{n}.py", f"{b}/{n}/__init__.py"]) for n in nombres]
            sub_hits = [h for h in sub_hits if h]
            directo = self._primero([b + ".py", b + "/__init__.py"])
            if sub_hits or directo:
                res += [(h, None) for h in sub_hits]
                if directo and not sub_hits:
                    res.append((directo, None))
                return res

        if mod.startswith("."):
            return []
        raiz = mod.split(".")[0]
        if raiz in self.dirs_top:
            return []
        if raiz in STDLIB_PY:
            return [(None, raiz)] if raiz in STDLIB_RELEVANTES else []
        return [(None, ALIAS_PY.get(raiz, raiz))]

    def html(self, desde: str, ref: str) -> tuple[str | None, str | None]:
        if ref.startswith(("http://", "https://", "//")):
            dominio = re.sub(r"^(?:https?:)?//", "", ref).split("/")[0]
            return None, f"CDN: {dominio}"
        ref = ref.split("?")[0]
        if ref.startswith("/"):
            return self._primero([ref.lstrip("/"), "public" + ref, "static" + ref]), None
        return self._primero([posixpath.normpath(posixpath.join(posixpath.dirname(desde), ref))]), None

    def generico(self, desde: str, ref: str, ext: str) -> str | None:
        if ext == ".rs":
            d = posixpath.dirname(desde)
            return self._primero([posixpath.join(d, ref + ".rs"), posixpath.join(d, ref, "mod.rs")])
        if ext == ".gd":
            return self._primero([ref])
        if ext == ".lua":
            ref = ref.replace(".", "/") + ".lua"
        if ext == ".rb" and not ref.endswith(".rb"):
            ref += ".rb"
        return self._primero([posixpath.normpath(posixpath.join(posixpath.dirname(desde), ref)), ref])


# ---------------------------------------------------------------------------
# Roles por ruta
# ---------------------------------------------------------------------------

ROLES = [
    (r"(^|/)(tests?|__tests__|spec)(/|$)|(^|/)test_|_test\.|\.test\.|\.spec\.", "pruebas automáticas"),
    (r"\.(css|scss|sass|less)$", "estilos"),
    (r"(^|/)preload\.", "puente seguro entre el proceso principal y la interfaz (Electron)"),
    (r"(^|/)(config|settings|conf)[\w.-]*\.|\.config\.|(^|/)config/", "configuración"),
    (r"(^|/)(routes?|router|urls)(/|\.|$)", "define las rutas / endpoints"),
    (r"(^|/)(models?|schemas?|entities)(/|\.|$)", "modelos / estructura de datos"),
    (r"(^|/)controllers?(/|\.|$)", "controladores (lógica de cada petición)"),
    (r"(^|/)(middlewares?)(/|\.|$)", "middleware (se ejecuta antes de cada petición)"),
    (r"(^|/)(views?|pages?|screens?|templates)(/|\.|$)", "pantallas / vistas"),
    (r"(^|/)components?(/|$)", "componente de interfaz"),
    (r"(^|/)hooks?/|(^|/)use[A-Z]\w*\.", "hook reutilizable (React)"),
    (r"(^|/)(store|state|redux|slices?)(/|\.|$)", "estado / almacenamiento de datos"),
    (r"(^|/)(db|database|migrations?|repositor(y|ies))(/|\.|$)", "acceso a base de datos"),
    (r"(^|/)(services?|api|clients?)(/|\.|$)", "servicios / comunicación con APIs externas"),
    (r"(^|/)(utils?|helpers?|lib|common|shared)(/|\.|$)", "utilidades compartidas"),
    (r"(^|/)renderer/", "interfaz (proceso renderer de Electron)"),
    (r"(^|/)(ai|ia|llm)/", "integración con IA"),
    (r"(^|/)tools?\.", "herramientas / acciones disponibles"),
    (r"(^|/)(scripts?|bin)/", "script auxiliar"),
    (r"(^|/)(docs?)/", "documentación"),
    (r"(^|/)(assets|static|public|img|images)/", "recurso estático"),
    (r"(^|/)readme", "documentación principal"),
    (r"(^|/)(package\.json|requirements\.txt|pyproject\.toml|Cargo\.toml|go\.mod|pom\.xml)$", "dependencias y configuración del proyecto"),
    (r"(^|/)\.gitignore$", "archivos que git debe ignorar"),
    (r"(^|/)Dockerfile$|docker-compose|compose\.ya?ml$", "contenedor Docker"),
]


def rol_de(inf: Info) -> str:
    ruta = inf.ruta
    for patron, rol in ROLES:
        if re.search(patron, ruta, re.I):
            return rol
    if inf.es_entrada:
        return "punto de entrada"
    if inf.archivo.ext == ".html":
        return "página HTML"
    return ""


# ---------------------------------------------------------------------------
# Análisis principal
# ---------------------------------------------------------------------------

def leer_manifiestos(esc: Escaneo) -> tuple[dict, dict[str, str], dict]:
    pkg, deps, py = {}, {}, {}
    a = esc.buscar("package.json")
    if a and a.contenido:
        try:
            pkg = json.loads(a.contenido)
            for clave in ("dependencies", "devDependencies", "peerDependencies"):
                for d in (pkg.get(clave) or {}):
                    deps[d] = "npm"
        except json.JSONDecodeError:
            pass
    a = esc.buscar("requirements.txt")
    if a and a.contenido:
        for linea in a.contenido.splitlines():
            m = re.match(r"\s*([A-Za-z0-9_.\-\[\]]+)", linea)
            if m and not linea.strip().startswith(("#", "-")):
                deps[re.sub(r"\[.*\]", "", m.group(1)).lower()] = "pip"
    a = esc.buscar("pyproject.toml")
    if a and a.contenido and tomllib:
        try:
            py = tomllib.loads(a.contenido)
            for d in py.get("project", {}).get("dependencies", []):
                m = re.match(r"\s*([A-Za-z0-9_.\-]+)", d)
                if m:
                    deps[m.group(1).lower()] = "pip"
        except Exception:
            pass
    return pkg, deps, py


def detectar_entradas(esc: Escaneo, info: dict[str, Info], pkg: dict, py: dict, res: Resolutor) -> list[str]:
    entradas = []
    if pkg.get("main"):
        r = res._primero([pkg["main"].lstrip("./")] + [pkg["main"].lstrip("./") + s for s in SUFIJOS_JS])
        if r:
            entradas.append(r)
    bins = pkg.get("bin")
    for b in (bins.values() if isinstance(bins, dict) else [bins] if isinstance(bins, str) else []):
        r = res._primero([b.lstrip("./")])
        if r:
            entradas.append(r)
    for cmd in (pkg.get("scripts") or {}).values():
        for tok in re.findall(r"(?:node|nodemon|ts-node|tsx|python3?|bun|deno run)\s+([\w./\-]+)", cmd):
            r = res._primero([tok.lstrip("./")] + [tok.lstrip("./") + s for s in SUFIJOS_JS])
            if r:
                entradas.append(r)
    for destino in (py.get("project", {}).get("scripts") or {}).values():
        mod = destino.split(":")[0].replace(".", "/")
        r = res._primero([mod + ".py", "src/" + mod + ".py", mod + "/__main__.py", mod + "/__init__.py"])
        if r:
            entradas.append(r)
    for ruta, inf in info.items():
        prof = ruta.count("/")
        if inf.tiene_main:
            entradas.append(ruta)
        elif ENTRADAS.match(inf.archivo.nombre) and (prof == 0 or (prof == 1 and ruta.split("/")[0] in ("src", "app"))):
            entradas.append(ruta)
        elif inf.archivo.nombre.lower() == "index.html" and prof <= 1:
            entradas.append(ruta)
    return unicos(entradas)


def tipo_de_proyecto(deps: set[str], esc: Escaneo, pkg: dict, info: dict[str, Info], py: dict) -> str:
    exts = Counter(a.ext for a in esc.archivos)
    # ¿Es en sí una librería conocida? (por ejemplo, el repo de Flask o de React)
    nombre = (py.get("project", {}).get("name") or pkg.get("name") or "").lower()
    if nombre in TECNOLOGIAS:
        return f"el código fuente de la librería **{nombre}**: {TECNOLOGIAS[nombre]}"
    usa_ia = deps & {"@anthropic-ai/sdk", "openai", "@google/genai", "@google/generative-ai", "anthropic",
                     "google-genai", "langchain"}
    reglas = [
        ("electron", "una **aplicación de escritorio** hecha con Electron (HTML/CSS/JS)"),
        ("next", "una **aplicación web** con Next.js (React)"),
        ("nuxt", "una **aplicación web** con Nuxt (Vue)"),
        ("@angular/core", "una **aplicación web** con Angular"),
        ("discord.js", "un **bot de Discord**"),
        ("discord.py", "un **bot de Discord** en Python"),
        ("python-telegram-bot", "un **bot de Telegram**"),
        ("django", "una **aplicación web** con Django"),
        ("fastapi", "una **API** en Python con FastAPI"),
        ("flask", "una **aplicación web / API** en Python con Flask"),
        ("streamlit", "una **app web de datos** con Streamlit"),
        ("gradio", "una **demo web de IA** con Gradio"),
        ("pygame", "un **videojuego** en Python con Pygame"),
        ("phaser", "un **videojuego** web con Phaser"),
        ("express", "un **servidor / API** en Node.js con Express"),
        ("fastify", "un **servidor / API** en Node.js con Fastify"),
        ("react", "un **frontend web** con React"),
        ("vue", "un **frontend web** con Vue"),
        ("svelte", "un **frontend web** con Svelte"),
        ("tkinter", "una **aplicación de escritorio** en Python (tkinter)"),
        ("customtkinter", "una **aplicación de escritorio** en Python (customtkinter)"),
        ("pyqt5", "una **aplicación de escritorio** en Python (Qt)"),
        ("pyside6", "una **aplicación de escritorio** en Python (Qt)"),
        ("netmiko", "una **herramienta de automatización de redes**"),
        ("scapy", "una **herramienta de redes** (análisis de paquetes)"),
        ("torch", "un proyecto de **machine learning / deep learning**"),
        ("tensorflow", "un proyecto de **machine learning / deep learning**"),
        ("scikit-learn", "un proyecto de **machine learning**"),
        ("pandas", "un proyecto de **análisis de datos**"),
    ]
    tipo = next((t for dep, t in reglas if dep in deps), None)
    paquete_py = py.get("project", {}).get("name")
    if not tipo and paquete_py:
        mod = paquete_py.lower().replace("-", "_")
        if any(a.ruta in (f"{mod}/__init__.py", f"src/{mod}/__init__.py") for a in esc.archivos):
            tipo = "una **librería de Python** (paquete instalable)"
            if py["project"].get("scripts"):
                tipo += " que también trae un comando de terminal"
    if not tipo and pkg and (pkg.get("exports") or pkg.get("types") or pkg.get("module")) \
            and not (pkg.get("scripts") or {}).get("start"):
        tipo = "una **librería de JavaScript/TypeScript** (paquete de npm)"
    if not tipo:
        cli = pkg.get("bin") or any(re.search(r"\bargparse\b|\bclick\b|\btyper\b|sys\.argv", i.archivo.contenido or "")
                                    for i in info.values() if i.archivo.ext == ".py")
        if exts[".ipynb"]:
            tipo = "un conjunto de **notebooks de Jupyter**"
        elif cli:
            tipo = "una **herramienta de línea de comandos**"
        elif exts[".html"] and not pkg and not exts[".py"]:
            tipo = "un **sitio web estático** (HTML/CSS/JS)"
        elif pkg:
            tipo = "un **proyecto de Node.js**"
        else:
            lenguajes = conteo_lenguajes(esc)
            codigo = [l for l in lenguajes if l[0] not in ("Markdown", "JSON", "YAML", "TOML")]
            tipo = f"un proyecto en **{codigo[0][0]}**" if codigo else "un proyecto"
    if usa_ia:
        tipo += " que **usa IA**"
    return tipo


def descripcion_proyecto(esc: Escaneo, pkg: dict, py: dict) -> str | None:
    if pkg.get("description"):
        return pkg["description"]
    if py.get("project", {}).get("description"):
        return py["project"]["description"]
    readme = next((a for a in esc.archivos if a.ruta.lower().startswith("readme") and a.contenido), None)
    if readme:
        for parrafo in re.split(r"\n\s*\n", readme.contenido):
            p = parrafo.strip()
            if not p or p.startswith(("#", "![", "[!", "<", "|", "```", "---", "=")):
                continue
            p = re.sub(r"\[([^\]]+)\]\([^)]+\)", r"\1", p)
            p = re.sub(r"[*_`]", "", re.sub(r"\s+", " ", p))
            if len(p) > 20:
                return p if len(p) < 400 else p[:397] + "…"
    return None


def comandos_ejecucion(esc: Escaneo, pkg: dict, py: dict, info: dict[str, Info], deps: set[str],
                       entradas: list[str]) -> list[str]:
    cmds = []
    if pkg:
        cmds.append("npm install                # instala dependencias")
        scripts = pkg.get("scripts") or {}
        for nombre in ("dev", "start", "build", "test"):
            if nombre in scripts:
                cmd = "npm start" if nombre == "start" else f"npm run {nombre}"
                cmds.append(f"{cmd:<26} # {scripts[nombre]}")
        for nombre, valor in list(scripts.items())[:8]:
            if nombre not in ("dev", "start", "build", "test"):
                cmds.append(f"{'npm run ' + nombre:<26} # {valor}")
    if esc.buscar("requirements.txt"):
        cmds.append("pip install -r requirements.txt")
    elif py:
        cmds.append("pip install -e .")
    py_entradas = [e for e in entradas if e.endswith(".py")]
    if esc.buscar("manage.py"):
        cmds.append("python manage.py runserver")
    elif "streamlit" in deps:
        app = next((r for r, i in info.items() if "streamlit" in (i.archivo.contenido or "") and r.endswith(".py")), "app.py")
        cmds.append(f"streamlit run {app}")
    elif "fastapi" in deps:
        for r, i in info.items():
            if re.search(r"^(\w+)\s*=\s*FastAPI\(", i.archivo.contenido or "", re.M):
                var = re.search(r"^(\w+)\s*=\s*FastAPI\(", i.archivo.contenido, re.M).group(1)
                cmds.append(f"uvicorn {r[:-3].replace('/', '.')}:{var} --reload")
                break
    elif py_entradas:
        cmds += [f"python {e}" for e in py_entradas[:2]]
    if esc.buscar("Dockerfile"):
        cmds.append(f"docker build -t {esc.nombre.lower()} . && docker run {esc.nombre.lower()}")
    if not cmds and any(e.endswith(".html") for e in entradas):
        html = next(e for e in entradas if e.endswith(".html"))
        cmds.append(f"# abre {html} en el navegador (o usa la extensión Live Server)")
    # Comandos que aparecen en el README
    readme = next((a for a in esc.archivos if a.ruta.lower().startswith("readme") and a.contenido), None)
    if readme:
        vistos = {c.split("#")[0].strip() for c in cmds}
        for bloque in re.findall(r"```[\w-]*\n(.*?)```", readme.contenido, re.S):
            for linea in bloque.splitlines():
                l = linea.strip().lstrip("$> ").strip()
                solo_cmd = l.split(" #")[0].strip()
                if re.match(r"(npm|npx|yarn|pnpm|pip3?|python3?|node|docker|go|cargo|make|uvicorn|flask|streamlit|git clone)\b", l) \
                        and solo_cmd not in vistos and len(cmds) < 14:
                    cmds.append(f"{solo_cmd:<26} # (del README)")
                    vistos.add(solo_cmd)
    return cmds


SECRETOS = [
    (r"sk-ant-[A-Za-z0-9_\-]{20,}", "API key de Anthropic"),
    (r"sk-(?:proj-)?[A-Za-z0-9]{32,}", "API key de OpenAI"),
    (r"AIza[0-9A-Za-z\-_]{35}", "API key de Google"),
    (r"ghp_[A-Za-z0-9]{36}", "token de GitHub"),
    (r"AKIA[0-9A-Z]{16}", "llave de AWS"),
    (r"xox[baprs]-[A-Za-z0-9\-]{10,}", "token de Slack"),
    (r"""(?i)\b(password|passwd|contraseña|secret|api_?key|token)\b\s*[:=]\s*['"][^'"\s]{6,}['"]""", "credencial escrita en el código"),
]
PLACEHOLDER = re.compile(r"(?i)x{4,}|your|tu_|example|ejemplo|changeme|placeholder|\.\.\.|<|process\.env|os\.environ|getenv")


def observaciones(esc: Escaneo, info: dict[str, Info], entradas: list[str]) -> list[str]:
    altas, medias, bajas = [], [], []
    agrupadas: dict[str, list[str]] = {}   # mismo problema en varios archivos → una sola línea

    def lugar(ruta, texto, pos):
        return f"`{ruta}:{texto.count(chr(10), 0, pos) + 1}`"

    for a in esc.legibles:
        t = a.contenido
        if a.ext in (".md", ".lock") or a.nombre in ("package-lock.json",):
            continue
        for patron, que in SECRETOS:
            for m in re.finditer(patron, t):
                if not PLACEHOLDER.search(m.group(0)):
                    altas.append(f"🔴 **Posible {que}** en {lugar(a.ruta, t, m.start())}. "
                                 "Muévela a una variable de entorno y cámbiala si ya la subiste a GitHub.")
                    break
        if a.ext in EXT_JS or a.ext == ".html":
            for patron, msg in [
                (r"nodeIntegration\s*:\s*true", "🔴 **`nodeIntegration: true`**: la interfaz puede ejecutar código del sistema; cualquier XSS se vuelve control total. Usa `preload` + `contextBridge`."),
                (r"contextIsolation\s*:\s*false", "🔴 **`contextIsolation: false`** desactiva una protección clave de Electron."),
                (r"\beval\s*\(", "🟠 Uso de **`eval()`**: ejecuta texto como código, riesgoso si viene del usuario."),
                (r"\.innerHTML\s*=(?!=)", "🟡 Asignación a **`innerHTML`**: si el texto viene del usuario o de una IA puede causar XSS; usa `textContent` cuando no necesites HTML."),
            ]:
                m = re.search(patron, t)
                if m:
                    agrupadas.setdefault(msg, []).append(lugar(a.ruta, t, m.start()))
        if a.ext == ".py":
            for patron, msg in [
                (r"\b(eval|exec)\s*\(", "🟠 Uso de **`eval/exec`**: ejecuta texto como código."),
                (r"^\s*except\s*:", "🟡 **`except:` sin tipo** atrapa todo (hasta Ctrl+C) y esconde errores."),
                (r"shell\s*=\s*True", "🟠 **`shell=True`** en subprocess: cuidado con inyección de comandos."),
                (r"verify\s*=\s*False", "🟠 **`verify=False`** desactiva la verificación HTTPS."),
            ]:
                m = re.search(patron, t, re.M)
                if m:
                    agrupadas.setdefault(msg, []).append(lugar(a.ruta, t, m.start()))

    for msg, lugares in agrupadas.items():
        extra = f" y {len(lugares) - 4} más" if len(lugares) > 4 else ""
        linea = f"{msg} ({', '.join(lugares[:4])}{extra})"
        (altas if msg.startswith("🔴") else medias if msg.startswith("🟠") else bajas).append(linea)

    rutas = {a.ruta for a in esc.archivos}
    if any(r == ".env" or r.endswith("/.env") for r in rutas):
        altas.append("🔴 Hay un archivo **`.env`** en el proyecto/repo: suele tener contraseñas. Agrégalo a `.gitignore`.")
    if not any(r.lower().startswith("readme") for r in rutas):
        medias.append("🟠 **No hay README**: agrega uno con qué hace el proyecto y cómo correrlo.")
    if ".gitignore" not in rutas:
        bajas.append("🟡 **No hay `.gitignore`**: podrías subir por error `node_modules`, `.env` o archivos temporales.")
    codigo = [i for i in info.values() if i.archivo.ext in CODIGO]
    if len(codigo) >= 5 and not any(re.search(ROLES[0][0], i.ruta, re.I) for i in codigo):
        bajas.append("🟡 **No hay pruebas automáticas**: aunque sean pocas, ayudan a no romper cosas al cambiar código.")
    grandes = sorted((i for i in codigo if i.archivo.lineas > 600), key=lambda i: -i.archivo.lineas)
    if grandes:
        lista = ", ".join(f"`{i.ruta}` ({i.archivo.lineas} líneas)" for i in grandes[:3])
        bajas.append(f"🟡 Archivos muy largos: {lista}. Considera dividirlos por responsabilidad.")
    todos = []
    for i in codigo:
        for m in re.finditer(r"\b(TODO|FIXME|HACK|XXX)\b", i.archivo.contenido or ""):
            todos.append(lugar(i.ruta, i.archivo.contenido, m.start()))
    if todos:
        bajas.append(f"🟡 Hay **{len(todos)} TODO/FIXME** pendientes, por ejemplo en {', '.join(todos[:3])}.")
    huerfanos = [i.ruta for i in codigo
                 if not i.importado_por and not i.es_entrada and i.archivo.ext in (".py", ".js", ".ts", ".jsx", ".tsx")
                 and not re.search(ROLES[0][0] + r"|config|setup\.py|scripts?/|bin/", i.ruta, re.I)
                 and i.ruta.count("/") > 0]
    if huerfanos and len(info) > 3:
        bajas.append("🟡 Archivos que **nadie importa** (¿código sin usar o se cargan de otra forma?): "
                     + ", ".join(f"`{h}`" for h in huerfanos[:5]))

    return (altas + medias + bajas)[:8]


def analizar(esc: Escaneo) -> Analisis:
    res = Resolutor(esc)
    info: dict[str, Info] = {}

    for a in esc.legibles:
        inf = Info(archivo=a)
        t = a.contenido
        if a.ext == ".py":
            extraer_python(t, inf)
        elif a.ext in EXT_JS:
            extraer_js(t, inf)
        elif a.ext in (".html", ".htm"):
            extraer_html(t, inf)
        else:
            extraer_generico(t, inf)
        inf.descripcion = comentario_inicial(t, a.ext) or inf.descripcion or doc_de_simbolo(t, a.ext)
        info[a.ruta] = inf

    # Resolver imports → grafo
    for ruta, inf in info.items():
        ext = inf.archivo.ext
        for crudo in inf.imports_crudos:
            if ext == ".py":
                pares = res.py(ruta, crudo)
            elif ext in EXT_JS:
                pares = [res.js(ruta, crudo)]
            elif ext in (".html", ".htm"):
                pares = [res.html(ruta, crudo) if not crudo.startswith("carga:") else res.js(ruta, crudo)]
            else:
                pares = [(res.generico(ruta, crudo, ext), None)]
            for interno, externo in pares:
                if interno and interno != ruta:
                    inf.internos.append(interno)
                elif externo:
                    inf.externos.append(externo)
        inf.internos = unicos(inf.internos)
        inf.externos = unicos(inf.externos)

    for ruta, inf in info.items():
        for dep in inf.internos:
            if dep in info:
                info[dep].importado_por.append(ruta)

    pkg, deps_decl, py = leer_manifiestos(esc)
    entradas = detectar_entradas(esc, info, pkg, py, res)
    for e in entradas:
        if e in info:
            info[e].es_entrada = True

    for inf in info.values():
        inf.rol = rol_de(inf)
        es_codigo = inf.archivo.ext in CODIGO or inf.archivo.ext in (".html", ".htm")
        inf.puntaje = (
            3 * len(inf.importado_por) + len(inf.internos)
            + math.log1p(min(inf.archivo.lineas, 1500)) + (8 if inf.es_entrada else 0)
            - (4 if "pruebas" in inf.rol else 0) - (3 if not es_codigo else 0)
            - (2 if inf.archivo.ext in (".html", ".htm") and not inf.es_entrada else 0)
        )

    # Tecnologías: declaradas en manifiestos + importadas en el código.
    # No cuentan: imports de pruebas/ejemplos/docs no declarados, módulos privados (_x)
    # ni nombres que coinciden con un archivo o carpeta del propio repo.
    locales = {posixpath.splitext(r.rsplit("/", 1)[-1])[0].lower() for r in res.rutas} | \
              {p.lower() for r in res.rutas for p in r.split("/")[:-1]}
    secundario = re.compile(r"(^|/)(tests?|examples?|docs?|samples?|demo|benchmarks?)/", re.I)
    usadas = Counter()
    for inf in info.values():
        for ext_dep in inf.externos:
            d = ext_dep.lower()
            if ext_dep.startswith("CDN:") or d.startswith("_"):
                continue
            if d not in deps_decl and (d in locales or secundario.search(inf.ruta)):
                continue
            usadas[d] += 1
    todas = set(deps_decl) | set(usadas)
    conocidas = sorted((d for d in todas if d in TECNOLOGIAS),
                       key=lambda d: (-usadas[d], d not in deps_decl, d))
    tecnologias = [(d, TECNOLOGIAS[d]) for d in conocidas]
    otras = sorted(d for d in todas if d not in TECNOLOGIAS)
    cdns = sorted({e[5:] for i in info.values() for e in i.externos if e.startswith("CDN:")})
    otras += [f"CDN {c}" for c in cdns]

    candidatos = [i for i in info.values() if i.archivo.ext in CODIGO or i.archivo.ext in (".html", ".htm")]
    n_clave = max(5, min(15, round(len(candidatos) ** 0.75)))
    clave = [i.ruta for i in sorted(candidatos, key=lambda i: -i.puntaje)][:n_clave]

    analisis = Analisis(
        esc=esc, info=info, pkg=pkg, deps_declaradas=deps_decl,
        tecnologias=tecnologias, otras_deps=otras,
        tipo=tipo_de_proyecto(todas, esc, pkg, info, py),
        descripcion=descripcion_proyecto(esc, pkg, py),
        entradas=sorted(entradas, key=lambda e: -info[e].puntaje if e in info else 0),
        clave=clave, orden_lectura=[], comandos=[], observaciones=[],
    )
    analisis.orden_lectura = ruta_de_lectura(analisis)
    analisis.comandos = comandos_ejecucion(esc, pkg, py, info, todas, analisis.entradas)
    analisis.observaciones = observaciones(esc, info, entradas)
    return analisis


# ---------------------------------------------------------------------------
# Ruta de lectura y flujo
# ---------------------------------------------------------------------------

def que_buscar(inf: Info) -> str:
    partes = []
    if inf.es_entrada:
        partes.append("aquí arranca el programa")
    if inf.descripcion:
        partes.append(inf.descripcion.rstrip("."))
    elif inf.rol and inf.rol != "punto de entrada":
        partes.append(inf.rol)
    simbolos = inf.clases[:3] + inf.funciones[:5]
    if simbolos:
        partes.append("fíjate en " + ", ".join(f"`{s}`" for s in simbolos[:6]))
    if len(inf.importado_por) >= 2:
        partes.append(f"lo usan {len(inf.importado_por)} archivos")
    return "; ".join(partes) or "léelo completo, es corto"


def ruta_de_lectura(an: Analisis, maximo: int = 8) -> list[tuple[str, str]]:
    orden: list[tuple[str, str]] = []
    vistos: set[str] = set()

    readme = next((a.ruta for a in an.esc.archivos if a.ruta.lower().startswith("readme")), None)
    if readme:
        orden.append((readme, "qué es el proyecto y cómo se usa"))
        vistos.add(readme)
    for m in ("package.json", "requirements.txt", "pyproject.toml", "Cargo.toml", "go.mod"):
        if an.esc.buscar(m):
            orden.append((m, "qué librerías usa" + (" y qué comandos tiene (`scripts`)" if m == "package.json" else "")))
            vistos.add(m)
            break

    cola = [e for e in an.entradas if e in an.info][:3]
    codigo_en_orden = 0
    while cola and codigo_en_orden < maximo:
        ruta = cola.pop(0)
        if ruta in vistos:
            continue
        inf = an.info[ruta]
        if inf.archivo.ext in (".css", ".scss", ".json"):
            continue
        vistos.add(ruta)
        orden.append((ruta, que_buscar(inf)))
        codigo_en_orden += 1
        hijos = sorted((d for d in inf.internos if d in an.info and d not in vistos),
                       key=lambda d: -an.info[d].puntaje)
        cola.extend(hijos)
    for ruta in an.clave:
        if codigo_en_orden >= maximo:
            break
        if ruta not in vistos:
            vistos.add(ruta)
            orden.append((ruta, que_buscar(an.info[ruta])))
            codigo_en_orden += 1
    return orden


def describir_flujo(an: Analisis) -> str:
    if not an.entradas:
        return ("No encontré un punto de entrada claro (como `main.py`, `index.js` o un script en "
                "`package.json`). Empieza por los archivos clave de arriba.")
    lineas = []
    principal = an.entradas[0]
    inf = an.info.get(principal)
    if not inf:
        return f"Todo arranca en `{principal}`."
    detalle = f": {inf.descripcion}" if inf.descripcion else "."
    if not inf.descripcion and (inf.clases or inf.funciones):
        detalle = ", que define " + ", ".join(f"`{s}`" for s in (inf.clases + inf.funciones)[:5]) + "."
    lineas.append(f"1. **Todo arranca en `{principal}`**{detalle}")
    paso = 2
    for dep in sorted(inf.internos, key=lambda d: -an.info[d].puntaje if d in an.info else 0)[:6]:
        d = an.info.get(dep)
        if not d:
            continue
        detalle = d.descripcion or d.rol or ""
        sub = [x for x in d.internos if x != principal][:3]
        extra = f" (y este a su vez usa {', '.join(f'`{s}`' for s in sub)})" if sub else ""
        lineas.append(f"{paso}. Usa **`{dep}`**" + (f": {detalle}" if detalle else "") + extra)
        paso += 1
    otras = [e for e in an.entradas[1:4] if e in an.info]
    if otras:
        lineas.append(f"\nOtros puntos de entrada: {', '.join(f'`{e}`' for e in otras)}.")
    return "\n".join(lineas)


def diagrama_mermaid(an: Analisis, maximo: int = 14) -> str | None:
    nodos = unicos([e for e in an.entradas if e in an.info][:3] + an.clave)[:maximo]
    conjunto = set(nodos)
    aristas = [(o, d) for o in nodos for d in an.info[o].internos if d in conjunto]
    if not aristas:
        return None
    ids = {r: f"n{i}" for i, r in enumerate(nodos)}
    lineas = ["```mermaid", "graph TD"]
    for r in nodos:
        if any(r in a for a in aristas):
            forma = ("([", "])") if an.info[r].es_entrada else ("[", "]")
            lineas.append(f'    {ids[r]}{forma[0]}"{r.rsplit("/", 1)[-1]}"{forma[1]}')
    for o, d in aristas:
        lineas.append(f"    {ids[o]} --> {ids[d]}")
    lineas.append("```")
    return "\n".join(lineas)


# ---------------------------------------------------------------------------
# Salida en Markdown
# ---------------------------------------------------------------------------

def generar_markdown(an: Analisis) -> str:
    esc = an.esc
    lenguajes = conteo_lenguajes(esc)
    codigo = [i for i in an.info.values() if i.archivo.ext in CODIGO]
    total_lineas = sum(i.archivo.lineas for i in codigo)
    principales = [l for l in lenguajes if l[0] not in ("Markdown", "JSON", "YAML", "TOML")][:3]

    md = [f"# 📦 {an.pkg.get('name') or esc.nombre}: resumen\n"]
    md.append(f"Es {an.tipo}.")
    if an.descripcion:
        md.append(f"\n> {an.descripcion}")
    md.append(f"\nTiene **{len(esc.archivos)} archivos**, de los cuales **{len(codigo)} son código** "
              f"(~{total_lineas:,} líneas)"
              + (", principalmente en " + ", ".join(f"**{l[0]}**" for l in principales) if principales else "")
              + ".")

    md.append("\n## 🧰 Tecnologías\n")
    for lang, n, lin in lenguajes[:6]:
        md.append(f"- **{lang}**: {n} archivos, {lin:,} líneas")
    if an.tecnologias:
        md.append("")
        for nombre, desc in an.tecnologias[:15]:
            md.append(f"- `{nombre}`: {desc}")
    if an.otras_deps:
        md.append(f"\nOtras dependencias: {', '.join(f'`{d}`' for d in an.otras_deps[:20])}"
                  + (" …" if len(an.otras_deps) > 20 else ""))

    md.append("\n## 🗺️ Mapa del proyecto\n")
    importantes = set(an.clave) | {r for r, _ in an.orden_lectura} | set(an.entradas)
    if len(esc.archivos) <= 40:
        importantes |= {a.ruta for a in esc.archivos}

    def nota(a: Archivo) -> str:
        inf = an.info.get(a.ruta)
        if not inf:
            return a.motivo_omitido or ""
        txt = "⭐ " if inf.es_entrada else ""
        txt += inf.rol or (inf.descripcion[:70] + "…" if inf.descripcion and len(inf.descripcion) > 70 else inf.descripcion or "")
        return txt.strip()

    md.append("```\n" + arbol(esc, solo=importantes, anotar=nota) + "\n```")
    if len(importantes) < len(esc.archivos):
        md.append(f"*(se muestran {len(importantes)} de {len(esc.archivos)} archivos; ⭐ = punto de entrada)*")
    else:
        md.append("*(⭐ = punto de entrada)*")

    md.append("\n## 🔍 Archivos clave\n")
    for ruta in an.clave:
        inf = an.info[ruta]
        titulo = f"### `{ruta}`" + (" ⭐" if inf.es_entrada else "")
        md.append(titulo)
        md.append(inf.descripcion or (inf.rol.capitalize() + "." if inf.rol else "Sin comentario descriptivo."))
        datos = [f"{inf.archivo.lineas} líneas"]
        if inf.clases:
            datos.append("clases: " + ", ".join(f"`{c}`" for c in inf.clases[:6]))
        if inf.funciones:
            extra = f" y {len(inf.funciones) - 8} más" if len(inf.funciones) > 8 else ""
            datos.append("funciones: " + ", ".join(f"`{f}`" for f in inf.funciones[:8]) + extra)
        md.append("- " + "\n- ".join(datos))
        if inf.internos:
            md.append("- usa → " + ", ".join(f"`{d}`" for d in inf.internos[:8]))
        if inf.importado_por:
            md.append("- lo usan ← " + ", ".join(f"`{d}`" for d in inf.importado_por[:8]))
        if inf.externos:
            md.append("- librerías: " + ", ".join(f"`{d}`" for d in inf.externos[:8]))
        md.append("")

    md.append("## 🔄 Cómo fluye\n")
    md.append(describir_flujo(an))
    diagrama = diagrama_mermaid(an)
    if diagrama:
        md.append("\nMapa de dependencias entre archivos (las flechas = «usa a»):\n")
        md.append(diagrama)

    md.append("\n## 📖 Por dónde empezar a leer\n")
    for n, (ruta, que) in enumerate(an.orden_lectura, 1):
        md.append(f"{n}. **`{ruta}`**: {que}.")

    md.append("\n## ▶️ Cómo ejecutarlo\n")
    if an.comandos:
        md.append("```bash\n" + "\n".join(an.comandos) + "\n```")
    else:
        md.append("No encontré comandos claros para ejecutarlo (no hay `package.json`, `requirements.txt` "
                  "ni instrucciones en el README).")

    md.append("\n## 💡 Observaciones\n")
    if an.observaciones:
        md += [f"- {o}" for o in an.observaciones]
    else:
        md.append("- ✅ No detecté problemas comunes (secretos, `eval`, configuraciones inseguras).")

    md.append("\n---\n*Generado por el motor local de explica-repo (análisis estático, sin IA). "
              "Para una explicación más profunda usa `--motor gemini`, `--motor ollama` o `--motor claude`.*")
    return "\n".join(md)


def resumen_para_ia(an: Analisis) -> str:
    """Resumen compacto del análisis estático, para darle contexto extra a una IA."""
    lineas = [
        f"Tipo detectado: {re.sub(r'[*]', '', an.tipo)}",
        "Puntos de entrada: " + (", ".join(an.entradas[:5]) or "(no detectados)"),
        "Archivos más importantes (por cuántos archivos los usan): " + ", ".join(an.clave[:10]),
        "Grafo de dependencias internas (A -> B significa A usa a B):",
    ]
    for ruta, inf in an.info.items():
        if inf.internos:
            lineas.append(f"  {ruta} -> {', '.join(inf.internos)}")
    if an.observaciones:
        lineas.append("Alertas del análisis estático:")
        lineas += [f"  - {re.sub(r'[*🔴🟠🟡]', '', o).strip()}" for o in an.observaciones]
    return "\n".join(lineas)


# ---------------------------------------------------------------------------
# Preguntas sin IA: búsqueda inteligente
# ---------------------------------------------------------------------------

PARADAS = set("""de la el los las un una unos unas y o en con por para que como donde dónde cual cuál
se es son esta este esto estos hay del al lo mi tu su sus qué cómo cuando cuándo quien quién
the a an of to in is are how where what which does do file archivo archivos codigo código parte""".split())

SINONIMOS = {
    "login": ["login", "auth", "signin", "session", "token"], "sesion": ["session", "login", "auth"],
    "usuario": ["user", "usuario"], "usuarios": ["user", "users"],
    "contrasena": ["password", "passwd", "hash"], "clave": ["key", "apikey", "api_key", "secret"],
    "guardar": ["save", "store", "write", "persist"], "guarda": ["save", "store", "write"],
    "leer": ["read", "load", "fetch"], "carga": ["load", "read"],
    "configuracion": ["config", "settings", "env"], "error": ["error", "exception", "catch", "throw"],
    "errores": ["error", "exception", "catch"], "ruta": ["route", "router", "path"], "rutas": ["route", "router"],
    "prueba": ["test", "spec"], "pruebas": ["test", "spec"], "estilo": ["css", "style"], "estilos": ["css", "style"],
    "boton": ["button", "btn", "click"], "ventana": ["window", "browserwindow"], "imagen": ["image", "img"],
    "mensaje": ["message", "msg", "chat"], "mensajes": ["message", "messages"], "base": ["db", "database", "sql"],
    "datos": ["data", "db", "store"], "inicio": ["main", "init", "start", "index"], "pantalla": ["screen", "view", "page"],
    "correo": ["email", "mail"], "pago": ["payment", "pay", "stripe"], "peticion": ["request", "fetch", "axios", "http"],
    "api": ["api", "fetch", "request", "endpoint"], "ia": ["ai", "claude", "gemini", "openai", "llm", "model"],
    "modelo": ["model"], "herramienta": ["tool"], "herramientas": ["tool", "tools"], "animacion": ["animation", "animate"],
    "sonido": ["sound", "audio"], "teclado": ["key", "keyboard", "keydown"], "raton": ["mouse", "click"],
    "mascota": ["pet", "mascota"], "juego": ["game", "player"], "red": ["network", "socket", "http"],
}


def buscar(an: Analisis, pregunta: str, n: int = 5) -> str:
    palabras = [sin_acentos(w) for w in re.findall(r"[\wáéíóúñü]{3,}", pregunta.lower())]
    terminos = []
    for w in palabras:
        if w in PARADAS:
            continue
        terminos.append(w)
        terminos += SINONIMOS.get(w, [])
        if w.endswith("s") and w[:-1] in SINONIMOS:
            terminos += SINONIMOS[w[:-1]]
    utiles = [w for w in palabras if w not in PARADAS]
    for w1, w2 in zip(utiles, utiles[1:]):      # "api key" → apikey / api_key
        terminos = [w1 + w2, f"{w1}_{w2}"] + terminos
    terminos = unicos(terminos)
    if not terminos:
        return "No entendí qué buscar. Intenta con palabras clave, por ejemplo: «¿dónde se guarda la configuración?»"

    resultados = []
    for ruta, inf in an.info.items():
        texto = inf.archivo.contenido or ""
        texto_min = sin_acentos(texto.lower())
        simbolos = " ".join(inf.funciones + inf.clases).lower()
        desc = sin_acentos((inf.descripcion or "") + " " + inf.rol).lower()
        puntos, lineas_hit = 0.0, []
        for t in terminos:
            puntos += 6 * (t in ruta.lower()) + 4 * (t in simbolos) + 3 * (t in desc)
            ocurrencias = texto_min.count(t)
            puntos += math.log1p(ocurrencias) * 1.5
        if puntos <= 0:
            continue
        for num, linea in enumerate(texto.splitlines(), 1):
            l = sin_acentos(linea.lower())
            if any(t in l for t in terminos) and linea.strip():
                lineas_hit.append((num, linea.strip()[:110]))
            if len(lineas_hit) >= 3:
                break
        resultados.append((puntos, ruta, lineas_hit))

    if not resultados:
        return f"No encontré nada relacionado con: {', '.join(terminos)}."
    resultados.sort(reverse=True)
    md = [f"### 🔎 Archivos relacionados con «{pregunta}»\n",
          f"*(busqué: {', '.join(terminos[:12])})*\n"]
    for puntos, ruta, hits in resultados[:n]:
        inf = an.info[ruta]
        md.append(f"**`{ruta}`**" + (f": {inf.descripcion or inf.rol}" if (inf.descripcion or inf.rol) else ""))
        for num, linea in hits:
            md.append(f"  - línea {num}: `{linea.replace('`', '')}`")
        md.append("")
    md.append("*Búsqueda local sin IA. Para respuestas explicadas usa `--motor gemini`, `ollama` o `claude`.*")
    return "\n".join(md)
