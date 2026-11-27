#!/usr/bin/env bash
# Le plafond épinglé puis sa confirmation A/B/B/A (21/11/2026 ; page : pod/page-depense-plafond-epinglage.md ; règles :
# charge/plafond_epinglage.py), une seule commande de l'atelier (pod/atelier/sur-machine.sh, ou le pilote automatique :
# AUTO_SCRIPT=pod/atelier/plafond-epinglage.sh) :
#   1. la grille pod/atelier/grilles/plafond-epinglage.yaml (ajoutée si absente), jouée par balayer.py tourner : la
#      recherche (E à 707, puis 813 ou 659), puis l'A/B/B/A au palier tenu, chaque passage contrôlé ; ses durées (chauffe
#      360 s, fenêtre 300 s) posées par le code lui-même (charge/jonction_essai.py, durees_essai), reprise comprise ;
#   2. le tableau ;
#   3. la FERMETURE de l'atelier dès que la mesure a rendu son verdict (une ligne « plafond_epingle » écrite) : sinon
#      l'atelier attendrait 30 min sans commande (≈ 0,8 $) avant de fermer seul. Rien n'est fermé si le balayage n'a pas
#      tourné (verrou de la carte refusé, code 3) : une relance de ce script reprend au passage suivant.
set -uo pipefail
source "$(cd "$(dirname "$0")" && pwd)/commun.sh"
G="${PLAFOND_GRILLE:-$ATELIER_ICI/grilles/plafond-epinglage.yaml}"
B() { PYTHONPATH="$DEPOT" "$VTAU/bin/python" "${BALAYER_PY:-$ATELIER_ICI/balayer.py}" "$@"; }   # BALAYER_PY : les tests seulement
n=$("$VTAU/bin/python" -c "import sys, yaml; print(yaml.safe_load(open(sys.argv[1]))['nom'])" "$G" 2>/dev/null) || { journal "plafond épinglé : grille illisible ($G)"; exit 2; }
journal "plafond épinglé : 1. grille $(basename "$G") (recherche puis A/B/B/A)"
grep -qsx "nom: $n" "$AT"/grilles/*.yaml || B ajouter "$G" || { journal "plafond épinglé : grille refusée"; exit 2; }
# (relecture de Sol du 21/11, point 6) « tourner » rend 0 aussi quand un AUTRE balayage tourne déjà : la fermeture n'est
# demandée que pour un verdict écrit PAR CE balayage (une ligne « plafond_epingle » postérieure à son départ) et quand plus
# aucun balayage ne tourne (balayer.pid absent) ; jamais sur une ancienne ligne
debut=$(date +%s)
B tourner; c=$?
journal "plafond épinglé : balayage fini (code $c) ; 2. tableau"
B tableau
verdict_neuf() {
  PYTHONPATH="$DEPOT" "$VTAU/bin/python" - "$AT/resultats.jsonl" "$debut" <<'EOF'
import json, sys
n = 0
for l in open(sys.argv[1]) if __import__("os").path.exists(sys.argv[1]) else []:
    try:
        d = json.loads(l)
    except ValueError:
        continue
    n += d.get("type") == "plafond_epingle" and int(d.get("t") or 0) >= int(sys.argv[2])
sys.exit(0 if n else 1)
EOF
}
if [ "$c" = 0 ] && [ ! -f "$AT/balayer.pid" ] && verdict_neuf; then
  journal "plafond épinglé : 3. verdict écrit : fermeture de l'atelier"
  printf '%s\n' "plafond épinglé fini (pod/atelier/plafond-epinglage.sh)" > "$AT/FERMER"
  exit 0
fi
journal "plafond épinglé : aucun verdict écrit (balayage code $c) : l'atelier reste ouvert, relancer ce script pour reprendre"
exit 3
