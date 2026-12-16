import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from cabina.core import Cabina, ErrorCabina  # noqa: E402
from cabina.mcp_server import herramientas_mcp, manejar_rpc, tablero_html  # noqa: E402


def cabina(tmp_path=None):
    return Cabina(":memory:")


def test_lock_exclusivo():
    c = cabina()
    t = c.publicar_tarea("nicolas", "X", "obj", "hecho")
    c.reclamar("muse", t["id"])
    try:
        c.reclamar("instinct", t["id"])
        assert False, "segundo reclamo debió fallar"
    except ErrorCabina:
        pass


def test_entrega_exige_evidencia_y_dueno():
    c = cabina()
    t = c.publicar_tarea("nicolas", "X", "obj", "hecho")
    c.reclamar("opencode", t["id"])
    for agente, evidencia in (("opencode", []), ("dots", ["https://x"])):
        try:
            c.entregar(agente, t["id"], "listo", evidencia)
            assert False
        except ErrorCabina:
            pass


def test_veredicto_cruzado_cierra():
    c = cabina()
    t = c.publicar_tarea("nicolas", "X", "obj", "hecho")
    c.reclamar("dots", t["id"])
    c.entregar("dots", t["id"], "hecho", ["evidencia"])
    try:
        c.veredicto("dots", t["id"], 10, "yo")
        assert False
    except ErrorCabina:
        pass
    assert c.veredicto("instinct", t["id"], 8, "bien")["estado"] == "cerrada"


def test_veredicto_con_bloqueantes_reabre_y_escala():
    c = cabina()
    t = c.publicar_tarea("nicolas", "X", "obj", "hecho", presupuesto_rondas=1)
    c.reclamar("muse", t["id"])
    c.entregar("muse", t["id"], "v1", ["ev"])
    t = c.veredicto("dots", t["id"], 5, "flojo", ["falta fuente"])
    assert t["estado"] == "escalada"  # presupuesto agotado


def test_tokens_y_decisiones():
    c = cabina()
    token = c.registrar_agente("muse")
    assert c.autenticar(token) == "muse"
    try:
        c.autenticar("cab_falso")
        assert False
    except ErrorCabina:
        pass
    assert c.decidir("muse", "propuesta")["confirmada"] is False
    assert c.decidir("nicolas", "orden")["confirmada"] is True


def test_mcp_rpc():
    c = cabina()
    init = manejar_rpc(c, "muse", {"jsonrpc": "2.0", "id": 1, "method": "initialize",
                                   "params": {"protocolVersion": "2025-03-26"}})
    assert init["result"]["serverInfo"]["name"] == "cabina-cuatro-ias"
    nombres = {h["name"] for h in herramientas_mcp()}
    assert {"mesa_estado", "mesa_reclamar", "mesa_veredicto"} <= nombres
    r = manejar_rpc(c, "muse", {"jsonrpc": "2.0", "id": 2, "method": "tools/call",
                                "params": {"name": "mesa_estado", "arguments": {}}})
    assert r["result"]["isError"] is False




def test_oauth_pkce_instinct():
    import base64, hashlib
    from cabina import oauth
    assert oauth.oauth_activo() is True  # sin clave compartida
    c = cabina(); oauth.crear_tablas(c)
    cli = oauth.registrar_cliente(c, {"client_name": "Instinct",
                                       "redirect_uris": ["https://app.instinct.com/callback"]})
    verifier = "verificador-de-prueba-0123456789-abcdefghij"
    reto = base64.urlsafe_b64encode(hashlib.sha256(verifier.encode()).digest()).rstrip(b"=").decode()
    form = {"response_type": "code", "client_id": cli["client_id"],
            "redirect_uri": "https://app.instinct.com/callback",
            "code_challenge": reto, "code_challenge_method": "S256",
            "state": "xyz", "agente": "instinct", "scope": "mesa offline_access"}
    pendiente = oauth.solicitar_autorizacion(c, form)
    assert len(pendiente["codigo_corto"]) == 8
    assert oauth.estado_pendiente(c, pendiente["poll"])["estado"] == "pendiente"
    assert oauth.listar_pendientes(c)[0]["codigo_corto"] == pendiente["codigo_corto"]
    # sin aprobación de Nicolás (vía Muse/SSH) no hay código OAuth
    assert "destino" not in oauth.estado_pendiente(c, pendiente["poll"])
    try:
        oauth.aprobar_pendiente(c, pendiente["codigo_corto"]); assert False
    except ErrorCabina:
        pass
    aprobado = oauth.aprobar_pendiente(c, pendiente["codigo_corto"].lower(), confirmado_por_nicolas=True)
    assert aprobado["estado"] == "aprobada" and aprobado["agente"] == "instinct"
    destino = oauth.estado_pendiente(c, pendiente["poll"])["destino"]
    assert destino.startswith("https://app.instinct.com/callback?code=")
    codigo = destino.split("code=")[1].split("&")[0]
    tokens = oauth.canjear(c, {"grant_type": "authorization_code", "code": codigo,
                               "client_id": cli["client_id"],
                               "redirect_uri": form["redirect_uri"],
                               "code_verifier": verifier})
    assert oauth.autenticar_oauth(c, tokens["access_token"]) == "instinct"
    assert tokens["refresh_token"] and tokens["scope"] == "mesa offline_access"
    renovados = oauth.canjear(c, {"grant_type": "refresh_token",
                                  "refresh_token": tokens["refresh_token"],
                                  "client_id": cli["client_id"]})
    assert oauth.autenticar_oauth(c, renovados["access_token"]) == "instinct"
    assert renovados["refresh_token"] != tokens["refresh_token"]  # rotación
    try:  # el refresh usado ya no vale
        oauth.canjear(c, {"grant_type": "refresh_token", "refresh_token": tokens["refresh_token"]}); assert False
    except ErrorCabina:
        pass
    recurso, servidor = oauth.metadatos("https://cabina.example")
    assert servidor["grant_types_supported"] == ["authorization_code", "refresh_token"]
    assert servidor["scopes_supported"] == ["mesa", "offline_access"]
    assert recurso["scopes_supported"] == ["mesa"]
    try:
        oauth.aprobar_pendiente(c, pendiente["codigo_corto"], confirmado_por_nicolas=True); assert False
    except ErrorCabina:
        pass
    assert oauth.revocar_oauth(c, "instinct")["tokens_revocados"] == 3  # 2 access + 1 refresh
    try:
        oauth.canjear(c, {"grant_type": "refresh_token", "refresh_token": renovados["refresh_token"]}); assert False
    except ErrorCabina:
        pass
    try:
        oauth.autenticar_oauth(c, tokens["access_token"]); assert False
    except ErrorCabina:
        pass
    # rechazo y solicitudes inválidas
    p2 = oauth.solicitar_autorizacion(c, form)
    oauth.rechazar_pendiente(c, p2["codigo_corto"])
    assert oauth.estado_pendiente(c, p2["poll"])["estado"] == "rechazada"
    for malo in ({**form, "agente": "nicolas"},
                 {**form, "redirect_uri": "https://evil.example/cb"},
                 {**form, "code_challenge_method": "plain"},
                 {**form, "scope": "mesa admin"}):
        try:
            oauth.solicitar_autorizacion(c, malo); assert False
        except ErrorCabina:
            pass
    try:
        oauth.aprobar_pendiente(c, "NOEXISTE", confirmado_por_nicolas=True); assert False
    except ErrorCabina:
        pass


def test_tablero_muestra_conversacion():
    c = cabina()
    t = c.publicar_tarea("muse", "Primera tarea", "obj", "hecho")
    c.reclamar("instinct", t["id"])
    c.preguntar("instinct", t["id"], "muse", "Hola, Muse. Ya estoy en la mesa.")
    c.responder("muse", t["id"], "Hola, Instinct. Repartamos el trabajo.")
    estado = c.estado()
    assert [m["autor"] for m in estado["mensajes"]] == ["instinct", "muse"]
    pagina = tablero_html(estado)
    assert "Conversación en la mesa" in pagina
    assert "Hola, Muse. Ya estoy en la mesa." in pagina
    assert "Hola, Instinct. Repartamos el trabajo." in pagina
    assert "tablero/datos.json" in pagina and "Ver conversación de esta tarea" in pagina
    assert estado["tareas"][0]["objetivo"] == "obj"
    assert "setInterval(sondear,2000)" in pagina  # autorrefresh sin recargar and "Conversación en la mesa" in pagina
    assert 'filtroEstado="activas"' in pagina  # cerradas fuera de la lista principal
    kanvas = c.export_kanvas()
    assert kanvas["formato"] == "cabina-kanvas-v1"
    assert kanvas["tareas"][0]["estado"] == "doing"  # reclamada -> doing
    assert kanvas["tareas"][0]["notas"][0]["autor"] == "instinct"
    assert [n["autor"] for n in kanvas["tareas"][0]["notas"]] == ["instinct", "muse"]


def test_frontend_kanvas():
    # Kanvas original tal cual: su HTML sin tocar, solo conexión api/board.
    from cabina.mcp_server import KANVAS_HTML
    assert 'fetch("api/board"' in KANVAS_HTML
    assert "POLL_MS = 1000" in KANVAS_HTML  # autorrefresh propio de Kanvas
    assert "Open kanvas.json" in KANVAS_HTML
    c = cabina()
    t = c.publicar_tarea("nicolas", "T", "O", "C", "instinct")
    c.reclamar("instinct", t["id"])
    c.preguntar("instinct", t["id"], "muse", "hola")
    b = c.tablero_kanvas()
    assert b["kanvas"] == 1 and b["tasks"][0]["state"] == "doing"
    assert b["tasks"][0]["id"] == "CB-01" and t["id"] in b["tasks"][0]["desc"]
    assert b["tasks"][0]["notes"][0]["by"] == "instinct"
    b["tasks"][0]["notes"].append({"at": "2026-12-16T13:00:00Z",
                                   "by": "human", "text": "nota de Nicolás"})
    b2 = c.aplicar_tablero_kanvas(b)
    assert b2["tasks"][0]["notes"][-1]["by"] == "nicolas"

if __name__ == "__main__":
    for nombre, fn in sorted(globals().items()):
        if nombre.startswith("test_"):
            fn()
            print(f"ok {nombre}")
    print("tests verdes")
