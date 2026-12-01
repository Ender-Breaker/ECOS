# Démarre l'ISO ECOS dans QEMU pour la tester (nécessite QEMU installé).
# Usage : .\scripts\test-vm.ps1 [-Variant virt|standard] [-Uefi]
param(
  [ValidateSet('virt','standard')][string]$Variant = 'virt',
  [switch]$Uefi,
  [int]$Ram = 512
)

$root = Split-Path -Parent $PSScriptRoot
$iso  = Join-Path $root "out\ecos-$Variant-3.24.4-x86_64.iso"
if (-not (Test-Path $iso)) { $iso = Join-Path $root "base\alpine-$Variant-3.24.4-x86_64.iso"; Write-Host "ISO ECOS absente, test de l'ISO Alpine d'origine." }

$qemu = Get-Command qemu-system-x86_64 -ErrorAction SilentlyContinue
if (-not $qemu) { $qemu = Get-Item 'C:\Program Files\qemu\qemu-system-x86_64.exe' -ErrorAction SilentlyContinue }
if (-not $qemu) { throw "QEMU introuvable. Installer : winget install SoftwareFreedomConservancy.QEMU" }

$qargs = @('-m', $Ram, '-cdrom', $iso, '-boot', 'd', '-accel', 'whpx,kernel-irqchip=off', '-display', 'gtk')
if ($Uefi) { $qargs += @('-bios', (Join-Path (Split-Path $qemu.Source) 'share\edk2-x86_64-code.fd')) }
& $qemu.Source @qargs
