import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from cabina.core import Cabina, ErrorCabina  # noqa: E402
from cabina.mcp_server import herramientas_mcp, manejar_rpc  # noqa: E402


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
            "state": "xyz", "agente": "instinct"}
    pendiente = oauth.solicitar_autorizacion(c, form)
    assert len(pendiente["codigo_corto"]) == 8
    assert oauth.estado_pendiente(c, pendiente["poll"])["estado"] == "pendiente"
    assert oauth.listar_pendientes(c)[0]["codigo_corto"] == pendiente["codigo_corto"]
    # sin aprobación de Nicolás (vía Muse/SSH) no hay código OAuth
    assert "destino" not in oauth.estado_pendiente(c, pendiente["poll"])
    aprobado = oauth.aprobar_pendiente(c, pendiente["codigo_corto"].lower())
    assert aprobado["estado"] == "aprobada" and aprobado["agente"] == "instinct"
    destino = oauth.estado_pendiente(c, pendiente["poll"])["destino"]
    assert destino.startswith("https://app.instinct.com/callback?code=")
    codigo = destino.split("code=")[1].split("&")[0]
    tokens = oauth.canjear(c, {"grant_type": "authorization_code", "code": codigo,
                               "client_id": cli["client_id"],
                               "redirect_uri": form["redirect_uri"],
                               "code_verifier": verifier})
    assert oauth.autenticar_oauth(c, tokens["access_token"]) == "instinct"
    nuevos = oauth.canjear(c, {"grant_type": "refresh_token",
                               "refresh_token": tokens["refresh_token"]})
    assert oauth.autenticar_oauth(c, nuevos["access_token"]) == "instinct"
    # rechazo y solicitudes inválidas
    p2 = oauth.solicitar_autorizacion(c, form)
    oauth.rechazar_pendiente(c, p2["codigo_corto"])
    assert oauth.estado_pendiente(c, p2["poll"])["estado"] == "rechazada"
    for malo in ({**form, "agente": "nicolas"},
                 {**form, "redirect_uri": "https://evil.example/cb"},
                 {**form, "code_challenge_method": "plain"}):
        try:
            oauth.solicitar_autorizacion(c, malo); assert False
        except ErrorCabina:
            pass
    try:
        oauth.aprobar_pendiente(c, "NOEXISTE"); assert False
    except ErrorCabina:
        pass


if __name__ == "__main__":
    for nombre, fn in sorted(globals().items()):
        if nombre.startswith("test_"):
            fn()
            print(f"ok {nombre}")
    print("tests verdes")
