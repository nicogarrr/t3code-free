"""Servidor MCP de la cabina: stdio (local, T3/OpenCode/Muse) y HTTP (remoto).

MCP = Model Context Protocol: el enchufe estándar para que un agente use
herramientas externas. Aquí las herramientas son las de la mesa común.
Cada agente se identifica con su token: en stdio vía CABINA_TOKEN, en HTTP
vía cabecera Authorization: Bearer <token>. Sin token no hay mesa.
"""
from __future__ import annotations

import hashlib
import hmac
import html
import json
import os
import sys
from urllib.parse import parse_qs, urlparse
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

from . import oauth
from .core import Cabina, ErrorCabina

HERRAMIENTAS = [
    ("mesa_estado", "Tablero: tareas por estado, dueños y decisiones recientes.", {}),
    ("mesa_publicar_tarea", "Publica una tarea para cualquier IA de la cabina.",
     {"titulo": "string", "objetivo": "string", "criterio_hecho": "string",
      "rol_sugerido": "string", "presupuesto_rondas": "integer"}),
    ("mesa_reclamar", "Reclama una tarea abierta con bloqueo exclusivo (lock+lease).",
     {"tarea_id": "string"}),
    ("mesa_liberar", "Libera una tarea que tienes reclamada.", {"tarea_id": "string"}),
    ("mesa_entregar", "Entrega tu tarea con evidencia obligatoria (enlaces/tests/cifras).",
     {"tarea_id": "string", "resumen": "string", "evidencia": "array"}),
    ("mesa_veredicto", "Revisa la entrega de OTRO agente: nota 0-10, hallazgos y bloqueantes.",
     {"tarea_id": "string", "nota": "number", "hallazgos": "string", "bloqueantes": "array"}),
    ("mesa_preguntar", "Pregunta a otro agente dentro de una tarea.",
     {"tarea_id": "string", "a_quien": "string", "pregunta": "string"}),
    ("mesa_responder", "Responde dentro de una tarea.",
     {"tarea_id": "string", "respuesta": "string"}),
    ("mesa_escalar", "Escala a Nicolás: único canal que le interrumpe.",
     {"tarea_id": "string", "motivo": "string"}),
    ("mesa_decision", "Registra una decisión (solo Nicolás la confirma; agentes proponen).",
     {"texto": "string"}),
    ("mesa_tarea", "Detalle completo de una tarea con su historial.", {"tarea_id": "string"}),
]
REQUERIDOS = {
    "mesa_estado": [], "mesa_publicar_tarea": ["titulo", "objetivo", "criterio_hecho"],
    "mesa_reclamar": ["tarea_id"], "mesa_liberar": ["tarea_id"],
    "mesa_entregar": ["tarea_id", "resumen", "evidencia"],
    "mesa_veredicto": ["tarea_id", "nota", "hallazgos"],
    "mesa_preguntar": ["tarea_id", "a_quien", "pregunta"],
    "mesa_responder": ["tarea_id", "respuesta"],
    "mesa_escalar": ["tarea_id", "motivo"], "mesa_decision": ["texto"],
    "mesa_tarea": ["tarea_id"],
}


def herramientas_mcp() -> list[dict]:
    out = []
    for nombre, desc, props in HERRAMIENTAS:
        out.append({
            "name": nombre, "description": desc,
            "inputSchema": {
                "type": "object",
                "properties": {k: {"type": v} for k, v in props.items()},
                "required": REQUERIDOS[nombre],
            },
            "annotations": {"readOnlyHint": nombre in ("mesa_estado", "mesa_tarea")},
        })
    return out


def ejecutar(cabina: Cabina, agente: str, nombre: str, args: dict):
    a = args or {}
    if nombre == "mesa_estado":
        return cabina.estado()
    if nombre == "mesa_tarea":
        return cabina.tarea(a["tarea_id"])
    if nombre == "mesa_publicar_tarea":
        return cabina.publicar_tarea(agente, a["titulo"], a["objetivo"], a["criterio_hecho"],
                                     a.get("rol_sugerido"), a.get("presupuesto_rondas", 3))
    if nombre == "mesa_reclamar":
        return cabina.reclamar(agente, a["tarea_id"])
    if nombre == "mesa_liberar":
        return cabina.liberar(agente, a["tarea_id"])
    if nombre == "mesa_entregar":
        return cabina.entregar(agente, a["tarea_id"], a["resumen"], a["evidencia"])
    if nombre == "mesa_veredicto":
        return cabina.veredicto(agente, a["tarea_id"], a["nota"], a["hallazgos"],
                                a.get("bloqueantes"))
    if nombre == "mesa_preguntar":
        return cabina.preguntar(agente, a["tarea_id"], a["a_quien"], a["pregunta"])
    if nombre == "mesa_responder":
        return cabina.responder(agente, a["tarea_id"], a["respuesta"])
    if nombre == "mesa_escalar":
        return cabina.escalar(agente, a["tarea_id"], a["motivo"])
    if nombre == "mesa_decision":
        return cabina.decidir(agente, a["texto"])
    raise ErrorCabina(f"herramienta desconocida: {nombre}")


def manejar_rpc(cabina: Cabina, agente: str, msg: dict) -> dict | None:
    metodo, mid = msg.get("method"), msg.get("id")
    if metodo == "initialize":
        return {"jsonrpc": "2.0", "id": mid, "result": {
            "protocolVersion": (msg.get("params") or {}).get("protocolVersion", "2025-03-26"),
            "capabilities": {"tools": {}},
            "serverInfo": {"name": "cabina-cuatro-ias", "version": "1.0.0"}}}
    if metodo in ("notifications/initialized", "notifications/cancelled"):
        return None
    if metodo == "ping":
        return {"jsonrpc": "2.0", "id": mid, "result": {}}
    if metodo == "tools/list":
        return {"jsonrpc": "2.0", "id": mid, "result": {"tools": herramientas_mcp()}}
    if metodo == "tools/call":
        p = msg.get("params") or {}
        try:
            resultado = ejecutar(cabina, agente, p.get("name"), p.get("arguments") or {})
            return {"jsonrpc": "2.0", "id": mid, "result": {
                "content": [{"type": "text", "text": json.dumps(resultado, ensure_ascii=False)}],
                "isError": False}}
        except (ErrorCabina, KeyError) as e:
            return {"jsonrpc": "2.0", "id": mid, "result": {
                "content": [{"type": "text", "text": f"Error: {e}"}], "isError": True}}
    return {"jsonrpc": "2.0", "id": mid,
            "error": {"code": -32601, "message": f"método no soportado: {metodo}"}}


def servir_stdio(ruta_db: str) -> None:
    cabina = Cabina(ruta_db)
    agente = cabina.autenticar(os.environ.get("CABINA_TOKEN"))
    for linea in sys.stdin:
        linea = linea.strip()
        if not linea:
            continue
        respuesta = manejar_rpc(cabina, agente, json.loads(linea))
        if respuesta is not None:
            sys.stdout.write(json.dumps(respuesta, ensure_ascii=False) + "\n")
            sys.stdout.flush()


def firma_tablero() -> str | None:
    """Firma de solo lectura del tablero (enlace firmado para Nicolás).

    Deriva de CABINA_TABLERO_SECRETO (solo en el servidor): el enlace lleva
    la firma, nunca el secreto ni ningún token de agente, y no sirve para
    escribir (POST /mcp sigue exigiendo token de agente u OAuth).
    """
    secreto = os.environ.get("CABINA_TABLERO_SECRETO", "")
    if not secreto:
        return None
    return hmac.new(secreto.encode(), b"tablero-lectura-v1",
                    hashlib.sha256).hexdigest()[:32]


def servir_http(ruta_db: str, puerto: int = 8765) -> None:
    cabina = Cabina(ruta_db)
    oauth.crear_tablas(cabina)
    base_publica = os.environ.get("CABINA_BASE_URL", "").rstrip("/")

    class Manejador(BaseHTTPRequestHandler):
        def log_message(self, fmt, *a):
            # Solo método/ruta/estado: nunca query (lleva poll/códigos).
            try:
                print(f"{self.command} {urlparse(self.path).path} {a[1] if len(a) > 1 else ''}",
                      flush=True)
            except Exception:
                pass

        def _base(self) -> str:
            return base_publica or f"http://{self.headers.get('Host', '127.0.0.1')}"

        def _json(self, codigo: int, obj, extra: dict | None = None) -> None:
            cuerpo = json.dumps(obj, ensure_ascii=False).encode()
            self.send_response(codigo)
            self.send_header("Content-Type", "application/json")
            self.send_header("Content-Length", str(len(cuerpo)))
            for k, v in (extra or {}).items():
                self.send_header(k, v)
            self.end_headers()
            self.wfile.write(cuerpo)

        def _html(self, codigo: int, texto: str, extra: dict | None = None) -> None:
            cuerpo = texto.encode()
            self.send_response(codigo)
            self.send_header("Content-Type", "text/html; charset=utf-8")
            self.send_header("Content-Length", str(len(cuerpo)))
            self.send_header("Cache-Control", "no-store")
            self.send_header("Referrer-Policy", "no-referrer")
            self.send_header("X-Content-Type-Options", "nosniff")
            for k, v in (extra or {}).items():
                self.send_header(k, v)
            self.end_headers()
            self.wfile.write(cuerpo)

        def _form(self) -> dict:
            largo = int(self.headers.get("Content-Length") or 0)
            crudo = self.rfile.read(largo) if largo else b""
            if "application/json" in self.headers.get("Content-Type", ""):
                return json.loads(crudo or b"{}")
            return {k: v[0] for k, v in parse_qs(crudo.decode()).items()}

        def _agente(self) -> str:
            token = self.headers.get("Authorization", "").removeprefix("Bearer ").strip() or None
            try:
                return cabina.autenticar(token)
            except ErrorCabina:
                return oauth.autenticar_oauth(cabina, token)

        def do_GET(self):
            ruta = urlparse(self.path)
            recurso, servidor = oauth.metadatos(self._base())
            if ruta.path in ("/", "/salud", "/mcp"):
                self._json(200, {"cabina": "cuatro-ias",
                                 "agentes": ["muse", "instinct", "dots", "opencode"],
                                 "mcp": "POST /mcp (Bearer de agente u OAuth)",
                                 "oauth": oauth.oauth_activo()})
            elif ruta.path == "/.well-known/oauth-protected-resource":
                self._json(200, recurso)
            elif ruta.path in ("/.well-known/oauth-authorization-server",
                               "/.well-known/openid-configuration"):
                self._json(200, servidor)
            elif ruta.path == "/authorize":
                params = {k: v[0] for k, v in parse_qs(ruta.query).items()}
                try:
                    cliente = oauth._validar_solicitud(cabina, params)
                except ErrorCabina as e:
                    return self._html(400, f"<!doctype html><html lang=es><meta charset=utf-8>"
                                           f"<h1>Solicitud no válida</h1><p>{html.escape(str(e))}</p>")
                self._html(200, oauth.pagina_autorizar(params, cliente))
            elif ruta.path == "/authorize/estado":
                poll = parse_qs(ruta.query).get("poll", [""])[0]
                try:
                    self._json(200, oauth.estado_pendiente(cabina, poll))
                except ErrorCabina as e:
                    self._json(404, {"error": str(e)})
            elif ruta.path == "/tablero":
                firma = firma_tablero()
                dada = parse_qs(ruta.query).get("k", [""])[0]
                cookie = ""
                for parte in self.headers.get("Cookie", "").split(";"):
                    if parte.strip().startswith("cabina_tablero="):
                        cookie = parte.strip().split("=", 1)[1]
                firmado = bool(firma) and (
                    hmac.compare_digest(dada, firma)
                    or hmac.compare_digest(cookie, firma))
                if firmado and dada:
                    # Enlace firmado válido: deja cookie y limpia la URL.
                    return self._html(
                        303, "<!doctype html><meta charset=utf-8>Entrando al tablero…",
                        {"Location": "/tablero",
                         "Set-Cookie": f"cabina_tablero={firma}; Path=/tablero; "
                                       "HttpOnly; Secure; SameSite=Lax; Max-Age=2592000"})
                if not firmado:
                    try:
                        self._agente()
                    except ErrorCabina:
                        return self._html(401, pagina_tablero_sin_acceso())
                self._html(200, tablero_html(cabina.estado()))
            else:
                self._json(404, {"error": "no existe"})

        def do_HEAD(self):
            self.send_response(200)
            self.send_header("Content-Type", "application/json")
            self.send_header("Content-Length", "0")
            self.end_headers()

        def do_POST(self):
            ruta = urlparse(self.path).path
            try:
                if ruta == "/register":
                    return self._json(201, oauth.registrar_cliente(cabina, self._form()))
                if ruta == "/authorize":
                    pendiente = oauth.solicitar_autorizacion(cabina, self._form())
                    return self._html(200, oauth.pagina_pendiente(pendiente))
                if ruta == "/token":
                    return self._json(200, oauth.canjear(cabina, self._form()))
            except ErrorCabina as e:
                return self._json(400, {"error": "invalid_request",
                                        "error_description": str(e)})
            if ruta != "/mcp":
                return self._json(404, {"error": "usa POST /mcp"})
            try:
                agente = self._agente()
            except ErrorCabina as e:
                reto = (f'Bearer resource_metadata="{self._base()}'
                        '/.well-known/oauth-protected-resource"')
                return self._json(401, {"error": str(e)},
                                  {"WWW-Authenticate": reto})
            msg = self._form()
            respuesta = manejar_rpc(cabina, agente, msg)
            self._json(200, respuesta or {})

    host = os.environ.get("CABINA_HOST", "127.0.0.1")
    print(f"Cabina en http://{host}:{puerto}  tablero: /tablero (con token)  MCP: POST /mcp")
    ThreadingHTTPServer((host, puerto), Manejador).serve_forever()


def pagina_tablero_sin_acceso() -> str:
    return """<!doctype html><html lang=es><meta charset=utf-8>
<meta name=viewport content="width=device-width,initial-scale=1">
<title>Cabina — tablero</title>
<style>body{font-family:system-ui;margin:2rem;background:#0f1115;color:#e8eaf0;max-width:34rem}</style>
<h1>Tablero de la cabina</h1>
<p>Este tablero se abre con el enlace firmado que te pasa Muse en vuestro
chat (solo lectura, sin teclear ningún token). Pídele: «pásame el enlace
del tablero».</p></html>"""


def tablero_html(estado: dict) -> str:
    filas = "".join(
        f"<tr><td>{html.escape(str(t['titulo']))}</td>"
        f"<td>{html.escape(str(t['estado']))}</td>"
        f"<td>{html.escape(str(t['dueno'] or '—'))}</td>"
        f"<td>{html.escape(str(t['rol_sugerido'] or '—'))}</td>"
        f"<td>{t['rondas']}/{t['presupuesto_rondas']}</td></tr>"
        for t in estado["tareas"]) or "<tr><td colspan=5>Sin tareas todavía</td></tr>"
    conteo = " · ".join(f"{html.escape(str(k))}: {v}"
                         for k, v in estado["conteo"].items() if v)
    return f"""<!doctype html><html lang=es><meta charset=utf-8>
<meta name=viewport content="width=device-width,initial-scale=1">
<meta http-equiv=refresh content=30>
<title>Cabina Cuatro IAs</title>
<style>body{{font-family:system-ui;margin:2rem;background:#0f1115;color:#e8eaf0}}
table{{border-collapse:collapse;width:100%}}td,th{{border:1px solid #333;padding:.5rem;text-align:left}}
h1{{font-size:1.4rem}}.agentes{{color:#8ab4ff}}</style>
<h1>Cabina Cuatro IAs</h1>
<p class=agentes>Muse · Instinct · Dots · OpenCode — Nicolás juez final</p>
<p>{conteo or 'Mesa vacía'}</p>
<table><tr><th>Tarea</th><th>Estado</th><th>Dueño</th><th>Rol sugerido</th><th>Rondas</th></tr>
{filas}</table></html>"""
