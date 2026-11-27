"""Escaneo de repositorios: qué archivos hay, cuáles se pueden leer y en qué orden."""

from __future__ import annotations

import os
import re
import shutil
import subprocess
import sys
import tempfile
from collections import Counter
from dataclasses import dataclass, field
from pathlib import Path

DIRS_IGNORADOS = {
    ".git", "node_modules", "__pycache__", ".venv", "venv", "env", ".env",
    "dist", "build", "out", "target", ".next", ".nuxt", ".svelte-kit",
    ".idea", ".vscode", ".pytest_cache", ".mypy_cache", ".ruff_cache",
    "coverage", ".gradle", "bin", "obj", ".turbo", ".cache", "vendor",
    ".terraform", "Pods", ".dart_tool",
}

EXT_BINARIAS = {
    ".png", ".jpg", ".jpeg", ".gif", ".bmp", ".ico", ".webp", ".svgz", ".tif", ".tiff",
    ".pdf", ".zip", ".tar", ".gz", ".7z", ".rar", ".exe", ".dll", ".so", ".dylib",
    ".bin", ".pyc", ".pyo", ".class", ".jar", ".war", ".o", ".a", ".lib",
    ".mp3", ".mp4", ".wav", ".ogg", ".mov", ".avi", ".mkv", ".flac",
    ".woff", ".woff2", ".ttf", ".otf", ".eot", ".db", ".sqlite", ".sqlite3",
    ".pkt", ".pka", ".psd", ".ai", ".sketch", ".fig", ".blend", ".fbx", ".glb",
    ".unitypackage", ".apk", ".ipa", ".iso", ".dmg", ".msi", ".pdb", ".npy", ".pt", ".onnx",
}

SOLO_EN_ARBOL = {
    "package-lock.json", "yarn.lock", "pnpm-lock.yaml", "poetry.lock", "Cargo.lock",
    "composer.lock", "Gemfile.lock", "go.sum", "bun.lockb", "uv.lock", "Pipfile.lock",
}

MANIFIESTOS = {
    "package.json", "requirements.txt", "pyproject.toml", "setup.py", "setup.cfg",
    "Pipfile", "Cargo.toml", "go.mod", "pom.xml", "build.gradle", "build.gradle.kts",
    "composer.json", "Gemfile", "Dockerfile", "docker-compose.yml", "docker-compose.yaml",
    "compose.yml", "compose.yaml", "Makefile", ".env.example", "tsconfig.json",
    "vite.config.js", "vite.config.ts", "next.config.js", "next.config.mjs",
    "manage.py", "CMakeLists.txt", "pubspec.yaml", "app.json", "angular.json",
}

ENTRADAS = re.compile(
    r"^(main|app|index|server|cli|__main__|program|run|start|bot|game|manage)\.[a-z0-9]+$",
    re.IGNORECASE,
)

LENGUAJES = {
    ".py": "Python", ".js": "JavaScript", ".mjs": "JavaScript", ".cjs": "JavaScript",
    ".jsx": "JavaScript (React)", ".ts": "TypeScript", ".tsx": "TypeScript (React)",
    ".java": "Java", ".kt": "Kotlin", ".go": "Go", ".rs": "Rust", ".c": "C",
    ".h": "C/C++ header", ".cpp": "C++", ".hpp": "C++ header", ".cs": "C#",
    ".rb": "Ruby", ".php": "PHP", ".swift": "Swift", ".dart": "Dart", ".lua": "Lua",
    ".html": "HTML", ".css": "CSS", ".scss": "SCSS", ".vue": "Vue", ".svelte": "Svelte",
    ".sql": "SQL", ".sh": "Shell", ".ps1": "PowerShell", ".bat": "Batch",
    ".md": "Markdown", ".json": "JSON", ".yml": "YAML", ".yaml": "YAML", ".toml": "TOML",
    ".ipynb": "Jupyter Notebook", ".r": "R", ".gd": "GDScript",
}

# Lenguajes "de programación" (los que cuentan como código, no datos o docs).
CODIGO = {
    ".py", ".js", ".mjs", ".cjs", ".jsx", ".ts", ".tsx", ".java", ".kt", ".go", ".rs",
    ".c", ".h", ".cpp", ".hpp", ".cs", ".rb", ".php", ".swift", ".dart", ".lua",
    ".vue", ".svelte", ".sh", ".ps1", ".bat", ".r", ".gd",
}

MAX_BYTES_POR_ARCHIVO = 120_000


@dataclass(eq=False)
class Archivo:
    ruta: str                 # relativa, con "/"
    bytes: int
    lineas: int = 0
    contenido: str | None = None
    motivo_omitido: str | None = None
    incluido: bool = False    # ¿su contenido entra en el contexto para la IA?

    @property
    def nombre(self) -> str:
        return self.ruta.rsplit("/", 1)[-1]

    @property
    def ext(self) -> str:
        return Path(self.ruta).suffix.lower()


@dataclass
class Escaneo:
    raiz: Path
    nombre: str
    archivos: list[Archivo] = field(default_factory=list)
    chars_contenido: int = 0

    @property
    def incluidos(self) -> list[Archivo]:
        return [a for a in self.archivos if a.incluido]

    @property
    def legibles(self) -> list[Archivo]:
        return [a for a in self.archivos if a.contenido is not None]

    @property
    def fuera_de_limite(self) -> list[Archivo]:
        return [a for a in self.archivos if a.contenido is not None and not a.incluido]

    def buscar(self, ruta: str) -> Archivo | None:
        for a in self.archivos:
            if a.ruta == ruta:
                return a
        return None


# ---------------------------------------------------------------------------

def es_url_git(texto: str) -> bool:
    return bool(re.match(r"^(https?://|git@)", texto)) or texto.endswith(".git")


def clonar(url: str) -> Path:
    if not shutil.which("git"):
        sys.exit("❌ Necesitas tener git instalado para analizar repos remotos.")
    destino = Path(tempfile.mkdtemp(prefix="explica-repo-"))
    print(f"📥 Clonando {url} ...", file=sys.stderr)
    r = subprocess.run(
        ["git", "clone", "--depth", "1", "--quiet", url, str(destino / "repo")],
        capture_output=True, text=True,
    )
    if r.returncode != 0:
        shutil.rmtree(destino, ignore_errors=True)
        sys.exit(f"❌ No se pudo clonar el repo:\n{r.stderr.strip()}")
    return destino / "repo"


def listar_archivos(raiz: Path) -> list[str]:
    """Usa git (respeta .gitignore) si es un repo; si no, recorre la carpeta."""
    if shutil.which("git") and (raiz / ".git").exists():
        r = subprocess.run(
            ["git", "-C", str(raiz), "ls-files", "--cached", "--others",
             "--exclude-standard", "-z"],
            capture_output=True,
        )
        if r.returncode == 0:
            rutas = [p for p in r.stdout.decode("utf-8", "replace").split("\0") if p]
            return sorted(p for p in rutas
                          if not any(parte in DIRS_IGNORADOS for parte in p.split("/")[:-1])
                          and (raiz / p).is_file())

    rutas = []
    for actual, dirs, files in os.walk(raiz):
        dirs[:] = sorted(d for d in dirs if d not in DIRS_IGNORADOS and not d.startswith("."))
        for f in sorted(files):
            rutas.append((Path(actual) / f).relative_to(raiz).as_posix())
    return rutas


def parece_binario(ruta: Path) -> bool:
    try:
        with open(ruta, "rb") as fh:
            return b"\0" in fh.read(8192)
    except OSError:
        return True


def prioridad(a: Archivo) -> tuple:
    """Orden en que se meten los contenidos: lo más explicativo primero."""
    profundidad = a.ruta.count("/")
    if a.nombre.lower().startswith("readme"):
        grupo = 0
    elif a.nombre in MANIFIESTOS:
        grupo = 1
    elif ENTRADAS.match(a.nombre):
        grupo = 2
    elif a.nombre.lower().endswith((".md", ".txt", ".rst")) and profundidad <= 1:
        grupo = 3
    elif a.ext in LENGUAJES:
        grupo = 4
    else:
        grupo = 5
    return (grupo, profundidad, a.bytes)


def escanear(raiz: Path, nombre: str, max_chars: int) -> Escaneo:
    esc = Escaneo(raiz=raiz, nombre=nombre)

    for rel in listar_archivos(raiz):
        p = raiz / rel
        try:
            tam = p.stat().st_size
        except OSError:
            continue
        a = Archivo(ruta=rel, bytes=tam)

        if a.ext in EXT_BINARIAS:
            a.motivo_omitido = "binario"
        elif a.nombre in SOLO_EN_ARBOL:
            a.motivo_omitido = "archivo lock"
        elif tam > MAX_BYTES_POR_ARCHIVO:
            a.motivo_omitido = f"muy grande ({tam // 1024} KB)"
        elif tam == 0:
            a.motivo_omitido = "vacío"
        elif parece_binario(p):
            a.motivo_omitido = "binario"
        else:
            try:
                a.contenido = p.read_text(encoding="utf-8", errors="replace")
                a.lineas = a.contenido.count("\n") + 1
            except OSError as e:
                a.motivo_omitido = f"no se pudo leer ({e})"
        esc.archivos.append(a)

    for a in sorted(esc.legibles, key=prioridad):
        if esc.chars_contenido + len(a.contenido) <= max_chars:
            a.incluido = True
            esc.chars_contenido += len(a.contenido)

    return esc


# ---------------------------------------------------------------------------

def arbol(esc: Escaneo, solo: set[str] | None = None, anotar=None) -> str:
    """Árbol tipo `tree`. `solo` limita a ciertas rutas; `anotar(archivo)` da el texto
    a la derecha de cada archivo."""
    raiz: dict = {}
    info = {a.ruta: a for a in esc.archivos}
    for a in esc.archivos:
        if solo is not None and a.ruta not in solo:
            continue
        nodo = raiz
        partes = a.ruta.split("/")
        for parte in partes[:-1]:
            nodo = nodo.setdefault(parte + "/", {})
        nodo[partes[-1]] = a.ruta

    if anotar is None:
        def anotar(a: Archivo) -> str:
            return f"{a.lineas} líneas" if a.lineas else (a.motivo_omitido or "")

    lineas = [esc.nombre + "/"]

    def pintar(nodo: dict, prefijo: str):
        claves = sorted(nodo, key=lambda k: (not k.endswith("/"), k.lower()))
        for i, k in enumerate(claves):
            ultimo = i == len(claves) - 1
            rama = "└── " if ultimo else "├── "
            v = nodo[k]
            if isinstance(v, dict):
                lineas.append(f"{prefijo}{rama}{k}")
                pintar(v, prefijo + ("    " if ultimo else "│   "))
            else:
                nota = anotar(info[v])
                lineas.append(f"{prefijo}{rama}{k}" + (f"  ({nota})" if nota else ""))

    pintar(raiz, "")
    return "\n".join(lineas)


def conteo_lenguajes(esc: Escaneo) -> list[tuple[str, int, int]]:
    archivos, lineas = Counter(), Counter()
    for a in esc.archivos:
        lang = LENGUAJES.get(a.ext)
        if lang:
            archivos[lang] += 1
            lineas[lang] += a.lineas
    return [(lang, n, lineas[lang]) for lang, n in archivos.most_common()]
