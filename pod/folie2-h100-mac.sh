#!/usr/bin/env bash
# La séance « folie 2 » (11/11, après la relecture d'E3 : banc/plan-optimisation.md § 12), côté Mac : une seule H100,
# suivie par pod/essai-h100-mac.sh (flux continus, copie vérifiée, minuterie, destruction vérifiée ; une fois lancée, elle
# ne dépend plus du Mac), avec pod/r1-h100.sh en ROLE=folie2 : le 31B officiel (cache BF16, f1 à 32, place mesurée,
# hôte choisi selon la mémoire mesurée, 177, 197 et 220/min rejoués, qualité au calme sur 90), nsys en trace CUDA seule,
# le FP8 du cache + rétention 128 en second (s'il laisse le temps du 26B), puis le 26B en deux instances derrière
# charge/routeur.py ; coupée par la fin des priorités si le temps manque.
# Environ 5 $ prévus, plafond de 7 $ : la minuterie vient du prix de l'offre (pod/louer_vast.py --seance folie2 la passe
# en --env DUREE_MAX_MIN=… ; 145 min par défaut, soit 6,77 $ au plafond de 2,80 $/h, plus 0,05 $ de robots).
# Le Mac envoie l'enregistrement d'avant gel et le journal de sa séance.
#   python pod/louer_vast.py --seance folie2 --enchainer
#   bash pod/folie2-h100-mac.sh --loueur vast --id <id> --hote root@<ip> --port-ssh <port> --cle ~/.ssh/runpod_ed25519 --env DUREE_MAX_MIN=<min>
# À sec : pod/folie2-h100-a-sec.sh.
set -uo pipefail
ICI="$(cd "$(dirname "$0")" && pwd)"; DEPOT="$(cd "$ICI/.." && pwd)"
SOURCE="${SOURCE_ENREGISTREMENT:-$HOME/.cache/agent-sous-charge/seances/reperage-gel-h100-20261110-1306}"
ENREG="${ENREGISTREMENT:-$SOURCE/rejeu/conversations.jsonl}"
JOURNAL="${JOURNAL_ENREGISTREMENT:-$SOURCE/m1-moteur/enregistrement/journal.jsonl}"
for f in "$ENREG" "$JOURNAL"; do
  [ -s "$f" ] || { echo "REFUS : $f absent ; rien n'est lancé"; exit 3; }
done
case " $* " in *" --a-sec "*) ;; *)
  git -C "$DEPOT" diff --quiet HEAD -- pod charge mcp_banque outils 2>/dev/null \
    || { echo "REFUS : des fichiers de la séance diffèrent du commit (la machine reçoit le commit)"; exit 3; } ;; esac
exec bash "$ICI/essai-h100-mac.sh" --script pod/r1-h100.sh --nom "folie2-h100-$(date +%Y%m%d-%H%M)" \
  --envoyer "$ENREG=seance/rejeu/conversations.jsonl" --envoyer "$JOURNAL=seance/rejeu/journal-enregistrement.jsonl" \
  --env "ROLE=folie2" "$@"
