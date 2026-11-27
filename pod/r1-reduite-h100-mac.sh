#!/usr/bin/env bash
# La R1 réduite (11/11 : 21,11 $ sur Vast), côté Mac : une seule H100, suivie par pod/essai-h100-mac.sh (flux continus,
# copie vérifiée, minuterie, destruction vérifiée ; une fois lancée, elle ne dépend plus du Mac), avec pod/r1-h100.sh en
# ROLE=r : le lien de l'hôte et les octets par séquence, la finale rejouée, 42,57 Gio de cache, le FP8 du cache sous le
# MTP (qualité au calme sur 90 conversations), f1, nsys et ncu, le connecteur natif ; coupée par la fin des priorités si
# le temps manque. Minuterie de 6 h : au plus 16,80 $ au plafond de 2,80 $/h (prévu : environ 5 h 20, 12 à 13,50 $).
#   python pod/louer_vast.py --seance r1-reduite --enchainer      # l'hôte entier d'abord (/dev/shm : connecteur natif)
#   bash pod/r1-reduite-h100-mac.sh --loueur vast --id <id> --hote root@<ip> --port-ssh <port> --cle ~/.ssh/runpod_ed25519
# À sec : pod/r1-reduite-h100-a-sec.sh.
set -uo pipefail
ICI="$(cd "$(dirname "$0")" && pwd)"; DEPOT="$(cd "$ICI/.." && pwd)"
SOURCE="${SOURCE_ENREGISTREMENT:-$HOME/.cache/agent-sous-charge/seances/reperage-gel-h100-20261110-1306}"
ENREG="${ENREGISTREMENT:-$SOURCE/rejeu/conversations.jsonl}"
JOURNAL="${JOURNAL_ENREGISTREMENT:-$SOURCE/m1-moteur/enregistrement/journal.jsonl}"
[ -s "$ENREG" ] && [ -s "$JOURNAL" ] || { echo "REFUS : enregistrement ou journal absent ($ENREG, $JOURNAL) ; rien n'est lancé"; exit 3; }
case " $* " in *" --a-sec "*) ;; *)
  git -C "$DEPOT" diff --quiet HEAD -- pod charge mcp_banque outils 2>/dev/null \
    || { echo "REFUS : des fichiers de la séance diffèrent du commit (la machine reçoit le commit)"; exit 3; } ;; esac
exec bash "$ICI/essai-h100-mac.sh" --script pod/r1-h100.sh --nom "r1-reduite-h100-$(date +%Y%m%d-%H%M)" \
  --envoyer "$ENREG=seance/rejeu/conversations.jsonl" --envoyer "$JOURNAL=seance/rejeu/journal-enregistrement.jsonl" \
  --env "ROLE=r" "$@"
