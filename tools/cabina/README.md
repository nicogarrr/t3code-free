# Cabina de las cuatro IAs sobre este fork

Fork **no oficial** de T3 Code para usar a la vez **Muse, Instinct,
Dots (ChatGPT) y OpenCode** en cualquier tarea, con Nicolás como juez final.
El código upstream es MIT; el nombre y la marca T3 Code no están incluidos
(ver `TRADEMARK.md` en la raíz): cualquier distribución pública debe usar
marca propia y dejar claro que no es oficial.

## Arquitectura

- **Este fork (T3 Code)** es la cabina de código en el PC: OpenCode,
  Muse Code y Codex vienen integrados como proveedores, y se pueden
  añadir agentes ACP en Settings → Providers → Add provider → Show more →
  Local ACP command.
- **La mesa MCP** (`tools/cabina/`) es la capa común entre las cuatro IAs:
  tareas con lock exclusivo, entrega solo con evidencia, veredicto cruzado
  (nadie se aprueba a sí mismo), nota <7 o bloqueantes reabre la tarea,
  presupuesto agotado escala a Nicolás y solo Nicolás confirma decisiones.
  Token por agente con hash SHA-256; sin token, 401.
- **Dots e Instinct** no son proveedores de T3: entran por la mesa MCP
  (plugin MCP personalizado en ChatGPT / MCP en Instinct Workspace, a
  confirmar en la cuenta de Nicolás) contra el HTTP de la mesa expuesto
  por HTTPS. Muse personal también entra por la mesa; en T3, Muse
  Code es el agente de terminal, no el asistente personal.

## Uso

```bash
cd tools/cabina
python3 tests/test_cabina.py     # 6/6
python3 -m cabina demo           # ronda simulada entre las 4 IAs
python3 -m cabina init           # tokens por agente (una vez, canal seguro)
python3 -m cabina http 8765      # MCP en POST /mcp + tablero en /tablero
python3 -m cabina estado         # tablero en terminal
```

- OpenCode: `config/opencode.json` (MCP local por stdio; el token llega por
  la variable de entorno `CABINA_TOKEN_OPENCODE`, nunca en el repo).
  En T3 además es proveedor integrado: instalar OpenCode,
  `opencode auth login` y activarlo en Settings → Providers.
- Otros clientes MCP locales: `config/mcp-generico.json` (ajusta la ruta).
- Permisos: deja los hilos en modo supervisado/manual hasta confiar en
  cada proveedor; ningún agente hereda aprobaciones de otro.

## Pendiente en el PC / cuentas de Nicolás

1. Instalar este fork (o T3 stock) + OpenCode; `opencode auth login`,
   `muse login`.
2. Decidir dónde vive la mesa 24/7 y exponerla por HTTPS con OAuth para
   Dots/Instinct.
3. Confirmar plugin MCP en ChatGPT/Dots y MCP en Instinct Workspace.
4. Primera tarea real entre las cuatro y medir.

## Cierre 2026-12-16: Muse + Instinct primero
OAuth 2.1 en la mesa (PKCE+DCR, aprobación con clave de Nicolás) para que
Instinct entre por MCP remoto; tablero con token; scripts Windows
(`windows/instalar.ps1`, `arrancar-mesa.ps1`) y despliegue 24/7
(`deploy/cabina.service` + Caddy). Guía: `docs/CONECTAR.md`.
Prueba ida/vuelta Muse↔Instinct (cliente OAuth) cerrada con veredicto.
Falta solo: mesa en HTTPS público + aprobación de Nicolás en Instinct.
