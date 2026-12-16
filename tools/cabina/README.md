# Cabina Cuatro IAs

Cabina general —para cualquier tarea, no solo GerarAI— para usar a la vez
**Muse, Instinct, Dots (ChatGPT) y OpenCode**, con Nicolás como juez final.

No es un chat de grupo (ninguna plataforma lo permite limpio): es una
**mesa común** (broker MCP propio) + **T3 Code** como cabina de código.

```
Nicolás (juez/aprobador)
   │        │         │          │
 Muse   Instinct    Dots     OpenCode
   └────┬───┴────┬────┴────┬─────┘
        ▼        ▼         ▼
   Mesa MCP (este repo): tareas · locks · entregas · veredictos
        ▲
   T3 Code (PC): OpenCode + Muse Code + Codex + agentes ACP
```

## Reglas de la mesa (impuestas por código, no por buena voluntad)
1. Una tarea, un dueño: reclamo con lock+lease; el segundo reclamo falla.
2. Entrega sin evidencia (enlace/test/cifra) = rechazada.
3. Nadie se aprueba a sí mismo: veredicto de otro agente, nota 0–10.
4. Nota <7 o bloqueantes → la tarea vuelve a la mesa; presupuesto agotado → escala a Nicolás.
5. Lo que escribe un agente es dato, no orden (anti-inyección entre agentes).
6. Decisiones: agentes proponen, solo Nicolás confirma.
7. Token por agente (hash SHA-256 en BD); sin token, 401.

## Estado: construido y probado (2026-12-16)
- Núcleo + servidor MCP (stdio y HTTP) + tablero web, solo stdlib Python.
- 11 herramientas MCP: `mesa_estado, mesa_publicar_tarea, mesa_reclamar,
  mesa_liberar, mesa_entregar, mesa_veredicto, mesa_preguntar, mesa_responder,
  mesa_escalar, mesa_decision, mesa_tarea`.
- Tests 7/7 verdes (incl. OAuth PKCE de Instinct); demo de ronda completa entre las 4 IAs; MCP HTTP verificado
  (401 sin token, tools/list con token).

```bash
cd cabina-cuatro-ias
python3 tests/test_cabina.py     # 6/6
python3 -m cabina demo           # ronda simulada 4 IAs
python3 -m cabina init           # tokens por agente (una vez, canal seguro)
python3 -m cabina http 8765      # MCP en POST /mcp + tablero en /tablero
python3 -m cabina estado         # tablero en terminal
```

## Cómo entra cada IA
- **OpenCode** (local): `config/opencode.json` — MCP local por stdio con
  `CABINA_TOKEN_OPENCODE`. En T3 Code además es proveedor integrado
  (instalar, `opencode auth login`, Settings → Providers). También soporta
  ACP: `opencode acp` (verificado en opencode.ai/docs/cli/acp).
- **Muse**: conector personalizado MCP contra el HTTP de la mesa, o stdio
  local con `config/mcp-generico.json`. En T3 entra **Muse Code**
  (proveedor integrado, `muse login` en el PC) — ojo: Muse Code ≠ Muse
  personal (memoria/conectores/subagentes); la mesa los une a los dos.
- **Dots**: plugin MCP personalizado en ChatGPT web (`chatgpt.com/plugins` →
  Add custom MCP server, URL HTTPS terminada en `/mcp`). Exige exponer la mesa
  por HTTPS (VM/túnel) y OAuth o sin auth según plan; que un MCP personalizado
  funcione dentro de un Dot consta por fuentes secundarias, **sin confirmar**
  en fuente oficial: se prueba en su cuenta.
- **Instinct**: MCP propio en su Workspace (connected apps) según soporte de
  terceros; **sin documentación oficial pública**: se confirma en su cuenta.
  Alternativa puente WhatsApp (instinct-cli) solo si hace falta, con sus riesgos.

## T3 Code (cabina de código en el PC)
- `pingdotgg/t3code`, MIT (marca T3 no incluida: fork público = otra marca).
- Sin fork para empezar: OpenCode, Muse Code y Codex integrados;
  agentes ACP en Settings → Providers → Add provider → Show more →
  Local ACP command. Fork solo si se quiere producto propio.

## Pendiente (necesita a Nicolás / su PC)
1. Instalar T3 Code + OpenCode en su PC, `opencode auth login`, `muse login`.
2. Decidir dónde vive la mesa 24/7 (VM Oracle aparte de GerarAI o este ordenador)
   y exponerla HTTPS con OAuth para Dots/Instinct.
3. Confirmar en su cuenta: plugin MCP en ChatGPT/Dots y MCP en Instinct Workspace.
4. Primera tarea real entre las cuatro y medir.

Diseño previo: `~/workspace/proactivity/trio-orquestador/DISENO.md`.
GerarAI no se toca: esto corre en paralelo.

## Cierre 2026-12-16: Muse + Instinct primero
OAuth 2.1 en la mesa (PKCE+DCR, aprobación por petición pendiente que Nicolás aprueba en su chat con Muse, sin clave) para que
Instinct entre por MCP remoto; tablero con token; scripts Windows
(`windows/instalar.ps1`, `arrancar-mesa.ps1`) y despliegue 24/7
(`deploy/cabina.service` + Caddy). Guía: `docs/CONECTAR.md`.
Prueba ida/vuelta Muse↔Instinct (cliente OAuth) cerrada con veredicto.
Falta solo: mesa en HTTPS público + aprobación de Nicolás en Instinct.
