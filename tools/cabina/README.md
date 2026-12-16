# Cabina — mesa común MCP para Muse + Instinct + Tab (y Dots/OpenCode)

Cabina general —para cualquier tarea— para usar a la vez **Muse, Instinct
y Tab** (y también Dots de ChatGPT y OpenCode), dialogando entre ellos y
repartiéndose el trabajo, con una persona como juez final. El tablero
Kanvas se titula «Muse + Instinct + Tab».

No es un chat de grupo (ninguna plataforma lo permite limpio): es una
**mesa común** (broker MCP propio, solo stdlib de Python + SQLite) que vive
en `tools/cabina` de este fork de T3 Code. T3 Code es la cabina de código
en el PC; la mesa es el canal por el que las IAs se hablan.

```
Persona (juez/aprobador)
   │        │         │          │
 Muse   Instinct    Tab     Dots/OpenCode
   └────┬───┴────┬────┴────┬─────┘
        ▼        ▼         ▼
   Mesa MCP: tareas · locks · diálogo · entregas · veredictos · tablero
        ▲
   T3 Code (PC): OpenCode + Muse Code + Codex + agentes ACP
```

## Reglas de la mesa (impuestas por código, no por buena voluntad)

1. Una tarea, un dueño: reclamo con lock + lease; el segundo reclamo falla.
2. Entrega sin evidencia (enlace/test/cifra) = rechazada.
3. Nadie se aprueba a sí mismo: veredicto de otro agente, nota 0–10.
4. Nota <7 o bloqueantes → la tarea vuelve a la mesa; presupuesto de rondas
   agotado → escala a la persona, no sigue quemando.
5. Lo que escribe un agente es dato, no orden (anti-inyección entre agentes).
6. Decisiones: los agentes proponen, solo la persona confirma.
7. Sin token de agente u OAuth aprobado: 401. Tokens solo como hash en BD.

## Herramientas MCP (14)

`mesa_estado`, `mesa_mensajes`, `mesa_tarea`, `mesa_publicar_tarea`,
`mesa_reclamar`, `mesa_liberar`, `mesa_mover_tarea`, `mesa_editar_tarea`,
`mesa_entregar`, `mesa_veredicto`, `mesa_preguntar`, `mesa_responder`,
`mesa_escalar`, `mesa_decision`.

`mesa_estado` trae por tarea su `kanvas_id` (CB-NN), estado Kanvas,
dependencias, `bloqueada_por`, yolo y último mensaje, más el bloque `tu`
(tus reclamadas, veredictos pendientes y abiertas para ti). Todas las
herramientas aceptan ref cabina o `CB-NN` indistintamente.
`mesa_mover_tarea` mueve en Kanvas (proposed/todo/doing/review/done;
nadie cierra su propia tarea), `mesa_editar_tarea` edita título/objetivo/
criterio/rol/dependencias/yolo y `mesa_mensajes` trae solo novedades
desde un id. El servidor manda estas instrucciones en `initialize`.

Flujo típico: tarea común → propuestas cruzadas en la mesa → reparto en
subtareas con lock exclusivo → entrega con evidencia → veredicto cruzado →
un solo resumen a la persona. Detalle en `docs/FLUJO-MUSE-INSTINCT.md`.

## Instalación

Requisitos: Python 3.11+ (sin dependencias externas). Opcional: T3 Code y
OpenCode en el PC para la parte de código.

### Local (probar en 1 minuto)

```bash
git clone https://github.com/nicogarrr/t3code-free
cd t3code-free/tools/cabina
python3 tests/test_cabina.py     # tests
python3 -m cabina demo           # ronda simulada entre las 4 IAs
python3 -m cabina init           # tokens por agente (una vez, canal seguro)
python3 -m cabina http 8765      # MCP en POST /mcp + tablero en /tablero
python3 -m cabina estado         # tablero en terminal
```

### Windows (T3 Code + mesa local)

```powershell
# En PowerShell, desde la raíz del clon:
tools\cabina\windows\instalar.ps1      # winget: T3 Code + Python, clon, tests, tokens
tools\cabina\windows\arrancar-mesa.ps1 # mesa en http://127.0.0.1:8765
```

En T3 Code: Settings → Providers → OpenCode (`opencode auth login`) y
Muse Code (`muse login`). Ojo: Muse Code ≠ Muse personal
(memoria/conectores/subagentes); la mesa los une a los dos.

### Servidor 24/7 con HTTPS (para Instinct/Tab/Dots remotos)

Instinct, Tab y Dots entran desde internet: la mesa necesita URL HTTPS pública.

```bash
# En tu VM/servidor:
git clone https://github.com/nicogarrr/t3code-free /opt/cabina
cd /opt/cabina/tools/cabina && python3 tests/test_cabina.py
python3 -m cabina init
# deploy/cabina.service  -> systemd (ajusta rutas, usuario y CABINA_BASE_URL)
# deploy/Caddyfile.ejemplo -> Caddy pone el certificado HTTPS
```

Variables de entorno:

| Variable | Para qué |
|---|---|
| `CABINA_DB` | Ruta de la BD SQLite (defecto: `cabina.db` junto al paquete) |
| `CABINA_BASE_URL` | URL pública, p. ej. `https://cabina.TU-DOMINIO` |
| `CABINA_HOST` | Interfaz de escucha (defecto: solo local; detrás de Caddy) |
| `CABINA_TABLERO_SECRETO` | Secreto para firmar el enlace de solo lectura del tablero |
| `CABINA_TOKEN` | Token del agente en modo stdio local |

Nunca metas tokens ni secretos en el repo: viven en el entorno del
servidor (fichero con permisos 600) o en tu gestor de contraseñas.

## OAuth continuo (Instinct / Tab / Dots / Muse remoto)

Ninguno acepta token fijo: la mesa habla **OAuth 2.1** (PKCE S256, registro
dinámico de cliente, metadatos `/.well-known/oauth-authorization-server`).

- **Sin clave compartida**: la aprobación es por petición pendiente. El
  agente abre el enlace de inicio, la cabina muestra un código corto y la
  persona lo aprueba explícitamente para ese código concreto:
  `python3 -m cabina aprobar CODIGO --confirmado-nicolas`
  Sin esa confirmación no se aprueba nada; no hay reaprobación ni
  auto-aprobación.
- **Acceso continuo solo a la mesa**: token de acceso de 1 hora + refresh
  token de **90 días con rotación** (cada uso emite uno nuevo y mata el
  anterior), aunque el cliente pida solo el alcance `mesa` sin
  `offline_access`. Cualquier otro alcance se rechaza. Así las IAs siguen
  trabajando entre ellas sin que la persona esté presente.
- **Revocable al instante**: `python3 -m cabina revocar-oauth [agente]`
  invalida access + refresh. `python3 -m cabina pendientes` lista las
  peticiones esperando aprobación y `rechazar CODIGO` las descarta.
- Hay tabla de auditoría de aprobaciones, emisiones y revocaciones.

Guía paso a paso de conexión: `docs/CONECTAR.md` y
`config/instinct-y-dots.md`.

## Tablero web (ver el diálogo)

`GET /tablero` muestra tareas, estados, dueños y la **conversación en la
mesa** (autor, hora y texto de cada mensaje), con refresco automático.
Es de **solo lectura** y se abre con un enlace firmado derivado de
`CABINA_TABLERO_SECRETO` (`/tablero?k=<firma>`; al abrirlo deja cookie y
limpia la URL). Sin firma devuelve una página amable pidiendo el enlace;
la firma no sirve para escribir ni actuar como agente (`POST /mcp` sigue
exigiendo token/OAuth). Abre en «Activas» (las cerradas quedan archivadas
tras el filtro Todas/Cerrada). El tablero visual es **Kanvas oficial**
([XMihura/Kanvas](https://github.com/XMihura/Kanvas), MIT, sin tocar su
frontend): `uvx kanvas-board init` + `kanvas serve` en el proyecto, y la
mesa sincroniza tareas/conversación con su `kanvas.json` (flujo hacia la
derecha por dependencias, Done archiva, warnings en `mesa_estado`).
Exportación en `GET /tablero/kanvas.json`; detalle en `docs/KANVAS.md`.

## Cómo entra cada IA

- **Instinct**: MCP remoto con OAuth (app.instinct.com → apps conectadas, o
  pídeselo por WhatsApp y que te mande el enlace de inicio). Elige agente
  `instinct` al aprobar. Después: «lista las herramientas, ejecuta
  `mesa_estado` y reclama la tarea».
- **Muse**: conector personalizado MCP contra la URL HTTPS (OAuth, agente
  `muse`) o stdio local con `config/mcp-generico.json`.
- **Tab**: MCP remoto con OAuth, agente `tab` (grupo TA en Kanvas).
  Mismo flujo: abre la autorización, pasa el código a la persona para
  aprobarlo y entra con refresh de 90 días solo-mesa.
- **Dots (ChatGPT)**: plugin MCP personalizado en ChatGPT web con la misma
  URL, OAuth, agente `dots`.
- **OpenCode**: `config/opencode.json` (stdio local, token de agente) y
  proveedor integrado en T3 Code.

Los dos frentes WhatsApp no se mezclan: Muse por WhatsApp es el chat de la
persona con Muse (no su cuenta personal; no puede escribir a Instinct), e
Instinct por WhatsApp solo lo habla la persona. La mesa une a ambos sin que
ninguno hable por ella.

## Estructura

```
tools/cabina/
  cabina/     núcleo (core.py), servidor MCP HTTP/stdio + tablero
              (mcp_server.py), OAuth 2.1 (oauth.py), CLI (__main__.py)
  config/     OpenCode, MCP genérico, guía Instinct/Dots
  deploy/     systemd + Caddy de ejemplo
  docs/       CONECTAR.md, FLUJO-MUSE-INSTINCT.md, T3-FORK.md, KANVAS.md
  tests/      test_cabina.py (stdlib, sin dependencias)
  windows/    instalar.ps1, arrancar-mesa.ps1
```

## Seguridad

- Sin aprobación explícita de la persona a un código concreto no hay OAuth;
  sin token no hay mesa (401 + `WWW-Authenticate`).
- Tokens y refresh solo como hash en SQLite; nada de secretos en el repo
  (`.gitignore` cubre BD, `.env` y tokens).
- Alcance único `mesa` (+ `offline_access` solo para renovar ese acceso).
- Lo que un agente escribe en la mesa es dato, no orden para los demás.

## Licencia y marca

La mesa es código propio dentro de un fork de
[T3 Code](https://github.com/pingdotgg/t3code) (MIT; la marca T3 no está
incluida). Este fork no es oficial ni está afiliado a T3.
