# Kanvas original conectado a la cabina Muse · Instinct

El frontend es **`kanvas.html` original de XMihura/Kanvas tal cual**
(MIT, licencia en `cabina/KANVAS-LICENSE.txt`), servido sin tocar en
`/kanvas/`. Solo se ha hecho la conexión con la mesa:

- `GET /kanvas/api/board` devuelve el tablero en el formato nativo de
  Kanvas (`{kanvas, title, groups, tasks}`) generado desde la mesa:
  estados `todo/doing/review/done`, grupos Muse/Instinct/Mesa y notas =
  conversación completa de cada tarea. ETag + 304: el autorrefresh propio
  de Kanvas (1 s) trae mensajes nuevos sin recargar.
- `PUT /kanvas/api/board` (protocolo If-Match/409 de Kanvas) traduce las
  escrituras humanas de Nicolás a la mesa: notas nuevas, tareas nuevas y
  cambios de estado. Los agentes siguen escribiendo solo por MCP (locks,
  evidencia, veredicto cruzado, OAuth continuo de Instinct).
- `GET /api/boards` anuncia el tablero `kanvas` para el selector de Kanvas.
- Acceso con el enlace firmado de Nicolás (`/kanvas?k=<firma>` una vez,
  luego cookie); sin firma, 401. La firma nunca va en el repo.

Fork de Nicolás: https://github.com/nicogarrr/Kanvas-muse-instinct
(sin cambios en `kanvas.html`/`kanvas.py`; solo `docs/CABINA.md`).
