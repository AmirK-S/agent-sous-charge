#!/usr/bin/env bash
# Le test de chaleur d'une machine LOUÉE, avant tout lancement, et la suite à en tirer (relecture du 22/11) : les lanceurs
# Mac de la réparation du 26B et de la campagne v10 l'appellent tel quel, une fois par machine.
#   bash pod/chaleur-avant-lancement.sh <fichier de la location> <étiquette>
# Le test lui-même : pod/sft-lfm2-chaleur.sh (200 s de produit matriciel BF16 en charge pleine, règle du 19/11 : un hôte mal
# refroidi a coûté 1,4 $). Code 0 : saine, on peut lancer. Code 4 : rien n'est lancé, la machine est détruite et l'API le
# confirme. Code 5 (troisième passe de Sol du 23/11) : rien n'est lancé, destruction NON vérifiée (ALERTE ; l'appelant
# la retente). Tout autre code est une fin anormale (tuée par un signal) que l'appelant traite comme telle. La machine
# n'est JAMAIS laissée allumée à vide jusqu'à son échéance :
#   - non saine (code 1 du test) : détruite, destruction vérifiée par l'API (sinon ALERTE à détruire à la main) ;
#   - test impossible (code 2 : moins de 10 mesures, ssh coupé) : le test est refait une fois ; impossible encore, la machine
#     est inutilisable pour nous (aucun accès fiable) et est détruite de la même façon.
# Dans les deux cas, la sortie dit de relouer avec --exclure-machines <machine_id> quand il est connu.
# Variables de test (jamais utiles en vrai) : CHALEUR_SCRIPT, LOUEUR_CMD, CHALEUR_REESSAI_S, DESTRUCTION_ATTENTE_S.
set -uo pipefail
ICI="$(cd "$(dirname "$0")" && pwd)"
LOC="${1:?fichier de la location}"; ETIQ="${2:-chaleur}"
CHALEUR_SCRIPT="${CHALEUR_SCRIPT:-$ICI/sft-lfm2-chaleur.sh}"
LOUEUR_CMD="${LOUEUR_CMD:-python3 $ICI/loueur_outils.py}"
dire() { echo "$(date +%H:%M:%S) $ETIQ : $*" >&2; }
champ() { python3 -c "import json, sys; print(json.load(open(sys.argv[1])).get(sys.argv[2], ''))" "$LOC" "$1" 2>/dev/null; }

bash "$CHALEUR_SCRIPT" "$LOC"; ch=$?
if [ "$ch" = 2 ]; then
  dire "test de chaleur impossible : un deuxième essai dans ${CHALEUR_REESSAI_S:-20} s"
  sleep "${CHALEUR_REESSAI_S:-20}"
  bash "$CHALEUR_SCRIPT" "$LOC"; ch=$?
fi
[ "$ch" = 0 ] && exit 0

id_=$(champ id); mid_=$(champ machine_id); [ -n "$mid_" ] || mid_="?"
if [ -z "$id_" ]; then dire "ALERTE : identifiant de l'instance illisible dans $LOC : la détruire à la main"; exit 5; fi
if [ "$ch" = 1 ]; then pourquoi="CHAUDE (non saine en charge)"; else pourquoi="sans test de chaleur possible deux fois"; fi
# shellcheck disable=SC2086
$LOUEUR_CMD detruire vast "$id_"
e_=""; fin_=$(( $(date +%s) + ${DESTRUCTION_ATTENTE_S:-120} ))
while r_=$(( fin_ - $(date +%s) )); [ "$r_" -gt 0 ]; do
  # shellcheck disable=SC2086
  e_=$(timeout "$(( r_ < 30 ? r_ : 30 ))" $LOUEUR_CMD etat vast "$id_" 2>&1); case "$e_" in *'"etat": "absente"'*) break ;; esac
  r_=$(( fin_ - $(date +%s) )); [ "$r_" -gt 0 ] && sleep "$(( r_ < 5 ? r_ : 5 ))"
done
case "$e_" in
  *'"etat": "absente"'*) dire "machine $id_ $pourquoi : détruite (vérifié) ; relouer avec --exclure-machines $mid_"; exit 4 ;;
  *) dire "ALERTE : machine $id_ $pourquoi, destruction NON vérifiée ($(printf '%s' "$e_" | cut -c1-160)) : la détruire à la main ($LOUEUR_CMD detruire vast $id_)"; exit 5 ;;
esac
