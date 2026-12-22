# Cria uma junction do pacote hyqgis na pasta de plugins do perfil do QGIS.
# Junction nao exige admin. Uso: powershell -ExecutionPolicy Bypass -File 03_SCRIPTS\link_plugin.ps1 [-Profile default]
param([string]$Profile = "default")

$src = Join-Path (Split-Path $PSScriptRoot -Parent) "hyqgis"
$dst = Join-Path $env:APPDATA "QGIS\QGIS3\profiles\$Profile\python\plugins\hyqgis"

if (Test-Path $dst) { Write-Host "Ja existe: $dst"; exit 0 }
New-Item -ItemType Directory -Force -Path (Split-Path $dst -Parent) | Out-Null
New-Item -ItemType Junction -Path $dst -Target $src | Out-Null
Write-Host "Link criado: $dst -> $src"
