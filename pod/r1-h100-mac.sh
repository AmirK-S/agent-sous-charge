#!/usr/bin/env bash
# Séance R1 (banc/plan-optimisation.md § 4), côté Mac : deux H100 en parallèle, chacune suivie par pod/essai-h100-mac.sh
# (flux continus, copie vérifiée, minuterie, destruction vérifiée ; une fois lancées, elles ne dépendent plus du Mac)
# avec le script pod/r1-h100.sh : A (ROLE=a) recale le moteur et la finale, puis le banc des pas, nsys et ncu de la
# finale ; B (ROLE=b) recale le MTP seul, enregistre l'agent allégé et recale le cumul. Les deux reçoivent
# l'enregistrement d'avant gel et le journal de sa séance (mots par tour, latences des robots). À la fin, le recalage
# des quatre configurations réunies (charge.recalage : écart des limites, classement, acceptation, tokens recalculés).
#   python pod/louer_vast.py --seance r1                           # la machine A
#   python pod/louer_vast.py --seance r1 --preferer-hote-entier    # la machine B : l'hôte entier d'abord (/dev/shm
#                                                                  # proportionnel à la part louée : connecteur natif)
# Minuteries : A 6 h (environ 4 h 40), B 5 h 30 (environ 4 h 20). Coût prévu : environ 9 h de carte à 2,20-2,50 $/h,
# soit 20 à 22,50 $, plus 0,25 $ de robots ; au plus 11 h 30 de minuterie, soit 29 $.
#   bash pod/r1-h100-mac.sh --cle ~/.ssh/runpod_ed25519 --a "vast <id> root@<ip> <port>" --b "vast <id> root@<ip> <port>"
# À sec : pod/r1-h100-a-sec.sh (--a-sec DOSSIER_A DOSSIER_B).
set -uo pipefail
ICI="$(cd "$(dirname "$0")" && pwd)"; DEPOT="$(cd "$ICI/.." && pwd)"
A="" B="" CLE="" A_SEC_A="" A_SEC_B="" NOM="r1-h100-$(date +%Y%m%d-%H%M)" PERIODE=300
while [ $# -gt 0 ]; do
  case "$1" in
    --a) A="$2"; shift ;; --b) B="$2"; shift ;; --cle) CLE="$2"; shift ;;
    --a-sec) A_SEC_A="$2"; A_SEC_B="$3"; shift 2 ;; --nom) NOM="$2"; shift ;; --periode) PERIODE="$2"; shift ;;
    *) echo "option inconnue : $1"; exit 2 ;;
  esac
  shift
done
DEST_RACINE="${DEST_RACINE:-$HOME/.cache/agent-sous-charge/seances}"
mkdir -p "$DEST_RACINE"
dire() { echo "$(date +%H:%M:%S) r1 : $*" | tee -a "$DEST_RACINE/$NOM.log"; }
SOURCE="${SOURCE_ENREGISTREMENT:-$HOME/.cache/agent-sous-charge/seances/reperage-gel-h100-20261110-1306}"
ENREG="${ENREGISTREMENT:-$SOURCE/rejeu/conversations.jsonl}"
JOURNAL="${JOURNAL_ENREGISTREMENT:-$SOURCE/m1-moteur/enregistrement/journal.jsonl}"
[ -s "$ENREG" ] && [ -s "$JOURNAL" ] || { dire "REFUS : enregistrement ou journal absent ($ENREG, $JOURNAL)"; exit 3; }
if [ -z "$A_SEC_A" ]; then
  [ -n "$A" ] && [ -n "$B" ] || { echo "il faut --a et --b (ou --a-sec)"; exit 2; }
  git -C "$DEPOT" diff --quiet HEAD -- pod charge mcp_banque outils 2>/dev/null \
    || { dire "REFUS : des fichiers de la séance diffèrent du commit (la machine reçoit le commit)"; exit 3; }
fi
dire "enregistrement : $ENREG ($(du -h "$ENREG" | cut -f1)) ; journal : $JOURNAL"
envois=(--envoyer "$ENREG=seance/rejeu/conversations.jsonl" --envoyer "$JOURNAL=seance/rejeu/journal-enregistrement.jsonl")
lancer() {   # lancer <a|b> <spec « loueur id hôte port »> <dossier à sec> <variables>
  local x="$1" spec="$2" asec="$3" vars="$4" args
  if [ -n "$asec" ]; then args=(--a-sec "$asec")
  else set -- $spec; args=(--loueur "$1" --id "$2" --hote "$3" --port-ssh "$4" ${CLE:+--cle "$CLE"}); fi
  DEST="$DEST_RACINE" bash "$ICI/essai-h100-mac.sh" --script pod/r1-h100.sh --nom "$NOM-$x" --periode "$PERIODE" \
    "${args[@]}" "${envois[@]}" --env "$vars" > "$DEST_RACINE/$NOM-$x.suivi.log" 2>&1
}
dire "machine a (moteur, finale, banc des pas, nsys, ncu) : ${A:-$A_SEC_A}"
lancer a "$A" "$A_SEC_A" "ROLE=a" &
pa=$!
dire "machine b (MTP seul, enregistrement de l'agent allégé, cumul) : ${B:-$A_SEC_B}"
lancer b "$B" "$A_SEC_B" "ROLE=b ${PORTS_B:-}" &
pb=$!
wait "$pa"; ra=$?; dire "machine a terminée (code $ra)"
wait "$pb"; rb=$?; dire "machine b terminée (code $rb)"
(cd "$DEPOT" && python3 -m charge.recalage "$DEST_RACINE/$NOM-a" "$DEST_RACINE/$NOM-b" --sortie "$DEST_RACINE/$NOM-recalage.json") \
  2>&1 | tee -a "$DEST_RACINE/$NOM.log"
[ "$ra" = 0 ] && [ "$rb" = 0 ]
