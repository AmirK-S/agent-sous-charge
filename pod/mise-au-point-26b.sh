#!/usr/bin/env bash
# La mise au point de la v9 (banc/PROTOCOLE.md, bloc v9 ; règles : charge/mise_au_point.py), côté machine louée : UNE
# H100, courte, **sans robots en charge** (les robots ne jouent qu'au calme : environ 0,25 $ en tout). Elle donne
# L_FINALE (le genou du rejeu × 0,95) et tranche le gabarit corrigé. Lancée par le Mac (pod/mise-au-point-26b-mac.sh,
# qui passe par pod/essai-h100-mac.sh : copie vérifiée, minuterie, destruction) ; à sec : pod/mise-au-point-26b-a-sec.sh.
# 1. la finale v9 servie exactement comme pod/campagne26-h100.sh : 26B-A4B en deux instances derrière charge/routeur.py,
#    agent « maxi », avec les poids distillés si ADAPTATEUR_SHA256 est donné (voie A : l'adaptateur envoyé dans
#    $W/adaptateur26/, refondu ici dans l'instantané d'origine), sinon le 26B d'origine ;
# 2. l'enregistrement du trafic naturel de cette finale : N_ENREG (400) conversations de DÉVELOPPEMENT, robots en direct,
#    CONCURRENCE (32) à la fois, graine neuve GRAINE_ENREG (refusée si c'est 2026, la v8, la v9, ou celle de la
#    distillation), textes complets, tokens de chaque appel (rejeu/conversations.jsonl) ;
# 3. le rejeu de ce trafic sans robots (charge.moteur --rejeu), paliers courts (chauffe 120 s, fenêtre 300 s, conditions
#    du § 7), montée géométrique DEBITS_MONTEE puis affinage par pas de 5 % jusqu'au premier rejet : le genou est le
#    dernier palier validé ;
# 4. le bras « gabarit corrigé » : le même trafic réécrit comme le gabarit corrigé l'aurait rendu
#    (charge/gabarit_corrige.py ; le gabarit servi ne joue pas au rejeu en tokens), rejoué au genou du témoin puis à
#    + 5 % (même calendrier) ; puis le service redémarré avec le gabarit corrigé (fichier à part, empreinte vérifiée),
#    son contrôle sur le /tokenize, et sa qualité au calme (développement × 2 = 180, robots en direct, même graine :
#    appariée aux 180 premières conversations de l'enregistrement) ; s'il est retenu et que le temps le permet, sa
#    montée continue par pas de 5 % (son propre genou) ;
# 5. la décision (règle écrite d'avance : gain ≥ 3 % au genou, qualité à −1 point ou mieux), L_FINALE, resume.json/txt,
#    FIN. Étapes reprenables (fait/marquer) ; minuterie de 2 h 30 au plus ; chaque palier ne part que s'il tient dans le
#    temps restant (priorité : le genou du témoin, puis le bras corrigé, puis sa qualité, puis sa montée).
set -uo pipefail

ICI="$(cd "$(dirname "$0")" && pwd)"
DEPOT="$(cd "$ICI/.." && pwd)"
W="${W:-/workspace}"
SEANCE="${SEANCE:-$W/seance}"
ETAPES="$SEANCE/etapes"
VTAU="${VTAU:-$W/venv-tau}"
MODELES=gemma26
NOM_SEANCE="${NOM_SEANCE:-mise-au-point-26b}"
DUREE_MAX_MIN="${DUREE_MAX_MIN:-150}"             # 2 h 30 au plus (prévu : environ 2 h 10)
A_SEC="${A_SEC:-0}"
MODELE_TEST="${MODELE_TEST:-}"
MANIFESTE_BLOQUANT="${MANIFESTE_BLOQUANT:-1}"
ATTENTE_COPIE_MIN="${ATTENTE_COPIE_MIN:-20}"
PORT_VLLM="${PORT_VLLM:-8000}"     # le routeur ; les instances sur PORT_VLLM + 1 et + 2
PORT_MCP="${PORT_MCP:-8765}"
CARTE="${CARTE:-nvidia-smi}"
export HF_HUB_DISABLE_XET="${HF_HUB_DISABLE_XET:-1}"
# la finale v9, exactement comme pod/campagne26-h100.sh
HOTE_GIO="${HOTE_GIO:-400}"; HOTE_CONNECTEUR=simple
HOTE_GIO_RAISON="hôte figé à $HOTE_GIO Gio au total (200 par instance), connecteur simple (protocole v9)"
SHM_MIN_GIO="${SHM_MIN_GIO:-$((HOTE_GIO + 20))}"; MEMOIRE_MIN_GIO="${MEMOIRE_MIN_GIO:-500}"
PREFIXE_ATTENDU="${PREFIXE_ATTENDU:-5568}"; PREFIXE_BLOQUANT="${PREFIXE_BLOQUANT:-1}"
N_INSTANCES="${N_INSTANCES:-2}"; U_INSTANCE="${U_INSTANCE:-0.47}"; MBT_26="${MBT_26:-4096}"; MNS_26="${MNS_26:-64}"
RETENTION_26="${RETENTION_26:-32}"; STREAM_INTERVAL="${STREAM_INTERVAL:-4}"; VARIANTE_FINALE="${VARIANTE_FINALE:-maxi}"
ADAPTATEUR_SHA256="${ADAPTATEUR_SHA256:-}"   # vide : le 26B d'origine ; sinon l'adaptateur envoyé (voie A)
# 2. l'enregistrement (développement seulement)
PARTIE="${PARTIE:-dev}"
N_ENREG="${N_ENREG:-400}"; CONCURRENCE="${CONCURRENCE:-32}"; GRAINE_ENREG="${GRAINE_ENREG:-7301117}"
GRAINE_DISTILLATION=7300101
_robots_figes='{"fournisseur": "openai,azure,amazon-bedrock"}'
ROBOT_IA_JSON="${ROBOT_IA_JSON:-$_robots_figes}"
ROBOT="${ROBOT:-ia}"; ROBOTS_IA="${ROBOTS_IA:-0}"
# 3. le rejeu du bras témoin
DEBITS_MONTEE="${DEBITS_MONTEE:-300,360,430,520,620,740}"; PAS_AFFINAGE="${PAS_AFFINAGE:-1.05}"; MAX_DESCENTE="${MAX_DESCENTE:-4}"
CHAUFFE_MIN_S="${CHAUFFE_MIN_S:-120}"; CHAUFFE_MAX_S="${CHAUFFE_MAX_S:-120}"; STABILITE_S="${STABILITE_S:-120}"
FENETRE_S="${FENETRE_S:-300}"; VIDAGE_MAX_S="${VIDAGE_MAX_S:-900}"   # 17/11 : 120 s coupait des conversations saines (« non finies », comptées en pannes); FACTEUR_REFLEXION="${FACTEUR_REFLEXION:-1}"
ARRET_P95_S="${ARRET_P95_S:-30}"
GRAINE_REJEU="${GRAINE_REJEU:-$GRAINE_ENREG}"     # le calendrier des arrivées : le même pour les deux bras (appariés)
# 4. le bras corrigé
N_QUALITE="${N_QUALITE:-180}"                     # développement × 2 (90 tâches) : les 180 premières de l'enregistrement
CORRIGE_IDS="${CORRIGE_IDS:-}"                    # à sec : « fin;nl;canal » (le faux serveur n'a pas les tokens de Gemma)
# le temps (minutes) : un palier, la qualité du corrigé (redémarrage compris), la marge de fin (copie)
EST_PALIER_MIN="${EST_PALIER_MIN:-10}"; EST_QUALITE_MIN="${EST_QUALITE_MIN:-18}"; MARGE_FIN_MIN="${MARGE_FIN_MIN:-8}"
TEXTES=""   # chaque calme a son fichier de textes
REGLAGES_NOMS="DUREE_MAX_MIN HOTE_GIO SHM_MIN_GIO MEMOIRE_MIN_GIO PREFIXE_ATTENDU PREFIXE_BLOQUANT N_INSTANCES U_INSTANCE MBT_26 MNS_26 RETENTION_26 STREAM_INTERVAL VARIANTE_FINALE ADAPTATEUR_SHA256 PARTIE N_ENREG CONCURRENCE GRAINE_ENREG ROBOT_IA_JSON ROBOT ROBOTS_IA DEBITS_MONTEE PAS_AFFINAGE MAX_DESCENTE CHAUFFE_MIN_S CHAUFFE_MAX_S STABILITE_S FENETRE_S VIDAGE_MAX_S FACTEUR_REFLEXION ARRET_P95_S GRAINE_REJEU N_QUALITE CORRIGE_IDS EST_PALIER_MIN EST_QUALITE_MIN MARGE_FIN_MIN CARTE"
# shellcheck source=reglages-seance.sh
source "$ICI/reglages-seance.sh"
export FICHIER_ACTIVITE="${FICHIER_ACTIVITE:-$W/activite}"
mkdir -p "$ETAPES"
rm -f "$SEANCE/FIN" "$SEANCE/COPIE_OK"
GABARIT_ACTUEL="$ICI/tool_chat_template_gemma4_outils_figes.jinja"; SHA_ACTUEL=c86277cb70c34ab61aa7d17619cd227961e130a310dc70d57fff97055ff0a20b
GABARIT_CORRIGE="$ICI/tool_chat_template_gemma4_outils_figes_corrige.jinja"; SHA_CORRIGE=16fe731d147e9c6bb0dd2dc9ad6d811a5c309299f7a7082907dbb13e9fe5626f

# ------------------------------------------------------------------------------------------- refus avant toute dépense
arret_tot() { echo "$(date -u +%Y-%m-%dT%H:%M:%SZ) séance : ARRÊT : $*" | tee -a "$SEANCE/seance.log"; touch "$SEANCE/FIN"; exit 1; }
PY_PRE="$VTAU/bin/python"; [ -x "$PY_PRE" ] || PY_PRE=/opt/venv-tau/bin/python; [ -x "$PY_PRE" ] || PY_PRE=python3
sha() { (sha256sum "$1" 2>/dev/null || shasum -a 256 "$1" 2>/dev/null) | cut -c1-64; }
[ "$PARTIE" = dev ] || arret_tot "PARTIE=$PARTIE : la mise au point ne joue que le développement (jamais le test)"
garde=$("$PY_PRE" - "$GRAINE_ENREG" "$DEPOT/banc/graine-officielle.json" "$DEPOT/banc/graine-officielle-v9.txt" "$GRAINE_DISTILLATION" <<'EOF'
import hashlib, json, os, sys
g, v8, v9, dist = sys.argv[1:]
if not g.isdigit():
    print(f"graine {g!r} : un entier attendu")
elif int(g) == 2026:
    print("2026, la graine des qualités au calme et du développement")
elif int(g) == int(dist):
    print("la graine des données de la distillation (conversations déjà vues à l'entraînement)")
elif int(g) == json.load(open(v8))["graine"]:
    print("la graine officielle v8 (révélée)")
elif os.path.exists(v9) and hashlib.sha256(g.encode()).hexdigest() == open(v9).read().strip():
    print("la graine officielle v9")
EOF
)
[ -z "$garde" ] || arret_tot "GRAINE_ENREG=$GRAINE_ENREG refusée : $garde ; il faut une graine neuve"
[ "$(sha "$GABARIT_ACTUEL")" = "$SHA_ACTUEL" ] || arret_tot "gabarit actuel d'une autre empreinte que $SHA_ACTUEL"
[ "$(sha "$GABARIT_CORRIGE")" = "$SHA_CORRIGE" ] || arret_tot "gabarit corrigé d'une autre empreinte que $SHA_CORRIGE"
if [ -n "$ADAPTATEUR_SHA256" ]; then
  h=$(sha "$W/adaptateur26/adaptateur.safetensors")
  [ "$h" = "$ADAPTATEUR_SHA256" ] || arret_tot "adaptateur distillé absent ou d'une autre empreinte (${h:-absent}, attendu $ADAPTATEUR_SHA256)"
fi

# shellcheck source=marches-commun.sh
source "$ICI/marches-commun.sh"
[ -s "$SEANCE/debut-minuterie.txt" ] || date +%s > "$SEANCE/debut-minuterie.txt"
temps_restant_s() { echo $(( DUREE_MAX_MIN * 60 - ($(date +%s) - $(cat "$SEANCE/debut-minuterie.txt")) - MARGE_FIN_MIN * 60 )); }
tient() {   # tient <minutes> <quoi> : assez de temps avant la fin de la minuterie (marge de fin comprise) ?
  local r; r=$(temps_restant_s)
  [ "$r" -ge $(($1 * 60)) ] && return 0
  journal "$2 : NON JOUÉ faute de temps ($((r / 60)) min restantes, $1 prévues)"; echo "$2" >> "$SEANCE/sautees.txt"; return 1
}
journal "$HOTE_GIO_RAISON ; mise au point de la v9 : enregistrement de $N_ENREG conversations de développement (graine $GRAINE_ENREG, $CONCURRENCE à la fois), rejeu en montée $DEBITS_MONTEE puis pas de $PAS_AFFINAGE, bras corrigé au genou et à + 5 % ; agent « $VARIANTE_FINALE »"
if [ "$HOTE_MODE" != simple ] || [ "$HOTE_GIO" != 400 ]; then
  journal "ARRÊT : machine non conforme ($HOTE_RAISON ; hôte $HOTE_GIO Gio) : il faut au moins $MEMOIRE_MIN_GIO Gio de mémoire de conteneur"
  terminer_seance "machine non conforme"; exit 1
fi
[ "$CARTE" = nvidia-smi ] && journal "carte au repos : $(nvidia-smi --query-gpu=name,temperature.gpu,clocks_event_reasons.hw_slowdown,clocks_event_reasons.hw_thermal_slowdown,clocks_event_reasons.sw_thermal_slowdown --format=csv,noheader 2>&1 | head -1)"
printf '{"montee": [%s], "pas": %s, "max_descente": %s}\n' "$DEBITS_MONTEE" "$PAS_AFFINAGE" "$MAX_DESCENTE" > "$SEANCE/regle-montee.json"

# ------------------------------------------------------------------------------------------- 0. tête MTP, poids distillés
MTP26_DEPOT="google/gemma-4-26B-A4B-it-assistant"; MTP26_REVISION="6e5aaaf4c42b98394530b8fda2e95cadd65c151c"
if ! fait poids-mtp26; then
  journal "téléchargement de la tête MTP du 26B $MTP26_DEPOT @ $MTP26_REVISION"
  if "$W/venv/bin/hf" download "$MTP26_DEPOT" --revision "$MTP26_REVISION" > "$SEANCE/hf-mtp26.log" 2>&1; then marquer poids-mtp26
  else echouer poids-mtp26 "téléchargement (voir hf-mtp26.log)"; terminer_seance "tête MTP absente"; exit 1; fi
fi
SPEC_26="{\"method\":\"mtp\",\"model\":\"$MTP26_DEPOT\",\"revision\":\"$MTP26_REVISION\",\"num_speculative_tokens\":3,\"disable_eagle_block_drop\":true}"
FUSION="${FUSION:-$(dirname "$HF_HOME")/gemma-4-26B-A4B-distille}"
if [ -n "$ADAPTATEUR_SHA256" ]; then
  # voie A (protocole v9, point 1) : l'adaptateur de la séance de distillation refondu dans l'instantané d'origine
  if ! fait fusion || [ ! -f "$FUSION/fusion.json" ]; then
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
  POIDS="distillés (adaptateur $ADAPTATEUR_SHA256, refondu ici)"
else
  unset MODELE_26
  POIDS="26B d'origine (google/gemma-4-26B-A4B-it @ $(revision gemma26))"
fi
journal "finale servie avec les poids : $POIDS"

# ------------------------------------------------------------------------------------------- outils (comme campagne26-h100.sh)
CACHE_VLLM="${VLLM_CACHE_ROOT:-$( [ "$A_SEC" = 1 ] && echo "$W/vllm-cache" || echo "$HOME/.cache/vllm")}"
vider_cache_compilation() {
  local c="$CACHE_VLLM/torch_compile_cache/torch_aot_compile"
  if [ -d "$c" ]; then journal "cache de compilation AOT vidé ($c)"; rm -rf "$c"; fi
  return 0
}
correctif_hote() {
  fait correctif-hote && return 0
  if [ "$A_SEC" = 1 ]; then journal "correctif de l'hôte : simulé (à sec)"; marquer correctif-hote; return 0; fi
  local paquet
  paquet=$("$W/venv/bin/python" -c 'import importlib.util; print(next(iter(importlib.util.find_spec("vllm").submodule_search_locations)))') || return 1
  "$W/venv/bin/python" "$DEPOT/kernel/offload_hote/patcher.py" appliquer --vllm "$paquet" > "$SEANCE/patch-hote.log" 2>&1 || return 1
  journal "correctif de l'hôte appliqué : $(tr '\n' ';' < "$SEANCE/patch-hote.log" | cut -c1-300)"
  marquer correctif-hote
}
xxhash_present() {
  [ "$A_SEC" = 1 ] && { journal "xxhash : simulé (à sec)"; return 0; }
  "$W/venv/bin/python" -c "import xxhash" 2>/dev/null && return 0
  VIRTUAL_ENV="$W/venv" "${UV:-/opt/uv/bin/uv}" pip install -q xxhash > "$SEANCE/xxhash.log" 2>&1 \
    || "$W/venv/bin/python" -m pip install -q xxhash >> "$SEANCE/xxhash.log" 2>&1
  "$W/venv/bin/python" -c "import xxhash" 2>/dev/null
}
mcp_variante() {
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
PIDS_26=""; ROUTEUR_PID=""; GABARIT_SERVI=""
arreter_deux() {
  arreter_arbre ${PIDS_26:-} ${ROUTEUR_PID:-} || return 1
  local k ports="$PORT_VLLM"
  for k in $(seq "$N_INSTANCES"); do ports="$ports $((PORT_VLLM + k))"; done
  attendre_ports_arretes $ports || return 1
  PIDS_26=""; ROUTEUR_PID=""; SERVICE=""; PIDS_JSON=""; GABARIT_SERVI=""; rm -f "$W/routeur.pid"
}
servir_deux() {   # servir_deux <dossier> <actuel|corrige> : les deux instances (l'une après l'autre), puis le routeur
  local D="$1" g="$2" k amonts="" port_avant="$PORT_VLLM" hote_avant=("${ARGS_HOTE[@]}") s
  case "$g" in actuel) export GABARIT_OUTILS="$GABARIT_ACTUEL" ;; corrige) export GABARIT_OUTILS="$GABARIT_CORRIGE" ;; esac
  mkdir -p "$D"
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
    journal "instance $k (port $PORT_VLLM, gabarit « $g ») : $(grep -hoE "Model loading took [0-9.]+ GiB|Available KV cache memory: [0-9.]+ GiB|GPU KV cache size: [0-9,]+ tokens" "$s/vllm.log" 2>/dev/null | sort -u | tr '\n' ';')"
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
  GABARIT_SERVI="$g"
  journal "finale servie : $N_INSTANCES instances (place $U_INSTANCE chacune, hôte $((HOTE_GIO / N_INSTANCES)) Gio chacune), gabarit « $g » ($(basename "$GABARIT_OUTILS")), derrière le routeur (port $PORT_VLLM) ; servi sous le nom $ID"
  if prefixe "$D"; then :
  elif [ "$PREFIXE_BLOQUANT" = 1 ]; then journal "GABARIT INACTIF : préfixe partagé sous $PREFIXE_ATTENDU tokens (voir $D/prefixe.json)"; arreter_deux; return 1
  fi
}
assurer_service() {   # assurer_service <actuel|corrige> : la finale servie avec ce gabarit (le rejeu en tokens sert sur l'une ou l'autre)
  [ -n "$GABARIT_SERVI" ] && [ "$GABARIT_SERVI" = "$1" ] && return 0
  [ "${2:-}" = "n-importe" ] && [ -n "$GABARIT_SERVI" ] && return 0
  [ -n "$GABARIT_SERVI" ] && { journal "arrêt du service (gabarit « $GABARIT_SERVI ») pour servir le gabarit « $1 »"; arreter_deux || return 1; }
  servir_deux "$SEANCE/services-$1" "$1"
}
enregistrer_entete() {   # enregistrer_entete <fichier> <gabarit> : l'en-tête du format d'E3 (service exact, empreinte du gabarit)
  py - "$1" "$2" "${ID:-}" "$(script_service gemma26-figes)" "$POIDS" "$GRAINE_ENREG" "$VARIANTE_FINALE" \
     --enable-prompt-tokens-details "${REGLAGE[@]}" --kv-offloading-size "$((HOTE_GIO / N_INSTANCES))" ${ARGS_EN_PLUS[@]+"${ARGS_EN_PLUS[@]}"} <<'EOF'
import hashlib, json, sys, time
sortie, gabarit, servi, *service = sys.argv[1:]
script, poids, graine, variante, *args = service
json.dump({"type": "entete", "modele": servi, "poids": poids, "revision": "4d7ae4984b7db7de8f8457170b3f1a419ee76d52",
           "vllm": "0.32.0", "service": [script, *args], "instances": 2, "gabarit": gabarit,
           "gabarit_sha256": hashlib.sha256(open(gabarit, "rb").read()).hexdigest(),
           "partie": "dev", "graine": int(graine), "variante": variante, "date": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime())},
          open(sortie, "w"), ensure_ascii=False)
open(sortie, "a").write("\n")
EOF
}
# rejouer_palier <dossier> <débit> <enregistrement> <journal> : un palier rejoué sans robots ; écrit l'état (dernière ligne)
rejouer_palier() {
  local d="$1" deb="$2" e="$3" je="$4"
  rm -rf "$d"; mkdir -p "$d"; actif
  curl -s "http://127.0.0.1:$PORT_VLLM/metrics" > "$d/metrics-avant.prom"
  py -m charge.moteur --rejeu "$e" --rejeu-journal "$je" --url "http://127.0.0.1:$PORT_VLLM" --modele "$ID" \
    --graine "$GRAINE_REJEU" --paliers "$deb" --carte "$CARTE" --chauffe-min-s "$CHAUFFE_MIN_S" --chauffe-max-s "$CHAUFFE_MAX_S" \
    --stabilite-s "$STABILITE_S" --fenetre-s "$FENETRE_S" --vidage-max-s "$VIDAGE_MAX_S" --facteur-reflexion "$FACTEUR_REFLEXION" \
    --arret-p95-s "$ARRET_P95_S" --traces non --pids "$PIDS_JSON" --sortie "$d" > "$d/moteur.log" 2>&1 \
    || journal "palier rejoué à $deb/min : charge.moteur en erreur (voir $d/moteur.log)"
  curl -s "http://127.0.0.1:$PORT_VLLM/metrics" > "$d/metrics-apres.prom"
  local ma="$d/metrics-avant.prom" mb="$d/metrics-apres.prom" duree="$FENETRE_S"
  [ -s "$d/metrics-fenetre-0-debut.prom" ] && [ -s "$d/metrics-fenetre-0-fin.prom" ] && { ma="$d/metrics-fenetre-0-debut.prom"; mb="$d/metrics-fenetre-0-fin.prom"; }
  py -m charge.marches_outils cache_hote "$ma" "$mb" "$duree" "$HOTE_GIO" > "$d/cache.json" 2>/dev/null
  [ -f "$d/journal.jsonl" ] && py -m charge.analyse "$d/journal.jsonl" > "$d/analyse.txt" 2>&1
  py -m charge.marches_outils palier_etat "$d" 2>/dev/null || echo rejete
}
# jouer <dossier du bras> <débit> <enregistrement> <journal> : le palier (rejoué une fois s'il tombe pour l'instrument)
jouer() {
  local D="$1" deb="$2" e="$3" je="$4" etat
  etat=$(rejouer_palier "$D/p$deb" "$deb" "$e" "$je" | tail -1)
  echo "$deb p$deb $etat" >> "$D/grille.txt"
  journal "$(basename "$D") : palier rejoué à $deb/min : $etat ($(py -m charge.marches_outils palier_ligne "$D/p$deb" 2>/dev/null) ; cache : $(cut -c1-160 < "$D/p$deb/cache.json" 2>/dev/null))"
  if [ "$etat" = instrument ]; then
    etat=$(rejouer_palier "$D/p$deb-r1" "$deb" "$e" "$je" | tail -1)
    echo "$deb p$deb-r1 $etat" >> "$D/grille.txt"
    journal "$(basename "$D") : palier à $deb/min rejoué pour l'instrument : $etat"
  fi
}
fusionner_bras() { [ -s "$1/grille.txt" ] && journal "$(basename "$1") : $(py -m charge.marches_outils fusion_grille "$1")"; }

# ------------------------------------------------------------------------------------------- 1-2. service, enregistrement
correctif_hote || { echouer service "correctif de l'hôte (voir patch-hote.log)"; terminer_seance "correctif de l'hôte"; exit 1; }
xxhash_present || { echouer service "paquet xxhash absent (voir xxhash.log)"; terminer_seance "xxhash absent"; exit 1; }
export AGENT_OFFLOAD_PRIO=normale
mcp_variante "$VARIANTE_FINALE" || { echouer service "serveur MCP avec la variante"; terminer_seance "serveur MCP"; exit 1; }
export BANQUE_VARIANTE="$VARIANTE_FINALE"
R="$SEANCE/rejeu"; ENREG="$R/conversations.jsonl"; ENREG_JOURNAL="$R/journal-enregistrement.jsonl"
fait enregistrement || vider_cache_compilation   # la première mise en service de la séance seulement
if ! fait enregistrement; then
  assurer_service actuel || { echouer enregistrement "les deux instances ou le routeur ne démarrent pas"; terminer_seance "service en échec"; exit 1; }
  mkdir -p "$R"; rm -rf "$SEANCE/enregistrement" "$ENREG"
  enregistrer_entete "$ENREG" "$GABARIT_ACTUEL"
  journal "enregistrement : $N_ENREG conversations de développement, graine $GRAINE_ENREG, $CONCURRENCE à la fois, robots en direct, textes complets"
  actif
  if GRAINE="$GRAINE_ENREG" TEXTES="$R/conversations-texte.jsonl" calme "$SEANCE/enregistrement" "$N_ENREG" "$CONCURRENCE" \
       --tokens "$ENREG" --part-textes 1; then
    cp "$SEANCE/enregistrement/journal.jsonl" "$ENREG_JOURNAL"
    journal "enregistrement : $(grep -c '"type": "appel"' "$ENREG") appels, $(du -h "$ENREG" | cut -f1) ; $(py -m charge.marches_outils calme "$SEANCE/enregistrement") ; $(py -c "import json, sys; from charge import rejeu; print(json.dumps(rejeu.Reservoir(sys.argv[1], sys.argv[2]).resume(), ensure_ascii=False))" "$ENREG" "$ENREG_JOURNAL" 2>&1 | cut -c1-300)"
    marquer enregistrement
  else
    echouer enregistrement "charge.calme (voir enregistrement.log)"; arreter_deux; terminer_seance "enregistrement en échec"; exit 1
  fi
fi
journal "contrôle du gabarit actuel sur l'enregistrement (sorties après outil reprises par le prompt suivant) : $(py -m charge.gabarit_corrige recopie "$ENREG" | cut -c1-300)"

# ------------------------------------------------------------------------------------------- 3. le rejeu du bras témoin
T="$SEANCE/temoin"; mkdir -p "$T"; touch "$T/grille.txt"
if ! fait temoin; then
  assurer_service actuel n-importe || { echouer temoin "service"; terminer_seance "service en échec"; exit 1; }
  journal "bras témoin : rejeu sans robots, montée $DEBITS_MONTEE puis pas de $PAS_AFFINAGE (chauffe $CHAUFFE_MAX_S s, fenêtre $FENETRE_S s)"
  while :; do
    deb=$(py -m charge.mise_au_point suivant "$T/grille.txt" --montee "$DEBITS_MONTEE" --pas "$PAS_AFFINAGE" --max-descente "$MAX_DESCENTE")
    [ -n "$deb" ] || break
    tient "$EST_PALIER_MIN" "témoin, palier à $deb/min" || break
    jouer "$T" "$deb" "$ENREG" "$ENREG_JOURNAL"
  done
  fusionner_bras "$T"
  marquer temoin
fi
GENOU=$(py -m charge.mise_au_point genou "$T/grille.txt" --montee "$DEBITS_MONTEE" --pas "$PAS_AFFINAGE" --max-descente "$MAX_DESCENTE" --sortie "$SEANCE/genou-temoin.json")
journal "bras témoin : $GENOU"
G=$(py -c "import json; g = json.load(open('$SEANCE/genou-temoin.json'))['genou']; print(g if g else '')")
# L_FINALE provisoire (gabarit actuel), lisible par le Mac dès maintenant ; la décision finale l'écrase
[ -n "$G" ] && py -c "import json, math; g = $G; L = int(math.floor(g * 0.95 + 0.5)); json.dump({'provisoire': True, 'gabarit': 'actuel', 'genou': g, 'L_FINALE': L}, open('$SEANCE/l-finale.json', 'w'))"

# ------------------------------------------------------------------------------------------- 4. le bras « gabarit corrigé »
C="$SEANCE/corrige"; mkdir -p "$C"; touch "$C/grille.txt"
ENREG_C="$C/conversations-corrige.jsonl"
if [ -n "$G" ] && ! fait corrige-ids; then
  ids=(); if [ -n "$CORRIGE_IDS" ]; then IFS=';' read -r f n c <<< "$CORRIGE_IDS"; ids=(--fin "$f" --nl "$n" --canal "$c")
  elif [ "$A_SEC" != 1 ]; then
    # les tokens du bloc vide par le /tokenize du serveur : ils doivent être ceux du tokenizer de Gemma 4 (100, 45518, 107, 101)
    v=$(py - "http://127.0.0.1:$PORT_VLLM" "$ID" <<'EOF'
import json, sys, urllib.request
from charge.gabarit_corrige import CANAL, NL
def tok(t):
    r = urllib.request.Request(sys.argv[1] + "/tokenize", data=json.dumps({"model": sys.argv[2], "prompt": t, "add_special_tokens": False}).encode(),
                               headers={"Content-Type": "application/json"})
    return tuple(json.load(urllib.request.urlopen(r, timeout=60))["tokens"])
c, n, f = tok("<|channel>thought\n<channel|>"), tok("\n"), tok("<tool_response|>")
ok = (c, n, f) == (CANAL, NL, (51,))
print(("conformes" if ok else "DIFFÉRENTS") + f" : bloc vide {list(c)}, « \\n » {list(n)}, <tool_response|> {list(f)}")
sys.exit(0 if ok else 1)
EOF
) || { journal "bras corrigé : tokens du serveur $v : bras non joué"; echouer corrige-ids "tokens du bloc vide différents"; }
    journal "bras corrigé : tokens du serveur $v"
  fi
  if ! [ -f "$ETAPES/corrige-ids.echec" ]; then
    b=$(py -m charge.gabarit_corrige corriger "$ENREG" "$ENREG_C" --bilan "$C/bilan-ids.json" ${ids[@]+"${ids[@]}"}) \
      && { journal "bras corrigé : $b"; marquer corrige-ids; } || echouer corrige-ids "charge.gabarit_corrige corriger"
  fi
fi
if [ -n "$G" ] && fait corrige-ids && ! fait corrige-rejeu; then
  assurer_service actuel n-importe || { echouer corrige-rejeu "service"; terminer_seance "service en échec"; exit 1; }
  journal "bras corrigé : le même trafic réécrit (gabarit corrigé), au genou du témoin ($G/min) puis à + 5 %, même calendrier (graine $GRAINE_REJEU)"
  while :; do
    deb=$(py -m charge.mise_au_point suivant_corrige "$C/grille.txt" --genou "$G" --pas "$PAS_AFFINAGE")
    [ -n "$deb" ] || break
    tient $((EST_PALIER_MIN)) "corrigé, palier à $deb/min" || break
    jouer "$C" "$deb" "$ENREG_C" "$ENREG_JOURNAL"
  done
  fusionner_bras "$C"
  marquer corrige-rejeu
fi
# le gain provisoire : la qualité ne vaut la peine que si le corrigé passe le palier à + 5 %
gain=$( [ -n "$G" ] && py -c "
import json; from charge.mise_au_point import genou_corrige, lire_grille, SEUIL_GAIN
g = genou_corrige(lire_grille('$C/grille.txt'), $G, pas=$PAS_AFFINAGE)['genou']
print('oui' if g and g / $G - 1 >= SEUIL_GAIN else 'non')")
if [ "$gain" = oui ] && ! fait corrige-qualite; then
  if tient "$EST_QUALITE_MIN" "corrigé, qualité au calme ($N_QUALITE)"; then
    if assurer_service corrige; then
      py -m charge.mise_au_point controle_gabarit --url "http://127.0.0.1:$PORT_VLLM" --modele "$ID" --attendu corrige \
        $( [ "$A_SEC" = 1 ] && echo --a-sec ) --sortie "$C/controle-gabarit.json" > /dev/null 2>&1 \
        || echo '{"actif": false, "note": "contrôle en erreur"}' > "$C/controle-gabarit.json"
      journal "bras corrigé : contrôle du gabarit servi : $(cat "$C/controle-gabarit.json")"
      if py -c "import json, sys; sys.exit(0 if json.load(open('$C/controle-gabarit.json')).get('actif') else 1)"; then
        rm -rf "$C/qualite"; actif
        enregistrer_entete "$C/qualite-conversations.jsonl" "$GABARIT_CORRIGE"
        journal "bras corrigé : qualité au calme, $N_QUALITE conversations de développement (graine $GRAINE_ENREG, $CONCURRENCE à la fois, robots en direct)"
        if GRAINE="$GRAINE_ENREG" TEXTES="$C/qualite-texte.jsonl" calme "$C/qualite" "$N_QUALITE" "$CONCURRENCE" \
             --tokens "$C/qualite-conversations.jsonl" --part-textes 1; then
          marquer corrige-qualite
          journal "bras corrigé : qualité : $(py -m charge.marches_outils calme "$C/qualite") ; sorties après outil reprises (vrai gabarit corrigé) : $(py -m charge.gabarit_corrige recopie "$C/qualite-conversations.jsonl" | cut -c1-200)"
        else echouer corrige-qualite "charge.calme (voir corrige/qualite.log)"; fi
      else
        echouer corrige-qualite "gabarit corrigé non actif sur le serveur : qualité non jouée"
      fi
    else
      echouer corrige-qualite "service du gabarit corrigé"
    fi
  fi
elif [ -n "$G" ] && [ "$gain" != oui ]; then
  journal "bras corrigé : pas de gain de 3 % au genou : la qualité n'est pas jouée (le gabarit actuel est retenu par la règle)"
fi
# s'il est retenu (gain et qualité), sa montée continue par pas de 5 % jusqu'au premier rejet : son propre genou
if fait corrige-qualite && ! fait corrige-montee; then
  prov=$(py -m charge.mise_au_point decision "$SEANCE" --n-qualite "$N_QUALITE" 2>/dev/null | grep -o 'RETENU : gabarit « [a-z]* »')
  if [ "$prov" = "RETENU : gabarit « corrige »" ]; then
    journal "bras corrigé : retenu provisoirement : sa montée continue par pas de 5 % (son genou)"
    while :; do
      deb=$(py -m charge.mise_au_point suivant_corrige "$C/grille.txt" --genou "$G" --pas "$PAS_AFFINAGE" --continuer)
      [ -n "$deb" ] || break
      tient "$EST_PALIER_MIN" "corrigé, palier à $deb/min (montée)" || break
      assurer_service corrige n-importe || break
      jouer "$C" "$deb" "$ENREG_C" "$ENREG_JOURNAL"
    done
    fusionner_bras "$C"
  fi
  marquer corrige-montee
fi
[ -n "$GABARIT_SERVI" ] && { curl -s "http://127.0.0.1:$PORT_VLLM/routeur" > "$SEANCE/routeur.json"; arreter_deux; }
unset BANQUE_VARIANTE AGENT_OFFLOAD_PRIO

# ------------------------------------------------------------------------------------------- 5. décision, L_FINALE, résumé
d=$(py -m charge.mise_au_point decision "$SEANCE" --n-qualite "$N_QUALITE" --sortie "$SEANCE/mise-au-point.json" 2>&1)
journal "DÉCISION : $d"
py - "$SEANCE" <<'EOF'
import json, os, sys
s = sys.argv[1]
d = json.load(open(os.path.join(s, "mise-au-point.json")))
if d.get("L_FINALE"):
    json.dump({"provisoire": False, "L_FINALE": d["L_FINALE"], "gabarit": d["gabarit"], "gabarit_sha256": d["gabarit_sha256"],
               "genou_retenu": d["genou_retenu"], "grille_v9": d["grille_v9"]}, open(os.path.join(s, "l-finale.json"), "w"), ensure_ascii=False)
    open(os.path.join(s, "L_FINALE.txt"), "w").write(f"{d['L_FINALE']}\n")
r = {"decision": d, "enregistrement": None, "sautees": open(os.path.join(s, "sautees.txt")).read().splitlines() if os.path.exists(os.path.join(s, "sautees.txt")) else []}
try:
    from charge.marches_outils import calme
    r["enregistrement"] = calme(os.path.join(s, "enregistrement"))
    r["qualite_corrige"] = calme(os.path.join(s, "corrige", "qualite")) if os.path.exists(os.path.join(s, "corrige", "qualite", "journal.jsonl")) else None
except Exception as e:
    r["erreur_calme"] = str(e)
json.dump(r, open(os.path.join(s, "resume.json"), "w"), ensure_ascii=False, indent=1, default=str)
t = d.get("temoin") or {}; c = d.get("corrige") or {}; q = d.get("qualite") or {}
lignes = ["== mise au point de la v9 (pod/mise-au-point-26b.sh)",
          f"  bras témoin (gabarit actuel) : paliers {t.get('joues')} ; genou {d.get('genou_temoin')}/min ({d.get('forme_temoin')})",
          f"  bras corrigé : paliers {c.get('joues')} ; genou {d.get('genou_corrige')}/min ; gain au genou {d.get('gain_au_genou')}",
          f"  qualité (corrigé contre actuel, appariée) : {q.get('communs')} passages, {q.get('reussies_corrige')} contre {q.get('reussies_actuel')}, écart {q.get('ecart_points')} points",
          f"  règle : {d.get('regle')}",
          f"  RETENU : gabarit « {d.get('gabarit')} »" + (f" ({' ; '.join(d['pourquoi_pas_corrige'])})" if d.get('pourquoi_pas_corrige') else ""),
          f"  L_FINALE = {d.get('L_FINALE')} (genou retenu {d.get('genou_retenu')} × 0,95) ; grille v9 {d.get('grille_v9')}",
          f"  non joués faute de temps : {r['sautees'] or 'aucun'}"]
open(os.path.join(s, "resume.txt"), "w").write("\n".join(lignes) + "\n")
EOF
journal "résumé : $(tr '\n' ' ' < "$SEANCE/resume.txt" | cut -c1-900)"
terminer_seance "L_FINALE et gabarit dans $SEANCE/mise-au-point.json (et l-finale.json, L_FINALE.txt)"
