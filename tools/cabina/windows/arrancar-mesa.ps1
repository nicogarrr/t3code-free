# Arranca la mesa MCP en local (127.0.0.1:8765). Para Instinct/Dots hace
# falta HTTPS publico + OAuth: ver docs\CONECTAR.md (opcion VM 24/7).
$ErrorActionPreference = "Stop"
Set-Location "$HOME\t3code-free\tools\cabina"
if (-not $env:CABINA_CLAVE_SHA256) {
  Write-Host "OAuth apagado (sin CABINA_CLAVE_SHA256): solo tokens de agente en local."
  Write-Host "Genera el hash de tu clave con: py -3 -m cabina clave"
}
py -3 -m cabina http 8765
