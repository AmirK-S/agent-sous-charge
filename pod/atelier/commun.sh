#!/usr/bin/env bash
# Outils communs des outils de l'atelier ×30 (installer.sh, servir.sh, qualite_calme.sh), chargés par « source ».
# Les mêmes fonctions que pod/seance-commune.sh (journal, étapes, arrêt par pid vérifié, ports), SANS son verrou de
# séance : les outils tournent sous la séance pod/x30-26b.sh (qui tient seance.pid), lancés par sa file de commandes.
# L'environnement de la séance (W, SEANCE, VTAU, CARTE, ports, échéance) est relu dans $W/atelier-env.sh, écrit par elle.
W="${W:-/workspace}"
[ -f "$W/atelier-env.sh" ] && source "$W/atelier-env.sh"
ATELIER_ICI="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
ICI="${ICI:-$(cd "$ATELIER_ICI/.." && pwd)}"; DEPOT="${DEPOT:-$(cd "$ICI/.." && pwd)}"
SEANCE="${SEANCE:-$W/seance}"; ETAPES="${ETAPES:-$SEANCE/etapes}"; VTAU="${VTAU:-$W/venv-tau}"
AT="$SEANCE/atelier"; mkdir -p "$AT" "$ETAPES"
CARTE="${CARTE:-nvidia-smi}"; PORT_VLLM="${PORT_VLLM:-8000}"; PORT_MCP="${PORT_MCP:-8765}"; A_SEC="${A_SEC:-0}"
FICHIER_ACTIVITE="${FICHIER_ACTIVITE:-$W/activite}"
journal() { echo "$(date -u +%Y-%m-%dT%H:%M:%SZ) atelier : $*" | tee -a "$SEANCE/seance.log" >> "$AT/atelier.log"; echo "$*" >&2; }
fait() { [ -f "$ETAPES/$1.fait" ]; }
marquer() { date -u +%Y-%m-%dT%H:%M:%SZ > "$ETAPES/$1.fait"; rm -f "$ETAPES/$1.echec"; }
echouer() { echo "$2" > "$ETAPES/$1.echec"; journal "ÉCHEC $1 : $2"; }
actif() { touch "$FICHIER_ACTIVITE"; }
detache() { if command -v setsid >/dev/null 2>&1; then setsid "$@"; else "$@"; fi; }
py() { PYTHONPATH="$DEPOT" "$VTAU/bin/python" "$@"; }
sha() { (sha256sum "$1" 2>/dev/null || shasum -a 256 "$1" 2>/dev/null) | cut -c1-64; }
tuer_arbre() { local p; for p in $(pgrep -P "$1" 2>/dev/null); do tuer_arbre "$p"; done; kill "$1" 2>/dev/null; }
descendants() { local p; for p in $(pgrep -P "$1" 2>/dev/null); do descendants "$p"; echo "$p"; done; }
# l'échéance de la séance (écrite une fois par pod/x30-26b.sh) : refus de tout ce qui ne finirait pas avant elle
reste_s() { "$VTAU/bin/python" -c "import json, sys, time; print(int(json.load(open(sys.argv[1]))['fin_seance'] - time.time()))" "$SEANCE/echeance.json" 2>/dev/null || echo 0; }
tient_min() {   # tient_min <minutes> <quoi> : assez de temps avant la fin de l'atelier ?
  local r; r=$(reste_s)
  [ "$r" -ge $(( $1 * 60 )) ] && return 0
  journal "$2 : REFUSÉ faute de temps ($((r / 60)) min avant la fin de l'atelier, $1 demandées)"; return 1
}
# la mémoire utilisée de la carte (Mio) ; à sec, 0 si aucune fausse instance ne vit
memoire_carte_mio() {
  # (Sol, passe 2 du DAgger, 24/11) borné : une lecture qui ne rend pas en 20 s rend vide, que chaque appelant lit comme
  # « carte non libre » (refus, jamais une attente sans fin)
  if [ "$CARTE" = nvidia-smi ]; then timeout -k 5 "${SMI_TIMEOUT_S:-20}" nvidia-smi --query-gpu=memory.used --format=csv,noheader,nounits 2>/dev/null | head -1 | tr -d '[:space:]'
  else
    local n=0 p g
    [ -f "$W/faux-carte.txt" ] && while read -r p g; do kill -0 "$p" 2>/dev/null && n=1; done < "$W/faux-carte.txt"
    [ "$n" = 1 ] && echo 30000 || echo 0
  fi
}
arreter_arbre() {   # tous les arbres, leur fin vérifiée (60 s), puis la mémoire de la carte (< 2 048 Mio, 60 s)
  local tous="" p vivants m
  for p in "$@"; do [ -n "$p" ] && tous="$tous $(descendants "$p") $p"; done
  for p in "$@"; do [ -n "$p" ] && tuer_arbre "$p"; done
  for _ in $(seq 60); do
    vivants=0; for p in $tous; do kill -0 "$p" 2>/dev/null && vivants=1; done
    [ "$vivants" = 0 ] && break; sleep 1
  done
  if [ "$vivants" != 0 ]; then
    for p in $tous; do kill -KILL "$p" 2>/dev/null; done; sleep 2
    for p in $tous; do kill -0 "$p" 2>/dev/null && { echo "processus encore vivant : $p" >&2; return 1; }; done
  fi
  # (Sol, passe 3 du DAgger, 24/11) 60 s d'horloge en tout, pas 60 lectures : une lecture bloquée (bornée à 20 s) ne
  # multiplie pas l'attente
  local fin_m=$(( $(date +%s) + 60 ))
  while [ "$(date +%s)" -lt "$fin_m" ]; do
    m=$(memoire_carte_mio); case "$m" in ''|*[!0-9]*) ;; *) [ "$m" -lt 2048 ] && return 0 ;; esac; sleep 1
  done
  echo "mémoire de la carte non libérée (${m:-?} Mio)" >&2; return 1
}
port_occupe() {
  curl --connect-timeout 1 --max-time 1 -s -o /dev/null "http://127.0.0.1:$1/health" && return 0
  "$VTAU/bin/python" - "$1" <<'PORT'
import socket, sys
p = int(sys.argv[1])
with socket.socket() as s:
    s.settimeout(1)
    if s.connect_ex(("127.0.0.1", p)) == 0:
        sys.exit(0)
with socket.socket() as s:
    s.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
    try:
        s.bind(("127.0.0.1", p))
    except OSError:
        sys.exit(0)
sys.exit(1)
PORT
}
# un seul utilisateur de la carte à la fois (balayage, qualité au calme, quantification, service, essai). (deuxième
# relecture de Sol du 18/11, P0-2) un verrou NOYAU : flock sur le fichier $AT/carte.verrou, pris sur le descripteur 9 et
# tenu jusqu'à la sortie du détenteur (le noyau le rend, même s'il meurt) ; `flock -n` sur la machine, fcntl.flock par
# pod/atelier/verrou.py sur le Mac (pas de `flock`). Les appels imbriqués héritent du descripteur (X30_VERROU_TENU=1,
# X30_VERROU_FD) et le revérifient ; les processus détachés de longue vie ne le reçoivent jamais (sans_verrou).
VERROU="$AT/carte.verrou"
verrou_fd() {   # verrou_fd <descripteur ouvert> : prend (ou confirme) le verrou sur ce descripteur
  if command -v flock > /dev/null 2>&1; then flock -n "$1"; else "$VTAU/bin/python" "$ATELIER_ICI/verrou.py" tenir "$1"; fi
}
prendre_verrou() {
  local nom="$1"
  if [ "${X30_VERROU_TENU:-}" = 1 ] && [ -n "${X30_VERROU_FD:-}" ] && { true >&"$X30_VERROU_FD"; } 2>/dev/null && verrou_fd "$X30_VERROU_FD"; then
    return 0   # imbriqué : le parent tient le verrou et nous a passé son descripteur
  fi
  exec 9>>"$VERROU"
  if ! verrou_fd 9; then
    exec 9>&-
    journal "$nom : REFUS : la carte est prise par $(cat "$VERROU.qui" 2>/dev/null || echo inconnu)"; return 1
  fi
  export X30_VERROU_TENU=1 X30_VERROU_FD=9
  echo "$nom ($$)" > "$VERROU.qui"
}
liberer_verrou() { :; }   # le noyau rend le verrou à la fermeture du descripteur (sortie du détenteur)
# sans_verrou <commande…> : une commande détachée de longue vie, sans le descripteur du verrou ni son annonce
sans_verrou() {
  ( exec 9>&-; [ -n "${X30_VERROU_FD:-}" ] && [ "$X30_VERROU_FD" != 9 ] && eval "exec ${X30_VERROU_FD}>&-"
    unset X30_VERROU_TENU X30_VERROU_FD; exec "$@" )
}
attendre_ports_libres() {
  local p fin
  for p in "$@"; do
    fin=$(( $(date +%s) + 60 ))
    while port_occupe "$p"; do [ "$(date +%s)" -ge "$fin" ] && { echo "port $p encore occupé" >&2; return 1; }; sleep 1; done
  done
}
