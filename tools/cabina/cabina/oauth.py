"""OAuth 2.1 (authorization code + PKCE S256 + registro dinámico) para la mesa.

Instinct y Dots/ChatGPT no aceptan token Bearer fijo: entran por MCP remoto
con OAuth. Sin clave compartida: /authorize crea una petición pendiente con
un código corto; Nicolás la aprueba en su chat con Muse y Muse la aprueba
en el servidor por SSH (python3 -m cabina aprobar CODIGO). La página en
espera detecta la aprobación y redirige sola al cliente con el código OAuth.
El token emitido identifica al agente elegido; nadie impersona a nadie.
Solo stdlib. Tokens guardados como hash SHA-256.
"""
from __future__ import annotations

import base64
import hashlib
import html
import json
import secrets
import time
from urllib.parse import urlencode

from .core import AGENTES, Cabina, ErrorCabina

ACCESO_S = 3600
REFRESCO_S = 90 * 24 * 3600  # continuo 90 días, revocable (orden de Nicolás)
CODIGO_S = 600
PENDIENTE_S = 900
MAX_PENDIENTES = 20


def _hash(valor: str) -> str:
    return hashlib.sha256(valor.encode()).hexdigest()


def oauth_activo() -> bool:
    return True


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
        CREATE TABLE IF NOT EXISTS oauth_auditoria(
          id INTEGER PRIMARY KEY AUTOINCREMENT, evento TEXT NOT NULL,
          codigo_corto TEXT, agente TEXT, client_id TEXT, detalle TEXT,
          creado_en REAL NOT NULL);
        CREATE TABLE IF NOT EXISTS oauth_pendientes(
          codigo_corto TEXT PRIMARY KEY, poll_hash TEXT NOT NULL UNIQUE,
          client_id TEXT NOT NULL, agente TEXT NOT NULL, redirect_uri TEXT NOT NULL,
          code_challenge TEXT NOT NULL, state TEXT, estado TEXT NOT NULL,
          destino TEXT, creado_en REAL NOT NULL, expira REAL NOT NULL);
        """
    )
    for tabla in ("oauth_codigos", "oauth_pendientes"):
        cols = {f["name"] for f in cabina.db.execute(f"PRAGMA table_info({tabla})")}
        if "alcance" not in cols:
            cabina.db.execute(f"ALTER TABLE {tabla} ADD COLUMN alcance TEXT NOT NULL DEFAULT 'mesa'")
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


def _validar_solicitud(cabina: Cabina, form: dict) -> dict:
    if form.get("response_type") != "code":
        raise ErrorCabina("response_type debe ser code")
    if form.get("code_challenge_method") != "S256" or not form.get("code_challenge"):
        raise ErrorCabina("PKCE S256 obligatorio")
    scopes = set((form.get("scope") or "mesa").split())
    if "mesa" not in scopes or scopes - {"mesa", "offline_access"}:
        raise ErrorCabina("solo se autoriza el alcance mesa (offline_access solo renueva ese acceso)")
    cliente = _cliente(cabina, form.get("client_id", ""))
    if form.get("redirect_uri") not in cliente["redirect_uris"]:
        raise ErrorCabina("redirect_uri no registrada para este cliente")
    return cliente


def pagina_autorizar(params: dict, cliente: dict | None = None) -> str:
    opciones = "".join(
        f'<option value="{a}"{" selected" if a == "instinct" else ""}>{a}</option>'
        for a in AGENTES if a != "nicolas")
    ocultos = "".join(
        f'<input type=hidden name="{html.escape(k)}" value="{html.escape(str(params.get(k, "")))}">'
        for k in ("client_id", "redirect_uri", "code_challenge", "code_challenge_method",
                  "state", "scope", "response_type"))
    nombre = html.escape(str((cliente or {}).get("nombre") or "Una IA"))
    destino = html.escape(str(params.get("redirect_uri", "")))
    return f"""<!doctype html><html lang=es><meta charset=utf-8>
<title>Cabina — autorizar conexión</title>
<style>body{{font-family:system-ui;margin:3rem auto;max-width:26rem;padding:0 1rem}}
label{{display:block;margin:1rem 0 .3rem}}select,button{{width:100%;padding:.6rem;font-size:1rem}}
code{{word-break:break-all}}</style>
<h1>Cabina Cuatro IAs</h1>
<p><strong>{nombre}</strong> quiere conectarse a la mesa común y volver a
<code>{destino}</code>. Sin clave: al solicitar, esta página te dará un código
corto para aprobarlo en tu chat con Muse. Acceso continuo solo a la mesa: token de 1 hora renovable durante 90 días, revocable en cualquier momento.</p>
<form method=post action=/authorize>{ocultos}
<label>Agente de esta conexión</label><select name=agente>{opciones}</select>
<p><button>Solicitar aprobación</button></p></form></html>"""


def solicitar_autorizacion(cabina: Cabina, form: dict) -> dict:
    """Crea la petición pendiente que Nicolás aprueba en el chat con Muse."""
    cliente = _validar_solicitud(cabina, form)
    agente = form.get("agente", "")
    if agente not in AGENTES or agente == "nicolas":
        raise ErrorCabina("elige un agente válido")
    ahora = time.time()
    cabina.db.execute("DELETE FROM oauth_pendientes WHERE expira<?", (ahora,))
    pendientes = cabina.db.execute(
        "SELECT COUNT(*) n FROM oauth_pendientes WHERE estado='pendiente'").fetchone()["n"]
    if pendientes >= MAX_PENDIENTES:
        raise ErrorCabina("demasiadas peticiones pendientes; espera a que caduquen")
    alfabeto = "ABCDEFGHJKMNPQRSTUVWXYZ23456789"
    corto = ""
    for _ in range(20):
        corto = "".join(secrets.choice(alfabeto) for _ in range(8))
        if not cabina.db.execute(
                "SELECT 1 FROM oauth_pendientes WHERE codigo_corto=?", (corto,)).fetchone():
            break
    poll = secrets.token_urlsafe(32)
    # Continuidad aprobada por Nicolás: la aprobación emite siempre refresh
    # de 90 días solo para la mesa, aunque el cliente pida solo "mesa" sin
    # offline_access (Instinct lo hace y su sesión caducaba a la hora).
    alcance = "mesa offline_access"
    cabina.db.execute(
        "INSERT INTO oauth_pendientes(codigo_corto,poll_hash,client_id,agente,redirect_uri,code_challenge,state,estado,destino,creado_en,expira,alcance) VALUES(?,?,?,?,?,?,?,?,?,?,?,?)",
        (corto, _hash(poll), cliente["client_id"], agente, form["redirect_uri"],
         form["code_challenge"], form.get("state"), "pendiente", None,
         ahora, ahora + PENDIENTE_S, alcance))
    cabina.db.commit()
    return {"codigo_corto": corto, "poll": poll, "agente": agente,
            "cliente": cliente.get("nombre"), "redirect_uri": form["redirect_uri"],
            "expira_en_s": PENDIENTE_S}


def pagina_pendiente(pendiente: dict) -> str:
    corto = html.escape(pendiente["codigo_corto"])
    poll = html.escape(pendiente["poll"])
    return f"""<!doctype html><html lang=es><meta charset=utf-8>
<title>Cabina — esperando aprobación</title>
<style>body{{font-family:system-ui;margin:3rem auto;max-width:28rem;padding:0 1rem;text-align:center}}
.codigo{{font-size:2.4rem;letter-spacing:.25rem;font-weight:700;margin:1.5rem 0}}</style>
<h1>Esperando tu aprobación</h1>
<p>Dile a Muse en vuestro chat:</p>
<p><strong>«Aprueba la cabina {corto}»</strong></p>
<div class=codigo>{corto}</div>
<p>Agente: <strong>{html.escape(pendiente['agente'])}</strong> ·
Cliente: {html.escape(str(pendiente.get('cliente') or ''))}</p>
<p id=estado>Esta página seguirá sola en cuanto Muse lo apruebe. No la cierres.
Si Instinct escucha en tu PC, esta página tiene que estar abierta en ese mismo PC.</p>
<p><a id=seguir href="#" style="display:none;font-size:1.2rem">Completar conexión</a></p>
<script>
async function mirar() {{
  try {{
    const r = await fetch('/authorize/estado?poll={poll}');
    const d = await r.json();
    if (d.estado === 'aprobada' && d.destino) {{ const a=document.getElementById('seguir'); a.href=d.destino; a.style.display='inline'; document.getElementById('estado').textContent='Aprobado. Completando conexión…'; location.href = d.destino; return; }}
    if (d.estado !== 'pendiente') {{
      document.getElementById('estado').textContent =
        'Petición ' + d.estado + '. Vuelve a intentarlo desde la IA.';
      return;
    }}
  }} catch (e) {{}}
  setTimeout(mirar, 2000);
}}
mirar();
</script></html>"""


def estado_pendiente(cabina: Cabina, poll: str) -> dict:
    fila = cabina.db.execute(
        "SELECT * FROM oauth_pendientes WHERE poll_hash=?", (_hash(poll or ""),)).fetchone()
    if not fila:
        raise ErrorCabina("petición desconocida")
    if fila["expira"] < time.time() and fila["estado"] == "pendiente":
        return {"estado": "caducada"}
    out = {"estado": fila["estado"], "agente": fila["agente"]}
    if fila["estado"] == "aprobada":
        out["destino"] = fila["destino"]
    return out


def listar_pendientes(cabina: Cabina) -> list[dict]:
    filas = cabina.db.execute(
        """SELECT p.codigo_corto, p.agente, p.redirect_uri, p.estado, p.expira,
                  c.nombre AS cliente
           FROM oauth_pendientes p JOIN oauth_clientes c USING(client_id)
           WHERE p.estado='pendiente' AND p.expira>? ORDER BY p.creado_en""",
        (time.time(),)).fetchall()
    return [dict(f) for f in filas]


def _pendiente_por_codigo(cabina: Cabina, corto: str):
    fila = cabina.db.execute(
        "SELECT * FROM oauth_pendientes WHERE codigo_corto=?",
        ((corto or "").strip().upper(),)).fetchone()
    if not fila:
        raise ErrorCabina("código de aprobación desconocido")
    if fila["expira"] < time.time() and fila["estado"] == "pendiente":
        raise ErrorCabina("petición caducada; que la IA lo intente otra vez")
    return fila


def aprobar_pendiente(cabina: Cabina, corto: str, *,
                      confirmado_por_nicolas: bool = False) -> dict:
    """Solo tras el sí explícito de Nicolás a ESTE código en su chat."""
    if not confirmado_por_nicolas:
        raise ErrorCabina("falta confirmación explícita de Nicolás para este código")
    fila = _pendiente_por_codigo(cabina, corto)
    if fila["estado"] != "pendiente":
        raise ErrorCabina(f"petición {fila['estado']}, no se puede aprobar ni reaprobar")
    codigo = secrets.token_urlsafe(32)
    # Aunque la petición naciera antes de este arreglo con alcance "mesa",
    # la aprobación confirmada por Nicolás es continua: refresh 90d solo mesa.
    alcance = "mesa offline_access"
    cabina.db.execute(
        "INSERT INTO oauth_codigos(codigo_hash,client_id,agente,redirect_uri,code_challenge,expira,alcance) VALUES(?,?,?,?,?,?,?)",
        (_hash(codigo), fila["client_id"], fila["agente"], fila["redirect_uri"],
         fila["code_challenge"], time.time() + CODIGO_S, alcance))
    q = {"code": codigo}
    if fila["state"]:
        q["state"] = fila["state"]
    sep = "&" if "?" in fila["redirect_uri"] else "?"
    destino = fila["redirect_uri"] + sep + urlencode(q)
    cabina.db.execute(
        "UPDATE oauth_pendientes SET estado='aprobada', destino=? WHERE codigo_corto=? AND estado='pendiente'",
        (destino, fila["codigo_corto"]))
    cabina.db.execute(
        "INSERT INTO oauth_auditoria(evento,codigo_corto,agente,client_id,detalle,creado_en) VALUES(?,?,?,?,?,?)",
        ("aprobada_confirmada_nicolas", fila["codigo_corto"], fila["agente"],
         fila["client_id"], f"alcance={alcance}; acceso=3600s; refresco=90d revocable", time.time()))
    cabina.db.commit()
    cliente = _cliente(cabina, fila["client_id"])
    return {"codigo_corto": fila["codigo_corto"], "agente": fila["agente"],
            "cliente": cliente.get("nombre"), "redirect_uri": fila["redirect_uri"],
            "estado": "aprobada", "alcance": alcance, "acceso_s": ACCESO_S,
            "refresco_s": REFRESCO_S,
            "continuo_revocable": True,
            "permiso_permanente": False}


def rechazar_pendiente(cabina: Cabina, corto: str) -> dict:
    fila = _pendiente_por_codigo(cabina, corto)
    if fila["estado"] == "pendiente":
        cabina.db.execute(
            "UPDATE oauth_pendientes SET estado='rechazada' WHERE codigo_corto=?",
            (fila["codigo_corto"],))
        cabina.db.commit()
    return {"codigo_corto": fila["codigo_corto"], "estado": "rechazada"}


def _emitir(cabina: Cabina, agente: str, client_id: str | None,
            con_refresco: bool = False) -> dict:
    acceso = secrets.token_urlsafe(32)
    ahora = time.time()
    cabina.db.execute(
        "INSERT INTO oauth_tokens VALUES(?,?,?,?,?)",
        (_hash(acceso), agente, "access", client_id, ahora + ACCESO_S))
    out = {"access_token": acceso, "token_type": "Bearer", "expires_in": ACCESO_S,
           "scope": "mesa offline_access" if con_refresco else "mesa"}
    if con_refresco:
        refresco = secrets.token_urlsafe(32)
        cabina.db.execute(
            "INSERT INTO oauth_tokens VALUES(?,?,?,?,?)",
            (_hash(refresco), agente, "refresh", client_id, ahora + REFRESCO_S))
        out["refresh_token"] = refresco
    cabina.db.execute(
        "INSERT INTO oauth_auditoria(evento,agente,client_id,detalle,creado_en) VALUES(?,?,?,?,?)",
        ("token_emitido", agente, client_id,
         f"alcance=mesa; acceso=3600s; refresco={'90d revocable' if con_refresco else 'no'}", ahora))
    cabina.db.commit()
    return out


def revocar_oauth(cabina: Cabina, agente: str | None = None) -> dict:
    """Invalida tokens y códigos OAuth (de un agente o todos)."""
    if agente:
        t = cabina.db.execute("DELETE FROM oauth_tokens WHERE agente=?", (agente,)).rowcount
        c = cabina.db.execute("DELETE FROM oauth_codigos WHERE agente=?", (agente,)).rowcount
        cabina.db.execute("UPDATE oauth_pendientes SET estado='revocada', destino=NULL WHERE agente=? AND estado IN ('pendiente','aprobada')", (agente,))
    else:
        t = cabina.db.execute("DELETE FROM oauth_tokens").rowcount
        c = cabina.db.execute("DELETE FROM oauth_codigos").rowcount
        cabina.db.execute("UPDATE oauth_pendientes SET estado='revocada', destino=NULL WHERE estado IN ('pendiente','aprobada')")
    cabina.db.execute(
        "INSERT INTO oauth_auditoria(evento,agente,detalle,creado_en) VALUES(?,?,?,?)",
        ("revocado", agente, f"tokens={t}; codigos={c}", time.time()))
    cabina.db.commit()
    return {"tokens_revocados": t, "codigos_revocados": c, "agente": agente}


def canjear(cabina: Cabina, form: dict) -> dict:
    tipo = form.get("grant_type")
    if tipo == "authorization_code":
        fila = cabina.db.execute(
            "SELECT * FROM oauth_codigos WHERE codigo_hash=?",
            (_hash(form.get("code", "")),)).fetchone()
        if not fila or fila["expira"] < time.time():
            raise ErrorCabina("código caducado o inválido")
        if form.get("client_id") and form["client_id"] != fila["client_id"]:
            raise ErrorCabina("client_id no coincide con el código")
        if form.get("redirect_uri") and form["redirect_uri"] != fila["redirect_uri"]:
            raise ErrorCabina("redirect_uri no coincide con el código")
        reto = base64.urlsafe_b64encode(
            hashlib.sha256(form.get("code_verifier", "").encode()).digest()
        ).rstrip(b"=").decode()
        if not secrets.compare_digest(reto, fila["code_challenge"]):
            raise ErrorCabina("code_verifier no cuadra (PKCE)")
        cabina.db.execute("DELETE FROM oauth_codigos WHERE codigo_hash=?",
                          (fila["codigo_hash"],))
        cabina.db.commit()
        return _emitir(cabina, fila["agente"], fila["client_id"], con_refresco=True)
    if tipo == "refresh_token":
        fila = cabina.db.execute(
            "SELECT * FROM oauth_tokens WHERE token_hash=? AND tipo='refresh' AND expira>?",
            (_hash(form.get("refresh_token", "")), time.time())).fetchone()
        if not fila:
            raise ErrorCabina("refresh token no válido, caducado o revocado")
        if form.get("client_id") and form["client_id"] != fila["client_id"]:
            raise ErrorCabina("client_id no coincide con el refresh token")
        # rotación: el refresh usado muere; revocación total con revocar-oauth
        cabina.db.execute("DELETE FROM oauth_tokens WHERE token_hash=?", (fila["token_hash"],))
        cabina.db.commit()
        return _emitir(cabina, fila["agente"], fila["client_id"], con_refresco=True)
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
               "scopes_supported": ["mesa"],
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
