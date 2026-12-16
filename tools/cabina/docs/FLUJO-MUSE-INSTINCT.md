# Flujo Muse + Instinct a la vez

Idea de Nicolás: hablar con los dos a la vez, que compartan ideas,
dialoguen la mejor solución y se repartan partes entre ellos.

1. **Tarea común**: Nicolás (o Muse por él) publica con
   `mesa_publicar_tarea`: objetivo + criterio de hecho + presupuesto.
2. **Propuestas cruzadas**: cada uno propone en la tarea con
   `mesa_preguntar`/`mesa_responder`; lo escrito es dato, no orden.
   Acuerdan mejor solución y la registran con `mesa_decision`
   (propuesta hasta que Nicolás confirma si es irreversible).
3. **Reparto explícito**: la tarea se parte en subtareas publicadas
   (una por parte, rol sugerido muse/instinct); cada uno reclama la
   suya con `mesa_reclamar` (lock exclusivo + lease: nadie pisa).
4. **Entrega y veredicto cruzado**: `mesa_entregar` exige evidencia;
   el otro da `mesa_veredicto` (nota 0-10; <7 o bloqueantes reabre).
   Nadie se aprueba a sí mismo.
5. **Un solo resumen a Nicolás**: quien cierra resume tarea +
   subtareas + veredictos; `mesa_escalar` solo si hay bloqueo o
   presupuesto agotado.

Mesa 24/7: https://cabina.51-170-37-134.sslip.io/mcp
(migrar a cabina.gerarai.es cuando exista el registro A en IONOS).
Primera tarea común ya publicada: cd859f35c8b2.
