#!/usr/bin/env bash
# La séance « MTP et agent allégé » sur H100 (E3 v13, banc/kernel-plan.md §2.12), côté Mac : la mécanique de l'essai
# (pod/essai-h100-mac.sh), avec le script pod/marches4-h100.sh (minuterie à 5 h 30). L'enregistrement des 200
# conversations du 09/11 est réutilisé :
#   bash pod/marches4-h100-mac.sh --loueur vast --id <id> --hote root@<ip> --port-ssh <port> --cle ~/.ssh/runpod_ed25519 \
#     --envoyer ~/.cache/agent-sous-charge/seances/marches2-h100-20261109-1927/rejeu/conversations.jsonl=seance/rejeu/conversations.jsonl
#   bash pod/marches4-h100-mac.sh … --suivre-seulement
exec bash "$(cd "$(dirname "$0")" && pwd)/essai-h100-mac.sh" --script pod/marches4-h100.sh \
  --nom "marches4-h100-$(date +%Y%m%d-%H%M)" "$@"
