#!/usr/bin/env bash
# La location commune du 20/11/2026 (page : pod/page-depense-porte0-epinglage.md ; oui d'Amir : « Oui, même location ») :
# la porte 0 du moonshot D'ABORD, puis l'épinglage de la jonction, en séquence, dans la même séance, une seule commande de
# l'atelier (pod/atelier/sur-machine.sh, ou le pilote automatique : AUTO_SCRIPT=pod/atelier/porte0-epinglage.sh) :
#   1. la grille de la porte 0 (ajoutée si absente), jouée jusqu'au bout (balayer.py tourner, sans témoin de clôture :
#      elle attend les candidats installés en fond, puis les joue ; chauffe adaptative par défaut) ;
#   2. la grille de l'épinglage (ajoutée seulement après : jamais jouée avant la fin de la porte 0), avec SA chauffe de 360 s
#      et sa fenêtre de 300 s, posées par charge/jonction_essai.py lui-même (une relance les garde) ;
#      charge/jonction_essai.py arrête d'abord les moteurs (vérifié), attend la carte libre et refroidie (≤ 70 °C) ;
#   3. le tableau. Le temps : chaque étape refuse ce qui ne finirait pas avant la fermeture de l'atelier.
# Reprenable : une grille déjà ajoutée ne l'est pas deux fois, une configuration finie n'est pas rejouée.
set -uo pipefail
source "$(cd "$(dirname "$0")" && pwd)/commun.sh"
G0="${PORTE0_GRILLE:-$ATELIER_ICI/grilles/porte0-moonshot.yaml}"
G1="${EPINGLAGE_GRILLE:-$ATELIER_ICI/grilles/epinglage-jonction.yaml}"
B() { PYTHONPATH="$DEPOT" "$VTAU/bin/python" "${BALAYER_PY:-$ATELIER_ICI/balayer.py}" "$@"; }   # BALAYER_PY : les tests seulement
deja() {   # deja <grille> : une grille de ce nom est-elle déjà dans l'atelier ?
  local n; n=$("$VTAU/bin/python" -c "import sys, yaml; print(yaml.safe_load(open(sys.argv[1]))['nom'])" "$1" 2>/dev/null) || return 1
  grep -qsx "nom: $n" "$AT"/grilles/*.yaml
}
journal "location commune : 1. porte 0 du moonshot ($(basename "$G0"))"
deja "$G0" || B ajouter "$G0" || { journal "location commune : grille de la porte 0 refusée"; exit 2; }
B tourner; c0=$?
if [ -f "$AT/FERMER" ] || [ -f "$AT/ARRET_BALAYAGE" ]; then journal "location commune : arrêt demandé, épinglage non joué"; exit 0; fi
# (relecture de Sol du 20/11, P0) la seconde grille seulement après une porte 0 FINIE : balayage sorti sans erreur (un refus
# du verrou de la carte rend 3) ET chaque configuration de la porte 0 close (fini, refusée ou sautée) ; sinon rien n'est
# ajouté (la porte 0 se reprend en relançant ce script)
ouvertes=$(PYTHONPATH="$DEPOT" "$VTAU/bin/python" -m charge.porte0_close "$G0" "$AT" 2>&1) || ouvertes="illisible ($ouvertes)"
if [ "$c0" != 0 ] || [ -n "$ouvertes" ]; then
  journal "location commune : porte 0 NON FINIE (balayage code $c0 ; configurations encore ouvertes : ${ouvertes:-aucune}) : épinglage non ajouté"
  exit 3
fi
journal "location commune : porte 0 finie (toutes ses configurations closes) ; 2. épinglage de la jonction ($(basename "$G1"))"
deja "$G1" || B ajouter "$G1" || { journal "location commune : grille de l'épinglage refusée"; exit 2; }
# ses durées (chauffe 360 s, fenêtre 300 s) sont posées par l'essai alterné lui-même (charge/jonction_essai.py,
# durees_essai), reprise comprise : rien à poser ici
B tourner; c1=$?
journal "location commune : épinglage fini (code $c1) ; 3. tableau"
B tableau
