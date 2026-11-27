#!/usr/bin/env bash
# Garde-fou indépendant du suivi côté Mac (lancé par essai-h100-mac.sh, un par séance) :
#   bash pod/garde-mac.sh <DEST de la séance> <pid du suivi>
# Toutes les 30 s, il lit le battement du suivi ($DEST.battement). S'il ne bouge plus depuis 5 min (GARDE_DELAI_S), ou
# si le suivi est mort sans avoir fini ($DEST.termine absent), il prend le relais : arrêt du suivi figé et de ses
# descendants, puis le même script relancé avec --suivre-seulement (rien n'est renvoyé ni relancé sur la machine) ; ce
# relais fait les copies, la copie finale vérifiée et la destruction. Il s'arrête dès que $DEST.termine existe.
# (atelier ×N, 19/11 : la copie finale de 333 Mo à ≈ 255 Ko/s a été coupée après 305 s sans battement, code 143) les
# octets d'une copie en cours comptent comme un progrès : $DEST.progres-copie (« <octets reçus> <attendus> <époque du
# dernier octet reçu> », écrit par charge/pod/archive_flux.py) ; cette époque vaut un battement ; une copie immobile
# garde la sienne et laisse vieillir l'âge.
set -u
DEST="$1"; SUIVI="$2"
ICI="$(cd "$(dirname "$0")" && pwd)"
DELAI="${GARDE_DELAI_S:-300}"; PAS="${GARDE_PAS_S:-30}"
dire() { echo "$(date +%H:%M:%S) garde : $*" | tee -a "$DEST.log"; }
arbre() { local p; for p in $(pgrep -P "$1" 2>/dev/null); do arbre "$p"; done; echo "$1"; }
while true; do
  sleep "$PAS"
  [ -f "$DEST.termine" ] && exit 0
  vu=$(cat "$DEST.battement" 2>/dev/null)
  # Une valeur vide ou illisible ne déclenche jamais la garde (11/11 : « date +%s > fichier » vide le fichier avant
  # d'écrire ; lu à cet instant, il rendait "" et l'âge valait la date Unix entière, d'où un relais à tort). On note la
  # valeur, et l'on se fie à la date du fichier ; sans elle non plus, la garde attend le tour suivant.
  case "$vu" in
    ''|*[!0-9]*)
      m=$(stat -f %m "$DEST.battement" 2>/dev/null || stat -c %Y "$DEST.battement" 2>/dev/null)
      if kill -0 "$SUIVI" 2>/dev/null; then
        case "$m" in
          ''|*[!0-9]*) dire "battement illisible (« $vu ») et sans date de fichier : noté, pas de relais à ce tour"; continue ;;
          *) dire "battement illisible (« $vu ») : noté ; la date du fichier fait foi ($m)"; vu="$m" ;;
        esac
      else
        vu=0   # le suivi est mort : le relais se fait de toute façon
      fi ;;
  esac
  # la copie en cours : l'heure de son dernier octet reçu vaut un battement (une valeur illisible : ignorée)
  t_o=""; read -r _ _ t_o < "$DEST.progres-copie" 2>/dev/null
  case "$t_o" in ''|*[!0-9]*) ;; *) [ "$t_o" -gt "$vu" ] && [ "$t_o" -le "$(date +%s)" ] && vu="$t_o" ;; esac
  age=$(( $(date +%s) - vu ))
  if kill -0 "$SUIVI" 2>/dev/null && [ "$age" -lt "$DELAI" ]; then continue; fi
  if kill -0 "$SUIVI" 2>/dev/null; then
    dire "le suivi ne progresse plus depuis $age s : je prends le relais"
    tous=$(arbre "$SUIVI"); kill -TERM $tous 2>/dev/null; sleep 3; kill -KILL $tous 2>/dev/null
  else
    dire "le suivi s'est arrêté sans finir : je prends le relais"
  fi
  [ -f "$DEST.termine" ] && exit 0
  eval "set -- $(cat "$DEST.args")"
  export GARDE_RELAIS=1 GARDE_NIVEAU=$(( ${GARDE_NIVEAU:-0} + 1 ))
  unset BLOCAGE_TEST_S
  if [ -n "${GARDE_COMMANDE:-}" ]; then exec bash -c "$GARDE_COMMANDE \"\$@\"" relais "$@" --suivre-seulement; fi   # tests
  exec bash "$ICI/essai-h100-mac.sh" "$@" --suivre-seulement
done
