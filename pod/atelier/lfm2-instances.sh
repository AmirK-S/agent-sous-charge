#!/usr/bin/env bash
# L'essai de LFM2 à 3 puis 4 instances sous MPS (21/11/2026 ; page : pod/page-depense-lfm2-instances.md ; grille :
# pod/atelier/grilles/lfm2-instances.yaml), une seule commande de l'atelier (pod/atelier/sur-machine.sh, ou le pilote
# automatique : AUTO_SCRIPT=pod/atelier/lfm2-instances.sh) :
#   1. la grille (ajoutée si absente), jouée par balayer.py tourner : le témoin d'ouverture du 26B, l'attente de LFM2
#      installé en fond (pod/atelier/candidats.sh), puis x3 à 963, puis x4 à 963 seulement si x3 n'a pas passé ;
#   2. le tableau ;
#   3. le bilan par configuration (charge/porte0_close.py --bilan : verdict, refus, sautée ou non jouée), puis la FERMETURE
#      de l'atelier dès que la séance ne peut plus avancer : balayage sorti sans erreur et plus aucun balayage en cours
#      (balayer.pid absent), toutes les configurations closes ou le reste refusé par le temps (écrit au bilan) ; sinon
#      l'atelier attendrait 30 min sans commande (≈ 0,8 $). Rien n'est fermé sur un refus du verrou de la carte (code 3)
#      ou si un autre balayage tourne : une relance de ce script reprend là.
set -uo pipefail
source "$(cd "$(dirname "$0")" && pwd)/commun.sh"
G="${LFM2_GRILLE:-$ATELIER_ICI/grilles/lfm2-instances.yaml}"
B() { PYTHONPATH="$DEPOT" "$VTAU/bin/python" "${BALAYER_PY:-$ATELIER_ICI/balayer.py}" "$@"; }   # BALAYER_PY : les tests seulement
n=$("$VTAU/bin/python" -c "import sys, yaml; print(yaml.safe_load(open(sys.argv[1]))['nom'])" "$G" 2>/dev/null) || { journal "lfm2 instances : grille illisible ($G)"; exit 2; }
journal "lfm2 instances : 1. grille $(basename "$G") (témoin du 26B, puis LFM2 x3 à 963, puis x4 si x3 n'a pas passé)"
grep -qsx "nom: $n" "$AT"/grilles/*.yaml || B ajouter "$G" || { journal "lfm2 instances : grille refusée"; exit 2; }
B tourner; c=$?
journal "lfm2 instances : balayage fini (code $c) ; 2. tableau"
B tableau
ouvertes=$(PYTHONPATH="$DEPOT" "$VTAU/bin/python" -m charge.porte0_close "$G" "$AT" 2>&1) || ouvertes="illisible ($ouvertes)"
# (relecture de Sol du 21/11, point 8) le bilan par configuration, jouée ou non (verdict, refus, sautée, non jouée)
PYTHONPATH="$DEPOT" "$VTAU/bin/python" -m charge.porte0_close "$G" "$AT" --bilan > "$AT/bilan-$n.txt" 2>&1
while IFS= read -r l_; do journal "lfm2 instances : BILAN : $l_"; done < "$AT/bilan-$n.txt"
# (relecture de Sol, bloquant 2) un balayage sorti sans erreur et plus aucun balayage en cours : la séance ne peut plus
# avancer (tout est clos, ou le reste a été refusé par le temps ou un arrêt) : fermeture, les non jouées écrites au bilan
if [ "$c" = 0 ] && [ ! -f "$AT/balayer.pid" ]; then
  if [ -n "$ouvertes" ]; then journal "lfm2 instances : 3. non jouées (temps ou arrêt) : $ouvertes ; fermeture de l'atelier"
  else journal "lfm2 instances : 3. toutes les configurations closes : fermeture de l'atelier"; fi
  printf '%s\n' "lfm2 instances fini (pod/atelier/lfm2-instances.sh)${ouvertes:+ ; non jouées : $ouvertes}" > "$AT/FERMER"
  exit 0
fi
journal "lfm2 instances : NON FINI (balayage code $c$( [ -f "$AT/balayer.pid" ] && echo " ; un autre balayage tourne") ; configurations encore ouvertes : ${ouvertes:-aucune}) : l'atelier reste ouvert, relancer ce script pour reprendre"
exit 3
