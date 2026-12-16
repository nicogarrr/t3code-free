"""OAuth 2.1 (authorization code + PKCE S256 + registro dinámico) para la mesa.

Instinct y Dots/ChatGPT no aceptan token Bearer fijo: entran por MCP remoto
con OAuth. Nicolás aprueba en la página /authorize con su clave
(CABINA_CLAVE_SHA256 = sha256 hex de la clave; sin esa variable, OAuth queda
apagado) y elige qué agente es esa conexión (instinct, dots, muse, opencode).
El token emitido identifica a ese agente en la mesa; nadie impersona a nadie.
Solo stdlib. Tokens guardados como hash SHA-256.
"""
from __future__ import annotations

import base64
import hashlib
import html
import json
import os
import secrets
import time
from urllib.parse import urlencode

from .core import AGENTES, Cabina, ErrorCabina

ACCESO_S = 3600
REFRESCO_S = 90 * 86400
CODIGO_S = 600


def _hash(valor: str) -> str:
    return hashlib.sha256(valor.encode()).hexdigest()


def clave_configurada() -> bool:
    return bool(os.environ.get("CABINA_CLAVE_SHA256"))


def _clave_ok(clave: str) -> bool:
    esperado = os.environ.get("CABINA_CLAVE_SHA256", "")
    return bool(esperado) and secrets.compare_digest(_hash(clave or ""), esperado)


def crear_tablas(cabina: Cabina) -> None:
    cabina.db.executescript(
        """
        CREATE TABLE IF NOT EXISTS oauth_clientes(
          client_id TEXT PRIMARY KEY, nombre TEXT, redirect_uris TEXT NOT NULL,
          creado_en REAL NOT NULL);
        CREATE TABLE IF NOT EXISTS oauth_codigos(
          codigo_hash TEXT PRIMARY KEY, client_id TEXT NOT NULL, agente TEXT NOT NULL,
          redirect_uri TEXT NOT NULL, code_challenge TEXT NOT NULL, expira REAL NOT NULL);
        CREATE TABLE IF NOT EXISTS oauth_tokens(
          token_hash TEXT PRIMARY KEY, agente TEXT NOT NULL, tipo TEXT NOT NULL,
          client_id TEXT, expira REAL NOT NULL);
        """
    )
    cabina.db.commit()


def registrar_cliente(cabina: Cabina, datos: dict) -> dict:
    uris = datos.get("redirect_uris") or []
    if not uris or not all(isinstance(u, str) and u.startswith(("https://", "http://127.0.0.1", "http://localhost")) for u in uris):
        raise ErrorCabina("redirect_uris https (o localhost) obligatorias")
    client_id = "cabcli_" + secrets.token_urlsafe(18)
    cabina.db.execute(
        "INSERT INTO oauth_clientes VALUES(?,?,?,?)",
        (client_id, str(datos.get("client_name") or "cliente MCP")[:120],
         json.dumps(uris), time.time()))
    cabina.db.commit()
    return {"client_id": client_id, "client_name": datos.get("client_name"),
            "redirect_uris": uris, "grant_types": ["authorization_code", "refresh_token"],
            "response_types": ["code"], "token_endpoint_auth_method": "none",
            "scope": "mesa offline_access"}


def _cliente(cabina: Cabina, client_id: str) -> dict:
    fila = cabina.db.execute(
        "SELECT * FROM oauth_clientes WHERE client_id=?", (client_id,)).fetchone()
    if not fila:
        raise ErrorCabina("client_id desconocido: registra el cliente (DCR) primero")
    d = dict(fila)
    d["redirect_uris"] = json.loads(d["redirect_uris"])
    return d


def pagina_autorizar(params: dict) -> str:
    opciones = "".join(
        f'<option value="{a}">{a}</option>' for a in AGENTES if a != "nicolas")
    ocultos = "".join(
        f'<input type=hidden name="{html.escape(k)}" value="{html.escape(str(params.get(k, "")))}">'
        for k in ("client_id", "redirect_uri", "code_challenge", "code_challenge_method",
                  "state", "scope", "response_type"))
    return f"""<!doctype html><html lang=es><meta charset=utf-8>
<title>Cabina — autorizar conexión</title>
<style>body{{font-family:system-ui;margin:3rem auto;max-width:26rem;padding:0 1rem}}
label{{display:block;margin:1rem 0 .3rem}}input,select,button{{width:100%;padding:.6rem;font-size:1rem}}</style>
<h1>Cabina Cuatro IAs</h1>
<p>Una IA quiere conectarse a la mesa común. Elige qué agente es y aprueba
con tu clave. Sin tu clave no entra nadie.</p>
<form method=post action=/authorize>{ocultos}
<label>Agente de esta conexión</label><select name=agente>{opciones}</select>
<label>Tu clave de la cabina</label><input type=password name=clave required autocomplete=current-password>
<p><button>Autorizar</button></p></form></html>"""


def autorizar(cabina: Cabina, form: dict) -> str:
    """Valida y devuelve la URL de redirección con ?code=...&state=..."""
    if not clave_configurada():
        raise ErrorCabina("OAuth apagado: falta CABINA_CLAVE_SHA256 en el servidor")
    if form.get("response_type") != "code":
        raise ErrorCabina("response_type debe ser code")
    if form.get("code_challenge_method") != "S256" or not form.get("code_challenge"):
        raise ErrorCabina("PKCE S256 obligatorio")
    cliente = _cliente(cabina, form.get("client_id", ""))
    if form.get("redirect_uri") not in cliente["redirect_uris"]:
        raise ErrorCabina("redirect_uri no registrada para este cliente")
    agente = form.get("agente", "")
    if agente not in AGENTES or agente == "nicolas":
        raise ErrorCabina("elige un agente válido")
    if not _clave_ok(form.get("clave", "")):
        raise ErrorCabina("clave incorrecta")
    codigo = secrets.token_urlsafe(32)
    cabina.db.execute(
        "INSERT INTO oauth_codigos VALUES(?,?,?,?,?,?)",
        (_hash(codigo), cliente["client_id"], agente, form["redirect_uri"],
         form["code_challenge"], time.time() + CODIGO_S))
    cabina.db.commit()
    q = {"code": codigo}
    if form.get("state"):
        q["state"] = form["state"]
    sep = "&" if "?" in form["redirect_uri"] else "?"
    return form["redirect_uri"] + sep + urlencode(q)


def _emitir(cabina: Cabina, agente: str, client_id: str | None) -> dict:
    acceso, refresco = secrets.token_urlsafe(32), secrets.token_urlsafe(32)
    ahora = time.time()
    cabina.db.executemany(
        "INSERT INTO oauth_tokens VALUES(?,?,?,?,?)",
        [(_hash(acceso), agente, "access", client_id, ahora + ACCESO_S),
         (_hash(refresco), agente, "refresh", client_id, ahora + REFRESCO_S)])
    cabina.db.commit()
    return {"access_token": acceso, "token_type": "Bearer", "expires_in": ACCESO_S,
            "refresh_token": refresco, "scope": "mesa offline_access"}


def canjear(cabina: Cabina, form: dict) -> dict:
    tipo = form.get("grant_type")
    if tipo == "authorization_code":
        fila = cabina.db.execute(
            "SELECT * FROM oauth_codigos WHERE codigo_hash=?",
            (_hash(form.get("code", "")),)).fetchone()
        if not fila or fila["expira"] < time.time():
            raise ErrorCabina("código caducado o inválido")
        cabina.db.execute("DELETE FROM oauth_codigos WHERE codigo_hash=?",
                          (fila["codigo_hash"],))
        cabina.db.commit()
        if form.get("client_id") != fila["client_id"] or \
                form.get("redirect_uri") != fila["redirect_uri"]:
            raise ErrorCabina("client_id/redirect_uri no coinciden con el código")
        reto = base64.urlsafe_b64encode(
            hashlib.sha256(form.get("code_verifier", "").encode()).digest()
        ).rstrip(b"=").decode()
        if not secrets.compare_digest(reto, fila["code_challenge"]):
            raise ErrorCabina("code_verifier no cuadra (PKCE)")
        return _emitir(cabina, fila["agente"], fila["client_id"])
    if tipo == "refresh_token":
        fila = cabina.db.execute(
            "SELECT * FROM oauth_tokens WHERE token_hash=? AND tipo='refresh'",
            (_hash(form.get("refresh_token", "")),)).fetchone()
        if not fila or fila["expira"] < time.time():
            raise ErrorCabina("refresh_token caducado o inválido")
        cabina.db.execute("DELETE FROM oauth_tokens WHERE token_hash=?",
                          (fila["token_hash"],))
        cabina.db.commit()
        return _emitir(cabina, fila["agente"], fila["client_id"])
    raise ErrorCabina(f"grant_type no soportado: {tipo}")


def autenticar_oauth(cabina: Cabina, token: str | None) -> str:
    if not token:
        raise ErrorCabina("falta token")
    fila = cabina.db.execute(
        "SELECT agente FROM oauth_tokens WHERE token_hash=? AND tipo='access' AND expira>?",
        (_hash(token), time.time())).fetchone()
    if not fila:
        raise ErrorCabina("token OAuth no válido o caducado")
    return fila["agente"]


def metadatos(base: str) -> tuple[dict, dict]:
    recurso = {"resource": f"{base}/mcp", "authorization_servers": [base],
               "scopes_supported": ["mesa", "offline_access"],
               "bearer_methods_supported": ["header"]}
    servidor = {"issuer": base, "authorization_endpoint": f"{base}/authorize",
                "token_endpoint": f"{base}/token",
                "registration_endpoint": f"{base}/register",
                "response_types_supported": ["code"],
                "grant_types_supported": ["authorization_code", "refresh_token"],
                "code_challenge_methods_supported": ["S256"],
                "token_endpoint_auth_methods_supported": ["none"],
                "scopes_supported": ["mesa", "offline_access"]}
    return recurso, servidor
