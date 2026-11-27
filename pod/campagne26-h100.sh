#!/usr/bin/env bash
# La campagne officielle v9 (banc/PROTOCOLE.md, bloc v9 en tête), côté machine louée : une des deux machines (le Mac les
# lance, pod/campagne26-h100-mac.sh ; à sec : pod/campagne26-h100-a-sec.sh). Ce qui change depuis la v8
# (pod/campagne-h100.sh) et seulement cela :
# - la finale seule (ORDRE=finale) : la référence n'est pas rejouée, c'est celle de la v8 (mêmes tâches de test, mêmes
#   robots ; son identité est vérifiée par le Mac avant le lancement, charge.campagne_v9 identite) ;
# - la finale : Gemma 4 26B-A4B, **deux instances** de vLLM sur la même H100 derrière charge/routeur.py (une conversation
#   reste sur son instance), chacune : poids FP8 à la volée, gabarit des outils figés, MTP du 26B à 3 tokens avec
#   disable_eagle_block_drop, rétention du préfixe 32, 4 096 × 64, place 0,47 de la carte, hôte de 200 Gio (400 au total,
#   connecteur simple, correctif de priorité), --stream-interval 4, hachage xxhash ; c'est la pile des 370/min validés
#   des séances folie 2 (11/11) et cumul (12/11) ; **agent « maxi »** (BANQUE_VARIANTE=maxi au serveur MCP et au moteur
#   de charge) ; et, si le protocole le retient, les poids **distillés du 31B** : l'adaptateur LoRA de la séance de
#   distillation (empreinte ADAPTATEUR_SHA256, posé par le Mac dans $W/adaptateur26/) refondu ici dans les poids
#   d'origine (pod/distiller_26b.py fusionner, une dizaine de minutes ; mêmes octets que la fusion de la séance) ;
# - la qualité au calme sur les 90 tâches de test × 4 passages, **à la graine v8** (banc/graine-officielle.json, révélée) :
#   ses passages sont ceux du calme v8 de la référence, appariés un à un sur le Mac ;
# - la grille v9 : 7 débits de 0,85 à 1,15 L_FINALE, départ au centre (§ 6 de la v8) ; les paliers à la graine officielle
#   v9 (posée par le Mac, empreinte commitée avant) ;
# - la capacité des robots mesurée sur cette machine juste avant sa grille : une rampe jusqu'à 1,3 × le besoin du plus
#   haut débit (× 2 pour B sans feu vert), arrêtée au premier palier raté ; au-dessus de ce qu'elle tient, aucun palier
#   n'est joué (« au moins X, limitée par l'instrument ») ; le centre hors de portée arrête la machine proprement ;
# - machines décalées sans chevauchement des grilles : A joue sa grille dès qu'elle est prête ; B prépare tout (poids,
#   fusion, service, calme) puis attend FEU_VERT, que le Mac pose quand A a fini sa grille (FEU_MAX_MIN au plus ; sans
#   feu vert, B ne joue que si l'instrument tient les deux machines à la fois).
# Puis resume.json, limite-v9.json, moities-v9.json, FIN.
set -uo pipefail

ICI="$(cd "$(dirname "$0")" && pwd)"
DEPOT="$(cd "$ICI/.." && pwd)"
W="${W:-/workspace}"
SEANCE="${SEANCE:-$W/seance}"
ETAPES="$SEANCE/etapes"
VTAU="${VTAU:-$W/venv-tau}"
MODELES=gemma26
NOM_SEANCE="${NOM_SEANCE:-campagne26}"
ROLE="${ROLE:-a}"    # a : grille dès que prête ; b : grille au feu vert (machines décalées)
case "$ROLE" in a) DUREE_DEFAUT=360 ;; b) DUREE_DEFAUT=480 ;; *) echo "ROLE=$ROLE : a ou b"; exit 2 ;; esac
DUREE_MAX_MIN="${DUREE_MAX_MIN:-$DUREE_DEFAUT}"   # A : 3 h à 4 h 30 prévues ; B : 4 h à 6 h 15 avec l'attente
A_SEC="${A_SEC:-0}"
MODELE_TEST="${MODELE_TEST:-}"
MANIFESTE_BLOQUANT="${MANIFESTE_BLOQUANT:-1}"
ATTENTE_COPIE_MIN="${ATTENTE_COPIE_MIN:-20}"
PORT_VLLM="${PORT_VLLM:-8000}"     # le routeur ; les instances sur PORT_VLLM + 1 et + 2
PORT_MCP="${PORT_MCP:-8765}"
CARTE="${CARTE:-nvidia-smi}"
export HF_HUB_DISABLE_XET="${HF_HUB_DISABLE_XET:-1}"   # leçon 1 de la v8 : le téléchargement Xet peut se bloquer sans erreur
# l'hôte : 400 Gio au total, partagés entre les deux instances, connecteur simple (comme la v8) ; machine de 500 Gio et plus
HOTE_GIO="${HOTE_GIO:-400}"; HOTE_CONNECTEUR=simple
HOTE_GIO_RAISON="hôte figé à $HOTE_GIO Gio au total (200 par instance), connecteur simple (protocole v9)"
SHM_MIN_GIO="${SHM_MIN_GIO:-$((HOTE_GIO + 20))}"; MEMOIRE_MIN_GIO="${MEMOIRE_MIN_GIO:-500}"
PREFIXE_ATTENDU="${PREFIXE_ATTENDU:-5568}"; PREFIXE_BLOQUANT="${PREFIXE_BLOQUANT:-1}"
# la finale v9
N_INSTANCES="${N_INSTANCES:-2}"; U_INSTANCE="${U_INSTANCE:-0.47}"; MBT_26="${MBT_26:-4096}"; MNS_26="${MNS_26:-64}"
RETENTION_26="${RETENTION_26:-32}"; STREAM_INTERVAL="${STREAM_INTERVAL:-4}"; VARIANTE_FINALE="${VARIANTE_FINALE:-maxi}"
ADAPTATEUR_SHA256="${ADAPTATEUR_SHA256:-}"   # vide : le 26B d'origine ; sinon l'adaptateur distillé retenu (protocole)
GABARIT_26="${GABARIT_26:-actuel}"           # actuel ou corrige : le gabarit retenu par la mise au point (protocole, GABARIT_26)
ORDRE="${ORDRE:-finale}"
L_FINALE="${L_FINALE:-}"; DEBITS_FINALE="${DEBITS_FINALE:-}"
PARTIE="${PARTIE:-test}"
GRAINES_DIR="${GRAINES_MACHINE:-$W/graines}"; export GRAINES_DIR
GRAINE="${GRAINE:-officielle:officielle-v9}"            # les paliers
GRAINE_CALME="officielle:officielle-v8"                 # le calme : la graine v8, révélée, pour apparier à la référence v8
EMPREINTE_GRAINE_V8=134072538d27d3dec036a76cdc9dc67c1065bb7294b568d52f1b9015d7900c40
N_CALME="${N_CALME:-360}"; CONCURRENCE="${CONCURRENCE:-16}"
_robots_figes='{"fournisseur": "openai,azure,amazon-bedrock"}'
ROBOT_IA_JSON="${ROBOT_IA_JSON:-$_robots_figes}"
ARRET_P95_S="${ARRET_P95_S:-30}"
CHAUFFE_MIN_S="${CHAUFFE_MIN_S:-600}"; CHAUFFE_MAX_S="${CHAUFFE_MAX_S:-600}"; STABILITE_S="${STABILITE_S:-120}"
FENETRE_S="${FENETRE_S:-900}"; VIDAGE_MAX_S="${VIDAGE_MAX_S:-1800}"; FACTEUR_REFLEXION="${FACTEUR_REFLEXION:-1}"
ROBOT="${ROBOT:-ia}"; ROBOTS_IA="${ROBOTS_IA:-0}"
BENCH_S="${BENCH_S:-180}"
# la capacité des robots (§ 4 en v9) : rampe calculée (charge.campagne_v9 paliers_capacite), sauf CAPACITE_PALIERS imposés
CAPACITE_APPELS="${CAPACITE_APPELS:-4.66}"; CAPACITE_FACTEUR="${CAPACITE_FACTEUR:-1.3}"; CAPACITE_PAS="${CAPACITE_PAS:-6}"
CAPACITE_DUREE_S="${CAPACITE_DUREE_S:-45}"; CAPACITE_PLAFOND_USD="${CAPACITE_PLAFOND_USD:-1.5}"
CAPACITE_PALIERS="${CAPACITE_PALIERS:-}"; CAPACITE_URL="${CAPACITE_URL:-}"
FEU_MAX_MIN="${FEU_MAX_MIN:-180}"
TEXTES="${TEXTES:-$SEANCE/conversations-texte.jsonl}"
REGLAGES_NOMS="ROLE DUREE_MAX_MIN HOTE_GIO SHM_MIN_GIO MEMOIRE_MIN_GIO PREFIXE_ATTENDU PREFIXE_BLOQUANT N_INSTANCES U_INSTANCE MBT_26 MNS_26 RETENTION_26 STREAM_INTERVAL VARIANTE_FINALE ADAPTATEUR_SHA256 GABARIT_26 ORDRE L_FINALE DEBITS_FINALE PARTIE GRAINE N_CALME CONCURRENCE ROBOT_IA_JSON ARRET_P95_S CHAUFFE_MIN_S CHAUFFE_MAX_S STABILITE_S FENETRE_S VIDAGE_MAX_S FACTEUR_REFLEXION ROBOT ROBOTS_IA BENCH_S CAPACITE_APPELS CAPACITE_FACTEUR CAPACITE_PAS CAPACITE_DUREE_S CAPACITE_PLAFOND_USD CAPACITE_PALIERS FEU_MAX_MIN CARTE"
# shellcheck source=reglages-seance.sh
source "$ICI/reglages-seance.sh"
export FICHIER_ACTIVITE="${FICHIER_ACTIVITE:-$W/activite}"
mkdir -p "$ETAPES"
rm -f "$SEANCE/FIN" "$SEANCE/COPIE_OK"

# ------------------------------------------------------------------------------------------- refus avant toute dépense
# (avant l'installation et les 52 Go du 26B : FIN, le Mac copie puis détruit la machine)
arret_tot() { echo "$(date -u +%Y-%m-%dT%H:%M:%SZ) séance : ARRÊT : $*" | tee -a "$SEANCE/seance.log"; touch "$SEANCE/FIN"; exit 1; }
# (venv-tau n'est relié dans $W qu'à l'installation : charge.campagne_v9 grille ne demande que la bibliothèque standard)
PY_PRE="$VTAU/bin/python"; [ -x "$PY_PRE" ] || PY_PRE=/opt/venv-tau/bin/python; [ -x "$PY_PRE" ] || PY_PRE=python3
sha() { (sha256sum "$1" 2>/dev/null || shasum -a 256 "$1" 2>/dev/null) | cut -c1-64; }
[ "$ORDRE" = finale ] || arret_tot "ORDRE=$ORDRE : la v9 ne joue que la finale (la référence est celle de la v8 ; la rejouer demande une v9.1 répétée à sec)"
attendue=$(PYTHONPATH="$DEPOT" "$PY_PRE" -m charge.campagne_v9 grille "${L_FINALE:-0}" 2>&1) \
  || arret_tot "L_FINALE=${L_FINALE:-vide} : grille impossible ($(echo "$attendue" | tail -1)) ; L se fixe avant le gel (genou du rejeu × 0,95)"
[ "$DEBITS_FINALE" = "$attendue" ] || arret_tot "DEBITS_FINALE=${DEBITS_FINALE:-vide} n'est pas la grille v9 de L_FINALE=$L_FINALE ($attendue)"
case "$GABARIT_26" in
  actuel) GABARIT_FICHIER="$ICI/tool_chat_template_gemma4_outils_figes.jinja"; GABARIT_SHA=c86277cb70c34ab61aa7d17619cd227961e130a310dc70d57fff97055ff0a20b ;;
  corrige) GABARIT_FICHIER="$ICI/tool_chat_template_gemma4_outils_figes_corrige.jinja"; GABARIT_SHA=16fe731d147e9c6bb0dd2dc9ad6d811a5c309299f7a7082907dbb13e9fe5626f ;;
  *) arret_tot "GABARIT_26=$GABARIT_26 : « actuel » ou « corrige » (inscrit dans le protocole par la mise au point)" ;;
esac
[ "$(sha "$GABARIT_FICHIER")" = "$GABARIT_SHA" ] || arret_tot "gabarit « $GABARIT_26 » : $GABARIT_FICHIER n'a pas l'empreinte $GABARIT_SHA"
export GABARIT_OUTILS="$GABARIT_FICHIER"   # pod/servir-gemma26-outils-figes.sh
if [ -n "$ADAPTATEUR_SHA256" ]; then
  h=$(sha "$W/adaptateur26/adaptateur.safetensors")
  [ "$h" = "$ADAPTATEUR_SHA256" ] || arret_tot "adaptateur distillé absent ou d'une autre empreinte (${h:-absent}, attendu $ADAPTATEUR_SHA256)"
fi

# shellcheck source=marches-commun.sh
source "$ICI/marches-commun.sh"
journal "$HOTE_GIO_RAISON ; machine $ROLE ; grille de la finale $DEBITS_FINALE (L_FINALE = $L_FINALE/min) ; agent « $VARIANTE_FINALE » ; gabarit « $GABARIT_26 » ($(basename "$GABARIT_FICHIER"), ${GABARIT_SHA:0:16}…)"
if [ "$HOTE_MODE" != simple ] || [ "$HOTE_GIO" != 400 ]; then
  journal "ARRÊT : machine non conforme pour la campagne ($HOTE_RAISON ; hôte $HOTE_GIO Gio) : il faut au moins $MEMOIRE_MIN_GIO Gio de mémoire de conteneur"
  terminer_seance "machine non conforme"; exit 1
fi
# leçon 2 de la v8 : l'état de la carte au repos, écrit avant tout service (la chaîne l'a déjà contrôlé avant le lancement)
[ "$CARTE" = nvidia-smi ] && journal "carte au repos : $(nvidia-smi --query-gpu=name,temperature.gpu,clocks_event_reasons.hw_slowdown,clocks_event_reasons.hw_thermal_slowdown,clocks_event_reasons.sw_thermal_slowdown --format=csv,noheader 2>&1 | head -1)"

# ------------------------------------------------------------------------------------------- 0. graines, tête MTP, poids distillés
if [ "${GRAINE%%:*}" = officielle ]; then
  e=$(py -c "from charge import calendrier as c; print(c.empreinte(c.lire_graine('${GRAINE#*:}')))" 2>&1) \
    || { journal "ARRÊT : graine officielle v9 absente de $GRAINES_DIR ($e)"; terminer_seance "graine absente"; exit 1; }
  journal "graine officielle « ${GRAINE#*:} » (paliers) lue dans $GRAINES_DIR, empreinte $e"
fi
# la graine v8, révélée après la campagne v8 (banc/graine-officielle.json) : le calme v9 rejoue exactement ses passages
e8=$(py - "$DEPOT/banc/graine-officielle.json" "$GRAINES_DIR/officielle-v8.json" <<'EOF'
import json, shutil, sys
from charge import calendrier as c
g = json.load(open(sys.argv[1]))
assert c.empreinte(g["graine"]) == g["empreinte"], "graine v8 non conforme à son empreinte"
shutil.copyfile(sys.argv[1], sys.argv[2])
print(g["empreinte"])
EOF
)
[ "$e8" = "$EMPREINTE_GRAINE_V8" ] || { journal "ARRÊT : graine v8 du calme : ${e8:-illisible} (attendu $EMPREINTE_GRAINE_V8)"; terminer_seance "graine v8"; exit 1; }
journal "graine du calme : la graine v8 révélée (officielle-v8, empreinte $e8) : mêmes passages que le calme v8 de la référence"

MTP26_DEPOT="google/gemma-4-26B-A4B-it-assistant"; MTP26_REVISION="6e5aaaf4c42b98394530b8fda2e95cadd65c151c"
if ! fait poids-mtp26; then
  journal "téléchargement de la tête MTP du 26B $MTP26_DEPOT @ $MTP26_REVISION"
  if "$W/venv/bin/hf" download "$MTP26_DEPOT" --revision "$MTP26_REVISION" > "$SEANCE/hf-mtp26.log" 2>&1; then marquer poids-mtp26
  else echouer poids-mtp26 "téléchargement (voir hf-mtp26.log)"; terminer_seance "tête MTP absente"; exit 1; fi
fi
SPEC_26="{\"method\":\"mtp\",\"model\":\"$MTP26_DEPOT\",\"revision\":\"$MTP26_REVISION\",\"num_speculative_tokens\":3,\"disable_eagle_block_drop\":true}"
FUSION="${FUSION:-$(dirname "$HF_HOME")/gemma-4-26B-A4B-distille}"
if [ -n "$ADAPTATEUR_SHA256" ]; then
  # Les poids distillés : l'adaptateur de la séance de distillation, refondu dans l'instantané d'origine (même recette,
  # même fichier : mêmes octets ; fusion.json comparé à celui de la séance quand le Mac l'a envoyé)
  if ! fait fusion; then
    SNAP26="$HF_HOME/hub/models--google--gemma-4-26B-A4B-it/snapshots/$(revision gemma26)"
    PY_FUSION="$W/venv/bin/python"; SIMULER=(); [ "$A_SEC" = 1 ] && { PY_FUSION="$VTAU/bin/python"; SIMULER=(--simuler); }
    rm -rf "$FUSION"; actif
    journal "fusion de l'adaptateur distillé (empreinte $ADAPTATEUR_SHA256) dans $SNAP26 → $FUSION"
    ( HF_HUB_OFFLINE=1 PYTHONPATH="$DEPOT" "$PY_FUSION" "$ICI/distiller_26b.py" fusionner --modele "$SNAP26" --adaptateur "$W/adaptateur26" \
        --sortie "$FUSION" ${SIMULER[@]+"${SIMULER[@]}"} ) > "$SEANCE/fusion.log" 2>&1 &
    p=$!
    while kill -0 "$p" 2>/dev/null; do actif; sleep 10; done
    wait "$p" || { echouer fusion "voir fusion.log : $(tail -2 "$SEANCE/fusion.log" | tr '\n' ' ' | cut -c1-300)"; terminer_seance "fusion en échec"; exit 1; }
    cp "$FUSION/fusion.json" "$SEANCE/fusion.json"
    if [ -f "$W/adaptateur26/fusion-reference.json" ]; then
      v=$(py - "$SEANCE/fusion.json" "$W/adaptateur26/fusion-reference.json" <<'EOF'
import json, sys
a, b = (json.load(open(x)) for x in sys.argv[1:])
cles = [k for k in ("modules", "poids_modifies", "delta_relatif", "adaptateur") if k in b]
diff = [k for k in cles if a.get(k) != b.get(k)]
print(("DIFFÉRENTE : " + ", ".join(diff)) if diff else "identique à la séance de distillation (" + ", ".join(cles) + ")")
sys.exit(1 if diff else 0)
EOF
) || { journal "ARRÊT : fusion $v"; echouer fusion "fusion différente de la séance de distillation"; terminer_seance "fusion différente"; exit 1; }
      journal "fusion : $v"
    else
      journal "fusion : pas de fusion.json de la séance de distillation pour comparer (seule l'empreinte de l'adaptateur est vérifiée)"
    fi
    marquer fusion
  fi
  export MODELE_26="$FUSION" NOM_SERVI_26="gemma-4-26B-A4B-distille"
  journal "finale servie avec les poids distillés ($FUSION, nom servi $NOM_SERVI_26)"
else
  unset MODELE_26
  journal "finale servie avec le 26B d'origine (google/gemma-4-26B-A4B-it @ $(revision gemma26))"
fi

# ------------------------------------------------------------------------------------------- outils de la finale
CACHE_VLLM="${VLLM_CACHE_ROOT:-$( [ "$A_SEC" = 1 ] && echo "$W/vllm-cache" || echo "$HOME/.cache/vllm")}"
vider_cache_compilation() {
  local c="$CACHE_VLLM/torch_compile_cache/torch_aot_compile"
  if [ -d "$c" ]; then journal "cache de compilation AOT vidé ($c)"; rm -rf "$c"; fi
  return 0
}
correctif_hote() {   # la priorité normale des transferts de l'hôte (kernel/offload_hote/patcher.py), comme la finale v8
  fait correctif-hote && return 0
  if [ "$A_SEC" = 1 ]; then journal "correctif de l'hôte : simulé (à sec)"; marquer correctif-hote; return 0; fi
  local paquet
  paquet=$("$W/venv/bin/python" -c 'import importlib.util; print(next(iter(importlib.util.find_spec("vllm").submodule_search_locations)))') || return 1
  "$W/venv/bin/python" "$DEPOT/kernel/offload_hote/patcher.py" appliquer --vllm "$paquet" > "$SEANCE/patch-hote.log" 2>&1 || return 1
  journal "correctif de l'hôte appliqué : $(tr '\n' ';' < "$SEANCE/patch-hote.log" | cut -c1-300)"
  marquer correctif-hote
}
xxhash_present() {   # --prefix-caching-hash-algo xxhash veut le paquet xxhash dans le Python de vLLM
  [ "$A_SEC" = 1 ] && { journal "xxhash : simulé (à sec)"; return 0; }
  "$W/venv/bin/python" -c "import xxhash" 2>/dev/null && return 0
  VIRTUAL_ENV="$W/venv" "${UV:-/opt/uv/bin/uv}" pip install -q xxhash > "$SEANCE/xxhash.log" 2>&1 \
    || "$W/venv/bin/python" -m pip install -q xxhash >> "$SEANCE/xxhash.log" 2>&1
  "$W/venv/bin/python" -c "import xxhash" 2>/dev/null
}
mcp_variante() {   # le serveur MCP du banc avec la variante de l'agent (BANQUE_VARIANTE), relancé hors conversation
  local v="$1"
  [ "$(cat "$W/mcp.variante" 2>/dev/null)" = "$v" ] && vivant "$W/mcp.pid" && return 0
  [ -f "$W/mcp.pid" ] && tuer_arbre "$(cat "$W/mcp.pid")"
  for _ in $(seq 30); do curl -s -o /dev/null "http://127.0.0.1:$PORT_MCP/mcp" || break; sleep 1; done
  (cd "$DEPOT" && PYTHONPATH="$DEPOT" BANQUE_VARIANTE="$v" detache nohup "$VTAU/bin/python" -m mcp_banque.serveur --domaine banque \
     --port "$PORT_MCP" --delai-outil 0.3 > "$SEANCE/mcp-${v:-reference}.log" 2>&1 & echo $! > "$W/mcp.pid")
  for _ in $(seq 60); do curl -s -o /dev/null "http://127.0.0.1:$PORT_MCP/mcp" && break; sleep 1; done
  curl -s -o /dev/null "http://127.0.0.1:$PORT_MCP/mcp" || { journal "ÉCHEC : le serveur MCP (variante « ${v:-aucune} ») ne répond pas"; return 1; }
  echo "$v" > "$W/mcp.variante"
  journal "serveur MCP relancé avec la variante « ${v:-aucune} » (BANQUE_VARIANTE)"
}
PIDS_26=""; ROUTEUR_PID=""
arreter_deux() {   # les deux moteurs et le routeur, puis leurs ports (et la mémoire de la carte : arreter_arbre)
  arreter_arbre ${PIDS_26:-} ${ROUTEUR_PID:-} || return 1
  local k ports="$PORT_VLLM"
  for k in $(seq "$N_INSTANCES"); do ports="$ports $((PORT_VLLM + k))"; done
  attendre_ports_arretes $ports || return 1
  PIDS_26=""; ROUTEUR_PID=""; SERVICE=""; PIDS_JSON=""; rm -f "$W/routeur.pid"
}
servir_deux() {   # servir_deux <dossier> : les instances l'une après l'autre (chacune mesure sa place), puis le routeur
  local D="$1" k amonts="" port_avant="$PORT_VLLM" hote_avant=("${ARGS_HOTE[@]}") s
  ARGS_HOTE=(--kv-offloading-size "$((HOTE_GIO / N_INSTANCES))" --kv-offloading-backend native)
  REGLAGE=(--max-num-batched-tokens "$MBT_26" --max-num-seqs "$MNS_26")
  ARGS_EN_PLUS=(--limit-mm-per-prompt '{"image":0,"audio":0,"video":0}' --speculative-config "$SPEC_26"
                --prefix-cache-retention-interval "$RETENTION_26" --gpu-memory-utilization "$U_INSTANCE"
                --stream-interval "$STREAM_INTERVAL" --prefix-caching-hash-algo xxhash)
  PIDS_26=""
  for k in $(seq "$N_INSTANCES"); do
    PORT_VLLM=$((port_avant + k)); s="$D/service$( [ "$k" = 1 ] || echo "-$k")"
    if ! servir "$s" gemma26-figes 1; then
      PORT_VLLM="$port_avant"; ARGS_HOTE=("${hote_avant[@]}"); PIDS_26="$PIDS_26 ${SERVICE:-}"
      journal "ÉCHEC : l'instance $k ne démarre pas (voir $s/vllm.log)"; arreter_deux; return 1
    fi
    PIDS_26="$PIDS_26 $SERVICE"; amonts="$amonts${amonts:+,}http://127.0.0.1:$PORT_VLLM"
    journal "instance $k (port $PORT_VLLM) : $(grep -hoE "Model loading took [0-9.]+ GiB|Available KV cache memory: [0-9.]+ GiB|GPU KV cache size: [0-9,]+ tokens" "$s/vllm.log" 2>/dev/null | sort -u | tr '\n' ';') FP8 : $(grep -iE "quantiz" "$s/vllm.log" 2>/dev/null | grep -iE "layer|expert|moe" | head -1 | cut -c1-160)"
  done
  PORT_VLLM="$port_avant"; ARGS_HOTE=("${hote_avant[@]}")
  (cd "$DEPOT" && PYTHONPATH="$DEPOT" detache nohup "$VTAU/bin/python" -m charge.routeur --port "$PORT_VLLM" --amont "$amonts" \
     > "$D/routeur.log" 2>&1 < /dev/null & echo $! > "$W/routeur.pid")
  ROUTEUR_PID=$(cat "$W/routeur.pid")
  for _ in $(seq 60); do curl -sf "http://127.0.0.1:$PORT_VLLM/health" > /dev/null && break; sleep 1; done
  curl -sf "http://127.0.0.1:$PORT_VLLM/health" > /dev/null || { journal "ÉCHEC : le routeur ne répond pas (voir $D/routeur.log)"; arreter_deux; return 1; }
  ID=$(curl -s "http://127.0.0.1:$PORT_VLLM/v1/models" | "$VTAU/bin/python" -c "import json,sys; print(json.load(sys.stdin)['data'][0]['id'])")
  set -- $PIDS_26; SERVICE="$1"
  PIDS_JSON="{\"modele\": $1, \"modele_2\": ${2:-0}, \"routeur\": $ROUTEUR_PID}"
  journal "finale : $N_INSTANCES instances (place $U_INSTANCE chacune, hôte $((HOTE_GIO / N_INSTANCES)) Gio chacune) derrière le routeur (port $PORT_VLLM, processus $ROUTEUR_PID) ; servi sous le nom $ID"
}
action_sante() {
  local D="$1"
  timeout $((BENCH_S + 300)) "$W/venv/bin/vllm" bench serve --backend openai-chat \
    --base-url "http://127.0.0.1:$PORT_VLLM" --endpoint /v1/chat/completions --model "$ID" \
    --dataset-name random --random-input-len 3000 --random-output-len 200 \
    --request-rate 2 --num-prompts $((BENCH_S * 2)) --seed 0 \
    --save-result --result-dir "$D" --result-filename sante.json > "$D/sante.log" 2>&1 \
    && journal "finale : santé : $(py -m charge.reperage_outils ligne-bench "$D/sante.json")"
}
FEU_MULT=1
attendre_feu() {   # B : la grille attend que A ait fini la sienne (le Mac pose FEU_VERT) ; sinon le besoin double
  FEU_MULT=1
  [ "$ROLE" = b ] || return 0
  if [ -f "$SEANCE/FEU_VERT" ]; then journal "feu vert déjà posé : la grille de A est finie"; return 0; fi
  journal "attente du feu vert (FEU_VERT, posé par le Mac quand A a fini sa grille) : $FEU_MAX_MIN min au plus"
  local fin=$(( $(date +%s) + FEU_MAX_MIN * 60 ))
  while [ ! -f "$SEANCE/FEU_VERT" ] && [ "$(date +%s)" -lt "$fin" ]; do actif; sleep 5; done
  if [ -f "$SEANCE/FEU_VERT" ]; then journal "feu vert reçu : la grille de A est finie"
  else FEU_MULT=2; journal "PAS DE FEU VERT en $FEU_MAX_MIN min : les deux grilles peuvent se chevaucher, la capacité des robots est jugée pour deux machines"; fi
}
PLAFOND_INSTRUMENT=""
action_capacite() {   # juste avant la grille : la rampe, arrêtée au premier palier raté, puis le plafond de l'instrument
  local D="$1" d7="${DEBITS_FINALE##*,}" paliers
  paliers="$CAPACITE_PALIERS"
  [ -n "$paliers" ] || paliers=$(py -m charge.campagne_v9 paliers_capacite "$d7" --multiplicateur "$FEU_MULT" --appels "$CAPACITE_APPELS" \
                                  --facteur "$CAPACITE_FACTEUR" --pas "$CAPACITE_PAS" --duree "$CAPACITE_DUREE_S")
  journal "capacité des robots : rampe $paliers appels/s ($( [ -n "$CAPACITE_PALIERS" ] && echo "paliers imposés" || echo "jusqu'à $CAPACITE_FACTEUR × le besoin de $d7/min$( [ "$FEU_MULT" = 2 ] && echo ", deux machines")"), arrêt au premier palier raté"
  py -m charge.capacite_robots --paliers "$paliers" --plafond-usd "$CAPACITE_PLAFOND_USD" --fournisseur openai,azure,amazon-bedrock \
    --arret-au-premier-rate ${CAPACITE_URL:+--url "$CAPACITE_URL"} --sortie "$D/capacite-robots.json" > "$D/capacite-robots.log" 2>&1 \
    || journal "capacité des robots : charge.capacite_robots en erreur (voir capacite-robots.log)"
  local v; v=$(py -m charge.campagne_v9 plafond "$D/capacite-robots.json" "$DEBITS_FINALE" --multiplicateur "$FEU_MULT" \
                 --appels "$CAPACITE_APPELS" --facteur "$CAPACITE_FACTEUR" --sortie "$D/plafond.json" 2>&1)
  local r=$?
  journal "capacité des robots : $(tail -1 "$D/capacite-robots.log" 2>/dev/null) ; $v"
  [ "$r" = 0 ] || return 1
  PLAFOND_INSTRUMENT=$(py -c "import json; p = json.load(open('$D/plafond.json')); print('' if p['tout_jouable'] else p['plafond'])")
  return 0
}

# ------------------------------------------------------------------------------------------- 1. la finale
jouer_finale26() {
  local D="$SEANCE/m2-finale"
  fait m2 && { journal "finale : déjà faite"; return 0; }
  mkdir -p "$D"
  correctif_hote || { echouer m2 "correctif de l'hôte (voir patch-hote.log)"; return 1; }
  xxhash_present || { echouer m2 "paquet xxhash absent (voir xxhash.log)"; return 1; }
  export AGENT_OFFLOAD_PRIO=normale
  mcp_variante "$VARIANTE_FINALE" || { echouer m2 "serveur MCP avec la variante"; return 1; }
  export BANQUE_VARIANTE="$VARIANTE_FINALE"   # le moteur de charge et le calme : mêmes consignes, mêmes lectures enchaînées
  vider_cache_compilation
  journal "marche 2 (finale) : service, débits $DEBITS_FINALE clients/min"
  servir_deux "$D/services" || { echouer m2 "les deux instances ou le routeur ne démarrent pas"; return 1; }
  if ! fait m2-prefixe; then
    if prefixe "$D"; then marquer m2-prefixe
    else echouer m2 "GABARIT INACTIF : préfixe partagé sous $PREFIXE_ATTENDU tokens (voir $D/prefixe.json) ; aucun palier joué"
         arreter_deux; return 1; fi
  fi
  fait m2-sante || { actif; action_sante "$D" && marquer m2-sante || echouer m2-sante "vllm bench serve (voir sante.log) ; la séance continue"; }
  if ! fait m2-calme; then
    actif
    local g="$GRAINE"; GRAINE="$GRAINE_CALME"
    if calme "$D/calme"; then marquer m2-calme; journal "finale : calme (graine v8) : $(py -m charge.marches_outils calme "$D/calme") ; moitiés : $(py -m charge.campagne_v9 moities "$D/calme")"
    else echouer m2-calme "charge.calme (voir calme.log)"; fi
    GRAINE="$g"
  fi
  curl -s "http://127.0.0.1:$PORT_VLLM/metrics" > "$D/metrics-avant.prom"
  attendre_feu
  actif
  if ! action_capacite "$D"; then
    journal "ARRÊT PROPRE : l'instrument ne tient pas le centre de la grille ; aucun palier joué (protocole v9)"
    echouer m2-capacite "capacité des robots insuffisante pour le centre"; echo "$FEU_MULT" > "$ETAPES/m2-capacite.multiplicateur"
    arreter_deux; return 1
  fi
  marquer m2-capacite
  [ -n "$PLAFOND_INSTRUMENT" ] && journal "plafond de l'instrument : $PLAFOND_INSTRUMENT/min (au-dessus, rien n'est joué)"
  if PLAFOND_INSTRUMENT="$PLAFOND_INSTRUMENT" paliers_grille "$D" "${DEBITS_FINALE#grille:}"; then :; else echouer m2-grille "charge.moteur (voir $D)"; fi
  journal "GRILLE FINIE : $(py -m charge.campagne_v9 limite "$D" --sortie "$SEANCE/limite-v9.json")"
  curl -s "http://127.0.0.1:$PORT_VLLM/metrics" > "$D/metrics-apres.prom"
  py -m charge.marches_outils spec "$D/metrics-avant.prom" "$D/metrics-apres.prom" > "$D/spec.json"
  journal "finale : acceptation du MTP (deux instances) : $(tr -d '\n' < "$D/spec.json" | cut -c1-200)"
  curl -s "http://127.0.0.1:$PORT_VLLM/routeur" > "$D/routeur.json"
  journal "finale : répartition du routeur : $(tr -d '\n' < "$D/routeur.json" | cut -c1-300)"
  arreter_deux || { echouer m2 "arrêt incomplet"; return 1; }
  unset BANQUE_VARIANTE AGENT_OFFLOAD_PRIO
  marquer m2
}
journal "ordre des configurations sur cette machine : finale seule (référence v8, non rejouée) ; machine $ROLE"
jouer_finale26

# ------------------------------------------------------------------------------------------- 2. résumé, fin
[ -f "$SEANCE/m2-finale/calme/journal.jsonl" ] && py - "$SEANCE/m2-finale/calme" "$SEANCE/moities-v9.json" <<'EOF'
import json, sys
from charge.campagne_v9 import moities
json.dump(moities(sys.argv[1]), open(sys.argv[2], "w"), ensure_ascii=False, indent=1)
EOF
py -m charge.marches_outils resume "$SEANCE" "$PREFIXE_ATTENDU" "m2-finale:finale"
journal "résumé : $(tr '\n' ' ' < "$SEANCE/resume.txt" | cut -c1-800)"
terminer_seance "résumé dans $SEANCE/resume.txt"
