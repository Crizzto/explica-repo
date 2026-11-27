#!/usr/bin/env python3
"""
explica-repo: le pasas una carpeta o un link de GitHub y te explica el proyecto:
mapa de carpetas, qué hace cada archivo y por dónde empezar a leer.

Motores:
    local   análisis estático propio: gratis, sin internet, sin API key (por defecto si no hay keys)
    gemini  IA de Google (tiene capa gratuita)        → GEMINI_API_KEY
    ollama  IA en tu propia PC (gratis, sin internet) → instalar Ollama
    claude  IA de Anthropic (de pago)                 → ANTHROPIC_API_KEY

Uso rápido:
    python explica.py .                              # explica la carpeta actual
    python explica.py https://github.com/usuario/repo
    python explica.py . --motor local
    python explica.py . --pregunta "¿Dónde se maneja el login?"
    python explica.py . -i                           # modo preguntas de seguimiento
    python explica.py . --simular                    # ve qué se enviaría a la IA (gratis)
"""

from __future__ import annotations

import argparse
import re
import shutil
import sys
from pathlib import Path

for _s in (sys.stdout, sys.stderr):
    try:
        _s.reconfigure(encoding="utf-8")
    except Exception:
        pass

sys.path.insert(0, str(Path(__file__).resolve().parent))

import local                                            # noqa: E402
from escaneo import clonar, es_url_git, escanear       # noqa: E402
from ia import PETICION_EXPLICACION, PROVEEDORES, Claude, ErrorIA, Gemini, Ollama, contexto_repo  # noqa: E402

COSTO_ENTRADA = {"claude": 4.0, "gemini": 0.0, "ollama": 0.0}   # USD por millón de tokens (aprox.)


def elegir_motor(pedido: str) -> str:
    if pedido != "auto":
        return pedido
    if Claude.disponible():
        return "claude"
    if Gemini.disponible():
        return "gemini"
    if Ollama.disponible():
        return "ollama"
    return "local"


def main():
    ap = argparse.ArgumentParser(prog="explica", description="Explica cualquier repositorio de código.")
    ap.add_argument("objetivo", nargs="?", default=".",
                    help="carpeta local o URL de GitHub (por defecto: carpeta actual)")
    ap.add_argument("-m", "--motor", default="auto", choices=["auto", "local", "gemini", "ollama", "claude"],
                    help="quién genera la explicación (auto: la primera IA con key configurada, si no, local)")
    ap.add_argument("--modelo", help="modelo específico del proveedor (ej. gemini-2.5-flash, qwen2.5-coder:7b)")
    ap.add_argument("-p", "--pregunta", help="haz una pregunta concreta en vez de la explicación completa")
    ap.add_argument("-i", "--interactivo", action="store_true", help="después de responder, sigue preguntando")
    ap.add_argument("-o", "--salida", help="dónde guardar (por defecto EXPLICACION.md; '-' para no guardar)")
    ap.add_argument("--esfuerzo", default="medium", choices=["low", "medium", "high", "xhigh", "max"],
                    help="(solo Claude) qué tanto piensa el modelo")
    ap.add_argument("--max-chars", type=int, help="límite de caracteres de código a enviar a la IA")
    ap.add_argument("--simular", action="store_true", help="no llama a la IA: muestra qué se enviaría")
    args = ap.parse_args()

    motor = elegir_motor(args.motor)
    clase = PROVEEDORES.get(motor)
    max_chars = args.max_chars or (clase.max_chars_default if clase else 400_000)

    temporal = None
    if es_url_git(args.objetivo):
        raiz = clonar(args.objetivo)
        temporal = raiz.parent
        nombre = re.sub(r"\.git$", "", args.objetivo.rstrip("/").rsplit("/", 1)[-1])
    else:
        raiz = Path(args.objetivo).expanduser().resolve()
        if not raiz.is_dir():
            sys.exit(f"❌ No existe la carpeta: {raiz}")
        nombre = raiz.name

    try:
        esc = escanear(raiz, nombre, max_chars)
        if not esc.archivos:
            sys.exit("❌ No encontré archivos para analizar.")
        analisis = local.analizar(esc)

        etiqueta = {"local": "motor local (sin IA)", "gemini": "Gemini", "ollama": "Ollama", "claude": "Claude"}[motor]
        print(f"📂 {nombre}: {len(esc.archivos)} archivos · motor: {etiqueta}", file=sys.stderr)

        # ---------------- Motor local ----------------
        if motor == "local":
            if args.simular:
                print("ℹ️ --simular no aplica al motor local (ya es gratis).", file=sys.stderr)
            respuesta = local.buscar(analisis, args.pregunta) if args.pregunta else local.generar_markdown(analisis)
            print(respuesta)
            conversacion = [respuesta]
            if args.interactivo:
                print("\n💬 Busca en el código (Enter vacío para salir).", file=sys.stderr)
                while True:
                    try:
                        q = input("\n❓ ").strip()
                    except (EOFError, KeyboardInterrupt):
                        print()
                        break
                    if not q:
                        break
                    r = local.buscar(analisis, q)
                    print(r)
                    conversacion.append(r)
            guardar(args.salida, conversacion)
            return

        # ---------------- Motores de IA ----------------
        contexto = contexto_repo(esc, local.resumen_para_ia(analisis))
        tokens_aprox = len(contexto) // 4
        print(f"   {len(esc.incluidos)} archivos con contenido · ~{tokens_aprox:,} tokens", file=sys.stderr)
        if esc.fuera_de_limite:
            print(f"⚠️ {len(esc.fuera_de_limite)} archivos quedaron fuera por el límite "
                  f"(--max-chars {max_chars:,}). Súbelo si quieres incluirlos.", file=sys.stderr)

        if args.simular:
            print("\n--- Archivos con contenido incluido ---")
            for a in esc.incluidos:
                print(f"  ✔ {a.ruta}  ({a.lineas} líneas)")
            sin = [a for a in esc.archivos if not a.incluido]
            if sin:
                print("\n--- Solo en el árbol (sin contenido) ---")
                for a in sin:
                    print(f"  · {a.ruta}  ({a.motivo_omitido or 'fuera del límite'})")
            costo = tokens_aprox / 1_000_000 * COSTO_ENTRADA[motor]
            nota = {"gemini": " (gratis dentro de la capa gratuita de Google)",
                    "ollama": " (corre en tu PC)"}.get(motor, " + la salida, normalmente < $0.10")
            print(f"\n💵 Costo aproximado de entrada: ${costo:.3f} USD{nota}")
            return

        try:
            proveedor = clase(modelo=args.modelo, esfuerzo=args.esfuerzo)
            print(file=sys.stderr)
            texto = proveedor.iniciar(contexto, args.pregunta or PETICION_EXPLICACION)
        except ErrorIA as e:
            print(f"\n❌ {e}", file=sys.stderr)
            if args.motor == "auto" or input("\n¿Usar el motor local (sin IA) en su lugar? [S/n] ").strip().lower() in ("", "s", "si", "sí", "y"):
                print("\n↪️ Usando el motor local (sin IA):\n", file=sys.stderr)
                respuesta = local.buscar(analisis, args.pregunta) if args.pregunta else local.generar_markdown(analisis)
                print(respuesta)
                guardar(args.salida, [respuesta])
                return
            sys.exit(1)

        conversacion = [texto]
        if args.interactivo:
            print("\n💬 Modo chat: pregunta lo que quieras del repo (Enter vacío para salir).", file=sys.stderr)
            while True:
                try:
                    q = input("\n❓ ").strip()
                except (EOFError, KeyboardInterrupt):
                    print()
                    break
                if not q:
                    break
                print()
                try:
                    texto = proveedor.seguir(q)
                except ErrorIA as e:
                    print(f"\n❌ {e}", file=sys.stderr)
                    continue
                conversacion.append(f"---\n\n**❓ {q}**\n\n{texto}")
        guardar(args.salida, conversacion)
    finally:
        if temporal:
            shutil.rmtree(temporal, ignore_errors=True)


def guardar(salida: str | None, conversacion: list[str]):
    if salida == "-":
        return
    destino = Path(salida) if salida else Path.cwd() / "EXPLICACION.md"
    destino.write_text("\n\n".join(conversacion) + "\n", encoding="utf-8")
    print(f"\n💾 Guardado en {destino}", file=sys.stderr)


if __name__ == "__main__":
    main()
