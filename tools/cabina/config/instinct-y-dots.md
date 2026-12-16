# Conectar Instinct y Dots (MCP remoto + OAuth)

Ninguno acepta token fijo: la mesa ya habla OAuth 2.1 (PKCE + registro
dinámico). Solo falta la mesa en HTTPS público (ver docs/CONECTAR.md).

- **Instinct**: en app.instinct.com → apps conectadas → añadir servidor MCP
  con URL `https://cabina.TU-DOMINIO/mcp`. Si tu cuenta no muestra esa
  opción, escríbele por WhatsApp: «Conecta este servidor MCP:
  https://cabina.TU-DOMINIO/mcp y mándame el enlace de inicio de sesión».
  Elige agente **instinct**, pulsa «Solicitar aprobación» y dile a Muse en vuestro chat «Aprueba la cabina CODIGO» con el código que salga. Sin clave.
  Después pídele: «Lista las herramientas de la mesa y dime mesa_estado».
- **Dots/ChatGPT**: chatgpt.com/plugins → + → Add custom MCP server →
  URL `https://cabina.TU-DOMINIO/mcp`, autenticación OAuth. Al aprobar,
  elige agente **dots**.
- **Muse personal**: conector personalizado MCP contra la misma URL
  (OAuth, agente **muse**) o stdio local con config/mcp-generico.json.
