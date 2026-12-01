# Lance la reconstruction de l'ISO ECOS depuis Windows (via WSL).
# Usage : .\scripts\build.ps1 [-Variant virt|standard]
param([ValidateSet('virt','standard')][string]$Variant = 'virt')

$root = Split-Path -Parent $PSScriptRoot
if (-not (Get-Command wsl.exe -ErrorAction SilentlyContinue)) { throw "WSL introuvable." }

$wslRoot = (wsl.exe wslpath -a ($root -replace '\\','/')).Trim()
wsl.exe bash "$wslRoot/scripts/build-iso.sh" $Variant
