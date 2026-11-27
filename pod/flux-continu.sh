#!/usr/bin/env bash
# Flux continu d'un journal de la machine vers le Mac (lancé par essai-h100-mac.sh, un par journal) :
#   bash pod/flux-continu.sh <chemin sous W sur la machine> <fichier local>
# Il suit le fichier par SSH (« tail -c +N -F ») et l'ajoute au fichier local ; après une coupure, il se reconnecte et
# reprend à l'octet N = taille locale + 1 : rien n'est perdu ni doublé. Une machine qui disparaît n'emporte que ce qui
# n'a pas encore traversé le réseau : quelques secondes, une minute au plus le temps que SSH voie la coupure
# (ServerAliveInterval 15 × 4).
# Environnement : FLUX_W (dossier de travail sur la machine), FLUX_FIN (fichier dont l'apparition arrête le flux),
# FLUX_SSH (commande SSH complète jusqu'à l'hôte, déjà protégée par printf %q) ; à sec : FLUX_A_SEC=1 (fichier local),
# COUPURE (fichier qui simule une coupure SSH).
set -u
REL="$1"; LOCAL="$2"
W="${FLUX_W:?}"; FIN="${FLUX_FIN:?}"
mkdir -p "$(dirname "$LOCAL")"; touch "$LOCAL"
coupe() {  # à sec : coupure simulée, ou machine « arrêtée » par sa minuterie
  { [ -n "${COUPURE:-}" ] && [ -f "$COUPURE" ]; } || { [ -n "${FLUX_ARRET:-}" ] && [ -f "$FLUX_ARRET" ] && grep -q "^arret" "$FLUX_ARRET"; }
}
une_fois() {  # écrit sur la sortie à partir de l'octet $1 jusqu'à la coupure
  if [ "${FLUX_A_SEC:-0}" = 1 ]; then
    coupe && { sleep 2; return 255; }
    tail -c "+$1" -F "$W/$REL" 2>/dev/null & local t=$!
    while kill -0 "$t" 2>/dev/null; do
      if coupe || [ -f "$FIN" ]; then kill "$t" 2>/dev/null; break; fi
      sleep 1
    done
    wait "$t" 2>/dev/null; return 0
  fi
  eval "$FLUX_SSH \"tail -c +$1 -F $W/$REL 2>/dev/null\""
}
trap 'pkill -P $$ 2>/dev/null' EXIT
while [ ! -f "$FIN" ]; do
  une_fois "$(( $(wc -c < "$LOCAL" | tr -d ' ') + 1 ))" >> "$LOCAL"
  [ -f "$FIN" ] || sleep 5
done
