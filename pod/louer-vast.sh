#!/usr/bin/env bash
# Loue la H100 de l'essai rapide chez Vast.ai, puis passe la main à pod/essai-h100-mac.sh.
#   bash pod/louer-vast.sh --chercher-seulement     # l'offre qui serait prise, sans rien louer
#   bash pod/louer-vast.sh                          # loue, attend le SSH, affiche la commande de la séance
#   bash pod/louer-vast.sh --enchainer              # loue, puis lance la séance tout de suite
# Plafond 2,80 $/h (--plafond), 180 Go de disque (--disque), clé SSH ~/.ssh/runpod_ed25519.pub attachée à
# l'instance seule (--cle-ssh). Détail et sources : pod/louer_vast.py.
exec python3 "$(cd "$(dirname "$0")" && pwd)/louer_vast.py" "$@"
