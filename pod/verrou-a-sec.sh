#!/usr/bin/env bash
# Verrou des répétitions à sec, chargé par « source » : elles se servent toutes des mêmes ports sur le Mac (faux vLLM
# 8000, serveur MCP 8765) ; deux à la fois se faussent l'une l'autre (09/11, 17:06 et 17:09 : « paliers [] »).
# prendre_verrou_a_sec <nom> : prend le verrou, ou s'arrête (code 3) avec un message clair si une autre répétition
# tourne. Les processus lancés ensuite par la même répétition héritent de A_SEC_VERROU (le verrou est déjà tenu).
VERROU_A_SEC="${VERROU_A_SEC:-$HOME/.cache/agent-sous-charge/a-sec.verrou}"
prendre_verrou_a_sec() {
  [ -n "${A_SEC_VERROU:-}" ] && return 0
  mkdir -p "$(dirname "$VERROU_A_SEC")"
  if ! ( set -o noclobber; echo "$$ $1 $(date '+%H:%M:%S')" > "$VERROU_A_SEC" ) 2>/dev/null; then
    read -r p nom heure < "$VERROU_A_SEC" 2>/dev/null
    if [ -n "${p:-}" ] && kill -0 "$p" 2>/dev/null; then
      echo "RÉPÉTITION À SEC REFUSÉE : une autre tourne déjà ($nom, processus $p, depuis $heure) ; elles partagent les ports 8000 et 8765 du Mac. Attendre sa fin (ou la tuer : kill $p)." >&2
      exit 3
    fi
    echo "verrou des répétitions à sec abandonné par le processus ${p:-?} ($nom) : repris" >&2
    rm -f "$VERROU_A_SEC"
    ( set -o noclobber; echo "$$ $1 $(date '+%H:%M:%S')" > "$VERROU_A_SEC" ) 2>/dev/null || { echo "verrou pris entre-temps : répétition refusée" >&2; exit 3; }
  fi
  export A_SEC_VERROU=$$
  [ "${2:-}" = sans-trap ] || trap liberer_verrou_a_sec EXIT
}
liberer_verrou_a_sec() { [ "$(cut -d" " -f1 "$VERROU_A_SEC" 2>/dev/null)" = "$$" ] && rm -f "$VERROU_A_SEC"; return 0; }
