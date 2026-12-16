# Cabina sobre fork de T3 Code

Decisión de Nicolás (2026-12-16): sí, tirar directamente de T3 Code
(`pingdotgg/t3code`, MIT, marca no incluida) en vez de cabina desde cero.
La mesa MCP de este repo queda como capa común entre las cuatro IAs;
T3 es la cabina de código en el PC.

## Estado del fork (2026-12-16)
- Fork vía API de GitHub intentado: **403 «Resource not accessible by
  integration»** — la GitHub App de Muse no tiene permiso de fork.
  El token fine-grained solo cubre GerarAI/asistenta.
- Clon local de upstream iniciado pero **bloqueado por control de riesgo
  de ejecución** (contenido externo sin aprobar): no se ejecutó ni se
  instaló nada de él. Queda en `~/workspace/t3code-cabina/` sin tocar.
- Para desbloquear, una de dos:
  1. Nicolás pulsa **Fork** en https://github.com/pingdotgg/t3code
     (un clic; nace `nicogarrr/t3code`) y selecciona ese repo en la
     GitHub App de Muse, o
  2. Nicolás aprueba expresamente procesar el clon local.

## En cuanto exista el fork, overlay a aplicar (ya preparado)
1. Rama `cabina` sobre el fork (no tocar `main`: sync con upstream fácil).
2. Copiar la mesa: `cabina/` + `config/` + `tests/` de este repo a
   `tools/cabina/` del fork, con `tools/cabina/README.md` enlazando aquí.
3. Proveedores en T3 (Settings → Providers):
   - OpenCode: integrado (`opencode auth login`); MCP `cabina` por
     `config/opencode.json`.
   - Muse Code: integrado (`muse login`). Ojo: Muse Code ≠ Muse
     personal; la mesa une ambos.
   - Codex: integrado (ecosistema OpenAI; no es un Dot).
   - Agentes ACP extra: Add provider → Show more → Local ACP command.
4. Dots e Instinct no son proveedores de T3: entran por la mesa MCP
   (plugin MCP en ChatGPT / MCP en Instinct Workspace, a confirmar en
   cuenta) contra el HTTP de la mesa expuesto por HTTPS.
5. Marca propia si el fork se hace público (MIT cubre código, no marca T3).

## Prueba mínima tras el fork
T3 stock en el PC + OpenCode y Muse Code conectados + hilo de prueba
en repo desechable + tarea en la mesa reclamada por OpenCode y verificada
por Muse. Después, Dots/Instinct contra la mesa.

## Actualización 2026-12-16: fork usado
- Nicolás creó el fork `nicogarrr/t3code-free` (público, MIT) y ordenó usarlo.
- Overlay aplicado: rama `cabina`, commit `6d062211`, PR #1 fusionada (squash
  `d827bfc5`) en `main`: mesa MCP en `tools/cabina/` (9 ficheros, tests 6/6,
  demo verificada), configs sin secretos y README con arquitectura/pendientes.
- Pendiente PC/cuentas: instalar fork + OpenCode (`opencode auth login`,
  `muse login`), mesa 24/7 HTTPS+OAuth para Dots/Instinct, primera tarea real.
