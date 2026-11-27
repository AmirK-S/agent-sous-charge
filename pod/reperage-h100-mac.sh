#!/usr/bin/env bash
# Repérage de la limite de Gemma sur H100, côté Mac : la même mécanique que l'essai (pod/essai-h100-mac.sh : envoi du
# dépôt, lancement détaché, suivi minute par minute, copies, copie finale vérifiée, destruction vérifiée), avec le
# script de la machine pod/reperage-h100.sh.
#   bash pod/reperage-h100-mac.sh --loueur vast --id <id> --hote root@<ip> --port-ssh <port> --cle ~/.ssh/runpod_ed25519 \
#        --env "DEBITS=a,b,c BALAYAGE_MBT='x y z' BALAYAGE_MNS='u v w'"
#   bash pod/reperage-h100-mac.sh … --suivre-seulement      # reprendre le suivi d'une séance qui tourne déjà
exec bash "$(cd "$(dirname "$0")" && pwd)/essai-h100-mac.sh" --script pod/reperage-h100.sh \
  --nom "reperage-h100-$(date +%Y%m%d-%H%M)" "$@"
