#!/usr/bin/env bash
# Loue la H100 SXM de l'essai rapide chez Runpod (Community d'abord, puis Secure), puis passe la main à pod/essai-h100-mac.sh.
#   bash pod/louer-runpod.sh --chercher-seulement     # ce qui serait loué, sans rien louer
#   bash pod/louer-runpod.sh                          # loue, attend le SSH, affiche la commande de la séance
#   bash pod/louer-runpod.sh --enchainer              # loue, puis lance la séance tout de suite
# Plafond 4,10 $/h avec le disque (--plafond), 180 Go de disque de conteneur, au moins 16 vCPU et 64 Go, clé SSH
# ~/.ssh/runpod_ed25519.pub passée au pod par PUBLIC_KEY (le compte n'est pas modifié). Détail : pod/louer_runpod.py.
exec python3 "$(cd "$(dirname "$0")" && pwd)/louer_runpod.py" "$@"
