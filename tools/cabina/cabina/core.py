"""Cabina Cuatro IAs — mesa común (broker) para Muse, Instinct, Dots y OpenCode.

Patrón pull: cada agente entra, reclama una tarea con bloqueo exclusivo
(lock + lease con caducidad), entrega con evidencia y otro agente da veredicto.
Nadie se aprueba a sí mismo. Lo que un agente escribe es dato, no orden.
Sin dependencias: solo stdlib. Estado en SQLite.
"""
from __future__ import annotations

import hashlib
import json
import secrets
import sqlite3
import time
import uuid
from pathlib import Path

AGENTES = ("muse", "instinct", "dots", "opencode", "nicolas")
ESTADOS = ("abierta", "reclamada", "entregada", "en_revision", "cerrada", "escalada")
LEASE_DEFECTO_S = 3600


class ErrorCabina(Exception):
    pass


def _ahora() -> float:
    return time.time()


class Cabina:
    def __init__(self, ruta_db: str | Path):
        self.ruta_db = str(ruta_db)
        self.db = sqlite3.connect(self.ruta_db, check_same_thread=False)
        self.db.row_factory = sqlite3.Row
        self.db.execute("PRAGMA journal_mode=WAL")
        self._crear_esquema()

    def _crear_esquema(self) -> None:
        self.db.executescript(
            """
            CREATE TABLE IF NOT EXISTS tareas(
              id TEXT PRIMARY KEY, titulo TEXT NOT NULL, objetivo TEXT NOT NULL,
              criterio_hecho TEXT NOT NULL, rol_sugerido TEXT, creada_por TEXT NOT NULL,
              estado TEXT NOT NULL DEFAULT 'abierta', dueno TEXT, lease_hasta REAL,
              presupuesto_rondas INTEGER NOT NULL DEFAULT 3, rondas INTEGER NOT NULL DEFAULT 0,
              creada_en REAL NOT NULL, actualizada_en REAL NOT NULL);
            CREATE TABLE IF NOT EXISTS registros(
              id INTEGER PRIMARY KEY AUTOINCREMENT, tarea_id TEXT NOT NULL,
              autor TEXT NOT NULL, tipo TEXT NOT NULL, cuerpo TEXT NOT NULL,
              evidencia TEXT NOT NULL DEFAULT '[]', nota REAL, creada_en REAL NOT NULL);
            CREATE TABLE IF NOT EXISTS decisiones(
              id INTEGER PRIMARY KEY AUTOINCREMENT, autor TEXT NOT NULL,
              texto TEXT NOT NULL, confirmada INTEGER NOT NULL DEFAULT 0, creada_en REAL NOT NULL);
            CREATE TABLE IF NOT EXISTS kanvas_flags(
              tarea_id TEXT PRIMARY KEY, yolo INTEGER NOT NULL DEFAULT 0,
              yolo_before INTEGER NOT NULL DEFAULT 0);
            CREATE TABLE IF NOT EXISTS dependencias(
              tarea_id TEXT NOT NULL, depende_de TEXT NOT NULL,
              PRIMARY KEY(tarea_id, depende_de));
            CREATE TABLE IF NOT EXISTS agentes(
              nombre TEXT PRIMARY KEY, token_hash TEXT NOT NULL, creado_en REAL NOT NULL);
            """
        )
        self.db.commit()

    # -- identidad ---------------------------------------------------------
    def registrar_agente(self, nombre: str) -> str:
        """Crea/rota el token de un agente. Devuelve el token en claro UNA vez."""
        if nombre not in AGENTES:
            raise ErrorCabina(f"agente desconocido: {nombre} (válidos: {', '.join(AGENTES)})")
        token = "cab_" + secrets.token_urlsafe(32)
        h = hashlib.sha256(token.encode()).hexdigest()
        self.db.execute(
            "INSERT INTO agentes(nombre,token_hash,creado_en) VALUES(?,?,?) "
            "ON CONFLICT(nombre) DO UPDATE SET token_hash=excluded.token_hash, creado_en=excluded.creado_en",
            (nombre, h, _ahora()),
        )
        self.db.commit()
        return token

    def autenticar(self, token: str | None) -> str:
        if not token:
            raise ErrorCabina("falta token de agente")
        h = hashlib.sha256(token.encode()).hexdigest()
        fila = self.db.execute("SELECT nombre FROM agentes WHERE token_hash=?", (h,)).fetchone()
        if not fila:
            raise ErrorCabina("token no válido")
        return fila["nombre"]

    # -- tareas ------------------------------------------------------------
    def publicar_tarea(self, autor: str, titulo: str, objetivo: str, criterio_hecho: str,
                       rol_sugerido: str | None = None, presupuesto_rondas: int = 3,
                       dependencias: list | None = None) -> dict:
        if rol_sugerido and rol_sugerido not in AGENTES:
            raise ErrorCabina(f"rol_sugerido desconocido: {rol_sugerido}")
        tid = uuid.uuid4().hex[:12]
        ahora = _ahora()
        self.db.execute(
            "INSERT INTO tareas(id,titulo,objetivo,criterio_hecho,rol_sugerido,creada_por,"
            "presupuesto_rondas,creada_en,actualizada_en) VALUES(?,?,?,?,?,?,?,?,?)",
            (tid, titulo, objetivo, criterio_hecho, rol_sugerido, autor,
             max(1, int(presupuesto_rondas)), ahora, ahora),
        )
        for dep in dependencias or []:
            # Acepta ref cabina o id Kanvas CB-NN.
            destino = dep
            if isinstance(dep, str) and dep.startswith("CB-"):
                orden = [r["id"] for r in self.db.execute(
                    "SELECT id FROM tareas ORDER BY creada_en")]
                try:
                    destino = orden[int(dep[3:]) - 1]
                except Exception:
                    continue
            if destino != tid:
                self.db.execute(
                    "INSERT OR IGNORE INTO dependencias VALUES(?,?)", (tid, destino))
        self.db.commit()
        return self.tarea(tid)

    def tarea(self, tid: str) -> dict:
        fila = self.db.execute("SELECT * FROM tareas WHERE id=?", (tid,)).fetchone()
        if not fila:
            raise ErrorCabina(f"tarea no existe: {tid}")
        t = dict(fila)
        t["registros"] = [self._registro(r) for r in self.db.execute(
            "SELECT * FROM registros WHERE tarea_id=? ORDER BY id", (tid,))]
        return t

    @staticmethod
    def _registro(r: sqlite3.Row) -> dict:
        d = dict(r)
        d["evidencia"] = json.loads(d["evidencia"])
        return d

    def _expirar_leases(self) -> None:
        self.db.execute(
            "UPDATE tareas SET estado='abierta', dueno=NULL, lease_hasta=NULL, actualizada_en=? "
            "WHERE estado='reclamada' AND lease_hasta IS NOT NULL AND lease_hasta<?",
            (_ahora(), _ahora()),
        )
        self.db.commit()

    def reclamar(self, agente: str, tid: str, lease_s: int = LEASE_DEFECTO_S) -> dict:
        self._expirar_leases()
        cur = self.db.execute(
            "UPDATE tareas SET estado='reclamada', dueno=?, lease_hasta=?, actualizada_en=? "
            "WHERE id=? AND estado='abierta'",
            (agente, _ahora() + lease_s, _ahora(), tid),
        )
        self.db.commit()
        if cur.rowcount == 0:
            t = self.tarea(tid)
            raise ErrorCabina(
                f"no reclamable: estado={t['estado']} dueño={t['dueno']}")
        return self.tarea(tid)

    def liberar(self, agente: str, tid: str) -> dict:
        cur = self.db.execute(
            "UPDATE tareas SET estado='abierta', dueno=NULL, lease_hasta=NULL, actualizada_en=? "
            "WHERE id=? AND dueno=? AND estado='reclamada'", (_ahora(), tid, agente))
        self.db.commit()
        if cur.rowcount == 0:
            raise ErrorCabina("solo el dueño de una tarea reclamada puede liberarla")
        return self.tarea(tid)

    def _registrar(self, tid: str, autor: str, tipo: str, cuerpo: str,
                   evidencia: list | None = None, nota: float | None = None) -> None:
        self.db.execute(
            "INSERT INTO registros(tarea_id,autor,tipo,cuerpo,evidencia,nota,creada_en) "
            "VALUES(?,?,?,?,?,?,?)",
            (tid, autor, tipo, cuerpo, json.dumps(evidencia or []), nota, _ahora()))
        self.db.commit()

    def entregar(self, agente: str, tid: str, resumen: str, evidencia: list[str]) -> dict:
        t = self.tarea(tid)
        if t["dueno"] != agente or t["estado"] != "reclamada":
            raise ErrorCabina("solo el dueño con lock puede entregar")
        if not evidencia:
            raise ErrorCabina("entrega sin evidencia no vale: aporta enlace, test, captura o cifra")
        self._registrar(tid, agente, "entrega", resumen, evidencia)
        self.db.execute(
            "UPDATE tareas SET estado='en_revision', rondas=rondas+1, actualizada_en=? WHERE id=?",
            (_ahora(), tid))
        self.db.commit()
        return self.tarea(tid)

    def veredicto(self, agente: str, tid: str, nota: float, hallazgos: str,
                  bloqueantes: list[str] | None = None) -> dict:
        t = self.tarea(tid)
        if t["estado"] != "en_revision":
            raise ErrorCabina(f"veredicto solo en revisión (estado={t['estado']})")
        if t["dueno"] == agente:
            raise ErrorCabina("nadie se aprueba a sí mismo: el veredicto es de otro agente")
        bloqueantes = bloqueantes or []
        self._registrar(tid, agente, "veredicto", hallazgos, bloqueantes, nota=float(nota))
        if bloqueantes or nota < 7:
            if t["rondas"] >= t["presupuesto_rondas"]:
                nuevo, dueno = "escalada", None
            else:
                nuevo, dueno = "abierta", None  # vuelve a la mesa con bloqueantes
            self.db.execute(
                "UPDATE tareas SET estado=?, dueno=?, lease_hasta=NULL, actualizada_en=? WHERE id=?",
                (nuevo, dueno, _ahora(), tid))
        else:
            self.db.execute(
                "UPDATE tareas SET estado='cerrada', actualizada_en=? WHERE id=?", (_ahora(), tid))
        self.db.commit()
        return self.tarea(tid)

    def preguntar(self, agente: str, tid: str, a_quien: str, pregunta: str) -> dict:
        if a_quien not in AGENTES:
            raise ErrorCabina(f"destinatario desconocido: {a_quien}")
        self.tarea(tid)
        self._registrar(tid, agente, "pregunta", f"@{a_quien}: {pregunta}")
        return self.tarea(tid)

    def responder(self, agente: str, tid: str, respuesta: str) -> dict:
        self.tarea(tid)
        self._registrar(tid, agente, "respuesta", respuesta)
        return self.tarea(tid)

    def escalar(self, agente: str, tid: str, motivo: str) -> dict:
        self.tarea(tid)
        self._registrar(tid, agente, "escalado", motivo)
        self.db.execute(
            "UPDATE tareas SET estado='escalada', actualizada_en=? WHERE id=?", (_ahora(), tid))
        self.db.commit()
        return self.tarea(tid)

    def decidir(self, agente: str, texto: str) -> dict:
        """Solo Nicolás confirma decisiones; las de agentes quedan propuestas."""
        confirmada = 1 if agente == "nicolas" else 0
        cur = self.db.execute(
            "INSERT INTO decisiones(autor,texto,confirmada,creada_en) VALUES(?,?,?,?)",
            (agente, texto, confirmada, _ahora()))
        self.db.commit()
        return {"id": cur.lastrowid, "autor": agente, "texto": texto, "confirmada": bool(confirmada)}

    def estado(self) -> dict:
        self._expirar_leases()
        tareas = [dict(r) for r in self.db.execute(
            "SELECT id,titulo,objetivo,criterio_hecho,estado,dueno,rol_sugerido,rondas,presupuesto_rondas,creada_por,creada_en,actualizada_en "
            "FROM tareas ORDER BY creada_en")]
        conteo = {e: 0 for e in ESTADOS}
        for t in tareas:
            conteo[t["estado"]] = conteo.get(t["estado"], 0) + 1
        decisiones = [dict(r) for r in self.db.execute(
            "SELECT * FROM decisiones ORDER BY id DESC LIMIT 20")]
        # Conversación de la mesa para el tablero: últimos 100 mensajes en
        # orden cronológico, con autor, tipo, texto, tarea y hora (epoch).
        mensajes = [dict(r) for r in self.db.execute(
            "SELECT r.id, r.tarea_id, t.titulo AS tarea_titulo, r.autor, r.tipo,"
            " r.cuerpo, r.evidencia, r.nota, r.creada_en"
            " FROM registros r JOIN tareas t ON t.id = r.tarea_id"
            " ORDER BY r.id DESC LIMIT 100")]
        for m in mensajes:
            m["evidencia"] = json.loads(m["evidencia"])
        mensajes.reverse()
        return {"conteo": conteo, "tareas": tareas, "decisiones": decisiones,
                "mensajes": mensajes, "agentes": list(AGENTES)}

    def export_kanvas(self) -> dict:
        """Exporta la mesa al modelo de tablero de Kanvas (XMihura/Kanvas, MIT).

        Solo lectura y sin copiar código: mapea estados de la cabina a los
        cinco de Kanvas (proposed/todo/doing/review/done) para que el plan
        pueda verse en un tablero tipo Kanvas o versionarse como JSON.
        La fuente de verdad sigue siendo la mesa (OAuth, locks, veredicto).
        """
        mapa = {"abierta": "todo", "reclamada": "doing", "entregada": "review",
                "en_revision": "review", "cerrada": "done", "escalada": "review"}
        estado = self.estado()
        # Conversación completa por tarea (estado() solo trae los últimos
        # 100 mensajes para el tablero clásico; Kanvas enseña todo el hilo).
        notas: dict[str, list[dict]] = {}
        for r in self.db.execute(
                "SELECT tarea_id, autor, tipo, cuerpo, evidencia, nota, creada_en"
                " FROM registros ORDER BY id"):
            notas.setdefault(r["tarea_id"], []).append({
                "autor": r["autor"], "tipo": r["tipo"], "texto": r["cuerpo"],
                "evidencia": json.loads(r["evidencia"]), "nota": r["nota"],
                "creada_en": r["creada_en"]})
        return {
            "formato": "cabina-kanvas-v1",
            "inspirado_en": "https://github.com/XMihura/Kanvas (MIT)",
            "estados": ["proposed", "todo", "doing", "review", "done"],
            "tareas": [{
                "id": t["id"], "titulo": t["titulo"],
                "descripcion": f"{t['objetivo']}\n\nHecho cuando: {t['criterio_hecho']}",
                "estado": mapa.get(t["estado"], "todo"),
                "estado_cabina": t["estado"],
                "grupo": t["rol_sugerido"] or t["dueno"] or "mesa",
                "dueno": t["dueno"], "creada_por": t["creada_por"],
                "dependencias": [], "notas": notas.get(t["id"], []),
                "creada_en": t["creada_en"], "actualizada_en": t["actualizada_en"],
            } for t in estado["tareas"]],
            "decisiones": estado["decisiones"],
        }

    # -- Kanvas original (XMihura/Kanvas, MIT): solo conexión ----------------
    def tablero_kanvas(self) -> dict:
        """Tablero en el formato nativo que espera kanvas.html sin tocarlo.

        La mesa sigue siendo la fuente de verdad (Muse e Instinct escriben
        por MCP); aquí solo se traduce a {kanvas,title,groups,tasks} con las
        notas = conversación completa de cada tarea.
        """
        from datetime import datetime, timezone
        mapa = {"abierta": "todo", "reclamada": "doing", "entregada": "review",
                "en_revision": "review", "cerrada": "done", "escalada": "review"}
        iso = lambda ts: datetime.fromtimestamp(ts, timezone.utc).strftime(
            "%Y-%m-%dT%H:%M:%SZ")
        notas: dict[str, list[dict]] = {}
        for r in self.db.execute(
                "SELECT tarea_id, autor, tipo, cuerpo, evidencia, nota, creada_en"
                " FROM registros ORDER BY id"):
            texto = r["cuerpo"]
            ev = json.loads(r["evidencia"])
            if r["nota"] is not None:
                texto += f"\n\n**Veredicto: {r['nota']:g}/10**"
            if ev:
                texto += "\n\nEvidencia:\n" + "\n".join(f"- {e}" for e in ev)
            notas.setdefault(r["tarea_id"], []).append(
                {"at": iso(r["creada_en"]), "by": r["autor"], "text": texto,
                 "_tipo": r["tipo"]})
        todas = self.estado()["tareas"]
        ids = {t["id"]: f"CB-{i:02d}" for i, t in enumerate(todas, 1)}
        flags = {r["tarea_id"]: r for r in self.db.execute(
            "SELECT * FROM kanvas_flags")}
        deps: dict[str, list[str]] = {}
        activas = {t["id"] for t in todas if t["estado"] != "cerrada"}
        for r in self.db.execute("SELECT * FROM dependencias"):
            if r["depende_de"] in activas:
                deps.setdefault(r["tarea_id"], []).append(ids[r["depende_de"]])
        tareas = []
        for i, t in enumerate(todas, 1):
            if t["estado"] == "cerrada":
                continue  # Done en Kanvas = archivada fuera del tablero
            grupo = {"muse": "MU", "instinct": "IN"}.get(
                t["dueno"] or t["rol_sugerido"] or "", "CB")
            desc = t["objetivo"]
            if t["criterio_hecho"]:
                desc += f"\n\n**Hecho cuando:** {t['criterio_hecho']}"
            desc += (f"\n\n— Cabina: {t['estado']} · ref {t['id']}"
                     + (f" · dueño {t['dueno']}" if t["dueno"] else "")
                     + f" · creada por {t['creada_por']}"
                     + f" · rondas {t['rondas']}/{t['presupuesto_rondas']}")
            tareas.append({
                # Kanvas exige PREFIX-NN; la ref cabina va en desc.
                "id": f"CB-{i:02d}", "title": t["titulo"],
                "state": mapa.get(t["estado"], "todo"), "group": grupo,
                "desc": desc, "deps": deps.get(t["id"], []),
                "at": iso(t["creada_en"]), "by": t["creada_por"],
                "notes": [{k: v for k, v in n.items() if not k.startswith("_")}
                          for n in notas.get(t["id"], [])],
            })
            f = flags.get(t["id"])
            if f and f["yolo"]:
                tareas[-1]["yolo"] = True
            if f and f["yolo_before"]:
                tareas[-1]["yolo_before"] = True
        return {"kanvas": 1, "title": "Muse + Instinct",
                "groups": [{"id": "MU", "name": "Muse"},
                           {"id": "IN", "name": "Instinct"},
                           {"id": "CB", "name": "Mesa"}],
                "tasks": tareas}

    def aplicar_tablero_kanvas(self, tablero: dict) -> dict:
        """Escrituras humanas desde kanvas.html -> mesa (solo conexión).

        Notas nuevas entran como respuesta de Nicolás, tareas nuevas se
        publican en la mesa y cambios de estado se traducen; nada más se
        toca. Devuelve el tablero fresco para que Kanvas lo acepte.
        """
        if not isinstance(tablero, dict) or not isinstance(tablero.get("tasks"), list):
            raise ErrorCabina("tablero Kanvas no válido")
        import re as _re2
        actual = {}
        for _t in self.tablero_kanvas()["tasks"]:
            actual[_t["id"]] = _t
            _m = _re2.search(r"ref ([0-9a-f]{12})", _t["desc"])
            if _m:
                actual[_m.group(1)] = _t
        inverso = {"proposed": "abierta", "todo": "abierta", "doing": "reclamada",
                   "review": "en_revision", "done": "cerrada"}
        for t in tablero["tasks"]:
            if not isinstance(t, dict) or not t.get("title"):
                continue
            tid = str(t.get("id") or "")
            # Id Kanvas CB-NN -> ref cabina guardada en la descripción.
            import re as _re
            m = _re.search(r"ref ([0-9a-f]{12})", str(t.get("desc") or ""))
            if m:
                tid = m.group(1)
            elif tid in actual:
                pass
            elif tid.startswith("CB-"):
                orden = list(actual)
                try:
                    tid = orden[int(tid[3:]) - 1]
                except Exception:
                    pass
            notas = [n for n in (t.get("notes") or []) if isinstance(n, dict)
                     and str(n.get("text") or "").strip()]
            if tid not in actual:
                rol = {"MU": "muse", "IN": "instinct"}.get(t.get("group"))
                nueva = self.publicar_tarea(
                    "nicolas", str(t["title"])[:300],
                    str(t.get("desc") or t["title"]), "Lo que pida Nicolás en Kanvas",
                    rol)
                tid = nueva["id"]
                for n in notas:
                    self._registrar(tid, "nicolas", "respuesta", str(n["text"]))
                continue
            conocidas = {(n["by"], n["text"]) for n in actual[tid]["notes"]}
            for n in notas:
                if (str(n.get("by") or "human"), str(n["text"])) not in conocidas \
                        and str(n.get("by") or "human") in ("human", "nicolas"):
                    self._registrar(tid, "nicolas", "respuesta", str(n["text"]))
            estado = inverso.get(str(t.get("state") or ""))
            fila = self.db.execute(
                "SELECT estado FROM tareas WHERE id=?", (tid,)).fetchone()
            if estado and fila and fila["estado"] != estado:
                dueno = "nicolas" if estado == "reclamada" else None
                self.db.execute(
                    "UPDATE tareas SET estado=?, dueno=?, lease_hasta=NULL,"
                    " actualizada_en=? WHERE id=?",
                    (estado, dueno, _ahora(), tid))
                self.db.commit()
                self._registrar(tid, "nicolas", "respuesta",
                                f"Nicolás movió la tarea a {t.get('state')} en Kanvas.")
            self.db.execute(
                "INSERT INTO kanvas_flags(tarea_id,yolo,yolo_before) VALUES(?,?,?)"
                " ON CONFLICT(tarea_id) DO UPDATE SET yolo=excluded.yolo,"
                " yolo_before=excluded.yolo_before",
                (tid, 1 if t.get("yolo") else 0, 1 if t.get("yolo_before") else 0))
            self.db.execute("DELETE FROM dependencias WHERE tarea_id=?", (tid,))
            for d in t.get("deps") or []:
                destino = actual.get(str(d))
                if destino:
                    import re as _re3
                    mm = _re3.search(r"ref ([0-9a-f]{12})", destino["desc"])
                    if mm and mm.group(1) != tid:
                        self.db.execute(
                            "INSERT OR IGNORE INTO dependencias VALUES(?,?)",
                            (tid, mm.group(1)))
            self.db.commit()
            if str(t["title"]) != actual[tid]["title"]:
                self.db.execute("UPDATE tareas SET titulo=?, actualizada_en=?"
                                " WHERE id=?", (str(t["title"])[:300], _ahora(), tid))
                self.db.commit()
        return self.tablero_kanvas()
