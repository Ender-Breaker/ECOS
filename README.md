# ECOS

**ECOS** (*Eco OS*) est un système d'exploitation basé sur Linux, conçu pour **créer et héberger des serveurs de manière économique**, avec une consommation d'énergie minimale.

> 🚧 Projet en cours de développement : rien n'est encore utilisable en production.

## Objectif

- Faire tourner des serveurs (jeux, web, services divers) sur du matériel modeste ou basse conso (mini-PC, vieux PC, SBC x86).
- Réduire la consommation électrique : système minimal, peu de services, gestion de l'énergie agressive.
- Simplifier la création et le déploiement de serveurs depuis une base légère et reproductible.

## Base technique

ECOS est construit sur **[Alpine Linux](https://alpinelinux.org/)** 3.24.4 (x86_64) :

- noyau et userland très légers (musl libc, BusyBox) ;
- démarrage rapide et faible empreinte mémoire ;
- système initialisé avec OpenRC, paquets via `apk`.

## Structure du dépôt

```
ECOS/
├── base/       # ISO Alpine d'origine + empreintes SHA256 (non versionnées)
├── iso-src/    # Contenu extrait des ISO, à modifier (non versionné)
│   ├── standard/   # base pour l'installation réelle
│   └── virt/       # base pour les tests en machine virtuelle
├── scripts/    # build-iso.sh, build.ps1, test-vm.ps1
├── out/        # ISO ECOS générées (non versionné)
└── README.md
```

| ISO | Usage |
|---|---|
| `alpine-standard-3.24.4-x86_64.iso` | installation sur matériel réel |
| `alpine-virt-3.24.4-x86_64.iso` | tests en VM (Hyper-V, VirtualBox, QEMU) |

Les ISO ne sont pas dans Git (trop lourdes). Pour les récupérer :
<https://dl-cdn.alpinelinux.org/latest-stable/releases/x86_64/> puis vérifier avec le fichier `.sha256`.

## Développer

**Prérequis (Windows) :** WSL avec une distribution Linux + `xorriso` (reconstruction de l'ISO), et QEMU (tests).

```powershell
# 1. Modifier les fichiers dans iso-src\virt (ou standard)
# 2. Reconstruire l'ISO (via WSL)
.\scripts\build.ps1 -Variant virt
# 3. La tester dans QEMU
.\scripts\test-vm.ps1 -Variant virt
```

## Feuille de route

- [x] Choix de la base : Alpine Linux
- [x] Récupération et vérification des ISO (standard + virt)
- [x] Extraction des ISO pour modification
- [ ] Environnement de test en VM
- [ ] Personnalisation : paquets, services, configuration énergie
- [ ] Reconstruction d'une ISO ECOS (sous Linux / WSL : `xorriso`)
- [ ] Outils de création et d'hébergement de serveurs
- [ ] Documentation d'installation

## Contribuer

Le projet est personnel pour l'instant. Les idées et retours sont les bienvenus via les *issues*.

## Licence

À définir. Alpine Linux et ses paquets restent soumis à leurs licences respectives.

## Auteur

[Ender-Breaker](https://github.com/Ender-Breaker)
