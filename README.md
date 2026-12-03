# ECOS

**ECOS** (*Eco OS*) est un système basé sur **Alpine Linux** pour héberger, sur un vieux PC ou un portable, des **serveurs**, un **drive chiffré** et un **gestionnaire de mots de passe**, avec une consommation minimale de RAM, de processeur et d'électricité.

> 🚧 Projet en développement (version 0.3) : pas encore prêt pour la production.

## Ce que fait ECOS

| Fonction | Outil | Accès depuis |
|---|---|---|
| Drive chiffré | Seafile (bibliothèques chiffrées côté client) | apps Seafile Windows, Android, iOS |
| Mots de passe | Vaultwarden (compatible Bitwarden) | apps Bitwarden Windows, Android, iOS |
| Fichiers bruts | SFTP chrooté par personne, avec quota | FileZilla |
| Administration | SSH (clé ou mot de passe, root interdit) | terminal, FileZilla |
| Accès à distance | VPN WireGuard | apps WireGuard Windows, Android, iOS |
| Serveurs (jeux, web, bots) | conteneurs Podman | `ecos new ...` |
| Sauvegardes | restic (chiffrées, dédupliquées) | disque externe ou autre serveur |
| Consommation électrique | RAPL, batterie, calibration | `ecos power watch / measure / report` |

## Consommation électrique

```sh
ecos power watch            # puissance en direct, Ctrl+C = bilan de la session
ecos power measure 10m      # mesure sur 10 minutes : moyenne, Wh, projection et coût
ecos power report semaine   # historique (kWh et euros par jour)
ecos power calibrate        # portable débranché : mesure la consommation de base sur la batterie
ecos power calibrate 12.5   # ou avec la valeur lue sur un wattmètre de prise
ecos power profile eco      # eco | equilibre | perf
```

Le processeur est mesuré par ses compteurs RAPL (Intel et AMD). Le reste de la machine (carte mère, disque, écran) est une **base** calibrée une fois : sur batterie (mesure réelle de toute la machine) ou avec un wattmètre. Portable débranché, la batterie donne directement la consommation réelle. Le service `ecos-energy` enregistre une ligne par heure (un relevé par minute en mémoire, presque aucune écriture disque). Le prix du kWh se règle dans `/etc/ecos/power.conf` (Tarif Bleu Base par défaut).

## Sécurité

- **Chiffrement par le compte de la personne** : les coffres Vaultwarden sont chiffrés **sur chaque appareil** (PC, téléphone), avec un mot de passe maître que le serveur ne connaît pas. Les bibliothèques Seafile chiffrées le sont sur l'appareil **avec l'appli PC** ; avec les applis mobiles et le site, le mot de passe de la bibliothèque est envoyé au serveur, qui déchiffre (les applis mobiles ne chiffrent plus elles-mêmes depuis leur version 3). Les noms de fichiers restent visibles du serveur.
- **Chiffrement par le serveur** : toutes les données sont dans un volume **LUKS2**. Après un redémarrage, il reste verrouillé : on le déverrouille par SSH (`ecos data unlock`). Un portable volé éteint ne livre rien.
- **Rien d'exposé** par défaut à part SSH et le VPN : le drive et les mots de passe ne sont joignables que par le VPN (mode `vpn`), en HTTPS.
- **Pare-feu** nftables (entrées bloquées par défaut), **SSH durci** (root interdit, anti-force brute intégré à OpenSSH), **noyau durci** (sysctl), **mises à jour de sécurité** hebdomadaires.
- Comptes SFTP **enfermés** dans leur dossier (pas de shell), avec quota disque.

## Économie de ressources

Mesures en machine virtuelle (RAM utilisée, hors cache) :

| État | RAM |
|---|---|
| ECOS installé et configuré (SSH, pare-feu, VPN, TLP, zram) | ~100 Mo |
| + mots de passe (Vaultwarden + Caddy) | ~120 Mo |
| + drive (Seafile + MariaDB + Redis) | ~590 Mo |

Réglages :
- Base Alpine : environ 30 Mo de RAM au repos.
- Podman **sans démon** : le service API d'Alpine est remplacé par un simple démarrage au boot (`ecos-containers`).
- Vaultwarden et Caddy en **natif** (pas de conteneur).
- Seafile bridé : MariaDB à 32 Mo de cache, Redis plafonné à 32 Mo, 2 processus web au lieu de 5, éditeur de documents et notifications désactivés.
- **TLP** (processeur en économie, turbo coupé, PCIe/USB/SATA en veille), **zram** au lieu d'un swap disque, écran console éteint, seuil de charge de la batterie (40-60 %).
- VPN en *split tunnel* : seul le trafic vers le serveur passe dans le tunnel (batterie du téléphone préservée).

## Installation

Pour un vrai PC, utiliser l'ISO **standard** (noyau `lts` et firmwares). L'ISO **virt** sert aux tests en machine virtuelle.

1. Démarrer sur l'ISO ECOS, se connecter en `root` (sans mot de passe).
2. `ecos-install` : efface le disque, installe Alpine et ECOS, crée le compte administrateur.
3. Redémarrer, se connecter avec le compte admin, puis :

```sh
doas ecos setup                 # paquets, sécurité, énergie
doas ecos data init 200G        # volume chiffré (phrase de passe demandée)
doas ecos vpn init              # VPN ; régler ECOS_ENDPOINT dans /etc/ecos/ecos.conf
doas ecos vpn add telephone     # QR code à scanner dans l'app WireGuard
doas ecos app install pass      # mots de passe
doas ecos app install drive     # drive chiffré
doas ecos app ca                # certificat à installer sur les appareils
doas ecos user add alice --quota 50G --sftp
```

Après chaque redémarrage : `ssh admin@ecos` puis `doas ecos data unlock`.

Sauvegardes (fortement conseillé dès qu'on héberge les données d'autres personnes) :

```sh
doas ecos backup init /media/usb/ecos   # noter le mot de passe affiché, hors du serveur
doas ecos backup auto on                # chaque nuit, 7 jours / 4 semaines / 6 mois conservés
```

Mettre à jour : `doas ecos update` (système, drive, images). Nouvelle version d'ECOS : insérer la nouvelle ISO (ou la clé) puis `doas ecos upgrade` : les réglages sont conservés.

## Commandes

```
ecos status                       état général (dont la consommation)
ecos doctor                       bilan de santé
ecos update [--check] | ecos upgrade [fichier]
ecos backup init|run|list|restore|check|auto|status
ecos power  watch|measure|report|calibrate|profile|install|apply|status
ecos data   init|unlock|lock|status|passwd|backup-header
ecos app    install|remove pass|drive, update drive, status, info, ca
ecos user   add|rm|list|sftp-passwd
ecos vpn    init|add|rm|list
ecos secure apply|firewall|ssh-keys-only|status
ecos new <nom> minecraft|web|<image> [-p port] [--ram 2G] [--cpus 1]
ecos new <nom> minecraft --type forge|fabric|neoforge|paper --version 1.20.1
    -> Java choisi selon la version (8 / 17 / 21, ou --java), pause automatique sans joueur (0 % de CPU)
ecos list | start | stop | restart | logs | rm <nom>
```

Configuration : `/etc/ecos/ecos.conf` (accès vpn/public, domaine, VPN) et `/etc/ecos/power.conf` (énergie).

## Structure du dépôt

```
ECOS/
├── overlay/      # fichiers ajoutés au système (commandes ecos*, services, configuration)
├── scripts/      # build-iso.sh, build.ps1, test-vm.ps1, check.sh
├── tests/        # tests automatiques en machine virtuelle (QEMU/KVM, console série)
├── docs/         # PLAN.md : conception et feuille de route
├── base/         # ISO Alpine d'origine (non versionné)
├── iso-src/      # contenu extrait des ISO (non versionné)
└── out/          # ISO ECOS générées, journaux de test (non versionné)
```

## Développer

Prérequis Windows : WSL (Ubuntu) avec `xorriso`, `qemu-system-x86`, `shellcheck`.

```powershell
.\scripts\build.ps1 -Variant virt          # ISO de test
.\scripts\build.ps1 -Variant standard      # ISO pour un vrai PC
.\scripts\test-vm.ps1 -Variant virt        # essai manuel dans QEMU (Windows)
```

```sh
bash scripts/check.sh                       # syntaxe + shellcheck de tous les scripts
sudo python3 tests/scenario.py              # installation + setup + redémarrage, en VM
sudo python3 tests/scenario.py drive        # test du drive (télécharge ~1 Go)
```

L'ISO est l'ISO Alpine d'origine plus le dossier `overlay/`, empaqueté en `ecos.apkovl.tar.gz` qu'Alpine charge au démarrage.

## Licence

[MIT](LICENSE) : libre d'utilisation, de modification et de redistribution, à condition de conserver la mention de l'auteur. Alpine Linux et les logiciels inclus (Seafile, Vaultwarden, Caddy, Podman...) restent soumis à leurs propres licences.

## Auteur

[Ender-Breaker](https://github.com/Ender-Breaker)
