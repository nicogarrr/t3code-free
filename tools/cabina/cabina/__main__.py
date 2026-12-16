"""CLI de la cabina.

  python3 -m cabina init                 crea tokens de los 5 agentes (una vez)
  python3 -m cabina estado               tablero en terminal
  python3 -m cabina kanvas-export [ruta] exporta kanvas.json (defecto ./kanvas.json; - = stdout)
  python3 -m cabina http [puerto]        servidor MCP HTTP + tablero web
  python3 -m cabina stdio                servidor MCP por stdio (CABINA_TOKEN=...)
  python3 -m cabina demo                 ronda completa simulada entre las 4 IAs
  python3 -m cabina pendientes           peticiones OAuth esperando aprobación
  python3 -m cabina aprobar CODIGO --confirmado-nicolas  aprueba SOLO tras el sí explícito de Nicolás a ese código
  python3 -m cabina revocar-oauth [agente]  invalida tokens/códigos OAuth
  python3 -m cabina rechazar CODIGO      rechaza una petición OAuth
Base de datos: $CABINA_DB o ./cabina.db junto al paquete.
"""
from __future__ import annotations

import json
import os
import sys
from pathlib import Path

from . import oauth
from .core import AGENTES, Cabina, ErrorCabina
from .mcp_server import servir_http, servir_stdio

RUTA_DB = os.environ.get("CABINA_DB", str(Path(__file__).resolve().parent.parent / "cabina.db"))


def main(argv: list[str] | None = None) -> int:
    argv = argv if argv is not None else sys.argv[1:]
    cmd = argv[0] if argv else "estado"
    cabina = Cabina(RUTA_DB)
    if cmd == "init":
        print("Tokens (guárdalos en canal seguro, no en chat; se muestran una sola vez):")
        for agente in AGENTES:
            print(f"  {agente}: {cabina.registrar_agente(agente)}")
    elif cmd in ("pendientes", "aprobar", "rechazar", "revocar-oauth"):
        oauth.crear_tablas(cabina)
        try:
            if cmd == "pendientes":
                print(json.dumps(oauth.listar_pendientes(cabina), ensure_ascii=False, indent=2))
            elif cmd == "revocar-oauth":
                print(json.dumps(oauth.revocar_oauth(cabina, argv[1] if len(argv)>1 else None), ensure_ascii=False))
            elif len(argv) < 2:
                print(f"uso: python3 -m cabina {cmd} CODIGO"); return 2
            elif cmd == "aprobar":
                if "--confirmado-nicolas" not in argv[2:]:
                    print("Error: falta --confirmado-nicolas (sí explícito de Nicolás a este código)"); return 2
                print(json.dumps(oauth.aprobar_pendiente(cabina, argv[1], confirmado_por_nicolas=True), ensure_ascii=False))
            else:
                print(json.dumps(oauth.rechazar_pendiente(cabina, argv[1]), ensure_ascii=False))
        except ErrorCabina as e:
            print(f"Error: {e}"); return 1
    elif cmd == "estado":
        print(json.dumps(cabina.estado(), ensure_ascii=False, indent=2))
    elif cmd == "kanvas-export":
        datos = json.dumps(cabina.export_kanvas(), ensure_ascii=False, indent=2)
        ruta = argv[1] if len(argv) > 1 else "kanvas.json"
        if ruta == "-":
            print(datos)
        else:
            Path(ruta).write_text(datos + "\n", encoding="utf-8")
            print(f"kanvas.json exportado a {ruta}")
    elif cmd == "http":
        servir_http(RUTA_DB, int(argv[1]) if len(argv) > 1 else 8765)
    elif cmd == "stdio":
        servir_stdio(RUTA_DB)
    elif cmd == "demo":
        demo(cabina)
    else:
        print(__doc__)
        return 2
    return 0


def demo(cabina: Cabina) -> None:
    """Ronda simulada: las 4 IAs cooperan en una tarea cualquiera (no GerarAI)."""
    t = cabina.publicar_tarea(
        "nicolas", "Ejemplo: plan de viaje de fin de semana",
        "Proponer plan con presupuesto cerrado", "Plan con costes sumados y fuentes",
        rol_sugerido="dots", presupuesto_rondas=3)
    tid = t["id"]
    print(f"1. Nicolás publica tarea {tid}")
    cabina.reclamar("dots", tid)
    print("2. Dots la reclama (lock exclusivo)")
    try:
        cabina.reclamar("instinct", tid)
    except Exception as e:
        print(f"3. Instinct intenta reclamarla y la mesa lo impide: {e}")
    cabina.preguntar("dots", tid, "muse", "¿Presupuesto máximo?")
    cabina.responder("muse", tid, "Dato de la mesa: 300 € (lo confirma Nicolás si hace falta)")
    print("4. Dots pregunta a Muse dentro de la tarea; Muse responde")
    cabina.entregar("dots", tid, "Plan de 2 días, total 287 €",
                    ["https://ejemplo.invalid/plan", "costes: 120+97+70=287"])
    print("5. Dots entrega con evidencia")
    try:
        cabina.veredicto("dots", tid, 10, "perfecto")
    except Exception as e:
        print(f"6. Dots no puede aprobarse a sí mismo: {e}")
    t = cabina.veredicto("instinct", tid, 8, "Cuadra; falta alternativa si llueve")
    print(f"7. Instinct da veredicto 8/10 → estado: {t['estado']}")
    t2 = cabina.publicar_tarea("muse", "Ejemplo: revisar un texto", "Corregir y acortar",
                               "Texto final sin errores", rol_sugerido="opencode")
    cabina.reclamar("opencode", t2["id"])
    cabina.entregar("opencode", t2["id"], "Texto corregido", ["diff: -40 palabras"])
    t2 = cabina.veredicto("muse", t2["id"], 9, "Correcto")
    print(f"8. OpenCode entrega, Muse verifica 9/10 → estado: {t2['estado']}")
    print(json.dumps(cabina.estado()["conteo"], ensure_ascii=False))


if __name__ == "__main__":
    raise SystemExit(main())
