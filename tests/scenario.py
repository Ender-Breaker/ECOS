#!/usr/bin/env python3
"""Scénario de test complet d'ECOS dans une VM (installation, sécurité, données, VPN, services).

Usage (root, sous Linux / WSL avec KVM) :
  python3 tests/scenario.py install   # installe ECOS sur un disque virtuel neuf
  python3 tests/scenario.py setup     # démarre sur le disque : setup, données, VPN, pass, comptes
  python3 tests/scenario.py reboot    # redémarre : volume verrouillé puis déverrouillé
  python3 tests/scenario.py drive     # installe le drive Seafile (~1 Go à télécharger)
Journal complet de la console : out/vm-<phase>.log
"""
import os
import subprocess
import sys
import time

from vm import ROOT, VM, TestError, show, step

ISO = os.path.join(ROOT, "out", "ecos-virt-3.24.4-x86_64.iso")
WORK = "/root/ecos-test"
DISK = os.path.join(WORK, "disk.qcow2")
MIRROR = "https://pkg.adfinis.com/alpine"
PW = "Ecos-Test-2026"
LUKS = "phrase de test ecos 2026"
LUKS_ANS = [(r"Enter passphrase for [^\n]*: $", LUKS), (r"Verify passphrase: $", LUKS)]
PW_ANS = [(r"New password: ?$", PW), (r"Retype password: ?$", PW)]


def root_shell(vm):
    vm.send("doas -s")
    vm.expect(r"password: ?$", 30)
    vm.send(PW)
    time.sleep(1)
    vm.send("export PS1='# '")
    time.sleep(1)


def boot_disk(name, cdrom=None, mem=3072):
    vm = VM(name, disks=[DISK], cdrom=cdrom, mem=mem)
    vm.login("admin", PW, timeout=240)
    root_shell(vm)
    return vm


def http(vm, url):
    _, out = vm.run(f"curl -sk -o /dev/null -w 'HTTP=%{{http_code}}\\n' {url}", ok=None)
    code = out.split("HTTP=")[-1][:3]
    print(f"{url} -> {code}", flush=True)
    return code


def phase_install():
    os.makedirs(WORK, exist_ok=True)
    if os.path.exists(DISK):
        os.remove(DISK)
    subprocess.run(["qemu-img", "create", "-q", "-f", "qcow2", DISK, "20G"], check=True)
    vm = VM("install", iso=ISO, disks=[DISK])
    try:
        vm.login("root")
        step("ecos-install /dev/vda")
        # Miroir imposé : le réseau de QEMU est trop lent et irrégulier pour un classement fiable.
        _, out = vm.run(f"ECOS_MIRROR={MIRROR} ecos-install /dev/vda", timeout=1800, answers=[
            (r"Tape OUI pour continuer : $", "OUI"),
            (r"Nom du compte administrateur[^\n]*: $", "admin"),
            (r"Allow root ssh login\?[^\n]*$", ""),
            (r"Enter ssh key or URL for root[^\n]*$", "none"),
        ] + PW_ANS)
        show(out, 15)
    finally:
        vm.stop()


def phase_setup():
    vm = boot_disk("setup")
    try:
        show(vm.run("cat /etc/apk/repositories")[1], 3)
        step("ecos setup")
        _, out = vm.run("ecos setup", timeout=1800)
        show(out, 20)
        for c in ["ecos secure status", "ecos power status", "rc-status default", "free -m"]:
            step(c)
            show(vm.run(c)[1], 30)

        step("ecos data init 3G")
        show(vm.run("ecos data init 3G", timeout=300, answers=LUKS_ANS)[1], 8)
        show(vm.run("ecos data status")[1], 8)

        step("VPN")
        show(vm.run("ecos vpn init")[1], 5)
        _, out = vm.run("ecos vpn add telephone")
        print("\n".join(out.splitlines()[:16]))
        show(vm.run("ecos vpn list; wg show wg0 | head -n 6")[1], 10)

        step("ecos app install pass")
        show(vm.run("ecos app install pass", timeout=900)[1], 10)
        time.sleep(3)
        if http(vm, "https://10.8.0.1:8443/alive") != "200":
            raise TestError("Vaultwarden ne répond pas via Caddy")

        step("ecos user add alice --sftp --quota 1G")
        show(vm.run("ecos user add alice --sftp --quota 1G", timeout=120, answers=PW_ANS)[1], 10)
        show(vm.run("ecos user list; repquota -s /srv/ecos | tail -n 3")[1], 8)

        step("SFTP chrooté pour alice")
        vm.send("sftp -o StrictHostKeyChecking=accept-new alice@127.0.0.1; echo __RC=$?__")
        vm.expect(r"password: $", 30); vm.send(PW)
        for c in ["pwd", "put /etc/hostname", "ls -l", "cd /", "ls", "bye"]:
            vm.expect(r"sftp> $", 30); vm.send(c)
        i, m = vm.expect([r"__RC=(\d+)__"], 30)
        print(vm.buf[-700:].decode(errors="replace"))
        _, out = vm.run("ssh -o StrictHostKeyChecking=accept-new alice@127.0.0.1 id", ok=None,
                        answers=[(r"password: $", PW)])
        show(out, 3)

        step("Verrouillage / déverrouillage")
        show(vm.run("ecos data lock")[1], 5)
        if http(vm, "https://10.8.0.1:8443/alive") == "200":
            raise TestError("le service répond alors que le volume est verrouillé")
        show(vm.run("ecos data unlock", timeout=180, answers=LUKS_ANS)[1], 8)
        time.sleep(5)
        if http(vm, "https://10.8.0.1:8443/alive") != "200":
            raise TestError("Vaultwarden absent après déverrouillage")

        step("État et mémoire")
        show(vm.run("ecos status; ecos app status")[1], 30)
    finally:
        vm.stop()


def phase_reboot():
    vm = boot_disk("reboot")
    try:
        step("Après redémarrage")
        show(vm.run("ecos status")[1], 20)
        show(vm.run("ecos data unlock", timeout=180, answers=LUKS_ANS)[1], 8)
        time.sleep(5)
        http(vm, "https://10.8.0.1:8443/alive")
        show(vm.run("free -m; ecos app status; nft list table inet ecos | head -n 20")[1], 40)
    finally:
        vm.stop()


def phase_drive():
    vm = boot_disk("drive")
    try:
        show(vm.run("ecos data unlock", timeout=180, answers=LUKS_ANS)[1], 8)
        step("ecos app install drive")
        show(vm.run("ecos app install drive", timeout=5400)[1], 15)
        http(vm, "https://10.8.0.1/")
        step("Réglages ECOS appliqués à Seafile")
        show(vm.run("grep -A10 '^# BEGIN ECOS' /srv/ecos/apps/seafile/data/seafile/conf/seahub_settings.py;"
                    " grep '^workers' /srv/ecos/apps/seafile/data/seafile/conf/gunicorn.conf.py")[1], 13)
        step("Compte drive pour bob")
        show(vm.run("ecos user add bob --quota 5G", timeout=120)[1], 8)
        step("Sauvegarde avec export de la base Seafile")
        show(vm.run("ecos backup run", timeout=600)[1], 8)
        step("Mémoire")
        time.sleep(30)
        show(vm.run("free -m; ecos app status")[1], 30)
    finally:
        vm.stop()


MIRROR_DIAG = ("sh -c '. /usr/local/lib/ecos/common.sh; ip route; for m in $ECOS_MIRRORS; do t0=$(uptime_cs);"
               " timeout 8 wget -q -O /dev/null $m/v3.24/main/x86_64/APKINDEX.tar.gz; r=$?;"
               " echo \"$m code=$r $(( $(uptime_cs) - t0 ))cs\"; done; echo choix: $(best_mirror)'")


def phase_mirrors():
    """Diagnostic de la sélection du miroir sur le système live (avant et après DHCP)."""
    vm = VM("mirrors", iso=ISO)
    try:
        vm.login("root")
        step("Sans réseau configuré")
        show(vm.run(MIRROR_DIAG, timeout=90)[1], 10)
        step("Après DHCP")
        show(vm.run("ip link set eth0 up; udhcpc -i eth0 -n -q -t 5; " + MIRROR_DIAG, timeout=120)[1], 12)
    finally:
        vm.stop()


def phase_repos():
    """Vérifie les dépôts configurés par l'installeur (main + community)."""
    vm = boot_disk("repos")
    try:
        _, out = vm.run("cat /etc/apk/repositories")
        show(out, 4)
        if "/community" not in out:
            raise TestError("dépôt community absent après installation")
    finally:
        vm.stop()


def phase_standard():
    """Démarre l'ISO standard (noyau lts, pour un vrai PC) et vérifie qu'ECOS est chargé."""
    iso = os.path.join(ROOT, "out", "ecos-standard-3.24.4-x86_64.iso")
    vm = VM("standard", iso=iso, live_variant="standard", flavor="lts")
    try:
        vm.login("root")
        _, out = vm.run("uname -r; hostname; ls /usr/local/bin; ecos help | head -n 3")
        show(out, 12)
        if "lts" not in out or "ecos-data" not in out:
            raise TestError("ISO standard : noyau lts ou commandes ECOS absents")
    finally:
        vm.stop()


def phase_upgrade():
    """Met à niveau un ECOS installé avec la nouvelle ISO insérée (ecos upgrade)."""
    vm = boot_disk("upgrade", cdrom=ISO)
    try:
        # 0.2 ne connaît pas encore "ecos upgrade" : le script est lancé depuis l'ISO (une seule fois).
        _, out = vm.run("cat /etc/ecos/version; mkdir -p /media/cdrom; modprobe isofs; mount -t iso9660 -o ro /dev/sr0 /media/cdrom;"
                        " tar -xzf /media/cdrom/ecos.apkovl.tar.gz -C /tmp ./usr/local/bin/ecos-update;"
                        " sh /tmp/usr/local/bin/ecos-update upgrade /media/cdrom/ecos.apkovl.tar.gz; umount /media/cdrom;"
                        " grep -c -E '^(POWER_PRICE_KWH|CPU_PROFILE|POWER_BASE_W)=' /etc/ecos/power.conf;"
                        " ls /usr/local/bin /etc/init.d | grep ecos | tr '\\n' ' '", timeout=120)
        show(out, 10)
        if "-> 0.3" not in out:
            raise TestError("la mise à niveau n'a pas installé la version 0.3")
        step("ecos upgrade avec détection automatique de l'ISO insérée")
        show(vm.run("ecos upgrade", timeout=120)[1], 4)
    finally:
        vm.stop()


# Capteurs simulés : processeur à 5 W (RAPL +5 J/s), batterie, température.
FAKE_SYS = (
    "F=/tmp/fs; mkdir -p $F/class/powercap/intel-rapl:0 $F/class/power_supply/BAT0 $F/class/thermal/thermal_zone0;"
    " echo 0 > $F/class/powercap/intel-rapl:0/energy_uj;"
    " echo 262143328850 > $F/class/powercap/intel-rapl:0/max_energy_range_uj;"
    " echo Charging > $F/class/power_supply/BAT0/status; echo 55 > $F/class/power_supply/BAT0/capacity;"
    " echo 40000000 > $F/class/power_supply/BAT0/energy_full; echo 50000000 > $F/class/power_supply/BAT0/energy_full_design;"
    " echo 11000000 > $F/class/power_supply/BAT0/power_now; echo 45000 > $F/class/thermal/thermal_zone0/temp;"
    " (e=0; while :; do e=$((e + 5000000)); echo $e > $F/class/powercap/intel-rapl:0/energy_uj; sleep 1; done) &"
    " echo capteurs-ok")


def phase_features():
    """Énergie (capteurs simulés), profils, diagnostic, sauvegardes, mises à jour."""
    vm = boot_disk("features")
    try:
        show(vm.run("ecos data unlock", timeout=180, answers=LUKS_ANS)[1], 4)
        vm.run(FAKE_SYS)

        step("Mesure sur une durée (processeur simulé à 5 W, base inconnue)")
        show(vm.run("ECOS_SYSFS=/tmp/fs ecos power measure 12s", timeout=60)[1], 9)
        step("Calibration avec un wattmètre (12,5 W lus à la prise)")
        show(vm.run("ECOS_SYSFS=/tmp/fs ecos power calibrate 12.5", timeout=90)[1], 3)
        show(vm.run("grep POWER_BASE_W /etc/ecos/power.conf; ECOS_SYSFS=/tmp/fs ecos power measure 6s",
                    timeout=60)[1], 9)
        step("Calibration automatique sur batterie (décharge simulée à 11 W)")
        vm.run("echo Discharging > /tmp/fs/class/power_supply/BAT0/status")
        show(vm.run("ECOS_SYSFS=/tmp/fs ecos power calibrate", timeout=120)[1], 4)
        show(vm.run("ECOS_SYSFS=/tmp/fs ecos power measure 4s", timeout=60)[1], 9)
        vm.run("echo Charging > /tmp/fs/class/power_supply/BAT0/status")

        step("Puissance en direct (arrêt par Ctrl+C après 7 s)")
        show(vm.run("ECOS_SYSFS=/tmp/fs timeout -s INT 7 ecos power watch 2", timeout=40, ok=None)[1], 14)

        step("Historique : collecteur accéléré (relevé toutes les 2 s) puis rapport")
        vm.run("rm -rf /tmp/energy; ECOS_SYSFS=/tmp/fs ECOS_ENERGY_INTERVAL=2 ECOS_ENERGY_DIR=/tmp/energy"
               " /usr/local/lib/ecos/energy-collector & c=$!; sleep 9; kill -TERM $c; sleep 1", timeout=40)
        show(vm.run("cat /tmp/energy/*.csv; ECOS_ENERGY_DIR=/tmp/energy ecos power report jour")[1], 10)

        step("Capteurs réels de la VM et profils")
        show(vm.run("ecos power status", timeout=60)[1], 25)
        show(vm.run("ecos power profile equilibre; grep -E 'EPP|ENERGY_PERF_POLICY_ON_AC|BOOST_ON_AC|PLATFORM_PROFILE_ON_AC|GOVERNOR_ON_AC'"
                    " /etc/tlp.d/10-ecos.conf; tlp-stat -c 2>&1 | grep -i -E 'unknown|invalid|error' || echo 'TLP : configuration valide';"
                    " ecos power profile eco >/dev/null", timeout=120)[1], 10)
        show(vm.run("rc-service ecos-energy status; cat /run/ecos-energy.now 2>/dev/null || echo 'pas encore de relevé'")[1], 4)

        step("Vaultwarden allégé")
        show(vm.run("p=$(pidof vaultwarden); tr '\\0' '\\n' < /proc/$p/environ | grep -E 'DATABASE_MAX_CONNS|DISABLE_ICON|ROCKET_WORKERS';"
                    " echo fils: $(ls /proc/$p/task | wc -l); grep -E 'RssAnon' /proc/$p/status")[1], 6)

        step("Sauvegardes")
        show(vm.run("ecos backup init /var/backups/ecos", timeout=300)[1], 8)
        show(vm.run("ecos backup run", timeout=300)[1], 8)
        show(vm.run("ecos backup list | tail -n 4; rm -rf /tmp/restore; ecos backup restore latest /tmp/restore >/dev/null;"
                    " ls /tmp/restore/srv/ecos/backup-dumps /tmp/restore/srv/ecos/sftp/alice/fichiers", timeout=300)[1], 8)
        show(vm.run("ecos backup auto on; ecos backup status")[1], 5)

        step("Diagnostic, état, mises à jour")
        show(vm.run("ecos doctor", ok=None, timeout=60)[1], 35)
        show(vm.run("ecos status")[1], 20)
        show(vm.run("ecos update --check", timeout=120)[1], 8)
    finally:
        vm.stop()


def phase_minecraft():
    """Serveur Fabric 1.20.1 avec pause automatique (ancienne méthode, knockd)."""
    vm = boot_disk("minecraft", cdrom=ISO, mem=4096)
    try:
        step("Mise à niveau vers les derniers scripts (ecos upgrade)")
        show(vm.run("ecos upgrade; ecos help | grep -i java", timeout=120)[1], 3)
        step("Choix de l'image Java selon la version")
        show(vm.run("for v in 1.12.2 1.16.5 1.17.1 1.20.1 1.20.4 1.20.5 1.21.4; do printf '%s ' $v;"
                    " printf '1.20.5\\n%s\\n' $v | sort -t. -k1,1n -k2,2n -k3,3n -c 2>/dev/null"
                    " && echo '>= 1.20.5 -> java21' || echo '< 1.20.5'; done")[1], 8)
        vm.run("ecos rm mc --purge >/dev/null 2>&1", ok=None, timeout=120)   # reste d'un test interrompu
        step("ecos new mc minecraft --type fabric --version 1.20.1 --ram 1G")
        show(vm.run("ecos new mc minecraft --type fabric --version 1.20.1 --ram 1G -e AUTOPAUSE_TIMEOUT_INIT=30",
                    timeout=1200)[1], 4)
        show(vm.run("podman inspect ecos-mc --format '{{range .Config.Env}}{{println .}}{{end}}'"
                    " | grep -E 'TYPE|VERSION|AUTOPAUSE|MAX_TICK|MEMORY'; ecos list")[1], 12)
        if "jdk-17" not in vm.run("podman inspect ecos-mc --format '{{range .Config.Env}}{{println .}}{{end}}'"
                                  " | grep JAVA_VERSION")[1]:
            raise TestError("Minecraft 1.20.1 devrait tourner sous Java 17")
        step("Attente du démarrage du serveur puis de sa mise en pause")
        _, out = vm.run("i=0; until podman logs ecos-mc 2>&1 | grep -q 'Done ('; do i=$((i+1)); [ $i -gt 90 ] && break; sleep 5; done;"
                        " podman logs ecos-mc 2>&1 | grep -E 'Done \\(|Starting|Autopause' | tail -n 4", timeout=600)
        show(out, 6)
        # Le mot témoin est assemblé à l'exécution : il ne figure pas dans l'écho de la commande.
        _, out = vm.run("i=0; until podman exec ecos-mc test -f /data/.paused; do i=$((i+1)); [ $i -gt 30 ] && break; sleep 5; done;"
                        " podman exec ecos-mc test -f /data/.paused && echo PAUSE\"\"-OK;"
                        " podman logs ecos-mc 2>&1 | grep -i -E 'autopause|knock|pause' | tail -n 6;"
                        " sleep 10; top -b -n 1 | grep -E 'java' | head -n 2", timeout=300, ok=None)
        show(out, 10)
        if "PAUSE-OK" not in out:
            raise TestError("la pause automatique ne s'est pas déclenchée")
        vm.run("ecos rm mc --purge", timeout=120)
    finally:
        vm.stop()


PHASES = {"upgrade": phase_upgrade, "features": phase_features, "minecraft": phase_minecraft,
          "mirrors": phase_mirrors, "repos": phase_repos, "standard": phase_standard, "install": phase_install, "setup": phase_setup, "reboot": phase_reboot, "drive": phase_drive}

if __name__ == "__main__":
    names = sys.argv[1:] or ["install", "setup", "reboot"]
    try:
        for n in names:
            print(f"\n======== PHASE {n} ========", flush=True)
            PHASES[n]()
        print("\nSCÉNARIO RÉUSSI", flush=True)
    except TestError as e:
        print(f"\nÉCHEC : {e}", flush=True)
        sys.exit(1)
