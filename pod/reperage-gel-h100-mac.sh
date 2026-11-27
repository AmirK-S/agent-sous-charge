#!/usr/bin/env bash
# Le repérage avant le gel (E3 v14, banc/kernel-plan.md §2.13 (4) A), côté Mac : la mécanique de l'essai
# (pod/essai-h100-mac.sh), avec le script pod/reperage-gel-h100.sh (minuterie à 5 h ; ordre de Fable, I11). L'enregistrement du 09/11 est
# réutilisé :
#   bash pod/reperage-gel-h100-mac.sh --loueur vast --id <id> --hote root@<ip> --port-ssh <port> --cle ~/.ssh/runpod_ed25519 \
#     --envoyer ~/.cache/agent-sous-charge/seances/marches2-h100-20261109-1927/rejeu/conversations.jsonl=seance/rejeu/conversations.jsonl
exec bash "$(cd "$(dirname "$0")" && pwd)/essai-h100-mac.sh" --script pod/reperage-gel-h100.sh \
  --nom "reperage-gel-h100-$(date +%Y%m%d-%H%M)" "$@"
