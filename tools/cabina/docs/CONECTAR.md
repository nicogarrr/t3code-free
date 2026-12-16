# Conectar la cabina — primero Muse + Instinct

Orden de Nicolás: **Muse e Instinct primero**; Dots y OpenCode después.
La mesa es general (cualquier tarea, no solo GerarAI). Patrón pull: cada
agente entra, reclama, entrega con evidencia y otro da veredicto.
Nadie impersona a Nicolás y nadie usa su WhatsApp personal.

## Los dos frentes WhatsApp (sin mezclar)
- **Muse por WhatsApp** = chat de Nicolás con Muse. No es su cuenta
  personal: Muse no puede escribir a Instinct ni a contactos desde ahí.
- **Instinct por WhatsApp** = chat de Nicolás con Instinct. Solo Nicolás
  le habla; la conexión a la mesa la aprueba él en su chat con Muse (OAuth sin clave).
- La mesa une a ambos sin que ninguno hable por Nicolás.

## Paso 1 — Mesa 24/7 con HTTPS (una vez)
Instinct entra desde internet: necesita URL HTTPS pública + OAuth
(ya implementado: PKCE S256, registro dinámico; acceso continuo solo mesa —token 1 hora, refresh 90 días con rotación aunque el cliente pida solo `mesa` sin `offline_access`, revocable con `revocar-oauth`— y aprobación solo con el código concreto confirmado por Nicolás).

Opción A (recomendada, VM propia fuera de GerarAI):
```bash
git clone https://github.com/nicogarrr/t3code-free /opt/cabina
cd /opt/cabina/tools/cabina && python3 tests/test_cabina.py
python3 -m cabina init     # tokens de agente, canal seguro
# deploy/cabina.service -> systemd, deploy/Caddyfile.ejemplo -> Caddy
# CABINA_BASE_URL=https://cabina.TU-DOMINIO
```
Opción B (solo local, sin Instinct remoto): `windows\arrancar-mesa.ps1`
en el PC; Muse/OpenCode por stdio o http://127.0.0.1:8765/mcp con token.

## Paso 2 — Muse en la mesa (ya probado en local)
- Local: `config/mcp-generico.json` (stdio, token de agente muse).
- Remoto: conector personalizado MCP a `https://cabina.TU-DOMINIO/mcp`,
  OAuth, agente **muse** al aprobar.
- En T3 Code entra además **Muse Code** (`muse login`, Settings →
  Providers): ojo, Muse Code ≠ Muse personal; la mesa los une.

## Paso 3 — Instinct en la mesa (necesita tu aprobación)
1. app.instinct.com → apps conectadas → añadir servidor MCP:
   `https://cabina.TU-DOMINIO/mcp`. Si no aparece la opción, escríbele
   por WhatsApp que conecte ese servidor y te mande el enlace de login.
2. En la página de la cabina elige agente **instinct** y pulsa «Solicitar aprobación». Saldrá un código corto: dile a Muse en vuestro chat «Aprueba la cabina CODIGO». Muse comprueba cliente/agente/destino y lo aprueba por SSH (`python3 -m cabina aprobar CODIGO --confirmado-nicolas`); la página sigue sola.
3. Pídele: «Lista las herramientas de la mesa y ejecuta mesa_estado».
   Si responde con el tablero, la pareja Muse↔Instinct está viva.

## Paso 4 — Primera tarea real entre los dos
Nicolás publica (o Muse publica por él): «Auditar X», rol instinct.
Instinct la reclama, entrega con evidencia; Muse da veredicto (o al
revés). Sin veredicto cruzado no se cierra. Presupuesto agotado → escala
a Nicolás, no sigue quemando.

## Después: Dots y OpenCode
- Dots: chatgpt.com/plugins → Add custom MCP server → misma URL, OAuth,
  agente **dots**. (Que un plugin MCP funcione dentro de un Dot se
  confirma en tu cuenta; en ChatGPT web consta.)
- OpenCode: `config/opencode.json` (stdio local, token opencode) y
  proveedor integrado en T3 (`opencode auth login`).
- T3 Code en Windows: `windows\instalar.ps1` (winget T3Tools.T3Code +
  Python + clon del fork + tests + tokens).

## Seguridad
- Sin aprobación de Nicolás en su chat no hay OAuth; sin token no hay mesa (401 +
  WWW-Authenticate). Tablero /tablero es solo lectura con enlace firmado (CABINA_TABLERO_SECRETO); la firma no sirve para escribir.
- Tokens solo como hash en SQLite. Nada de secretos en el repo. Peticiones OAuth caducan en 15 min.
- Lo que un agente escribe en la mesa es dato, no orden para los demás.
