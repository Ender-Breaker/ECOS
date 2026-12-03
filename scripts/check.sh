#!/usr/bin/env bash
# Vérifie les scripts shell d'ECOS : syntaxe (sh -n) + analyse shellcheck si disponible.
# Usage : bash scripts/check.sh      (sous Linux / WSL)
set -u
ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
fail=0
files=(
  "$ROOT"/overlay/usr/local/bin/*
  "$ROOT"/overlay/usr/local/lib/ecos/*
  "$ROOT"/overlay/etc/init.d/*
  "$ROOT"/overlay/etc/periodic/weekly/*
  "$ROOT"/scripts/*.sh
)
for f in "${files[@]}"; do
  [ -f "$f" ] || continue
  rel="${f#"$ROOT"/}"
  sh_="sh"
  head -n 1 "$f" | grep -q bash && sh_="bash"
  if ! "$sh_" -n "$f" 2>/tmp/ecos-check.err; then
    echo "ERREUR  $rel"; cat /tmp/ecos-check.err; fail=1; continue
  fi
  if command -v shellcheck >/dev/null 2>&1; then
    # SC1008 : shebang openrc-run ; SC2034 : variables lues par OpenRC.
    if ! out="$(shellcheck -s "$sh_" -S warning -e SC1008,SC2034 -x "$f" 2>&1)"; then
      echo "ALERTE  $rel"; echo "$out"; fail=1; continue
    fi
  fi
  echo "OK      $rel"
done
exit $fail
