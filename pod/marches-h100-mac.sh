#!/usr/bin/env bash
# Les marches sur H100 (banc/kernel-plan.md §2.6), côté Mac : la même mécanique que l'essai (pod/essai-h100-mac.sh :
# envoi du dépôt, lancement détaché, suivi minute par minute, journaux copiés en continu, copie finale vérifiée,
# machine arrêtée et reprise si le Mac a été hors ligne, destruction vérifiée), avec le script pod/marches-h100.sh.
#   bash pod/marches-h100-mac.sh --loueur vast --id <id> --hote root@<ip> --port-ssh <port> --cle ~/.ssh/runpod_ed25519
#   bash pod/marches-h100-mac.sh … --suivre-seulement      # reprendre le suivi d'une séance qui tourne déjà
# Les débits et réglages sont ceux du plan, écrits dans pod/marches-h100.sh ; --env "VAR=… VAR=…" pour en changer.
exec bash "$(cd "$(dirname "$0")" && pwd)/essai-h100-mac.sh" --script pod/marches-h100.sh \
  --nom "marches-h100-$(date +%Y%m%d-%H%M)" "$@"
