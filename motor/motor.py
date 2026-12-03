#!/usr/bin/env python3
"""MOTOR — motor matemático auto-aprendizaje. CLI.

Uso (desde la carpeta motor/):
    python3 motor.py solve "x^2 - 5x + 6 = 0"
    python3 motor.py solve "1, 2, 4, 8, 16, ..." --var x
    python3 motor.py explore 10 --domain secuencias --solve
    python3 motor.py expedition 100
    python3 motor.py ask "¿qué edad tiene Juan?"        (requiere LLM configurado)
    python3 motor.py stats
    python3 motor.py test-llm [proveedor]
    python3 motor.py ui [--port 8080]
"""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent
sys.path.insert(0, str(ROOT))

from engine import APP_NAME, __version__          # noqa: E402
from engine.config import Config                  # noqa: E402
from engine.orchestrator import Motor             # noqa: E402


def _print_result(r, color=True) -> None:
    if r.ok:
        mark = "✓" if color else ""
        print(f"{mark} [{r.kind}] {r.answer}")
        if r.method:
            print(f"  método: {r.method}")
        v = r.verification or {}
        if v:
            estado = "verificado" if v.get("ok") else "SIN verificar"
            checks = v.get("checks")
            if checks:
                okn = sum(1 for c in checks if c.get("exact") or c.get("ok"))
                estado += f" ({okn}/{len(checks)})"
            print(f"  verificación: {estado}")
        print(f"  confianza: {r.confidence:.2f} · {r.ms} ms")
    else:
        print(f"✗ {r.error or 'sin resultado'}")


def cmd_solve(args) -> int:
    motor = Motor(Config())
    text = " ".join(args.pregunta)
    r = motor.solve(text, var=args.var)
    _print_result(r)
    return 0 if r.ok else 1


def cmd_explore(args) -> int:
    motor = Motor(Config())
    items = motor.explore(args.n, domain=args.domain, auto_solve=args.solve)
    for it in items:
        print(f"◆ [{it['domain']} · dif {it['difficulty']:.2f}] {it['statement']}")
        if "solve" in it:
            s = it["solve"]
            if s.get("ok"):
                print(f"   → {s['answer']}  ({s['method']})")
            else:
                print(f"   → (sin resolver: {s.get('error', '?')})")
    return 0


def cmd_expedition(args) -> int:
    motor = Motor(Config())
    print(f"Expedición de aprendizaje: {args.iters} iteraciones…")
    seen = 0

    def on_event(ev: dict) -> None:
        nonlocal seen
        seen += 1
        tag = "✓" if ev.get("ok") else "✗"
        line = f"{tag} {ev.get('domain', '?'):<18} {ev.get('statement', '')[:60]}"
        if ev.get("solver"):
            line += f"  [{ev['solver']}]"
        print(line, flush=True)

    summary = motor.expedition(args.iters, use_llm=not args.no_llm,
                               dmin=args.dmin, dmax=args.dmax, on_event=on_event)
    print(f"\nResumen: {summary['solved']} resueltos / {summary['iterations']} · "
          f"{summary['failed']} fallidos · {summary['evolved']} evolucionados · "
          f"{summary['elapsed_s']} s")
    st = motor.stats()
    print("Solvers:")
    for row in sorted(st["solvers"], key=lambda s: -s["attempts"]):
        acc = row["successes"] / max(1, row["attempts"]) * 100
        print(f"  {row['name']:<16} {row['successes']:>4}/{row['attempts']:<4} ({acc:.1f}%)")
    return 0


def cmd_ask(args) -> int:
    motor = Motor(Config())
    try:
        resp = motor.ask(" ".join(args.pregunta), provider=args.provider)
        print(resp["text"])
        print(f"\n[{resp['provider']} · {resp['model']} · {resp['ms']} ms"
              f"{' · cache' if resp.get('cached') else ''}]")
    except Exception as exc:  # noqa: BLE001
        print(f"✗ {exc}", file=sys.stderr)
        return 1
    return 0


def cmd_stats(args) -> int:
    motor = Motor(Config())
    st = motor.stats()
    print(f"{APP_NAME} v{__version__} — base de conocimiento")
    print(f"  problemas: {st['problems_total']} "
          f"(nuevos {st['problems_new']}, resueltos {st['problems_solved']}, "
          f"verificados {st['problems_verified']}, fallidos {st['problems_failed']})")
    at = st["attempts"]
    print(f"  intentos: {at.get('total', 0)} (verificados {at.get('verified', 0)}, "
          f"correctos {at.get('correct', 0)})")
    llm = st.get("llm", {})
    print(f"  LLM: {llm.get('calls', 0)} llamadas, "
          f"{llm.get('cached_hits') or 0} de caché")
    print("  por dominio:")
    for dom, c in list(st["by_domain"].items())[:12]:
        print(f"    {dom:<20} {c}")
    return 0


def cmd_test_llm(args) -> int:
    motor = Motor(Config())
    ok, msg = motor.test_llm(args.proveedor)
    print(("✓ " if ok else "✗ ") + msg)
    return 0 if ok else 1


def cmd_ui(args) -> int:
    import webbrowser
    from ui.server import run_server
    url = f"http://0.0.0.0:{args.port}"
    print(f"Abriendo {APP_NAME} en http://localhost:{args.port}  (Ctrl-C para salir)")
    if not args.no_browser:
        try:
            webbrowser.open(f"http://localhost:{args.port}")
        except Exception:  # noqa: BLE001
            pass
    run_server(port=args.port)
    return 0


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(prog="motor", description=f"{APP_NAME} v{__version__}")
    sub = ap.add_subparsers(dest="cmd", required=True)

    s = sub.add_parser("solve", help="resolver un problema puntual")
    s.add_argument("pregunta", nargs="+")
    s.add_argument("--var", default=None, help="nombre de variable (por defecto x)")
    s.set_defaults(fn=cmd_solve)

    e = sub.add_parser("explore", help="explorar problemas nuevos")
    e.add_argument("n", nargs="?", type=int, default=5)
    e.add_argument("--domain", default=None)
    e.add_argument("--solve", action="store_true", help="resolver cada uno")
    e.set_defaults(fn=cmd_explore)

    x = sub.add_parser("expedition", help="campaña de aprendizaje")
    x.add_argument("iters", nargs="?", type=int, default=25)
    x.add_argument("--no-llm", action="store_true", help="solo motor local")
    x.add_argument("--dmin", type=float, default=0.35)
    x.add_argument("--dmax", type=float, default=1.0)
    x.set_defaults(fn=cmd_expedition)

    a = sub.add_parser("ask", help="preguntar al LLM (con contexto de la base)")
    a.add_argument("pregunta", nargs="+")
    a.add_argument("--provider", default=None)
    a.set_defaults(fn=cmd_ask)

    t = sub.add_parser("stats", help="estadísticas de la base")
    t.set_defaults(fn=cmd_stats)

    tl = sub.add_parser("test-llm", help="probar conexión con un proveedor")
    tl.add_argument("proveedor", nargs="?", default=None)
    tl.set_defaults(fn=cmd_test_llm)

    u = sub.add_parser("ui", help="interfaz web local")
    u.add_argument("--port", type=int, default=8080)
    u.add_argument("--no-browser", action="store_true")
    u.set_defaults(fn=cmd_ui)

    args = ap.parse_args(argv)
    try:
        return args.fn(args)
    except KeyboardInterrupt:
        print("\nInterrumpido.")
        return 130


if __name__ == "__main__":
    sys.exit(main())
