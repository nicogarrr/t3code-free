# Cabina Cuatro IAs en Windows: T3 Code + mesa local. Ejecutar en PowerShell.
$ErrorActionPreference = "Stop"
Write-Host "1) T3 Code (cabina de codigo)"
winget install --id T3Tools.T3Code -e --accept-source-agreements --accept-package-agreements
Write-Host "2) Python (mesa MCP, solo stdlib)"
winget install --id Python.Python.3.12 -e --accept-source-agreements --accept-package-agreements
Write-Host "3) Clon del fork con la mesa en tools\cabina"
if (-not (Test-Path "$HOME\t3code-free")) { git clone https://github.com/nicogarrr/t3code-free "$HOME\t3code-free" }
Set-Location "$HOME\t3code-free\tools\cabina"
py -3 tests\test_cabina.py
Write-Host "4) Tokens de agente (una vez; guardalos en tu gestor, no en chat)"
py -3 -m cabina init
Write-Host "Listo. Arranca la mesa con windows\arrancar-mesa.ps1 y abre T3 Code:"
Write-Host "Settings > Providers: OpenCode (opencode auth login) y Muse Code (muse login)."
