#!/usr/bin/env bash
# La voie du kernel « FP8 réparé » (E3 v18, banc/kernel-plan.md §2.16), côté Mac : la mécanique de l'essai
# (pod/essai-h100-mac.sh : flux continus, copie vérifiée, minuterie, destruction vérifiée, suivi qui survit au Mac hors
# ligne), avec le script pod/kernel-fp8-h100.sh (minuterie à 6 h). Page de dépense : pod/page-depense-kernel-fp8-h100.md.
# L'enregistrement des 200 conversations du 09/11 est envoyé avec la séance (le rejeu forcé de K3 en a besoin) :
#   python pod/louer_vast.py --seance kernel-fp8 --enchainer        # ou, la machine louée :
#   bash pod/kernel-fp8-h100-mac.sh --loueur vast --id <id> --hote root@<ip> --port-ssh <port> --cle ~/.ssh/runpod_ed25519
# Par défaut l'enregistrement est ENREGISTREMENT (sinon celui des marches 2 du 09/11) ; sans lui, rien ne se lance.
# À sec : pod/kernel-fp8-h100-a-sec.sh.
set -uo pipefail
ICI="$(cd "$(dirname "$0")" && pwd)"
ENREG="${ENREGISTREMENT:-$HOME/.cache/agent-sous-charge/seances/marches2-h100-20261109-1927/rejeu/conversations.jsonl}"
[ -s "$ENREG" ] || { echo "REFUS : l'enregistrement des 200 conversations est absent ($ENREG) : K3 ne pourrait pas rejouer ; rien n'est lancé"; exit 3; }
exec bash "$ICI/essai-h100-mac.sh" --script pod/kernel-fp8-h100.sh \
  --nom "kernel-fp8-h100-$(date +%Y%m%d-%H%M)" --envoyer "$ENREG=seance/rejeu/conversations.jsonl" "$@"
