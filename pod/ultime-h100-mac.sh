#!/usr/bin/env bash
# Séance tout ultimeé : une H100, ROLE=ultime. Ordre dans ultime-h100-commun.sh.
# Durée calculée par louer_vast.py --seance ultime : dix heures au plus, budget 20 $.
# Envoi du rejeu existant, suivi, copies vérifiées et destruction par essai-h100-mac.sh.
set -uo pipefail
ICI="$(cd "$(dirname "$0")" && pwd)"; DEPOT="$(cd "$ICI/.." && pwd)"
SOURCE="${SOURCE_ENREGISTREMENT:-$HOME/.cache/agent-sous-charge/seances/reperage-gel-h100-20261110-1306}"
ENREG="${ENREGISTREMENT:-$SOURCE/rejeu/conversations.jsonl}"
JOURNAL="${JOURNAL_ENREGISTREMENT:-$SOURCE/m1-moteur/enregistrement/journal.jsonl}"
for f in "$ENREG" "$JOURNAL"; do
  [ -s "$f" ] || { echo "REFUS : $f absent ; rien n'est lancé"; exit 3; }
done
case " $* " in *" --a-sec "*) ;; *)
  git -C "$DEPOT" diff --quiet HEAD -- pod charge mcp_banque outils kernel 2>/dev/null \
    || { echo "REFUS : des fichiers de la séance diffèrent du commit (la machine reçoit le commit)"; exit 3; } ;; esac
exec bash "$ICI/essai-h100-mac.sh" --script pod/r1-h100.sh --nom "ultime-h100-$(date +%Y%m%d-%H%M)" \
  --envoyer "$ENREG=seance/rejeu/conversations.jsonl" --envoyer "$JOURNAL=seance/rejeu/journal-enregistrement.jsonl" \
  --env "ROLE=ultime" --env "F2_KV=bf16" --env "DEBITS_31_F2=197,220,240" --env "DEBIT_26_DEPART=370" --env "PAS_26=1.25" "$@"
