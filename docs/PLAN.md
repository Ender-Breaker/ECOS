# ECOS — OS Linux économe en énergie

> OS basé sur Linux, conçu pour créer et héberger des serveurs (stockage + sites web) avec une consommation minimale. Projet public sur GitHub, utilisé en perso sur un PC portable.

## 1. Choix de la base

| Base | Verdict | Raison |
|---|---|---|
| **Alpine Linux** | **Retenu** | ~5 Mo, 30-50 Mo de RAM au repos, musl + BusyBox, OpenRC, mode diskless (tourne en RAM), noyau durci, outils de build officiels (`mkimage`, `aports`) |
| Debian | Alternative sûre | Plus lourd (~100-150 Mo), mais très stable, `live-build`, glibc (meilleure compatibilité) |
| Ubuntu | Écarté | Couches en plus (snapd, cloud-init…), plus gourmand |
| Arch | Écarté | Rolling release : risqué pour un serveur, maintenance lourde |

**Limites d'Alpine à anticiper :**
- Compatibilité musl : certains logiciels précompilés attendent glibc → contournement par conteneurs Debian si besoin.
- Pas de systemd : services à écrire en OpenRC.
- Firmware : installer `linux-firmware` (Wi-Fi, GPU) sinon la gestion d'énergie peut mal fonctionner.

## 2. Architecture

- **Hôte** : Alpine minimal (noyau, OpenRC, SSH, runtime de conteneurs). Branche **stable** (pas `edge`).
- **Conteneurs** : **Podman rootless** (sans démon, léger, bien isolé) ou LXC/Incus.
- **Sites web** : un **reverse proxy unique** (Caddy : HTTPS Let's Encrypt automatique) devant un conteneur par site.
- **Stockage par personne** : un conteneur + un volume par personne. SFTP/WebDAV au début (léger) ; Syncthing ou Nextcloud plus tard si besoin.
- **Quotas** : sous-volume par personne avec quota (btrfs/ZFS), ou LVM / quotas de projet XFS.
- **Isolation** : utilisateurs distincts + user namespaces, données d'une personne inaccessibles aux autres.
- **Sauvegardes** : restic ou borg (indispensable dès que l'on héberge les données d'autres personnes).

## 3. Stabilité

- Système en **lecture seule** + `overlayfs` pour la partie modifiable.
- **Mises à jour A/B** (deux partitions, retour arrière automatique).
- **Watchdog** matériel.
- Chaque serveur dans un conteneur, isolé de l'hôte.

## 4. Économie d'énergie (cible : PC portable)

**Méthode : mesurer → régler → seulement ensuite toucher au noyau.** Mesurer avec un wattmètre prise, `powertop`, `turbostat`. Les réglages système représentent l'essentiel du gain ; le noyau sur mesure apporte quelques pourcents.

### Réglages système
- Gouverneur CPU : `amd-pstate` / `intel_pstate` en `powersave`, préférence `balance_power` ou `power`.
- Paramètres noyau : `pcie_aspm=force` (si stable), `consoleblank=60`.
- `tlp` ou `powertop --auto-tune` au démarrage (autosuspend USB, SATA, Wi-Fi).
- Écran éteint en permanence, rétroéclairage à 0 ; capot fermé sans mise en veille (`HandleLidSwitch=ignore` / équivalent `acpid`).
- Désactiver Bluetooth, webcam, micro, lecteur de cartes, GPU dédié.
- Ethernet de préférence au Wi-Fi.
- Mise en veille des disques (`hdparm`), `zram` plutôt que swap disque.
- Conteneurs lancés **à la demande** (socket activation), un seul reverse proxy partagé.

### Noyau sur mesure (à étudier après mesures)
- Partir de `linux-lts` d'Alpine, retirer les drivers inutiles.
- Options : `CONFIG_NO_HZ_IDLE`, `CONFIG_HZ=100/250`, `CONFIG_CPU_FREQ_DEFAULT_GOV_SCHEDUTIL`, `CONFIG_PCIEASPM_POWERSAVE`, `CONFIG_PM`.
- Contrepartie : recompiler à chaque mise à jour de sécurité.

### Batterie (le portable reste branché en permanence)
- Seuil de charge : `/sys/class/power_supply/BAT0/charge_control_end_threshold` (parfois `BAT1`), ou `STOP_CHARGE_THRESH_BAT0=...` dans `/etc/tlp.conf`.
- Dépend du constructeur (certains refusent les valeurs trop basses, minimum souvent 40-50 %). Si le fichier n'existe pas : pas de réglage logiciel.
- **40-60 % recommandé** : meilleur pour la longévité du lithium et garde un rôle d'onduleur.
- **20 % possible mais déconseillé** : quasi aucune autonomie en cas de coupure (extinction propre des conteneurs non garantie), risque de décharge profonde.
- Si non supporté : options du BIOS, retrait de la batterie (perd le rôle d'onduleur), ou prise connectée (bricolé).

## 5. Dépôt public GitHub

- **Aucun secret** dans le dépôt (mots de passe, clés, domaines → fichier de config non versionné).
- **Licence** claire (MIT ou GPLv3 selon l'ouverture voulue).
- **GitHub Actions** pour construire l'image à chaque version (build reproductible et vérifiable).

## 6. Décisions prises (version 0.2, décembre 2026)

| Sujet | Décision | Raison |
|---|---|---|
| Construction de l'ISO | ISO Alpine d'origine + `overlay/` en `apkovl` | le plus simple ; `mkimage` reste possible plus tard |
| Drive | **Seafile 13 CE** (pod Podman bridé) | seul drive mature avec chiffrement côté client et apps gratuites Windows/Android/iOS ; ~470 Mo de RAM mesurés |
| Mots de passe | **Vaultwarden** natif (apps Bitwarden) | chiffrement de bout en bout, ~20 Mo de RAM |
| Fichiers bruts | SFTP chrooté par personne + quotas ext4 | FileZilla ; pas de logiciel en plus (OpenSSH) |
| Chiffrement serveur | volume **LUKS2** (fichier ou disque), déverrouillé par SSH après boot | portable volé éteint = données illisibles, sans clavier au démarrage |
| Accès distant | **VPN WireGuard** en split tunnel ; drive/pass joignables seulement par le VPN | une seule porte (udp/51820), quasi aucune RAM/CPU |
| HTTPS | Caddy natif, autorité interne (mode vpn) ou Let's Encrypt (mode public) | |
| Pare-feu | table nftables `inet ecos`, sans `flush ruleset` | le pare-feu d'Alpine par défaut bloque `forward` et effacerait les règles de Podman |
| Conteneurs | Podman **rootful** sans démon (`ecos-containers`) | le service API d'Alpine coûte ~40-60 Mo ; rootless reporté |
| Anti-force brute SSH | `PerSourcePenalties` d'OpenSSH 10 | intégré, pas de fail2ban (Python, ~40 Mo) |

Tests automatiques en VM (`tests/scenario.py`, décembre 2026) : installation, setup, volume chiffré,
VPN, Vaultwarden, comptes, SFTP chrooté + quota, verrouillage/déverrouillage, redémarrage, Seafile
et création de compte drive : **tout passe**.

Ajouts de la version 0.3 :

| Sujet | Décision | Raison |
|---|---|---|
| Mesure d'énergie | RAPL (processeur) + base calibrée ; batterie en décharge = mesure réelle | pas de capteur de la machine entière sur secteur ; calibration unique (batterie ou wattmètre) |
| Historique | relevé par minute en mémoire, 1 ligne CSV par heure | presque aucune écriture disque (le disque peut rester en veille) |
| Profils | eco / equilibre / perf (EPP, turbo, profil plateforme) ; schedutil si pas de pilote *pstate* | `powersave` bloquerait le processeur à sa fréquence minimale avec acpi-cpufreq |
| Sauvegardes | restic (chiffré, dédupliqué), exports MariaDB/SQLite avant chaque sauvegarde | copie cohérente des bases ; conservation 7 j / 4 sem. / 6 mois |
| Mise à niveau | `ecos upgrade` depuis une ISO/clé ECOS, fusion des nouveaux réglages | pas de dépôt de paquets à maintenir |
| Minecraft | image Java choisie selon la version ; pause sans joueur (native 1.21.2+, autopause avant) | les mods anciens plantent avec un Java trop récent ; un serveur vide ne consomme presque rien |
| Vaultwarden | 2 connexions SQLite, pas d'icônes, corbeille 30 j, indices interdits | RAM et vie privée |
| Seafile | 2FA, chiffrement v4 argon2id, changement du mot de passe provisoire | sécurité |

Écarts connus :
- Les applis mobiles Seafile **ne chiffrent plus côté client** depuis leur version 3 : sur téléphone (et sur le site), le serveur déchiffre avec le mot de passe de la bibliothèque. Le chiffrement de bout en bout n'est garanti qu'avec l'appli PC.
- Seafile laisse les **noms de fichiers** visibles du serveur (pas le contenu) dans les bibliothèques chiffrées.
- Les fichiers envoyés par **SFTP/FileZilla** ne sont chiffrés que par le serveur (LUKS), pas par le compte.

## 7. Questions ouvertes

- [ ] Modèle exact du portable (CPU, GPU dédié ?, type de disque) → réglages précis et seuil de batterie réalisable.
- [ ] Domaine / DynDNS pour joindre le VPN depuis l'extérieur (`ECOS_ENDPOINT`).
- [x] ECOS = l'hôte qui fait tourner les conteneurs.
- [x] Stockage par personne : Seafile (+ SFTP optionnel).

## 8. Feuille de route

1. [ ] Mesurer la consommation de base du portable (wattmètre + `powertop`).
2. [x] Construire l'image (ISO Alpine + overlay ECOS, virt et standard).
3. [x] Réglages énergie (TLP, zram, écran, seuil batterie) — à re-mesurer sur le vrai portable.
4. [x] Podman + Caddy ; drive, mots de passe, comptes, VPN.
5. [x] Stockage par personne (Seafile + SFTP chrooté, quotas, volume chiffré).
6. [x] Outil de création de serveurs (`ecos new`).
7. [x] Sauvegardes chiffrées (restic vers disque externe) : `ecos backup`.
7b. [x] Mesure de la consommation (direct, durée, historique, coût) : `ecos power`.
8. [ ] Podman rootless pour les serveurs de jeux/bots.
9. [x] Licence (MIT).
9b. [ ] GitHub Actions (build + tests en VM).
10. [ ] Noyau sur mesure si les mesures le justifient.