#!/usr/bin/env bash
# La séance de réparation du 26B distillé, RECETTE V2 (banc/reparation-26b-v2-23-11.md ; page :
# pod/page-depense-reparation-26b-v2.md), côté Mac : le lanceur de la v1 (pod/reparation-26b-mac.sh, toutes ses
# protections) avec REPARATION_RECETTE=v2 : le jeu v2 (~/.cache/agent-sous-charge/reparation-26b/23-11-v2, porte v2
# passée exigée), pas de bras consigne, 1 époque à 5e-5 (chauffe 15 %), mesure de dérive de chaque bras, verdict C1 à C6.
#   bash pod/reparation-26b-v2-mac.sh --verifier
#   bash pod/reparation-26b-v2-mac.sh --nom reparation-26b-v2-<date> --cle ~/.ssh/runpod_ed25519 --location <fichier de louer_vast.py>
REPARATION_RECETTE=v2 exec bash "$(cd "$(dirname "$0")" && pwd)/reparation-26b-mac.sh" "$@"
