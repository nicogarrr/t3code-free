# Arranca la mesa MCP en local (127.0.0.1:8765). Para Instinct/Dots hace
# falta HTTPS publico + OAuth: ver docs\CONECTAR.md (opcion VM 24/7).
$ErrorActionPreference = "Stop"
Set-Location "$HOME\t3code-free\tools\cabina"
Write-Host "OAuth activo sin clave: aprobación por código en el chat con Muse."
py -3 -m cabina http 8765
