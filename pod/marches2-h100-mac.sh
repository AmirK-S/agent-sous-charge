#!/usr/bin/env bash
# La séance des marches suivantes de Gemma sur H100 (E3 v11, banc/kernel-plan.md §2.10), côté Mac : la mécanique de
# l'essai (pod/essai-h100-mac.sh : envoi du dépôt et des fichiers --envoyer, lancement détaché, suivi, flux continus,
# copie par connexion SSH maîtresse, machine arrêtée et reprise si le Mac est hors ligne, copie finale vérifiée,
# destruction vérifiée), avec le script pod/marches2-h100.sh (minuterie à 5 h 40). L'enregistrement des 200
# conversations du 09/11 est réutilisé (E3 v11) :
#   bash pod/marches2-h100-mac.sh --loueur vast --id <id> --hote root@<ip> --port-ssh <port> --cle ~/.ssh/runpod_ed25519 \
#     --envoyer ~/.cache/agent-sous-charge/seances/marches2-h100-20261109-1927/rejeu/conversations.jsonl=seance/rejeu/conversations.jsonl
#   bash pod/marches2-h100-mac.sh … --suivre-seulement
# Débits et options : ceux d'E3 v11, écrits dans pod/marches2-h100.sh ; --env "DEBITS_FP8=… …" pour en changer.
exec bash "$(cd "$(dirname "$0")" && pwd)/essai-h100-mac.sh" --script pod/marches2-h100.sh \
  --nom "marches2-h100-$(date +%Y%m%d-%H%M)" "$@"
