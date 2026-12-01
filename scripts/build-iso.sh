#!/usr/bin/env bash
# Reconstruit une ISO bootable (BIOS + UEFI) à partir de iso-src/<variante>.
# Usage : scripts/build-iso.sh [virt|standard]   (défaut : virt)
# À lancer sous Linux / WSL. Dépendance : xorriso (apt install xorriso).
#
# Si le dossier overlay/ existe, il est empaqueté en ecos.apkovl.tar.gz et placé
# à la racine de l'ISO : Alpine le charge au démarrage (hostname, motd, services...).
set -euo pipefail

VARIANT="${1:-virt}"
VERSION="3.24.4"
ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
SRC="$ROOT/iso-src/$VARIANT"
ORIG="$ROOT/base/alpine-$VARIANT-$VERSION-x86_64.iso"
OUT="$ROOT/out/ecos-$VARIANT-$VERSION-x86_64.iso"

[ -d "$SRC" ]  || { echo "Introuvable : $SRC (extraire l'ISO d'abord)"; exit 1; }
[ -f "$ORIG" ] || { echo "Introuvable : $ORIG"; exit 1; }
command -v xorriso >/dev/null || { echo "xorriso manquant : sudo apt install xorriso"; exit 1; }

# Overlay de configuration ECOS -> apkovl (propriétaire root, droits normalisés).
if [ -d "$ROOT/overlay" ]; then
  tar --owner=0 --group=0 --numeric-owner --mode='u=rwX,go=rX' \
      -czf "$SRC/ecos.apkovl.tar.gz" -C "$ROOT/overlay" .
  echo "apkovl généré : $(tar -tzf "$SRC/ecos.apkovl.tar.gz" | wc -l) entrées"
fi

# On reprend le label d'origine de l'ISO Alpine (utilisé par le démarrage).
LABEL="$(xorriso -indev "$ORIG" -pvd_info 2>/dev/null | sed -n 's/^Volume Id *: *//p' | head -n1)"
LABEL="${LABEL:-ECOS}"

mkdir -p "$ROOT/out"
xorriso -as mkisofs \
  -o "$OUT" \
  -V "$LABEL" \
  -isohybrid-mbr "$SRC/boot/syslinux/isohdpfx.bin" \
  -c boot/syslinux/boot.cat \
  -b boot/syslinux/isolinux.bin \
  -no-emul-boot -boot-load-size 4 -boot-info-table \
  -eltorito-alt-boot \
  -e boot/grub/efi.img \
  -no-emul-boot -isohybrid-gpt-basdat \
  -joliet -rock \
  "$SRC"

echo "ISO générée : $OUT"
ls -lh "$OUT"
