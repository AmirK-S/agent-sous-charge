#!/usr/bin/env bash
# Étapes communes aux séances sur machine louée (essai-h100.sh, reperage-h100.sh), chargées par « source ».
# Le script appelant fixe avant : ICI, DEPOT, W, SEANCE, ETAPES, VTAU, MODELES, DUREE_MAX_MIN, A_SEC, MODELE_TEST,
# MANIFESTE_BLOQUANT, ATTENTE_COPIE_MIN, PORT_VLLM, PORT_MCP, NOM_SEANCE.
# Ce fichier : outils du script, verrou seance.pid (une seule séance à la fois sur la machine), identifiants du loueur,
# installation, manifeste, minuterie, serveur MCP du banc, poids ; puis les fonctions servir_demarrer, servir_arreter
# et terminer_seance.
journal() { echo "$(date -u +%Y-%m-%dT%H:%M:%SZ) séance : $*" | tee -a "$SEANCE/seance.log"; }
fait() { [ -f "$ETAPES/$1.fait" ]; }
marquer() { date -u +%Y-%m-%dT%H:%M:%SZ > "$ETAPES/$1.fait"; rm -f "$ETAPES/$1.echec"; }
echouer() { echo "$2" > "$ETAPES/$1.echec"; journal "ÉCHEC $1 : $2"; }
actif() { touch "$FICHIER_ACTIVITE"; }
# FIN_PAR_MACHINE=1 (clôture) : la machine est seule propriétaire de sa fin (charge/pod/fin_machine.sh) ; FIN pour le Mac,
# et la demande de fin pour elle (archive, puis destruction sur preuve liée, sinon arrêt)
demander_fin() { touch "$SEANCE/FIN"; if [ "${FIN_PAR_MACHINE:-0}" = 1 ]; then mkdir -p "$W/fin"; touch "$W/fin/demande-fin"; fi; }
detache() { if command -v setsid >/dev/null 2>&1; then setsid "$@"; else "$@"; fi; }
coeurs() { if command -v taskset >/dev/null 2>&1 && [ -n "${COEURS_GENERATEUR:-}" ]; then taskset -c "$COEURS_GENERATEUR" "$@"; else "$@"; fi; }
py() { PYTHONPATH="$DEPOT" coeurs "$VTAU/bin/python" "$@"; }
tuer_arbre() { local p; for p in $(pgrep -P "$1" 2>/dev/null); do tuer_arbre "$p"; done; kill "$1" 2>/dev/null; }
vivant() { [ -f "$1" ] && kill -0 "$(cat "$1")" 2>/dev/null; }

# Une seule séance à la fois (09/11 : relancer le script Mac relançait le script de la machine pendant qu'il tournait).
if [ -f "$W/seance.pid" ] && kill -0 "$(cat "$W/seance.pid")" 2>/dev/null && [ "$(cat "$W/seance.pid")" != "$$" ]; then
  echo "$(date -u +%Y-%m-%dT%H:%M:%SZ) séance : une séance tourne déjà (processus $(cat "$W/seance.pid")) : rien n'est relancé" | tee -a "$SEANCE/seance.log"
  exit 0
fi
echo $$ > "$W/seance.pid"
# Répétition à sec lancée à la main (sans son script de répétition, qui tient déjà le verrou) : le verrou des ports.
# shellcheck source=verrou-a-sec.sh
source "$ICI/verrou-a-sec.sh"
[ "$A_SEC" = "1" ] && prendre_verrou_a_sec "$NOM_SEANCE (script de la machine)" sans-trap
trap '[ "$(cat "$W/seance.pid" 2>/dev/null)" = "$$" ] && rm -f "$W/seance.pid"; liberer_verrou_a_sec' EXIT

# Les identifiants que le loueur donne au conteneur (Vast : CONTAINER_ID et CONTAINER_API_KEY ; Runpod :
# RUNPOD_POD_ID et RUNPOD_API_KEY) ne sont pas toujours dans une session SSH : on les reprend au processus 1.
if [ -r /proc/1/environ ]; then
  for v in CONTAINER_ID CONTAINER_API_KEY RUNPOD_POD_ID RUNPOD_API_KEY; do
    if [ -z "${!v:-}" ]; then
      val=$(tr '\0' '\n' < /proc/1/environ | sed -n "s/^$v=//p" | head -1)
      [ -n "$val" ] && export "$v=$val"
    fi
  done
fi

journal "début de $NOM_SEANCE (A_SEC=$A_SEC) ; modèles : $MODELES ; dépôt $(git -C "$DEPOT" rev-parse --short HEAD 2>/dev/null || cat "$DEPOT/COMMIT" 2>/dev/null)"

# ------------------------------------------------------------------------------------------- 1. installation
if ! fait installation; then
  for d in venv venv-tau tau2-bench; do [ -d "/opt/$d" ] && [ ! -e "$W/$d" ] && ln -s "/opt/$d" "$W/$d"; done
  if ! "$VTAU/bin/python" -c "import httpx, psutil, mcp, starlette, uvicorn" 2>/dev/null; then
    journal "ajout de psutil, starlette et uvicorn à $VTAU"
    VIRTUAL_ENV="$VTAU" "${UV:-/opt/uv/bin/uv}" pip install -q psutil starlette uvicorn || { echouer installation "pip"; exit 1; }
  fi
  py -c "import charge.calme, charge.banc_e1, mcp_banque.banque.environnement" || { echouer installation "imports"; exit 1; }
  marquer installation
fi
# ninja : le moteur hors ligne de vLLM (rejeu forcé) compile des kernels JIT à l'échauffement et appelle « ninja » par
# le PATH ; vllm serve n'en a pas besoin. Le 09/11 (séance « plafond 64 »), le rejeu est mort sur
# « FileNotFoundError: … 'ninja' » après « JIT kernel warmup ». Installé dans le venv de vLLM, vérifié par le PATH du rejeu.
if ! fait ninja; then
  if ! PATH="$W/venv/bin:$PATH" command -v ninja > /dev/null 2>&1; then
    if [ "$A_SEC" = "1" ]; then ln -sf "$DEPOT/pod/a-sec-h100/ninja" "$W/venv/bin/ninja"
    else
      VIRTUAL_ENV="$W/venv" "${UV:-/opt/uv/bin/uv}" pip install -q ninja 2>> "$SEANCE/ninja.log" \
        || "$W/venv/bin/python" -m pip install -q ninja >> "$SEANCE/ninja.log" 2>&1
    fi
  fi
  if PATH="$W/venv/bin:$PATH" ninja --version > /dev/null 2>&1; then
    marquer ninja; journal "ninja : $(PATH="$W/venv/bin:$PATH" command -v ninja) ($(PATH="$W/venv/bin:$PATH" ninja --version))"
  else
    echouer ninja "ninja introuvable dans $W/venv/bin (voir ninja.log) : le rejeu forcé échouera"
  fi
fi

ulimit -n 65535 2>/dev/null || journal "ulimit -n 65535 refusé : $(ulimit -n)"

# ------------------------------------------------------------------------------------------- 2. manifeste
if ! fait manifeste; then
  ARGS_M=()
  [ "$A_SEC" = "1" ] && ARGS_M=(--nvidia-smi "$DEPOT/charge/tests/faux_smi.py" --vcpu 20 --ram-gio 251)
  if py "$DEPOT/charge/pod/manifeste.py" --sortie "$SEANCE/manifeste.json" ${ARGS_M[@]+"${ARGS_M[@]}"} > /dev/null; then
    marquer manifeste
  elif [ "$MANIFESTE_BLOQUANT" = "0" ]; then
    journal "manifeste NON conforme, noté sans arrêter (MANIFESTE_BLOQUANT=0, enquête seulement)"
    marquer manifeste
  else
    echouer manifeste "machine non conforme (voir $SEANCE/manifeste.json) : rendre la machine"
    demander_fin; exit 2
  fi
fi

# ------------------------------------------------------------------------------------------- 3. minuterie
if [ "${FIN_PAR_MACHINE:-0}" != 1 ] && ! vivant "$W/minuterie.pid"; then
  [ -f "$W/minuterie.pid" ] && journal "ATTENTION : la minuterie était arrêtée, relancée (sa durée repart de zéro)"
  actif
  ENV_M=(DUREE_MAX_MIN="$DUREE_MAX_MIN" VLLM_URL="http://127.0.0.1:$PORT_VLLM" FICHIER_ETAT="$W/minuterie.etat"
         FICHIER_RAISON="$SEANCE/minuterie-raison.txt" FICHIER_PID="$W/minuterie.pid"
         FICHIER_FIN="$SEANCE/FIN" FICHIER_COPIE_OK="$SEANCE/COPIE_OK" FICHIER_PID_SEANCE="$W/seance.pid")
  [ "$A_SEC" = "1" ] && ENV_M+=(SIMULATION=1 FICHIER_SIMULATION="$SEANCE/minuterie-suppression" PERIODE_S=2)
  # Journal dans le dossier de la séance : il part avec la copie toutes les 5 minutes. Au test à blanc du 08/11, le
  # journal était hors de ce dossier et a disparu avec le pod : on n'a pas pu lire comment il avait été supprimé.
  # La minuterie écrit elle-même son numéro dans minuterie.pid (et refuse de tourner en double).
  detache env "${ENV_M[@]}" nohup bash "$DEPOT/charge/pod/minuterie.sh" >> "$SEANCE/minuterie.log" 2>&1 < /dev/null &
  sleep 3
  if [ "$A_SEC" != "1" ] && ! grep -q '"loueur": "\(vast\|runpod\)"' "$W/minuterie.etat" 2>/dev/null; then
    echouer minuterie "loueur non reconnu : la machine ne saurait pas se supprimer seule ; arrêt"
    demander_fin; exit 3
  fi
  journal "minuterie lancée ($DUREE_MAX_MIN min) : $(cat "$W/minuterie.etat" 2>/dev/null)"
fi
marquer minuterie

# ------------------------------------------------------------------------------------------- 4. serveur MCP du banc
if ! vivant "$W/mcp.pid" || ! curl -s -o /dev/null "http://127.0.0.1:$PORT_MCP/mcp"; then
  (cd "$DEPOT" && PYTHONPATH="$DEPOT" detache nohup "$VTAU/bin/python" -m mcp_banque.serveur --domaine banque \
     --port "$PORT_MCP" --delai-outil 0.3 > "$SEANCE/mcp.log" 2>&1 & echo $! > "$W/mcp.pid")
  for _ in $(seq 60); do curl -s -o /dev/null "http://127.0.0.1:$PORT_MCP/mcp" && break; sleep 1; done
  curl -s -o /dev/null "http://127.0.0.1:$PORT_MCP/mcp" || { echouer mcp "le serveur MCP ne répond pas"; exit 1; }
  journal "serveur MCP du banc prêt (port $PORT_MCP, délai d'outil 0,3 s)"
fi

# ------------------------------------------------------------------------------------------- 5. poids (une fois)
# (bash 3.2 sur le Mac pour la répétition à sec : pas de tableaux associatifs)
depot_hf() { case "$1" in mistral) echo "mistralai/Mistral-Small-3.2-24B-Instruct-2506" ;; gemma) echo "google/gemma-4-31B-it" ;;
  gemma26) echo "google/gemma-4-26B-A4B-it" ;; test) echo "$MODELE_TEST" ;; esac; }
script_service() { case "$1" in mistral) echo "$ICI/servir-modele.sh" ;; gemma) echo "$ICI/servir-gemma.sh" ;;
  gemma-figes) echo "$ICI/servir-gemma-outils-figes.sh" ;; gemma26) echo "$ICI/servir-gemma26.sh" ;;
  gemma26-figes) echo "$ICI/servir-gemma26-outils-figes.sh" ;; esac; }
revision() { [ "$1" = test ] && { echo "${REVISION_TEST:-main}"; return; }; sed -n 's/.*--revision \([0-9a-f]*\).*/\1/p' "$(script_service "$1")"; }
# Chez Runpod, le disque de conteneur est effacé à l'arrêt et seul le volume /workspace survit (docs Runpod, 09/11) :
# les poids (qui se retéléchargent) vont sur le disque de conteneur, les données de la séance restent sur le petit volume.
if [ -n "${RUNPOD_POD_ID:-}" ]; then export HF_HOME="${HF_HOME:-/root/hf}"; else export HF_HOME="${HF_HOME:-$W/hf}"; fi
for m in $MODELES; do
  fait "poids-$m" && continue
  journal "téléchargement de $(depot_hf "$m") @ $(revision "$m")"
  ( while true; do actif; sleep 60; done ) & veille=$!
  EXCLURE=(); [ "$m" = "mistral" ] && EXCLURE=(--exclude "*.pth" --exclude "consolidated.safetensors")
  # INSTALLATION_FIN_EPOCH, TELECHARGEMENT_FIGE_S (clôture, relecture de Sol) : le téléchargement surveillé PENDANT qu'il
  # tourne : arrêté au-delà de l'échéance de l'installation, ou si les poids ne grossissent plus depuis tant de secondes
  "$W/venv/bin/hf" download "$(depot_hf "$m")" --revision "$(revision "$m")" ${EXCLURE[@]+"${EXCLURE[@]}"} > "$SEANCE/hf-$m.log" 2>&1 &
  hfp=$!; raison_hf=""; taille_hf=-1; fige_hf=$(date +%s)
  while kill -0 "$hfp" 2>/dev/null; do
    sleep "${TELECHARGEMENT_PERIODE_S:-10}"
    if [ -n "${TELECHARGEMENT_FIGE_S:-}" ]; then
      t_hf=$(du -sk "$HF_HOME" 2>/dev/null | cut -f1)
      [ "$t_hf" != "$taille_hf" ] && { taille_hf="$t_hf"; fige_hf=$(date +%s); }
      [ $(( $(date +%s) - fige_hf )) -gt "$TELECHARGEMENT_FIGE_S" ] && { raison_hf="téléchargement figé (aucun octet depuis $TELECHARGEMENT_FIGE_S s)"; break; }
    fi
    if [ -n "${INSTALLATION_FIN_EPOCH:-}" ] && [ "$(date +%s)" -gt "$INSTALLATION_FIN_EPOCH" ]; then raison_hf="installation au-delà de son échéance"; break; fi
  done
  if [ -n "$raison_hf" ]; then
    tuer_arbre "$hfp"; kill "$veille" 2>/dev/null
    echouer "poids-$m" "$raison_hf"
    journal "ARRÊT IMMÉDIAT : $raison_hf ; la séance s'arrête (le Mac copie et détruit, la garde et la minuterie de secours veillent)"
    touch "$SEANCE/arret-immediat"; demander_fin; exit 1
  fi
  if wait "$hfp"; then
    marquer "poids-$m"
  else
    echouer "poids-$m" "téléchargement (voir hf-$m.log)"
  fi
  kill "$veille" 2>/dev/null
done

# ------------------------------------------------------------------------------------------- service vLLM
# servir_demarrer <modèle> <dossier> [arguments en plus de vllm serve] : démarre, attend /health (40 min au plus),
# remplit SERVICE (pid) et ID (nom servi) ; code 1 si le service ne démarre pas.
servir_demarrer() {
  local m="$1" d="$2"; shift 2
  attendre_ports_arretes "$PORT_VLLM" || return 1
  mkdir -p "$d"; actif
  # LANCEUR_SERVICE (clôture, vide par défaut) : un préfixe de lancement, « nsys launch … » ou « numactl … »
  # shellcheck disable=SC2086
  VLLM_LOG="$d/vllm.log" detache nohup ${LANCEUR_SERVICE:-} bash "$(script_service "$m")" --enable-prompt-tokens-details "$@" > "$d/service.log" 2>&1 < /dev/null &
  SERVICE=$!; echo "$SERVICE" > "$W/vllm.pid"
  for _ in $(seq 480); do
    curl -sf "http://127.0.0.1:$PORT_VLLM/health" > /dev/null && break
    kill -0 "$SERVICE" 2>/dev/null || return 1
    actif; sleep 5
  done
  curl -sf "http://127.0.0.1:$PORT_VLLM/health" > /dev/null || return 1
  ID=$(curl -s "http://127.0.0.1:$PORT_VLLM/v1/models" | "$VTAU/bin/python" -c "import json,sys; print(json.load(sys.stdin)['data'][0]['id'])")
  grep -iE "attention backend|using [a-z_]+ backend|attn_backend|backend for attention" "$d/vllm.log" | head -5 > "$d/attention.txt"
  return 0
}
# Arrêt par PID : tous les arbres d'abord, puis leur fin, puis la mémoire GPU.
# Chaque attente est bornée à 60 s ; un échec interdit le démarrage suivant.
descendants() { local p; for p in $(pgrep -P "$1" 2>/dev/null); do descendants "$p"; echo "$p"; done; }
arreter_arbre() {
  local tous="" p _ vivants memoire
  for p in "$@"; do tous="$tous $(descendants "$p") $p"; done
  for p in "$@"; do tuer_arbre "$p" || :; done
  # Récolte les enfants directs terminés ; les autres PID restent surveillés.
  for _ in $(seq 60); do
    vivants=0
    for p in $tous; do
      if kill -0 "$p" 2>/dev/null; then vivants=1
      else wait "$p" 2>/dev/null || :; fi
    done
    [ "$vivants" = 0 ] && break
    sleep 1
  done
  if [ "$vivants" != 0 ]; then
    echo "Échec arrêt : processus encore vivants après 60 s (PID : $tous)" >&2
    return 1
  fi
  if [ "${CARTE:-}" = nvidia-smi ]; then
    for _ in $(seq 60); do
      memoire=$(nvidia-smi --query-gpu=memory.used --format=csv,noheader,nounits 2>/dev/null | head -1 | tr -d '[:space:]')
      case "$memoire" in
        ''|*[!0-9]*) ;;
        *) [ "$memoire" -lt 2048 ] && return 0 ;;
      esac
      sleep 1
    done
    echo "Échec arrêt : mémoire GPU non libérée après 60 s (utilisée : ${memoire:-inconnue} Mio, seuil : 2048 Mio)" >&2
    return 1
  fi
  return 0
}
# /health peut disparaître avant que le serveur ait fermé son écoute.
port_service_occupe() {
  curl --connect-timeout 1 --max-time 1 -s -o /dev/null "http://127.0.0.1:$1/health" && return 0
  "$VTAU/bin/python" - "$1" <<'PORT'
import socket, sys
with socket.socket() as s:
    s.settimeout(1)
    port = int(sys.argv[1])
    if s.connect_ex(("127.0.0.1", port)) == 0:
        sys.exit(0)
with socket.socket() as s:
    s.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
    try:
        s.bind(("127.0.0.1", port))
    except OSError:
        sys.exit(0)
sys.exit(1)
PORT
}
attendre_ports_arretes() {
  local port fin
  for port in "$@"; do
    fin=$(( $(date +%s) + 60 ))
    while port_service_occupe "$port"; do
      if [ "$(date +%s)" -ge "$fin" ]; then
        echo "Échec arrêt : /health ou port $port encore occupé après 60 s" >&2
        return 1
      fi
      sleep 1
    done
  done
  return 0
}
servir_arreter() {
  if [ -n "${SERVICE:-}" ]; then arreter_arbre "$SERVICE" || return 1; fi
  attendre_ports_arretes "$PORT_VLLM" || return 1
  SERVICE=""
  return 0
}

# ------------------------------------------------------------------------------------------- fin
# FIN, puis la machine reste « active » pour la minuterie tant que le Mac n'a pas écrit COPIE_OK (au plus
# ATTENTE_COPIE_MIN) : le 09/11, la minuterie l'a supprimée 15 min après la fin du script, la copie du Mac étant bloquée.
terminer_seance() {
  ls "$ETAPES"/*.echec >/dev/null 2>&1 && journal "étapes en échec : $(cd "$ETAPES" && ls *.echec | tr '\n' ' ')"
  if [ "${FIN_PAR_MACHINE:-0}" = 1 ]; then
    journal "fin : $1 ; la machine arrête tout, publie son archive, puis se détruit sur preuve de copie liée (sinon s'arrête)"
    demander_fin; return 0
  fi
  touch "$SEANCE/FIN"
  journal "fin : $1 ; le Mac fait la copie finale vérifiée puis supprime la machine"
  local fin_attente=$(( $(date +%s) + ATTENTE_COPIE_MIN * 60 ))
  while [ ! -f "$SEANCE/COPIE_OK" ] && [ "$(date +%s)" -lt "$fin_attente" ]; do actif; sleep 5; done
  if [ -f "$SEANCE/COPIE_OK" ]; then journal "copie finale confirmée par le Mac"
  else journal "pas de COPIE_OK après $ATTENTE_COPIE_MIN min : la minuterie supprimera la machine après son délai d'inactivité"; fi
}
