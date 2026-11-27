#!/usr/bin/env bash
# Le service d'une configuration de l'atelier ×30 :
#   bash pod/atelier/servir.sh demarrer <config.env>   # N instances (1 à 3 ; 4 pour un candidat) derrière le routeur, MPS ou non, FP8 ou 4 bits
#   bash pod/atelier/servir.sh arreter                 # arrêt vérifié (processus, ports, mémoire de la carte, démon MPS)
#   bash pod/atelier/servir.sh etat                    # le service en cours ($SEANCE/atelier/service.json)
# La configuration (clés et défauts : charge/x30.py, CLES et DEFAUTS) est validée, sa place mémoire calculée et
# journalisée AVANT le démarrage (refus si le cache d'une instance tombe sous 2 Gio). Refus de démarrer sur une carte non
# libérée (mémoire utilisée ≥ 2 048 Mio, ports occupés, ou un arrêt précédent en échec : $SEANCE/atelier/carte-non-liberee).
# Les instances sont les enfants d'un seul processus parent ($W/vllm.pid) : la fin de la machine (charge/pod/fin_machine.sh)
# les arrête toutes avec lui. Le routeur ($W/routeur.pid, port PORT_VLLM) garde chaque conversation sur son instance.
# Une instance : pod/servir-gemma26-outils-figes.sh (la finale v9 : gabarit actuel, MTP, hôte en connecteur simple),
# poids distillés (FP8 à la volée) ou leur W4A16 (sans --quantization : compressed-tensors lu dans config.json).
set -uo pipefail
source "$(cd "$(dirname "$0")" && pwd)/commun.sh"
export HF_HOME="${HF_HOME:-$W/hf}" HF_HUB_DISABLE_XET=1 PATH="$PATH:$W/venv/bin"   # nsys, nvidia-cuda-mps-control (après ceux du système)
FUSION="${FUSION:-$(dirname "$HF_HOME")/gemma-4-26B-A4B-distille}"; QUANT="${QUANT:-$FUSION-w4a16}"
GABARIT_ACTUEL="$ICI/tool_chat_template_gemma4_outils_figes.jinja"; SHA_ACTUEL=c86277cb70c34ab61aa7d17619cd227961e130a310dc70d57fff97055ff0a20b
PREFIXE_ATTENDU="${PREFIXE_ATTENDU:-5568}"
CONTROLE_TEXTE_BLOQUANT="${CONTROLE_TEXTE_BLOQUANT:-1}"
SMI_MPS="${SMI_MPS:-nvidia-smi}"; SMI_Q="${SMI_Q:-nvidia-smi}"; MPS_DIR="${MPS_DIR:-/tmp}"
BLOQUEE="$AT/carte-non-liberee"; SJ="$AT/service.json"; CROCHETS_ACTIF="$W/crochets-actifs"
C_DIR="$SEANCE/collecte"; mkdir -p "$C_DIR"

# (le nom du processus du démon, tronqué à 15 caractères par Linux : « nvidia-cuda-mps », comme pod/cloture-26b.sh)
mps_actif() { pgrep -x nvidia-cuda-mps > /dev/null 2>&1 || [ -f "$MPS_DIR/mps-pipe/faux-demon" ]; }
# (relecture de Sol du 18/11, debug-mps, P0-2) les journaux du démon MPS COMPLETS (tout $MPS_DIR/mps-log : control.log,
# server.log…), jamais tronqués, copiés dans la séance (archivée) AVANT l'arrêt du démon et APRÈS (ses dernières lignes)
mps_journaux() {
  [ -d "$MPS_DIR/mps-log" ] || return 0
  local d_="$AT/mps-log/$(date +%Y%m%d-%H%M%S)-$1"; mkdir -p "$d_" && cp -p "$MPS_DIR/mps-log/"* "$d_/" 2>/dev/null
  journal "journaux MPS complets copiés ($1) : $d_ ($(du -sk "$d_" 2>/dev/null | cut -f1) Kio)"
}
mps_arreter() {
  mps_actif || return 0
  mps_journaux avant-arret
  CUDA_MPS_PIPE_DIRECTORY="$MPS_DIR/mps-pipe" CUDA_MPS_LOG_DIRECTORY="$MPS_DIR/mps-log" bash -c 'echo quit | nvidia-cuda-mps-control' >> "$AT/mps.log" 2>&1
  for _ in $(seq 30); do mps_actif || { mps_journaux apres-arret; return 0; }; sleep 1; done
  mps_journaux demon-encore-la
  return 1
}
# lancer_detache <journal> <fichier pid> <commande…> : détaché, SANS aucun descripteur hérité (un appelant qui lit la
# sortie de servir.sh par un tube n'attend jamais ses enfants : 18/11, répétition à sec), le pid est celui du processus
lancer_detache() {
  local log="$1" pf="$2"; shift 2
  ( cd "$DEPOT" || exit 1; exec 9>&-; [ -n "${X30_VERROU_FD:-}" ] && [ "$X30_VERROU_FD" != 9 ] && eval "exec ${X30_VERROU_FD}>&-"
    unset X30_VERROU_TENU X30_VERROU_FD   # (P0-2) jamais le verrou de la carte dans un processus détaché
    if command -v setsid > /dev/null 2>&1; then exec setsid nohup "$@"; else exec nohup "$@"; fi ) >> "$log" 2>&1 < /dev/null &
  echo $! > "$pf"
}
champ() { "$VTAU/bin/python" -c "import json, sys; d = json.load(open(sys.argv[1])); print(d.get(sys.argv[2], ''))" "$SJ" "$1" 2>/dev/null; }

arreter() {
  local pp rp ok=0 ports="$PORT_VLLM" k tous="" d p v_
  for k in 1 2 3 4; do ports="$ports $((PORT_VLLM + k))"; done   # (essai LFM2, 21/11) jusqu'à 4 instances d'un candidat
  pp=$(cat "$W/vllm.pid" 2>/dev/null); rp=$(cat "$W/routeur.pid" 2>/dev/null)
  # PYSPY_PARENT : tout l'arbre relevé AVANT (l'instance survit à son py-spy et changerait de parent), puis SIGINT à chaque
  # py-spy (il écrit ses échantillons et sort, 30 s au plus), puis l'arbre relevé arrêté et vérifié comme toujours
  d=$(champ dossier)
  if [ -n "$pp" ] && [ -n "$d" ] && grep -qs '"PYSPY_PARENT": 1' "$d/config.json" && [ -f "$d/pids" ]; then
    tous="$(descendants "$pp") $pp"
    while read -r k p; do kill -INT "$p" 2>/dev/null; done < "$d/pids"
    for _ in $(seq "${PYSPY_ARRET_S:-30}"); do v_=0; while read -r k p; do kill -0 "$p" 2>/dev/null && v_=1; done < "$d/pids"; [ "$v_" = 0 ] && break; sleep 1; done
    journal "py-spy parent : échantillons écrits ($(ls "$d"/service-*/pyspy-parent.raw 2>/dev/null | wc -l | tr -d ' ') fichiers)"
  fi
  if ! arreter_arbre ${rp:-} ${pp:-} $tous 2> "$AT/arret.err" || ! attendre_ports_libres $ports 2>> "$AT/arret.err"; then ok=1; fi
  if ! mps_arreter; then echo "démon MPS encore là 30 s après « quit »" >> "$AT/arret.err"; ok=1; fi
  if [ "$ok" = 0 ]; then
    rm -f "$W/vllm.pid" "$W/routeur.pid"
    [ -f "$SJ" ] && "$VTAU/bin/python" -c "import json, sys, time; d = json.load(open(sys.argv[1])); d.update(etat='arrete', arrete=int(time.time())); json.dump(d, open(sys.argv[1], 'w'), ensure_ascii=False)" "$SJ"
    journal "service arrêté (processus, ports, mémoire de la carte et démon MPS vérifiés)"; return 0
  fi
  touch "$BLOQUEE"; journal "CARTE NON LIBÉRÉE : $(tr '\n' ' ' < "$AT/arret.err" | cut -c1-300) ; plus aucun démarrage sur cette carte"; return 1
}

# _parent <dossier> <config validée json> : le parent des instances (détaché) ; démarre chaque instance l'une après
# l'autre (la place se mesure sur la mémoire libre au démarrage), écrit « pret » ou « echec <k> » dans <dossier>/etat
parent() {
  local D="$1" CJ="$2" n k s port modele nom quant lanceur
  n=$(py -c "import json, sys; print(json.load(open(sys.argv[1]))['N_INSTANCES'])" "$CJ")
  local POIDS; POIDS=$(py -c "import json, sys; print(json.load(open(sys.argv[1]))['POIDS'])" "$CJ")
  local NSYS_; NSYS_=$(py -c "import json, sys; print(json.load(open(sys.argv[1]))['NSYS'])" "$CJ")
  local PP_; PP_=$(py -c "import json, sys; print(json.load(open(sys.argv[1]))['PYSPY_PARENT'])" "$CJ")
  # (séance debug-mps) l'environnement des instances : le connecteur simple seulement s'il y a un hôte (HOTE_GIO_TOTAL
  # 0 : aucun connecteur), et ENV_EN_PLUS (liste blanche de charge/x30.py)
  ENVX=(); local e_; while IFS= read -r e_; do [ -n "$e_" ] && ENVX+=("$e_"); done < <(py -c "import json, sys; from charge.x30 import env_en_plus
c = json.load(open(sys.argv[1]))
print('\n'.join((['VLLM_USE_SIMPLE_KV_OFFLOAD=1'] if c['HOTE_GIO_TOTAL'] else []) + [f'{k}={v}' for k, v in env_en_plus(c.get('ENV_EN_PLUS', '')).items()]))" "$CJ")
  ARGS=(); local a_; while IFS= read -r a_; do [ -n "$a_" ] && ARGS+=("$a_"); done < <(py -c "import json, sys; from charge.x30 import args_instance; print('\n'.join(args_instance(json.load(open(sys.argv[1])))))" "$CJ")
  local MODELE_C; MODELE_C=$(py -c "import json, sys; print(json.load(open(sys.argv[1])).get('MODELE', 'gemma26'))" "$CJ")
  if [ "$MODELE_C" != gemma26 ]; then modele="$(py -m charge.x30 candidat "$MODELE_C" snapshot --hf-home "$HF_HOME")"; nom="$MODELE_C"; quant=candidat
  elif [ "$POIDS" = w4a16 ]; then modele="$QUANT"; nom=gemma-4-26B-A4B-distille-w4a16; quant=aucune
  else modele="$FUSION"; nom=gemma-4-26B-A4B-distille; quant=fp8; fi
  # (atelier SGLang) MOTEUR=sglang : chaque instance par pod/atelier/servir_sglang.sh (même modèle, même gabarit), sa part
  # statique (place.json) passée en Gio ; sinon l'instance de vLLM de toujours
  local inst_="$ICI/servir-gemma26-outils-figes.sh"; envm_=()
  # (porte 0) un candidat brut : son instantané épinglé, son propre gabarit, sans MTP (pod/atelier/servir_candidat.sh)
  if [ "$MODELE_C" != gemma26 ]; then
    inst_="$ATELIER_ICI/servir_candidat.sh"; envm_=("MODELE_CANDIDAT=$modele" "NOM_SERVI=$nom")
  elif [ "$(py -c "import json, sys; print(json.load(open(sys.argv[1])).get('MOTEUR', 'vllm'))" "$CJ")" = sglang ]; then
    inst_="$ATELIER_ICI/servir_sglang.sh"
    envm_=("SGLANG_STATIQUE_GIO=$(py -c "import json, sys; print(json.load(open(sys.argv[1]))['part_statique_gio'])" "$D/place.json")")
  fi
  PIDS=()
  trap 'for p in "${PIDS[@]}"; do tuer_arbre "$p"; done; exit 0' TERM INT
  for k in $(seq "$n"); do
    s="$D/service-$k"; mkdir -p "$s"; port=$((PORT_VLLM + k))
    lanceur=(); [ "$NSYS_" = 1 ] && lanceur=(nsys launch "--session-new=x30-$k" --trace=cuda,nvtx --cuda-graph-trace=node --trace-fork-before-exec=true)
    # PYSPY_PARENT=1 (repli quand ptrace est refusé sur un processus étranger : atelier/ptrace.json) : py-spy est le PARENT
    # de l'instance et suit ses sous-processus (le cœur moteur est lancé par le frontal, donc son descendant) ; 10 Hz,
    # --native ; ses échantillons sont écrits à l'arrêt (SIGINT, servir.sh arreter)
    [ "$PP_" = 1 ] && lanceur=("$W/venv/bin/py-spy" record --subprocesses --native --rate "${PYSPY_PARENT_HZ:-10}" --format raw -o "$s/pyspy-parent.raw" --)
    # (protocole v10, § 2 point 3) VLLM_SERVER_DEV_MODE=1 : la route /reset_prefix_cache de vLLM 0.32 (le vidage du cache
    # entre deux essais) ; les instances n'écoutent QUE 127.0.0.1 (--host) : les routes de développement ne sortent jamais
    VLLM_SERVER_DEV_MODE=1 VLLM_LOG="$s/vllm.log" MODELE_26="$modele" NOM_SERVI_26="$nom" QUANTIFICATION_26="$quant" GABARIT_OUTILS="$GABARIT_ACTUEL" \
      AGENT_OFFLOAD_PRIO=normale CHARGE_CROCHETS="$s" CHARGE_CROCHETS_ACTIF="$CROCHETS_ACTIF" \
      PYTHONPATH="$W/crochets${PYTHONPATH:+:$PYTHONPATH}" \
      env -u VLLM_USE_SIMPLE_KV_OFFLOAD -u VLLM_MARLIN_INPUT_DTYPE ${ENVX[@]+"${ENVX[@]}"} ${envm_[@]+"${envm_[@]}"} ${lanceur[@]+"${lanceur[@]}"} bash "$inst_" "${ARGS[@]}" --host 127.0.0.1 --port "$port" > "$s/service.log" 2>&1 < /dev/null &
    local dernier=$!; PIDS+=("$dernier"); echo "$k $dernier" >> "$D/pids"
    for _ in $(seq 480); do
      curl -sf "http://127.0.0.1:$port/health" > /dev/null && break
      kill -0 "$dernier" 2>/dev/null || break
      sleep 5
    done
    curl -sf "http://127.0.0.1:$port/health" > /dev/null || { echo "echec $k" > "$D/etat"; wait; exit 1; }
  done
  echo pret > "$D/etat"
  # (relecture de Sol du 18/11, P0-3) le code de sortie de chaque instance, écrit dès sa fin (« <k> <code> » dans
  # <dossier>/sorties) : la preuve d'un plantage indépendante d'un remplacement du service (bash récolte ses enfants
  # finis et garde leur code : « wait <pid> » le rend)
  local fini_=() i_ code_
  while :; do
    local vivant_=0
    for i_ in "${!PIDS[@]}"; do
      [ -n "${fini_[$i_]:-}" ] && continue
      if kill -0 "${PIDS[$i_]}" 2>/dev/null; then vivant_=1
      else wait "${PIDS[$i_]}" 2>/dev/null; code_=$?; echo "$((i_ + 1)) $code_" >> "$D/sorties"; fini_[$i_]=1; fi
    done
    [ "$vivant_" = 0 ] && break
    sleep 2
  done
  wait
}
if [ "${1:-}" = _parent ]; then parent "$2" "$3"; exit $?; fi

demarrer() {
  local CF="$1" CJ nom D n poids consomme place k amonts="" pp rp ID m texte
  [ -f "$CF" ] || { journal "servir : configuration absente : $CF"; return 2; }
  CJ=$(mktemp); py -m charge.x30 config "$CF" > "$CJ" 2> "$AT/config.err" || { journal "servir : REFUS : $(tail -1 "$AT/config.err")"; return 2; }
  nom=$(py -c "import json, sys; print(json.load(open(sys.argv[1]))['NOM'])" "$CJ")
  n=$(py -c "import json, sys; print(json.load(open(sys.argv[1]))['N_INSTANCES'])" "$CJ")
  poids=$(py -c "import json, sys; print(json.load(open(sys.argv[1]))['POIDS'])" "$CJ")
  local mps; mps=$(py -c "import json, sys; print(json.load(open(sys.argv[1]))['MPS'])" "$CJ")
  local moteur; moteur=$(py -c "import json, sys; print(json.load(open(sys.argv[1])).get('MOTEUR', 'vllm'))" "$CJ")
  local modele_c; modele_c=$(py -c "import json, sys; print(json.load(open(sys.argv[1])).get('MODELE', 'gemma26'))" "$CJ")
  # un service déjà là avec la même configuration : rien à refaire
  if [ -f "$SJ" ] && [ "$(champ etat)" = pret ] && [ "$(champ empreinte)" = "$(py -c "import json, sys; from charge.x30 import empreinte; print(empreinte(json.load(open(sys.argv[1]))))" "$CJ")" ] \
     && curl -sf "http://127.0.0.1:$PORT_VLLM/health" > /dev/null; then
    journal "servir : $nom déjà servi (même empreinte)"; return 0
  fi
  [ -f "$BLOQUEE" ] && { journal "servir : REFUS : la carte n'a pas été libérée par un arrêt précédent"; return 3; }
  [ -f "$AT/FERMER" ] && { journal "servir : REFUS : l'atelier se ferme"; return 3; }
  tient_min "${EST_SERVICE_MIN:-10}" "servir $nom" || return 4
  # la configuration précédente arrêtée d'abord (vérifié)
  if [ -s "$W/vllm.pid" ] || [ -s "$W/routeur.pid" ] || mps_actif; then arreter || return 3; fi
  m=$(memoire_carte_mio); case "$m" in ''|*[!0-9]*) m=0 ;; esac
  [ "$m" -lt 2048 ] || { touch "$BLOQUEE"; journal "servir : REFUS : la carte n'est pas libre ($m Mio utilisés)"; return 3; }
  attendre_ports_libres "$PORT_VLLM" $(seq $((PORT_VLLM + 1)) $((PORT_VLLM + n))) 2>/dev/null || { journal "servir : REFUS : ports occupés"; return 3; }
  [ "$(sha "$GABARIT_ACTUEL")" = "$SHA_ACTUEL" ] || { journal "servir : REFUS : gabarit d'une autre empreinte"; return 2; }
  # (atelier SGLang) son venv installé et vérifié par installer.sh, sinon refus (la configuration est sautée, la séance continue)
  if [ "$moteur" = sglang ] && ! fait venv-sglang; then
    journal "servir : REFUS : SGLang indisponible ($(cat "$ETAPES/sglang.incompatible" 2>/dev/null || echo "venv-sglang non installé"))"; return 5
  fi
  # les poids et leur place mémoire, calculée et journalisée avant tout démarrage
  if [ "$modele_c" != gemma26 ]; then
    # (porte 0) le candidat téléchargé, vérifié et son rejeu converti et contrôlé (pod/atelier/candidats.sh), sinon refus
    fait "candidat-$modele_c" && [ -s "$(py -m charge.x30 dossier_rejeu "$CF" --w "$W")/conversations.jsonl" ] \
      || { journal "servir : REFUS : candidat $modele_c indisponible ($(cat "$ETAPES/candidat-$modele_c.incompatible" 2>/dev/null || echo "installation non faite"))"; return 5; }
    consomme=$(py -c "import sys; from charge.x30 import consomme_candidat; print(consomme_candidat(sys.argv[1], sys.argv[2]))" "$modele_c" "$poids")
  elif [ "$poids" = w4a16 ]; then
    fait quantification && [ -f "$QUANT/config.json" ] || { journal "servir : REFUS : 4 bits indisponible ($(cat "$ETAPES/quantification.incompatible" 2>/dev/null || echo "quantification non faite"))"; return 5; }
    consomme=$(py -m charge.x30 consomme_w4a16 "$QUANT" --mtp "$HF_HOME/hub/models--google--gemma-4-26B-A4B-it-assistant")
  else
    fait fusion && [ -f "$FUSION/fusion.json" ] || { journal "servir : REFUS : fusion absente"; return 5; }
    consomme=26.34
  fi
  D="$AT/services/$nom-$(date +%Y%m%d-%H%M%S)"; mkdir -p "$D"; cp "$CF" "$D/config.env"; cp "$CJ" "$D/config.json"
  # (atelier ×N, 19/11 : l'effet d'ordre) la mémoire de l'hôte carte libre, avant ce service : l'état de départ des essais
  # la compare au premier repos de la séance ($AT/memoire-hote.jsonl ; pod/atelier/banc_moteur.py, charge.x30 juger_depart)
  py -m charge.x30 memoire_hote --etiquette "repos avant $nom" --journal "$AT/memoire-hote.jsonl" > "$D/memoire-hote-repos.json" 2>/dev/null
  place=$(py -m charge.x30 place "$CF" --consomme-gio "$consomme"); echo "$place" > "$D/place.json"
  journal "servir $nom : PLACE MÉMOIRE calculée : $(py -c "import json, sys; p = json.loads(sys.argv[1]); print(f\"{p['n']} × {p['part_gio']} Gio (u {p['u_instance']}) : poids et hors torch {p['consomme_gio']} Gio, activation {p['activation_gio']}, graphes {p['graphes_gio']}, cache {p['cache_gio']} Gio par instance ; hôte {p['hote_gio_par_instance']} Gio par instance\" + ('' if p['tient'] else ' ; NE TIENT PAS : ' + '; '.join(p['raisons'])))" "$place")"
  printf '%s' "$place" | grep -q '"tient": true' || { journal "servir $nom : REFUS : la place ne tient pas"; return 6; }
  # MPS : le démon démarré dans CE shell (ses variables passent au parent des instances) ; sans MPS, aucun démon
  unset CUDA_MPS_PIPE_DIRECTORY CUDA_MPS_LOG_DIRECTORY
  if [ "$mps" = 1 ]; then
    export CUDA_MPS_PIPE_DIRECTORY="$MPS_DIR/mps-pipe" CUDA_MPS_LOG_DIRECTORY="$MPS_DIR/mps-log"
    mkdir -p "$CUDA_MPS_PIPE_DIRECTORY" "$CUDA_MPS_LOG_DIRECTORY"
    if ! command -v nvidia-cuda-mps-control > /dev/null 2>&1 || ! sans_verrou nvidia-cuda-mps-control -d > "$D/mps-demarrage.log" 2>&1; then
      journal "servir $nom : MPS INDISPONIBLE ($(tail -1 "$D/mps-demarrage.log" 2>/dev/null | cut -c1-160 || echo "nvidia-cuda-mps-control absent")) : configuration refusée"
      echo '{"etat": "mps indisponible"}' > "$D/etat.json"; unset CUDA_MPS_PIPE_DIRECTORY CUDA_MPS_LOG_DIRECTORY; return 7
    fi
    sleep 2; journal "servir $nom : démon MPS lancé ($CUDA_MPS_PIPE_DIRECTORY)"
  fi
  touch "$CROCHETS_ACTIF"
  lancer_detache "$D/parent.log" "$W/vllm.pid" bash "$ATELIER_ICI/servir.sh" _parent "$D" "$D/config.json"
  pp=$(cat "$W/vllm.pid"); journal "servir $nom : $n instance(s) $poids, MPS $mps, parent $pp ; arguments : $(py -m charge.x30 args "$CF" | tr '\n' ' ' | cut -c1-500)"
  for _ in $(seq $((n * 500))); do [ -s "$D/etat" ] && break; kill -0 "$pp" 2>/dev/null || break; actif; sleep 5; done
  if [ "$(cat "$D/etat" 2>/dev/null)" != pret ]; then
    journal "servir $nom : ÉCHEC du démarrage ($(cat "$D/etat" 2>/dev/null || echo "parent mort")) : $(grep -hE "Error|error|OOM" "$D"/service-*/vllm.log 2>/dev/null | tail -1 | cut -c1-240)"
    echo '{"etat": "echec"}' > "$D/etat.json"; arreter; return 8
  fi
  for k in $(seq "$n"); do
    amonts="$amonts${amonts:+,}http://127.0.0.1:$((PORT_VLLM + k))"
    journal "servir $nom : instance $k : $(py -m charge.x30 place_reelle "$D/service-$k/vllm.log")"
  done
  # (séance mps-marlin) le moteur MoE de chaque instance (« Using MARLIN Fp8 MoE backend » de vLLM 0.32) et l'absence de
  # VLLM_MARLIN_INPUT_DTYPE (qui quantifierait les activations des experts : Sol, banc/contournement-mps-sol-18-11.md)
  journal "servir $nom : moteur MoE : $(py -c "import json, sys; from charge.x30 import place_reelle; print(' '.join(str(place_reelle(f).get('moe')) for f in sys.argv[1:]))" "$D"/service-*/vllm.log) ; VLLM_MARLIN_INPUT_DTYPE retirée de l'environnement des instances"
  # (Sol, 18/11) sans hôte, aucun connecteur ne doit apparaître dans le journal de vLLM
  if [ "$(py -c "import json, sys; print(json.load(open(sys.argv[1]))['HOTE_GIO_TOTAL'])" "$CJ")" = 0 ]; then
    local cx_; cx_=$(py -m charge.x30 connecteur "$D"/service-*/vllm.log)
    if [ $? = 0 ]; then journal "servir $nom : connecteur de déchargement : absent (vérifié dans vllm.log ; kv_connector_metadata=null attendu dans un vidage)"
    else journal "servir $nom : ATTENTION : HOTE_GIO_TOTAL 0 mais un connecteur apparaît dans vllm.log : $cx_"; fi
    echo "$cx_" > "$D/connecteur.json"
  fi
  # (21/11, mesures/routeur-local-21-11.md) le routeur en ROUTEUR_PROCESSUS processus (6 par défaut ; un seul plafonnait
  # vers 95 à 100 appels/s à 100 % d'un cœur), une prise SO_REUSEPORT par processus sous Linux ; ses connexions inactives
  # vers les instances vivent 2 s (vLLM les referme à 5 s : les déconnexions de l'essai LFM2)
  lancer_detache "$D/routeur.log" "$W/routeur.pid" env PYTHONPATH="$DEPOT" "$VTAU/bin/python" -m charge.routeur --port "$PORT_VLLM" --amont "$amonts" --mesures \
      --traces "$D/routeur-traces.jsonl" --traces-actif "$CROCHETS_ACTIF" --processus "${ROUTEUR_PROCESSUS:-6}"
  rp=$(cat "$W/routeur.pid")
  for _ in $(seq 60); do curl -sf "http://127.0.0.1:$PORT_VLLM/health" > /dev/null && break; sleep 1; done
  curl -sf "http://127.0.0.1:$PORT_VLLM/health" > /dev/null || { journal "servir $nom : ÉCHEC : le routeur ne répond pas"; arreter; return 8; }
  ID=$(curl -s "http://127.0.0.1:$PORT_VLLM/v1/models" | "$VTAU/bin/python" -c "import json,sys; print(json.load(sys.stdin)['data'][0]['id'])")
  # le gabarit actif (le préfixe partagé de la v9), bloquant comme en v9
  "$VTAU/bin/python" -I "$ICI/verifier_gabarit.py" "$ICI/marches-conversations-controle.json" --url "http://127.0.0.1:$PORT_VLLM" \
    --modele "$ID" --etiquette serveur --sortie "$D/prefixe.json" > "$D/prefixe.log" 2>&1
  if [ "$modele_c" != gemma26 ]; then
    # (porte 0) le préfixe du rejeu converti est contrôlé avant (charge.x30 controle_conversion) ; ce contrôle-ci (le gabarit
    # figé de Gemma, 5 568 jetons) ne vaut pas pour un autre gabarit : dit, non bloquant
    journal "servir $nom : candidat $modele_c : préfixe du rejeu converti contrôlé à l'installation ($(py -c "import json, sys; m = json.load(open(sys.argv[1])); print(f\"{m['prefixe_commun']} jetons, Gemma {m['prefixe_commun_gemma']}\")" "$(py -m charge.x30 dossier_rejeu "$CF" --w "$W")/manifeste-conversion.json" 2>/dev/null)) ; contrôle du gabarit de Gemma sans objet"
  elif ! py -c "import sys; from charge.marches_outils import prefixe; sys.exit(0 if prefixe('$D/prefixe.json', $PREFIXE_ATTENDU)['tenu'] else 1)"; then
    # (atelier SGLang) dit sans arrêter : le rejeu envoie les jetons enregistrés (le gabarit du serveur n'y joue aucun
    # rôle) et le /tokenize de SGLang rend les messages à sa façon (protocol.py, TokenizeRequest : add_special_tokens)
    if [ "$moteur" = sglang ]; then journal "servir $nom : préfixe du gabarit sous $PREFIXE_ATTENDU tokens par le /tokenize de SGLang (dit, non bloquant : le rejeu est en jetons)"
    else journal "servir $nom : GABARIT INACTIF (préfixe sous $PREFIXE_ATTENDU tokens, voir prefixe.json) : arrêt"; arreter; return 9; fi
  fi
  # le contrôle du texte (issue vLLM #46088 : un W4A16 avec MTP a déjà rendu du charabia dès le premier token) : une
  # question à réponse connue, température 0 ; bloquant (CONTROLE_TEXTE_BLOQUANT=0 seulement à sec : le faux vLLM ne calcule pas)
  texte=$(curl -s -m 120 "http://127.0.0.1:$PORT_VLLM/v1/chat/completions" -H 'Content-Type: application/json' \
    -d "{\"model\": \"$ID\", \"temperature\": 0, \"max_tokens\": 64, \"messages\": [{\"role\": \"user\", \"content\": \"Combien font 2 + 3 ? Réponds par un seul nombre.\"}]}" \
    | "$VTAU/bin/python" -c "import json, sys; print((json.load(sys.stdin)['choices'][0]['message'].get('content') or '').strip()[:200])" 2>/dev/null)
  echo "$texte" > "$D/controle-texte.txt"
  # (Sol, P0) une réponse EXACTE : le seul nombre de la réponse, courte (charge.x30.reponse_juste)
  # (porte 0) un candidat brut peut redire l'opération (« 2 + 3 = 5 ») : le contrôle adapté (charge.x30 ENONCES), rien d'autre
  local souple_=""; [ "$modele_c" != gemma26 ] && souple_="2 + 3"
  if py -c "import sys; from charge.x30 import reponse_juste; sys.exit(0 if reponse_juste('5', sys.argv[1], sys.argv[2] or None) else 1)" "$texte" "$souple_"; then journal "servir $nom : contrôle du texte : « $texte » (juste)"
  elif [ "$CONTROLE_TEXTE_BLOQUANT" = 1 ]; then journal "servir $nom : CONTRÔLE DU TEXTE RATÉ (« $texte ») : arrêt"; arreter; return 10
  else journal "servir $nom : contrôle du texte : « $texte » (non bloquant : CONTROLE_TEXTE_BLOQUANT=0)"; fi
  # (relecture de Sol de l'atelier ×N, P0) le même contrôle sur CHAQUE instance, quatre réponses connues (dont un contexte
  # long), une à une puis toutes ensemble ; bloquant comme le précédent
  py -m charge.x30 controle_texte $(printf '%s' "$amonts" | tr ',' ' ') $( [ "$modele_c" != gemma26 ] && echo --souple ) > "$D/controle-texte-instances.json" 2>&1
  ct_=$(py -c "import json, sys; d = json.load(open(sys.argv[1])); print(f\"{d.get('justes')}/{d.get('total')} justes\" + ('' if d.get('ok') else ' ; fausses : ' + '; '.join(f\"{r['question']} ({r['phase']}) « {r['reponse'][:60]} »\" for r in d.get('reponses', []) if not r['juste'])[:400]))" "$D/controle-texte-instances.json" 2>/dev/null || echo "illisible")
  if grep -q '"ok": true' "$D/controle-texte-instances.json"; then journal "servir $nom : contrôle du texte par instance : $ct_"
  elif [ "$CONTROLE_TEXTE_BLOQUANT" = 1 ]; then journal "servir $nom : CONTRÔLE DU TEXTE PAR INSTANCE RATÉ ($ct_) : arrêt"; arreter; return 10
  else journal "servir $nom : contrôle du texte par instance : $ct_ (non bloquant : CONTROLE_TEXTE_BLOQUANT=0)"; fi
  # (protocole v10, § 2 point 3) le vidage du cache essayé dès le démarrage (drainage, puis /reset_prefix_cache sur chaque
  # instance) : un échec est dit ici ; chaque essai le refait et refuse de mesurer sans lui (pod/atelier/banc_moteur.py)
  py -m charge.x30 vider_cache $(printf '%s' "$amonts" | tr ',' ' ') --drainage-max-s 30 --moteur "$moteur" > "$D/vidage-demarrage.json" 2>&1
  if grep -q '"ok": true' "$D/vidage-demarrage.json"; then journal "servir $nom : vidage du cache des préfixes : possible sur chaque instance ($( [ "$moteur" = sglang ] && echo "/flush_cache de SGLang" || echo "VLLM_SERVER_DEV_MODE=1"), 127.0.0.1)"
  else journal "servir $nom : ATTENTION : vidage du cache IMPOSSIBLE ($(cut -c1-240 < "$D/vidage-demarrage.json")) : les essais seront refusés"; fi
  # la carte avec les instances : le type de chaque processus (M+C sous MPS) ; MPS demandé mais non utilisé : arrêt
  "$SMI_Q" -q > "$D/smi-q.txt" 2>&1
  py -m charge.cloture etat_carte "$D/smi-q.txt" $( [ "$mps" = 1 ] && echo --demon ) > "$D/carte.json" 2>/dev/null
  local clients; clients=$("$SMI_MPS" 2>/dev/null | grep -cE "M\+C")
  if [ "$mps" = 1 ] && [ "${clients:-0}" -lt "$n" ]; then journal "servir $nom : MPS demandé mais $clients clients M+C pour $n instances : arrêt"; arreter; return 7; fi
  # les processus de chaque instance (frontaux, cœurs moteurs) et les cibles de la collecte continue
  local pj="{"
  while read -r k p; do pj="$pj\"modele$( [ "$k" = 1 ] || echo "_$k")\": $p, "; done < "$D/pids"
  pj="$pj\"routeur\": $rp}"
  py - "$pj" > "$D/processus.json" 2>/dev/null <<'EOF'
import json, sys
from charge.sondes import ArbreProcessus
a = ArbreProcessus(json.loads(sys.argv[1]), fils=False)
a.refaire()
print(json.dumps([{k: v for k, v in e.items() if k != "famille"} | {"pid": q.pid} for e, q in a.suivis]))
EOF
  printf '{"racines": %s, "instances": [%s], "routeur": "http://127.0.0.1:%s", "etiquette": "%s"}\n' "$pj" \
    "$(echo "$amonts" | sed 's/[^,]*/"&"/g')" "$PORT_VLLM" "$nom" > "$C_DIR/cibles.json"
  if ! { vivant_c=$(cat "$W/collecte.pid" 2>/dev/null); [ -n "$vivant_c" ] && kill -0 "$vivant_c" 2>/dev/null; }; then
    PYSPY=""; [ -x "$W/venv/bin/py-spy" ] && PYSPY="$W/venv/bin/py-spy"
    rm -f "$C_DIR/ARRET"
    lancer_detache "$C_DIR/collecte.log" "$W/collecte.pid" env PYTHONPATH="$DEPOT" "$VTAU/bin/python" -m charge.collecte --sortie "$C_DIR" --cibles "$C_DIR/cibles.json" \
        --arret "$C_DIR/ARRET" --carte "$( [ "$CARTE" = nvidia-smi ] && echo nvidia-smi || echo simulee)" --smi-ms "${SMI_MS:-100}" \
        --pyspy "$PYSPY" --pyspy-periode-s "${PYSPY_PERIODE_S:-300}" --pyspy-duree-s "${PYSPY_DUREE_S:-20}" --file-copie "$SEANCE/a-copier.txt" \
        --trafic-fichier "$W/fin/trafic-montant" --seance-racine "$SEANCE" --plafond-octets "${PLAFOND_MONTANT_OCTETS:-10000000000}"
    journal "collecte continue lancée ($(cat "$W/collecte.pid") : processus et CPU par fil, /metrics brut, nvidia-smi, DCGM s'il est là, py-spy)"
  fi
  # (P0-3) l'empreinte de ce qui est mesuré : la configuration, les pids, le modèle servi, le commit du code
  export X30_MODELE_SERVI="$( if [ "$modele_c" != gemma26 ]; then py -m charge.x30 candidat "$modele_c" snapshot --hf-home "$HF_HOME"; elif [ "$poids" = w4a16 ]; then echo "$QUANT"; else echo "$FUSION"; fi)"
  export X30_COMMIT="$(cat "$DEPOT/COMMIT-ATELIER" 2>/dev/null || git -C "$DEPOT" rev-parse HEAD 2>/dev/null || cat "$DEPOT/COMMIT" 2>/dev/null)"
  # (protocole v10, § 2 point 5) l'identité COMPLÈTE, sur le contenu : poids, tokenizer, adaptateur, assistant MTP, gabarit,
  # trafic enregistré, code (commit, modifications, arbre réel), dépendances du venv de vLLM, pilote ; une fois par service
  # (le SHA-256 de chaque fichier est gardé en cache : $W/empreintes-cache.json) ; le détail dans identite.json
  py -m charge.x30 memoire_hote --etiquette "pret $nom" --journal "$AT/memoire-hote.jsonl" > "$D/memoire-hote-pret.json" 2>/dev/null
  local t_id=$SECONDS
  if [ "$moteur" = sglang ]; then export X30_PYTHON_MOTEUR="$W/venv-sglang/bin/python"; else unset X30_PYTHON_MOTEUR; fi
  # (porte 0) l'identité d'un candidat : son gabarit et son rejeu converti (ceux du 26B sinon)
  if [ "$modele_c" != gemma26 ]; then export X30_GABARIT="$X30_MODELE_SERVI/chat_template.jinja" X30_REJEU_DOSSIER="$(py -m charge.x30 dossier_rejeu "$CF" --w "$W")"
  else unset X30_GABARIT X30_REJEU_DOSSIER; fi
  export X30_MODELE_EMPREINTE="$(py -m charge.x30 identite_complete "$X30_MODELE_SERVI" --commit "$X30_COMMIT" --sortie "$D/identite.json")"
  journal "servir $nom : identité complète $X30_MODELE_EMPREINTE ($((SECONDS - t_id)) s ; $(py -c "import json, sys; d = json.load(open(sys.argv[1])); c = d['cache']; print(f\"{c['calcules']} fichiers hachés, {c['relus']} relus du cache ; \" + ', '.join(f'{k} {str(v)[:12]}' for k, v in d['composants'].items()))" "$D/identite.json" 2>/dev/null))"
  py - "$D" "$CJ" "$ID" "$pj" "$amonts" "$clients" "$PORT_VLLM" > "$SJ.tmp" <<'EOF'
import json, sys, time
from charge.x30 import empreinte, place_reelle
D, cj, ident, pj, amonts, clients, port = sys.argv[1:8]
c = json.load(open(cj))
n = c["N_INSTANCES"]
print(json.dumps({"etat": "pret", "nom": c["NOM"], "config": c, "empreinte": empreinte(c), "dossier": D, "id": ident,
                  "pids": json.loads(pj), "instances": amonts.split(","), "routeur": f"http://127.0.0.1:{port}",
                  "place_calculee": json.load(open(D + "/place.json")), "clients_mps": int(clients or 0),
                  "place_reelle": {str(k): place_reelle(f"{D}/service-{k}/vllm.log") for k in range(1, n + 1)},
                  "carte": json.load(open(D + "/carte.json")) if __import__("os").path.exists(D + "/carte.json") else None,
                  "controle_texte": open(D + "/controle-texte.txt").read().strip(), "pret": int(time.time()),
                  "memoire_hote": {k: json.load(open(f"{D}/memoire-hote-{k}.json")) for k in ("repos", "pret")
                                   if __import__("os").path.exists(f"{D}/memoire-hote-{k}.json") and __import__("os").path.getsize(f"{D}/memoire-hote-{k}.json")},
                  "modele": __import__("os").environ.get("X30_MODELE_SERVI", ""), "commit": __import__("os").environ.get("X30_COMMIT", ""),
                  "modele_empreinte": __import__("os").environ.get("X30_MODELE_EMPREINTE", ""),
                  "identite": __import__("charge.x30", fromlist=["identite"]).identite(empreinte(c), __import__("os").environ.get("X30_MODELE_SERVI", ""),
                              __import__("os").environ.get("X30_MODELE_EMPREINTE", ""), __import__("os").environ.get("X30_COMMIT", ""))}, ensure_ascii=False))
EOF
  mv -f "$SJ.tmp" "$SJ"; cp "$SJ" "$D/service.json"
  journal "servir $nom : PRÊT ($ID, $n instance(s), MPS $mps, $clients clients M+C) : $D"
  return 0
}

case "${1:-}" in
  demarrer) prendre_verrou servir || exit 3; demarrer "${2:?config.env}" ;;   # (P0-3) jamais sans le verrou de la carte
  arreter) prendre_verrou servir || exit 3; arreter ;;
  etat) cat "$SJ" 2>/dev/null || echo '{"etat": "aucun"}' ;;
  *) echo "usage : servir.sh demarrer <config.env> | arreter | etat"; exit 2 ;;
esac
