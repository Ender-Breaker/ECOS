# Démarre ECOS dans QEMU pour la tester (nécessite QEMU installé).
# Usage : .\scripts\test-vm.ps1 [-Variant virt|standard] [-Uefi] [-Ram 1536]
#                               [-Disk] [-NoIso] [-ResetDisk]
#   -Disk       attache un disque virtuel de 8 Go (out\ecos-disk.qcow2), créé au besoin
#   -NoIso      démarre depuis le disque (après installation), sans l'ISO
#   -ResetDisk  supprime et recrée le disque virtuel
param(
  [ValidateSet('virt','standard')][string]$Variant = 'virt',
  [switch]$Uefi,
  [int]$Ram = 1536,
  [switch]$Disk,
  [switch]$NoIso,
  [switch]$ResetDisk
)

$root = Split-Path -Parent $PSScriptRoot
$iso  = Join-Path $root "out\ecos-$Variant-3.24.4-x86_64.iso"
if (-not (Test-Path $iso)) {
  $iso = Join-Path $root "base\alpine-$Variant-3.24.4-x86_64.iso"
  Write-Host "ISO ECOS absente, test de l'ISO Alpine d'origine."
}

# Localise QEMU : dans le PATH, sinon dans le dossier d'installation par défaut.
$exe = $null
$cmd = Get-Command qemu-system-x86_64 -ErrorAction SilentlyContinue
if ($cmd) { $exe = $cmd.Source }
elseif (Test-Path 'C:\Program Files\qemu\qemu-system-x86_64.exe') { $exe = 'C:\Program Files\qemu\qemu-system-x86_64.exe' }
if (-not $exe) { throw "QEMU introuvable. Installer : winget install SoftwareFreedomConservancy.QEMU" }
$qdir = Split-Path $exe

$qargs = @('-m', $Ram, '-accel', 'tcg', '-display', 'gtk')

if ($Disk -or $NoIso) {
  $img = Join-Path $root 'out\ecos-disk.qcow2'
  if ($ResetDisk -and (Test-Path $img)) { Remove-Item $img -Force }
  if (-not (Test-Path $img)) {
    & (Join-Path $qdir 'qemu-img.exe') create -f qcow2 $img 8G | Out-Null
    Write-Host "Disque virtuel créé : $img (8 Go)"
  }
  $qargs += @('-drive', "file=$img,if=virtio,format=qcow2")
}

if ($NoIso) {
  $qargs += @('-boot', 'c')
} else {
  $qargs += @('-cdrom', $iso, '-boot', 'd')
}

if ($Uefi) {
  $fw = Join-Path $qdir 'share\edk2-x86_64-code.fd'
  if (-not (Test-Path $fw)) { throw "Firmware UEFI introuvable : $fw" }
  $qargs += @('-drive', "if=pflash,format=raw,readonly=on,file=$fw")
}

Write-Host "QEMU : $exe"
if (-not $NoIso) { Write-Host "ISO  : $iso" }
& $exe @qargs
