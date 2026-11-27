#!/usr/bin/env bash
# Détruit une machine LOUÉE sur laquelle RIEN n'a tourné (l'autre H100 d'une paire dont le test de chaleur a échoué, relecture
# de Sol du 22/11, 2e passe) et ne l'affirme qu'après vérification par l'API : état Vast « absente ». Aucune copie finale à
# garder, donc destruction permise ; ne JAMAIS l'appeler pour une machine qui a produit des données.
#   bash pod/detruire-machine-verifiee.sh <fichier de la location> <étiquette>
# Code 0 : détruite, vérifié. Code 1 : destruction NON vérifiée (ALERTE sur stderr : à détruire à la main).
# Variables de test : LOUEUR_CMD, DESTRUCTION_ATTENTE_S. Compatible bash 3.2.
set -uo pipefail
ICI="$(cd "$(dirname "$0")" && pwd)"
LOC="${1:?fichier de la location}"; ETIQ="${2:-machine}"
LOUEUR_CMD="${LOUEUR_CMD:-python3 $ICI/loueur_outils.py}"
dire() { echo "$(date +%H:%M:%S) $ETIQ : $*" >&2; }
id_=$(python3 -c "import json, sys; print(json.load(open(sys.argv[1])).get('id', ''))" "$LOC" 2>/dev/null)
if [ -z "$id_" ]; then dire "ALERTE : destruction non vérifiée, identifiant de l'instance illisible dans $LOC : la détruire à la main"; exit 1; fi
# shellcheck disable=SC2086
$LOUEUR_CMD detruire vast "$id_"
e_=""; fin_=$(( $(date +%s) + ${DESTRUCTION_ATTENTE_S:-120} ))
while r_=$(( fin_ - $(date +%s) )); [ "$r_" -gt 0 ]; do
  # shellcheck disable=SC2086
  e_=$(timeout "$(( r_ < 30 ? r_ : 30 ))" $LOUEUR_CMD etat vast "$id_" 2>&1); case "$e_" in *'"etat": "absente"'*) break ;; esac
  r_=$(( fin_ - $(date +%s) )); [ "$r_" -gt 0 ] && sleep "$(( r_ < 5 ? r_ : 5 ))"
done
case "$e_" in
  *'"etat": "absente"'*) dire "machine $id_ détruite (vérifié : état absente)"; exit 0 ;;
  *) dire "ALERTE : machine $id_ destruction non vérifiée ($(printf '%s' "$e_" | cut -c1-160)) : la détruire à la main ($LOUEUR_CMD detruire vast $id_)"; exit 1 ;;
esac
