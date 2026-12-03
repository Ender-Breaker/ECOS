# Capteurs d'énergie d'ECOS (à sourcer après common.sh).
# shellcheck shell=sh
#
# Sources de mesure, de la plus fiable à la moins fiable :
#   1. batterie en décharge : consommation réelle de toute la machine
#   2. RAPL (Intel et AMD) : énergie du processeur + base calibrée (écran, disque, carte mère)
#   3. base seule (pas de capteur, ex. machine virtuelle)
# ECOS_SYSFS remplace /sys (tests avec des capteurs simulés).

ESYS="${ECOS_SYSFS:-/sys}"
POWER_CONF=/etc/ecos/power.conf

# Réglages énergie : base en mW et prix du kWh.
load_power_conf() {
  POWER_BASE_W=0; POWER_PRICE_KWH=0.2001
  # shellcheck source=/dev/null
  [ -f "$POWER_CONF" ] && . "$POWER_CONF"
  BASE_MW="$(awk -v w="${POWER_BASE_W:-0}" 'BEGIN {printf "%d", w * 1000}')"
  PRICE="${POWER_PRICE_KWH:-0.2001}"
}

# Domaines RAPL de premier niveau (un par processeur physique).
rapl_dirs() {
  for d in "$ESYS"/class/powercap/intel-rapl:[0-9] "$ESYS"/class/powercap/intel-rapl:[0-9][0-9]; do
    [ -r "$d/energy_uj" ] && echo "$d"
  done
  return 0
}
has_rapl() { [ -n "$(rapl_dirs)" ]; }
rapl_energy_uj() {
  t=0
  for d in $(rapl_dirs); do t=$((t + $(cat "$d/energy_uj"))); done
  echo "$t"
}
rapl_range_uj() {
  t=0
  for d in $(rapl_dirs); do t=$((t + $(cat "$d/max_energy_range_uj" 2>/dev/null || echo 0))); done
  echo "$t"
}

# Puissance tirée de la batterie (mW), seulement si elle se décharge.
bat_power_mw() {
  t=0
  for b in "$ESYS"/class/power_supply/BAT*; do
    [ -d "$b" ] || continue
    [ "$(cat "$b/status" 2>/dev/null)" = Discharging ] || continue
    if [ -r "$b/power_now" ]; then
      p=$(( $(cat "$b/power_now") / 1000 ))
    elif [ -r "$b/current_now" ] && [ -r "$b/voltage_now" ]; then
      p=$(( $(cat "$b/current_now") / 1000 * ($(cat "$b/voltage_now") / 1000) / 1000 ))
    else
      p=0
    fi
    [ "$p" -lt 0 ] && p=$(( -p ))
    t=$((t + p))
  done
  echo "$t"
}

on_battery() {
  for b in "$ESYS"/class/power_supply/BAT*; do
    [ "$(cat "$b/status" 2>/dev/null)" = Discharging ] && return 0
  done
  return 1
}

# Jiffies processeur : "total inactif".
cpu_jiffies() { awk '/^cpu / {t = 0; for (i = 2; i <= NF; i++) t += $i; print t, $5 + $6; exit}' /proc/stat; }

temp_c() {
  m=""
  for z in "$ESYS"/class/thermal/thermal_zone*/temp; do
    [ -r "$z" ] || continue
    v=$(( $(cat "$z") / 1000 ))
    { [ -z "$m" ] || [ "$v" -gt "$m" ]; } && m="$v"
  done
  echo "${m:-}"
}

# Toujours un code de retour 0 : appelée sous "set -e" (fréquence absente en VM).
freq_mhz() {
  awk '{s += $1; n++} END {if (n) printf "%d", s / n / 1000}' \
    "$ESYS"/devices/system/cpu/cpu[0-9]*/cpufreq/scaling_cur_freq 2>/dev/null || true
}

# Échantillon courant -> variables S_T (cs), S_E (µJ), S_CT, S_CI (jiffies).
sample() {
  S_T="$(cut -d' ' -f1 /proc/uptime | tr -d .)"
  S_E="$(rapl_energy_uj)"
  # shellcheck disable=SC2046
  set -- $(cpu_jiffies)
  S_CT="$1"; S_CI="$2"
}

# Puissance entre l'échantillon précédent (P_*) et le courant (S_*).
# Résultat : D_CS (durée en cs), CPU_MW, TOT_MW, SRC, LOAD (%).
compute_power() {
  D_CS=$((S_T - P_T)); [ "$D_CS" -gt 0 ] || D_CS=1
  dE=$((S_E - P_E))
  [ "$dE" -lt 0 ] && dE=$((dE + RAPL_RANGE))
  CPU_MW=$(( dE / (D_CS * 10) ))
  dct=$((S_CT - P_CT)); dci=$((S_CI - P_CI))
  if [ "$dct" -gt 0 ]; then LOAD=$(( 100 * (dct - dci) / dct )); else LOAD=0; fi
  b="$(bat_power_mw)"
  if [ "$b" -gt 0 ]; then
    TOT_MW="$b"; SRC=batterie
  elif [ "$HAS_RAPL" = 1 ]; then
    TOT_MW=$((CPU_MW + BASE_MW)); SRC=processeur+base
  else
    TOT_MW="$BASE_MW"; SRC=base
  fi
}

next_sample() { P_T="$S_T"; P_E="$S_E"; P_CT="$S_CT"; P_CI="$S_CI"; }

energy_init() {
  load_power_conf
  if has_rapl; then HAS_RAPL=1; else HAS_RAPL=0; fi
  RAPL_RANGE="$(rapl_range_uj)"
  sample; next_sample
}

# mW -> "12,3"
fmt_w() { awk -v m="$1" 'BEGIN {s = sprintf("%.1f", m / 1000); sub(/\./, ",", s); print s}'; }

source_label() {
  case "$1" in
    batterie) echo "mesure réelle (batterie)" ;;
    processeur+base)
      if [ "$BASE_MW" -gt 0 ]; then echo "processeur mesuré + base $(fmt_w "$BASE_MW") W"
      else echo "processeur seul (base inconnue : ecos power calibrate)"; fi ;;
    *) if [ "$BASE_MW" -gt 0 ]; then echo "estimation (base $(fmt_w "$BASE_MW") W, pas de capteur)"
       else echo "aucun capteur (pas de RAPL ni de batterie)"; fi ;;
  esac
}
