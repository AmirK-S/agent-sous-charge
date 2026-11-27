#!/usr/bin/env bash
# La séance « folie » (11/11, « go try the insanity routine »), côté Mac : une seule H100, suivie par
# pod/essai-h100-mac.sh (flux continus, copie vérifiée, minuterie, destruction vérifiée ; une fois lancée, elle ne dépend
# plus du Mac), avec pod/r1-h100.sh en ROLE=folie : le lien de l'hôte, Gemma 4 26B-A4B (qualité au calme sur 360, paliers
# rejoués jusqu'à la limite, FP8 du cache), le 31B avec place et FP8, f1, nsys ; coupée par la fin des priorités si le
# temps manque. Minuterie de 6 h : au plus 16,80 $ au plafond de 2,80 $/h, plus 0,20 $ de robots.
# Le Mac envoie l'enregistrement d'avant gel, le journal de sa séance, et la qualité de la finale du 31B (331/360).
#   python pod/louer_vast.py --seance folie --enchainer
#   bash pod/folie-h100-mac.sh --loueur vast --id <id> --hote root@<ip> --port-ssh <port> --cle ~/.ssh/runpod_ed25519
# À sec : pod/folie-h100-a-sec.sh.
set -uo pipefail
ICI="$(cd "$(dirname "$0")" && pwd)"; DEPOT="$(cd "$ICI/.." && pwd)"
SOURCE="${SOURCE_ENREGISTREMENT:-$HOME/.cache/agent-sous-charge/seances/reperage-gel-h100-20261110-1306}"
ENREG="${ENREGISTREMENT:-$SOURCE/rejeu/conversations.jsonl}"
JOURNAL="${JOURNAL_ENREGISTREMENT:-$SOURCE/m1-moteur/enregistrement/journal.jsonl}"
QUALITE="${QUALITE_REFERENCE:-$SOURCE/m5-qualite/sans-variante}"
for f in "$ENREG" "$JOURNAL" "$QUALITE/journal.jsonl" "$QUALITE/rapport-calme.json"; do
  [ -s "$f" ] || { echo "REFUS : $f absent ; rien n'est lancé"; exit 3; }
done
case " $* " in *" --a-sec "*) ;; *)
  git -C "$DEPOT" diff --quiet HEAD -- pod charge mcp_banque outils 2>/dev/null \
    || { echo "REFUS : des fichiers de la séance diffèrent du commit (la machine reçoit le commit)"; exit 3; } ;; esac
exec bash "$ICI/essai-h100-mac.sh" --script pod/r1-h100.sh --nom "folie-h100-$(date +%Y%m%d-%H%M)" \
  --envoyer "$ENREG=seance/rejeu/conversations.jsonl" --envoyer "$JOURNAL=seance/rejeu/journal-enregistrement.jsonl" \
  --envoyer "$QUALITE/journal.jsonl=seance/reference-qualite/journal.jsonl" \
  --envoyer "$QUALITE/rapport-calme.json=seance/reference-qualite/rapport-calme.json" \
  --env "ROLE=folie" "$@"
