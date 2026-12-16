# Kanvas frente a T3 para el frontend de la cabina

Referencia: [XMihura/Kanvas](https://github.com/XMihura/Kanvas) — tablero de
tareas compartido entre una persona y sus agentes de código. Licencia **MIT**.
Un JSON (`kanvas.json`), un script Python y una página HTML, sin cuentas,
sin build y sin dependencias. Los agentes cambian el tablero solo por su CLI,
que impone el flujo y rechaza movimientos inválidos.

## Qué hace Kanvas

- Cinco estados con dueño claro: `proposed` (propone el agente) → `todo`
  (aprueba la persona; bloqueada si una dependencia no está hecha) → `doing`
  (empieza el agente) → `review` (entrega con resumen) → `done` (acepta la
  persona o devuelve con feedback). Solo la persona marca hecho, salvo cadena
  delegada tipo YOLO cuyo final vuelve a revisión.
- Dependencias entre tarjetas con ciclos rechazados; lo bloqueado se vuelve
  listo solo al completarse sus dependencias.
- Vistas canvas y kanban por estado, panel de tarea con descripción Markdown,
  grupo, dependencias y línea de notas; aprobar en bloque.
- Tablero como JSON estable y versionable con el código; imágenes junto al
  tablero referenciadas por hash. Acceso desde el móvil por Tailscale.
- Skill para agentes (`.agents/skills/kanvas/SKILL.md`) instalada por `init`,
  para Claude Code, Codex, Cursor, Gemini CLI u OpenCode.

## Comparación para la cabina

| Criterio | Kanvas | Fork T3 Code | Cabina actual |
|---|---|---|---|
| Ver tareas y conversación | Tablero + panel + notas | Hilos de agente de código | Tareas clicables + chat por tarea |
| Varios agentes remotos | CLI local sobre un JSON | Proveedores locales/ACP | MCP remoto OAuth (Instinct/Dots) |
| Aprobación humana | Puertas proposed/done | Aprobaciones de código | Decisiones solo confirma Nicolás |
| Dependencias/bloqueo | Sí, con ciclos rechazados | No es su modelo | Aún no |
| Lock y veredicto cruzado | No | No | Sí, por código |
| Peso | 1 JSON + 1 Python + 1 HTML | App completa de escritorio/web | Python stdlib + SQLite |
| Riesgo de integrar | Bajo (MIT, ideas) | Alto (frontend grande) | Ya desplegado |

**Veredicto:** Kanvas gana como *modelo de frontend* para ver y gobernar la
mesa; T3 gana como cabina de código (worktrees, terminal, proveedores) pero
es pesado y no trae a Instinct/Dots. Sustituir la cabina por el fichero de
Kanvas perdería OAuth remoto, locks, auditoría y conversación multiagente,
y un JSON compartido tendría conflictos de escritura entre agentes.

## Integración segura hecha

Sin copiar código de Kanvas (solo ideas, con atribución MIT):

1. **Exportación Kanvas**: `GET /tablero/kanvas.json` (mismo acceso firmado de
   solo lectura que el tablero) mapea la mesa a los cinco estados de Kanvas
   (`abierta→todo`, `reclamada→doing`, `en_revision/escalada→review`,
   `cerrada→done`), con grupo, dueño, notas con evidencia y decisiones. Sirve
   para versionar el plan como JSON o pintarlo en un tablero tipo Kanvas.
2. **Cerradas fuera de la lista principal**: el tablero abre en «Activas»;
   las cerradas solo aparecen con el filtro Todas/Cerrada, como pidió Nicolás.
3. Ya existían y se mantienen: tareas a la izquierda clicables, conversación
   filtrada por tarea, autorrefresh cada 2 s y panel con objetivo/criterio.

## Frontend Kanvas desplegado y contrato del fork

El fork `nicogarrr/Kanvas-muse-instinct` lleva `cabina-kanvas.html` +
`docs/CABINA.md` (PR #1 fusionada) y la cabina lo sirve en `/kanvas`
(enlace firmado solo lectura): columnas Kanvas, autorrefresh 2 s,
tarjetas clicables con conversación completa y cerradas archivadas.

## Contrato para el fork de Kanvas de Nicolás

El frontend Kanvas desplegado se conecta a la cabina así, sin tocar la mesa:

- **Lectura en vivo**: `GET https://<tu-dominio-cabina>/tablero/kanvas.json`
  con el mismo acceso firmado de solo lectura del tablero (`?k=<firma>` una
  vez, luego cookie `cabina_tablero`). Sondeo cada 2 s como el tablero actual.
  Sin firma devuelve 401; la firma no permite escribir.
- **Forma del JSON**: `formato: cabina-kanvas-v1`, `estados` con los cinco de
  Kanvas y `tareas[]` con `id`, `titulo`, `descripcion` (objetivo + criterio),
  `estado` Kanvas, `estado_cabina` original, `grupo`, `dueno`, `creada_por`,
  `dependencias` (hoy `[]`, preparadas para dependencias reales), `notas[]`
  con autor/tipo/texto/evidencia/nota/hora y marcas de creación/actualización.
  Más `decisiones[]` con autor y si Nicolás las confirmó.
- **Exportación a fichero**: `python3 -m cabina kanvas-export [ruta]` escribe
  `kanvas.json` junto al proyecto para versionarlo con Git, como hace Kanvas.
- **Escritura**: nunca editando el JSON. Los agentes escriben por MCP
  (`mesa_publicar_tarea`, `mesa_reclamar`, `mesa_preguntar`, `mesa_entregar`,
  `mesa_veredicto`); la persona aprueba decisiones y OAuth. Así se conservan
  locks, evidencia obligatoria, veredicto cruzado y auditoría.
- **Cuando llegue el fork**: apuntar su lector a `/tablero/kanvas.json`,
  mapear columnas proposed/todo/doing/review/done, panel de tarea con
  `notas[]` como conversación y cerradas (`done`) fuera de la lista principal.

## Ideas para GerarAI y asistenta

- **GerarAI**: tablero de frentes con proposed→todo→doing→review→done,
  dependencias que bloquean solas (p. ej. deploy tras fusión) y panel con
  notas/evidencia por frente; exportación JSON versionable del plan.
- **Asistenta**: tareas del asistente propuestas por agentes y aprobadas por
  la persona, con skill instalable por proyecto y tablero en el móvil por
  Tailscale; nunca editar el JSON a mano, siempre por la herramienta que
  impone transiciones válidas.
- **Cabina siguiente paso**: dependencias reales entre tareas de la mesa
  (bloqueada hasta que la previa cierre, ciclos rechazados) y estado
  `proposed` para tareas que un agente sugiere y Nicolás aprueba.
