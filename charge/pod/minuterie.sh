#!/usr/bin/env bash
# Minuterie dans la machine louée (protocole v5 §11, relecture de Fable I10).
#
# Supprime la machine toute seule, sans le Mac ni SkyPilot, dès que l'une de ces deux conditions est vraie :
#   - la séance dure plus que DUREE_MAX_MIN (comptée depuis le lancement de la minuterie) ;
#   - aucune requête depuis INACTIVITE_MIN minutes (15 par défaut) ;
#   - FIN_ABSOLUE_EPOCH (clôture v9, facultatif) : l'heure, en secondes Unix, où la machine doit être DÉTRUITE au plus
#     tard (comptée par la séance depuis le début de la facturation) ; la fin de séance est demandée assez tôt pour que
#     l'attente de la copie (ATTENTE_COPIE_MAX_S) et la destruction (DESTRUCTION_S) y tiennent, et une minuterie
#     relancée à la reprise garde cette heure au lieu de repartir pour DUREE_MAX_MIN.
# MINUTERIE_SANS_COPIE=detruire (clôture) : sans copie confirmée, la machine est DÉTRUITE (les copies périodiques du Mac,
# toutes les 5 min, ont l'essentiel) au lieu d'être arrêtée avec son disque, qui reste facturé.
# « Requête » : les compteurs de vLLM bougent (requêtes finies, tokens), ou des requêtes sont en cours ou en
# attente, ou le fichier FICHIER_ACTIVITE a été touché (le script de séance le touche pendant les
# téléchargements et les démarrages ; Amir peut faire `touch` à la main).
#
# Le loueur est reconnu tout seul (LOUEUR=vast|runpod pour forcer) :
#   - Vast.ai : l'instance reçoit CONTAINER_ID et CONTAINER_API_KEY, une clé propre à l'instance qui peut l'arrêter
#     ou la détruire (docs.vast.ai/documentation/instances/docker-environment). On la DÉTRUIT : un arrêt laisse le
#     stockage facturé (docs.vast.ai, FAQ instances). Dans l'ordre :
#       1. DELETE https://console.vast.ai/api/v0/instances/$CONTAINER_ID, « Authorization: Bearer $CONTAINER_API_KEY »,
#          réponse attendue {"success": true} (docs.vast.ai/api-reference/instances/destroy-instance) ;
#       2. vastai destroy instance $CONTAINER_ID --api-key $CONTAINER_API_KEY (si la CLI est là) ;
#       3. en dernier recours, vastai stop instance (la carte s'arrête, le disque reste facturé).
#   - Runpod : RUNPOD_POD_ID et RUNPOD_API_KEY. Dans l'ordre : runpodctl remove pod, l'API REST
#     (DELETE https://rest.runpod.io/v1/pods/$RUNPOD_POD_ID), l'API GraphQL (podTerminate), puis runpodctl stop pod.
# Elle ne s'arrête jamais en silence : en cas d'échec, elle réessaie toutes les REESSAI_S secondes et l'écrit.
#
# Lancement au démarrage, détaché de toute session SSH :
#   DUREE_MAX_MIN=120 setsid nohup bash charge/pod/minuterie.sh >/workspace/minuterie.log 2>&1 &
# Test à sec sur le Mac (aucune suppression, la commande est remplacée) :
#   SIMULATION=1 DUREE_MAX_MIN=0.1 INACTIVITE_MIN=0.05 PERIODE_S=1 bash charge/pod/minuterie.sh
set -u

DUREE_MAX_MIN="${DUREE_MAX_MIN:-180}"
INACTIVITE_MIN="${INACTIVITE_MIN:-15}"
PERIODE_S="${PERIODE_S:-30}"
VLLM_URL="${VLLM_URL:-http://127.0.0.1:8000}"
FICHIER_ACTIVITE="${FICHIER_ACTIVITE:-/workspace/activite}"
FICHIER_ETAT="${FICHIER_ETAT:-/workspace/minuterie.etat}"
SIMULATION="${SIMULATION:-0}"
# Avant de supprimer : la raison en une ligne dans FICHIER_RAISON (le Mac le recopie chaque minute), puis une attente
# de DELAI_AVANT_SUPPRESSION_S secondes pour que cette ligne parte avant que la machine ne disparaisse (09/11 : la machine
# a disparu sans laisser de trace lisible).
FICHIER_RAISON="${FICHIER_RAISON:-}"
DELAI_AVANT_SUPPRESSION_S="${DELAI_AVANT_SUPPRESSION_S:-90}"
# Avant de supprimer (durée maximale ou inactivité), si FICHIER_FIN est donné : arrêter la séance (FICHIER_PID_SEANCE),
# écrire FIN (le Mac lance alors sa copie finale), et attendre FICHIER_COPIE_OK au plus ATTENTE_COPIE_MAX_S secondes.
# Le 09/11, la minuterie a supprimé la machine à sa durée maximale avec 2 h de journal sur son disque.
FICHIER_FIN="${FICHIER_FIN:-}"
FICHIER_COPIE_OK="${FICHIER_COPIE_OK:-}"
FICHIER_PID_SEANCE="${FICHIER_PID_SEANCE:-}"
ATTENTE_COPIE_MAX_S="${ATTENTE_COPIE_MAX_S:-600}"
FICHIER_SIMULATION="${FICHIER_SIMULATION:-/tmp/minuterie-suppression}"
# Les identifiants du loueur ne sont pas toujours dans une session SSH : on les reprend au processus 1 du conteneur.
ENVIRON_1="${PROC_ENVIRON:-/proc/1/environ}"
if [ -r "$ENVIRON_1" ]; then
  for v in CONTAINER_ID CONTAINER_API_KEY RUNPOD_POD_ID RUNPOD_API_KEY; do
    if [ -z "${!v:-}" ]; then
      val=$(tr '\0' '\n' < "$ENVIRON_1" | sed -n "s/^$v=//p" | head -1)
      [ -n "$val" ] && export "$v=$val"
    fi
  done
fi
POD="${RUNPOD_POD_ID:-}"
REESSAI_S="${REESSAI_S:-60}"
VAST_API="${VAST_API:-https://console.vast.ai/api/v0}"
RUNPOD_REST="${RUNPOD_REST:-https://rest.runpod.io/v1}"
if [ -z "${LOUEUR:-}" ]; then
  if [ -n "${CONTAINER_ID:-}" ] && [ -n "${CONTAINER_API_KEY:-}" ]; then LOUEUR=vast
  elif [ -n "$POD" ]; then LOUEUR=runpod
  else LOUEUR=inconnu; fi
fi
ID_MACHINE="${CONTAINER_ID:-$POD}"

maintenant() { date +%s; }
journal() { echo "$(date -u +%Y-%m-%dT%H:%M:%SZ) minuterie : $*"; }
en_secondes() { awk -v m="$1" 'BEGIN { printf "%d", m * 60 }'; }
mtime() {  # date de modification d'un fichier (GNU puis BSD), 0 s'il n'existe pas
  stat -c %Y "$1" 2>/dev/null || stat -f %m "$1" 2>/dev/null || echo 0
}

DEBUT=$(maintenant)
LIMITE=$(( DEBUT + $(en_secondes "$DUREE_MAX_MIN") ))
DESTRUCTION_S="${DESTRUCTION_S:-120}"
FIN_ABSOLUE_EPOCH="${FIN_ABSOLUE_EPOCH:-}"
if [ -n "$FIN_ABSOLUE_EPOCH" ]; then
  l=$(( FIN_ABSOLUE_EPOCH - ATTENTE_COPIE_MAX_S - DESTRUCTION_S ))
  [ "$l" -lt "$LIMITE" ] && LIMITE=$l
fi
INACTIF_S=$(en_secondes "$INACTIVITE_MIN")
DERNIERE_ACTIVITE=$DEBUT
ANCIENS_COMPTEURS=""

supprimer_vast() {
  rep=$(curl -s -m 20 -w '\n%{http_code}' -X DELETE -H "Authorization: Bearer $CONTAINER_API_KEY" \
        "$VAST_API/instances/$CONTAINER_ID")
  code=$(printf '%s' "$rep" | tail -n 1); corps=$(printf '%s' "$rep" | sed '$d')
  case "$code" in
    2*) case "$corps" in *'"success": true'*|*'"success":true'*) journal "détruite par l'API de Vast ($code)"; return 0 ;; esac ;;
  esac
  journal "API de Vast : HTTP $code ${corps:0:200}"
  if command -v vastai >/dev/null 2>&1 && vastai destroy instance "$CONTAINER_ID" --api-key "$CONTAINER_API_KEY"; then
    journal "détruite par vastai"; return 0
  fi
  if command -v vastai >/dev/null 2>&1 && vastai stop instance "$CONTAINER_ID" --api-key "$CONTAINER_API_KEY"; then
    journal "ARRÊTÉE seulement (le disque reste facturé) : destruction à finir à la main"
  fi
  return 1
}

supprimer_runpod() {
  if command -v runpodctl >/dev/null 2>&1 && runpodctl remove pod "$POD"; then
    journal "supprimé par runpodctl"; return 0
  fi
  if [ -n "${RUNPOD_API_KEY:-}" ]; then
    code=$(curl -s -o /dev/null -w '%{http_code}' -m 20 -X DELETE -H "Authorization: Bearer $RUNPOD_API_KEY" \
           "$RUNPOD_REST/pods/$POD")
    case "$code" in 2*) journal "supprimé par l'API REST ($code)"; return 0 ;; esac
    journal "API REST : HTTP $code"
    rep=$(curl -s -m 20 -H 'Content-Type: application/json' -H "Authorization: Bearer $RUNPOD_API_KEY" \
          -d "{\"query\":\"mutation { podTerminate(input: {podId: \\\"$POD\\\"}) }\"}" https://api.runpod.io/graphql)
    case "$rep" in *'"errors"'*|'') journal "GraphQL : échec ${rep:0:200}" ;; *) journal "supprimé par GraphQL"; return 0 ;; esac
  fi
  if command -v runpodctl >/dev/null 2>&1 && runpodctl stop pod "$POD"; then
    journal "ARRÊTÉ seulement (le disque reste facturé) : suppression à finir à la main"
  fi
  return 1
}

arreter_vast() {
  local rep code corps
  rep=$(curl -s -m 20 -w '\n%{http_code}' -X PUT -H "Authorization: Bearer $CONTAINER_API_KEY" -H 'Content-Type: application/json' \
        -d '{"state": "stopped"}' "$VAST_API/instances/$CONTAINER_ID")
  code=$(printf '%s' "$rep" | tail -n 1); corps=$(printf '%s' "$rep" | sed '$d')
  case "$code" in 2*) case "$corps" in *'"success": true'*|*'"success":true'*) journal "arrêtée par l'API de Vast ($code)"; return 0 ;; esac ;; esac
  journal "API de Vast (arrêt) : HTTP $code ${corps:0:200}"
  command -v vastai >/dev/null 2>&1 && vastai stop instance "$CONTAINER_ID" --api-key "$CONTAINER_API_KEY" && { journal "arrêtée par vastai"; return 0; }
  return 1
}
arreter_runpod() {
  if command -v runpodctl >/dev/null 2>&1 && runpodctl stop pod "$POD"; then journal "arrêté par runpodctl"; return 0; fi
  if [ -n "${RUNPOD_API_KEY:-}" ]; then
    local code; code=$(curl -s -o /dev/null -w '%{http_code}' -m 20 -X POST -H "Authorization: Bearer $RUNPOD_API_KEY" "$RUNPOD_REST/pods/$POD/stop")
    case "$code" in 2*) journal "arrêté par l'API REST ($code)"; return 0 ;; esac
    journal "API REST (arrêt) : HTTP $code"
  fi
  return 1
}
arreter_machine() {  # l'arrêt ; s'il échoue cinq fois, la destruction (jamais une machine qui reste allumée)
  if [ "$SIMULATION" = "1" ]; then
    echo "arret : $1" > "$FICHIER_SIMULATION"
    journal "SIMULATION : arrêt non fait, écrit dans $FICHIER_SIMULATION"
    exit 0
  fi
  local essai
  for essai in 1 2 3 4 5; do
    case "$LOUEUR" in
      vast) arreter_vast && exit 0 ;;
      runpod) arreter_runpod && exit 0 ;;
    esac
    journal "ÉCHEC de l'arrêt (essai $essai) ; nouvel essai dans $REESSAI_S s"
    sleep "$REESSAI_S"
  done
  journal "l'arrêt échoue : destruction, pour que la dépense ne s'emballe pas"
}

arbre() { local p; for p in $(pgrep -P "$1" 2>/dev/null); do arbre "$p"; done; echo "$1"; }
arreter_seance() {  # le script de séance et tous ses descendants (générateur, vLLM) : les journaux cessent de grossir
  [ -n "$FICHIER_PID_SEANCE" ] && [ -f "$FICHIER_PID_SEANCE" ] || return 0
  local pid; pid=$(cat "$FICHIER_PID_SEANCE")
  kill -0 "$pid" 2>/dev/null || return 0
  journal "arrêt de la séance (processus $pid et descendants) avant FIN"
  local tous; tous=$(arbre "$pid")
  kill -TERM $tous 2>/dev/null
  for _ in $(seq 20); do kill -0 "$pid" 2>/dev/null || break; sleep 1; done
  kill -KILL $tous 2>/dev/null
  return 0
}

supprimer() {
  raison="$1"
  journal "suppression de la machine ${ID_MACHINE:-?} ($LOUEUR) : $raison"
  if [ -n "$FICHIER_RAISON" ]; then
    if [ -n "$FICHIER_FIN" ]; then
      echo "$(date -u +%Y-%m-%dT%H:%M:%SZ) minuterie : fin de séance demandée pour ${ID_MACHINE:-?} ($LOUEUR) : $raison ; FIN, puis copie attendue ${ATTENTE_COPIE_MAX_S} s au plus" >> "$FICHIER_RAISON"
    else
      echo "$(date -u +%Y-%m-%dT%H:%M:%SZ) minuterie : suppression de ${ID_MACHINE:-?} ($LOUEUR) dans ${DELAI_AVANT_SUPPRESSION_S} s : $raison" >> "$FICHIER_RAISON"
    fi
  fi
  if [ -n "$FICHIER_FIN" ]; then
    arreter_seance
    touch "$FICHIER_FIN"
    journal "FIN écrite ; attente de la copie finale du Mac (au plus ${ATTENTE_COPIE_MAX_S} s)"
    limite_copie=$(( $(maintenant) + ATTENTE_COPIE_MAX_S ))
    if [ -n "$FIN_ABSOLUE_EPOCH" ] && [ $(( FIN_ABSOLUE_EPOCH - DESTRUCTION_S )) -lt "$limite_copie" ]; then
      limite_copie=$(( FIN_ABSOLUE_EPOCH - DESTRUCTION_S ))
    fi
    while [ "$(maintenant)" -lt "$limite_copie" ] && { [ -z "$FICHIER_COPIE_OK" ] || [ ! -f "$FICHIER_COPIE_OK" ]; }; do sleep 5; done
    if [ -n "$FICHIER_COPIE_OK" ] && [ -f "$FICHIER_COPIE_OK" ]; then
      journal "copie finale confirmée par le Mac : destruction"
    elif [ "${MINUTERIE_SANS_COPIE:-arreter}" = detruire ]; then
      journal "pas de copie confirmée : DESTRUCTION quand même (MINUTERIE_SANS_COPIE=detruire : aucun disque laissé facturé ; le Mac a les copies périodiques)"
      [ -n "$FICHIER_RAISON" ] && echo "$(date -u +%Y-%m-%dT%H:%M:%SZ) minuterie : DESTRUCTION de ${ID_MACHINE:-?} ($LOUEUR) sans copie confirmée : $raison" >> "$FICHIER_RAISON"
    else
      # Pas de copie confirmée (Mac hors ligne, 09/11) : on ARRÊTE au lieu de détruire. La carte n'est plus facturée,
      # le disque reste (stockage seulement) ; le Mac, à son retour, redémarre, copie, puis détruit (48 h au plus).
      journal "pas de copie confirmée après ${ATTENTE_COPIE_MAX_S} s : ARRÊT de la machine (disque gardé) au lieu de la destruction"
      [ -n "$FICHIER_RAISON" ] && echo "$(date -u +%Y-%m-%dT%H:%M:%SZ) minuterie : ARRÊT de ${ID_MACHINE:-?} ($LOUEUR), disque gardé, copie non confirmée : $raison" >> "$FICHIER_RAISON"
      arreter_machine "$raison"
    fi
  else
    [ "$DELAI_AVANT_SUPPRESSION_S" -gt 0 ] 2>/dev/null && sleep "$DELAI_AVANT_SUPPRESSION_S"
  fi
  if [ "$SIMULATION" = "1" ]; then
    echo "$raison" > "$FICHIER_SIMULATION"
    journal "SIMULATION : suppression non faite, écrite dans $FICHIER_SIMULATION"
    exit 0
  fi
  while true; do
    case "$LOUEUR" in
      vast) supprimer_vast && exit 0 ;;
      runpod) supprimer_runpod && exit 0 ;;
      *) journal "loueur inconnu : ni CONTAINER_ID/CONTAINER_API_KEY (Vast) ni RUNPOD_POD_ID (Runpod)" ;;
    esac
    journal "ÉCHEC de la suppression ; nouvel essai dans $REESSAI_S s"
    sleep "$REESSAI_S"
  done
}

# Un seul exemplaire, et son vrai numéro de processus dans FICHIER_PID (09/11 : le script de séance notait le numéro
# d'un processus intermédiaire, croyait la minuterie arrêtée quand celui-ci disparaissait, et en lançait une autre).
FICHIER_PID="${FICHIER_PID:-}"
if [ -n "$FICHIER_PID" ]; then
  ancien=$(cat "$FICHIER_PID" 2>/dev/null)
  if [ -n "$ancien" ] && [ "$ancien" != "$$" ] && kill -0 "$ancien" 2>/dev/null && grep -q minuterie "/proc/$ancien/cmdline" 2>/dev/null; then
    journal "une minuterie tourne déjà (processus $ancien) : celle-ci s'arrête"
    exit 0
  fi
  echo $$ > "$FICHIER_PID"
fi
journal "démarrée : durée max ${DUREE_MAX_MIN} min${FIN_ABSOLUE_EPOCH:+, fin de séance au plus tard à $(date -u -r "$LIMITE" +%H:%M:%SZ 2>/dev/null || date -u -d "@$LIMITE" +%H:%M:%SZ) (destruction avant $FIN_ABSOLUE_EPOCH)}, inactivité ${INACTIVITE_MIN} min, loueur $LOUEUR, machine ${ID_MACHINE:-inconnue}, vLLM $VLLM_URL"
[ "$LOUEUR" = "inconnu" ] && [ "$SIMULATION" != "1" ] && journal "ATTENTION : loueur inconnu, la suppression échouera"
while true; do
  t=$(maintenant)
  metriques=$(curl -s -m 5 "$VLLM_URL/metrics" 2>/dev/null)
  compteurs=$(printf '%s\n' "$metriques" | grep -E '^vllm:(request_success_total|prompt_tokens_total|generation_tokens_total)' | awk '{ s += $NF } END { printf "%.0f", s }')
  en_cours=$(printf '%s\n' "$metriques" | grep -E '^vllm:num_requests_(running|waiting)' | awk '{ s += $NF } END { printf "%.0f", s }')
  if [ -n "$compteurs" ] && { [ "$compteurs" != "$ANCIENS_COMPTEURS" ] || [ "${en_cours:-0}" != "0" ]; }; then
    DERNIERE_ACTIVITE=$t
  fi
  ANCIENS_COMPTEURS="$compteurs"
  m=$(mtime "$FICHIER_ACTIVITE")
  [ "$m" -gt "$DERNIERE_ACTIVITE" ] && DERNIERE_ACTIVITE=$m
  reste=$(( LIMITE - t )); inactif=$(( t - DERNIERE_ACTIVITE ))
  printf '{"t": %s, "reste_s": %s, "inactif_s": %s, "limite_inactivite_s": %s, "loueur": "%s"}\n' "$t" "$reste" "$inactif" "$INACTIF_S" "$LOUEUR" > "$FICHIER_ETAT"
  [ "$t" -ge "$LIMITE" ] && supprimer "durée maximale de ${DUREE_MAX_MIN} min atteinte"
  [ "$inactif" -ge "$INACTIF_S" ] && supprimer "aucune requête depuis ${inactif} s"
  sleep "$PERIODE_S"
done
