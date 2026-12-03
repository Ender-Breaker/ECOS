# Fonctions partagées des commandes ECOS (à sourcer : . /usr/local/lib/ecos/common.sh).
# shellcheck shell=sh

ECOS_CONF=/etc/ecos/ecos.conf
_env_mirror="${ECOS_MIRROR:-}"   # ECOS_MIRROR=... ecos-install : prioritaire sur ecos.conf
# shellcheck disable=SC1090
[ -f "$ECOS_CONF" ] && . "$ECOS_CONF"
[ -n "$_env_mirror" ] && ECOS_MIRROR="$_env_mirror"
: "${ECOS_DATA:=/srv/ecos}" "${ECOS_ACCESS:=vpn}" "${ECOS_DOMAIN:=}" "${ECOS_ENDPOINT:=}"
: "${WG_PORT:=51820}" "${WG_NET:=10.8.0}" "${AUTO_UPDATE:=1}" "${ECOS_TZ:=Europe/Paris}"

ECOS_VPN_IP="$WG_NET.1"
ECOS_SECRETS="$ECOS_DATA/secrets"
ECOS_APPS="$ECOS_DATA/apps"
ECOS_DATA_SERVICES=/etc/ecos/data-services

die()  { echo "ecos : $*" >&2; exit 1; }
info() { echo "==> $*"; }
warn() { echo "Avertissement : $*" >&2; }

need_root() { [ "$(id -u)" -eq 0 ] || die "à lancer en root (doas $(basename "$0") ...)."; }
need_cmd()  { command -v "$1" >/dev/null 2>&1 || die "$1 absent : lancer d'abord ecos-setup."; }

# Chaîne aléatoire alphanumérique (défaut : 32 caractères).
rand() { tr -dc 'A-Za-z0-9' </dev/urandom | head -c "${1:-32}"; }

# Volume de données chiffré monté ?
data_unlocked() { grep -qs " $ECOS_DATA " /proc/mounts; }
need_data() {
  data_unlocked || die "volume de données verrouillé ou absent (ecos data unlock / ecos data init)."
}

svc_enable()  { rc-update add "$1" "${2:-default}" >/dev/null 2>&1 || true; }
svc_disable() { rc-update del "$1" "${2:-default}" >/dev/null 2>&1 || true; }
svc_running() { rc-service "$1" status >/dev/null 2>&1; }

# Services qui ont besoin du volume chiffré : démarrés par "ecos data unlock".
data_service_add() {
  touch "$ECOS_DATA_SERVICES"
  grep -qx "$1" "$ECOS_DATA_SERVICES" || echo "$1" >> "$ECOS_DATA_SERVICES"
  svc_disable "$1"
}
data_service_del() {
  [ -f "$ECOS_DATA_SERVICES" ] || return 0
  grep -vx "$1" "$ECOS_DATA_SERVICES" > "$ECOS_DATA_SERVICES.tmp" || true
  mv "$ECOS_DATA_SERVICES.tmp" "$ECOS_DATA_SERVICES"
}
data_services() { [ -f "$ECOS_DATA_SERVICES" ] && cat "$ECOS_DATA_SERVICES"; return 0; }

# Adresse IPv4 principale (interface de la route par défaut).
main_ip() {
  ip -4 route get 1.1.1.1 2>/dev/null | awk '{for (i = 1; i < NF; i++) if ($i == "src") {print $(i + 1); exit}}'
}

# Adresses des services selon le mode d'accès.
drive_host() { if [ "$ECOS_ACCESS" = public ]; then echo "drive.$ECOS_DOMAIN"; else echo "$ECOS_VPN_IP"; fi; }
drive_url()  { echo "https://$(drive_host)"; }
pass_url()   { if [ "$ECOS_ACCESS" = public ]; then echo "https://pass.$ECOS_DOMAIN"; else echo "https://$ECOS_VPN_IP:8443"; fi; }

check_access_conf() {
  case "$ECOS_ACCESS" in
    vpn) ;;
    public) [ -n "$ECOS_DOMAIN" ] || die "ECOS_ACCESS=public demande ECOS_DOMAIN dans $ECOS_CONF." ;;
    *) die "ECOS_ACCESS doit valoir vpn ou public ($ECOS_CONF)." ;;
  esac
}

# Taille lisible -> Mio. Accepte 500M, 20G, 1T (défaut : Gio).
size_to_mib() {
  case "$1" in
    *[Tt]) n="${1%?}"; m=1048576 ;;
    *[Gg]) n="${1%?}"; m=1024 ;;
    *[Mm]) n="${1%?}"; m=1 ;;
    *)     n="$1"; m=1024 ;;
  esac
  case "$n" in ''|*[!0-9]*) return 1 ;; esac
  echo $((n * m))
}

# Miroir apk le plus rapide (débit réel sur l'index, ~1 Mo) parmi une liste courte.
# ECOS_MIRROR dans ecos.conf impose un miroir.
ECOS_MIRRORS="https://dl-cdn.alpinelinux.org/alpine https://pkg.adfinis.com/alpine
https://mirrors.ircam.fr/pub/alpine https://ftp.halifax.rwth-aachen.de/alpine
https://alpine.mirror.wearetriple.com"
uptime_cs() { cut -d' ' -f1 /proc/uptime | tr -d .; }
best_mirror() {
  if [ -n "${ECOS_MIRROR:-}" ]; then echo "$ECOS_MIRROR"; return; fi
  v="$(cut -d. -f1,2 /etc/alpine-release)"
  # Seuls les miroirs qui ont répondu en entier sont candidats ; 3 essais si le réseau
  # n'est pas encore prêt (DHCP/DNS en cours).
  for _try in 1 2 3; do
    best=""; bt=999999
    for m in $ECOS_MIRRORS; do
      t0="$(uptime_cs)"
      if timeout 12 wget -q -O /dev/null "$m/v$v/main/x86_64/APKINDEX.tar.gz" 2>/dev/null; then
        t=$(( $(uptime_cs) - t0 ))
        if [ "$t" -lt "$bt" ]; then bt="$t"; best="$m"; fi
      fi
    done
    if [ -n "$best" ]; then echo "$best"; return; fi
    sleep 5
  done
  echo "https://dl-cdn.alpinelinux.org/alpine"
}

# Utilisateur qui a lancé doas (pour déposer des fichiers dans son dossier).
invoking_user() { echo "${DOAS_USER:-${SUDO_USER:-root}}"; }
user_home() { awk -F: -v u="$1" '$1 == u {print $6}' /etc/passwd; }
