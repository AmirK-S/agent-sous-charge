#!/usr/bin/env bash
# Repérage de la limite de référence de Gemma 4 31B sur H100 (protocole v6, §6 et §10), côté machine louée.
# Lancé et suivi depuis le Mac par pod/reperage-h100-mac.sh. Répétition à sec : pod/reperage-h100-a-sec.sh.
#
# 1. Étapes communes (pod/seance-commune.sh) : installation, manifeste, minuterie (2 h 30), serveur MCP, poids de Gemma.
# 2. Petit balayage écrit d'avance (§10, « référence de départ ») : max-num-batched-tokens × max-num-seqs, 3 valeurs
#    chacun (BALAYAGE_MBT, BALAYAGE_MNS : celles d'E3), chacun servi avec les arguments épinglés de servir-gemma.sh plus
#    --enable-prompt-tokens-details, et mesuré court par vllm bench serve sur notre profil réel : préfixe commun de
#    5 750 tokens (servi par le cache), 550 tokens neufs, 57 générés (essai du 09/11 : 6 300 en entrée dont 5 752 en
#    cache, 56,8 générés). Règle de choix écrite d'avance : le plus grand débit de requêtes parmi les réglages dont le
#    premier token p99 reste sous 2 s ; si aucun, le premier token p99 le plus bas.
# 3. Avec ce réglage : escalier de paliers enchaînés (§6) sur le développement, robots IA, débits DEBITS (ceux d'E3),
#    relevés de la carte chaque seconde ; analyse de la section 7 sur chaque palier, et débit où le tour p95 atteint 10 s.
# 4. Trace Nsight Systems de 30 s au débit le plus haut, si nsys est là et que ses compteurs sont accessibles.
# 5. resume.json et resume.txt, FIN ; la machine attend la copie finale du Mac (COPIE_OK).
# Reprise : chaque étape faite laisse une marque ; relancer saute ce qui est fait.
set -uo pipefail

ICI="$(cd "$(dirname "$0")" && pwd)"
DEPOT="$(cd "$ICI/.." && pwd)"
W="${W:-/workspace}"
SEANCE="${SEANCE:-$W/seance}"
ETAPES="$SEANCE/etapes"
VTAU="${VTAU:-$W/venv-tau}"
MODELES=gemma
NOM_SEANCE="${NOM_SEANCE:-reperage}"
DUREE_MAX_MIN="${DUREE_MAX_MIN:-150}"
A_SEC="${A_SEC:-0}"
MODELE_TEST="${MODELE_TEST:-}"
MANIFESTE_BLOQUANT="${MANIFESTE_BLOQUANT:-1}"
ATTENTE_COPIE_MIN="${ATTENTE_COPIE_MIN:-20}"
PORT_VLLM=8000
PORT_MCP=8765
CARTE="${CARTE:-nvidia-smi}"
# Balayage (valeurs d'E3 à passer ; à défaut, autour des défauts de vLLM)
BALAYAGE_MBT="${BALAYAGE_MBT:-4096 8192 16384}"
BALAYAGE_MNS="${BALAYAGE_MNS:-64 128 256}"
BENCH_PROMPTS="${BENCH_PROMPTS:-320}"
BENCH_CONCURRENCE="${BENCH_CONCURRENCE:-32}"
PREFIXE="${PREFIXE:-5750}"; NEUFS="${NEUFS:-550}"; GENERES="${GENERES:-57}"
# Escalier (débits d'E3 à passer, en clients par minute)
DEBITS="${DEBITS:-3,5,7}"
CHAUFFE_MIN_S="${CHAUFFE_MIN_S:-240}"; CHAUFFE_MAX_S="${CHAUFFE_MAX_S:-600}"; STABILITE_S="${STABILITE_S:-120}"
FENETRE_S="${FENETRE_S:-600}"; VIDAGE_MAX_S="${VIDAGE_MAX_S:-900}"; FACTEUR_REFLEXION="${FACTEUR_REFLEXION:-1}"
ROBOT="${ROBOT:-ia}"; ROBOTS_IA="${ROBOTS_IA:-0}"
TRACE_NSYS="${TRACE_NSYS:-1}"; NSYS_ATTENTE_S="${NSYS_ATTENTE_S:-180}"; NSYS_DUREE_S="${NSYS_DUREE_S:-30}"
export FICHIER_ACTIVITE="${FICHIER_ACTIVITE:-$W/activite}"
mkdir -p "$ETAPES"
rm -f "$SEANCE/FIN" "$SEANCE/COPIE_OK"

# shellcheck source=seance-commune.sh
source "$ICI/seance-commune.sh"
fait "poids-gemma" || { echouer reperage "poids de Gemma absents"; terminer_seance "poids absents"; exit 1; }
MAXT=$(py -c "from mcp_banque.banque.agent import MAX_TOKENS; print(MAX_TOKENS)")

# ------------------------------------------------------------------------------------------- 2. balayage
B="$SEANCE/balayage"; mkdir -p "$B"
[ "$DEBITS" = "3,5,7" ] && journal "ATTENTION : débits par défaut (3,5,7 clients/min) : passer ceux d'E3 (DEBITS)"
for mbt in $BALAYAGE_MBT; do
  for mns in $BALAYAGE_MNS; do
    cle="mbt${mbt}-mns${mns}"
    fait "balayage-$cle" && continue
    journal "balayage $cle : service"
    if ! servir_demarrer gemma "$B/$cle" --max-num-batched-tokens "$mbt" --max-num-seqs "$mns"; then
      echouer "balayage-$cle" "le service ne démarre pas (voir $B/$cle/vllm.log)"; servir_arreter; continue
    fi
    actif
    if timeout 900 "$W/venv/bin/vllm" bench serve --backend openai-chat --base-url "http://127.0.0.1:$PORT_VLLM" \
         --endpoint /v1/chat/completions --model "$ID" --dataset-name random --random-prefix-len "$PREFIXE" \
         --random-input-len "$NEUFS" --random-output-len "$GENERES" --ignore-eos --num-prompts "$BENCH_PROMPTS" \
         --max-concurrency "$BENCH_CONCURRENCE" --request-rate inf --seed 0 \
         --percentile-metrics ttft,tpot,itl,e2el --metric-percentiles 50,95,99 \
         --save-result --result-dir "$B/$cle" --result-filename bench.json > "$B/$cle/bench.log" 2>&1; then
      marquer "balayage-$cle"
      journal "balayage $cle : $(py -m charge.reperage_outils ligne-bench "$B/$cle/bench.json")"
    else
      echouer "balayage-$cle" "vllm bench serve (voir $B/$cle/bench.log)"
    fi
    servir_arreter
  done
done
CHOIX=$(py -m charge.reperage_outils choix "$B")
[ -n "$CHOIX" ] || { echouer reperage "balayage sans aucune mesure"; terminer_seance "balayage vide"; exit 1; }
set -- $CHOIX; MBT_CHOISI=$1; MNS_CHOISI=$2
journal "réglage retenu : max-num-batched-tokens $MBT_CHOISI, max-num-seqs $MNS_CHOISI (voir balayage/choix.json)"

# ------------------------------------------------------------------------------------------- 3. escalier
E="$SEANCE/escalier"
ARGS_ROBOT=(--robot "$ROBOT"); [ "$ROBOT" = scripte ] && ARGS_ROBOT+=(--robots-ia "$ROBOTS_IA")
if ! fait escalier; then
  journal "escalier : service avec le réglage retenu, débits $DEBITS clients/min"
  if servir_demarrer gemma "$E/service" --max-num-batched-tokens "$MBT_CHOISI" --max-num-seqs "$MNS_CHOISI"; then
    if BANQUE_MCP_URL="http://127.0.0.1:$PORT_MCP/mcp" py -m charge.moteur --banc e1 --url "http://127.0.0.1:$PORT_VLLM" \
         --modele "$ID" --partie dev --paliers "$DEBITS" "${ARGS_ROBOT[@]}" --max-tokens "$MAXT" --carte "$CARTE" \
         --chauffe-min-s "$CHAUFFE_MIN_S" --chauffe-max-s "$CHAUFFE_MAX_S" --stabilite-s "$STABILITE_S" \
         --fenetre-s "$FENETRE_S" --vidage-max-s "$VIDAGE_MAX_S" --facteur-reflexion "$FACTEUR_REFLEXION" \
         --traces fichier --pids "{\"modele\": $SERVICE}" --sortie "$E" > "$E/moteur.log" 2>&1; then
      marquer escalier
    else
      echouer escalier "charge.moteur (voir $E/moteur.log)"
    fi
  else
    echouer escalier "le service ne démarre pas (voir $E/service/vllm.log)"
  fi
  servir_arreter
fi
if [ -f "$E/journal.jsonl" ]; then
  py -m charge.analyse "$E/journal.jsonl" > "$E/analyse.txt" 2>&1
  journal "escalier : $(py -m charge.reperage_outils limite "$E" 2>&1 | tail -1)"
fi

# ------------------------------------------------------------------------------------------- 4. trace Nsight Systems
N="$SEANCE/nsys"; mkdir -p "$N"
if [ "$TRACE_NSYS" = 1 ] && ! fait nsys; then
  if ! command -v nsys >/dev/null 2>&1; then
    journal "nsys absent de l'image : pas de trace (à ajouter à l'image, voir charge/NSIGHT.md)"; echo absent > "$N/etat.txt"
  elif ! nsys status -e > "$N/status.txt" 2>&1; then
    journal "nsys : environnement refusé (compteurs inaccessibles ?), voir nsys/status.txt"; echo refuse > "$N/etat.txt"
  else
    HAUT=${DEBITS##*,}
    journal "trace Nsight Systems de ${NSYS_DUREE_S} s au débit le plus haut ($HAUT clients/min)"
    NSYS_LANCEUR="nsys launch --session-new=reperage --trace=cuda,nvtx,osrt --cuda-graph-trace=node --trace-fork-before-exec=true"
    VLLM_LOG="$N/vllm.log" detache nohup $NSYS_LANCEUR bash "$(script_service gemma)" --enable-prompt-tokens-details \
      --max-num-batched-tokens "$MBT_CHOISI" --max-num-seqs "$MNS_CHOISI" > "$N/service.log" 2>&1 < /dev/null &
    SERVICE=$!
    for _ in $(seq 480); do curl -sf "http://127.0.0.1:$PORT_VLLM/health" > /dev/null && break; kill -0 "$SERVICE" 2>/dev/null || break; actif; sleep 5; done
    if curl -sf "http://127.0.0.1:$PORT_VLLM/health" > /dev/null; then
      ID=$(curl -s "http://127.0.0.1:$PORT_VLLM/v1/models" | "$VTAU/bin/python" -c "import json,sys; print(json.load(sys.stdin)['data'][0]['id'])")
      BANQUE_MCP_URL="http://127.0.0.1:$PORT_MCP/mcp" py -m charge.moteur --banc e1 --url "http://127.0.0.1:$PORT_VLLM" \
        --modele "$ID" --partie dev --paliers "$HAUT" "${ARGS_ROBOT[@]}" --max-tokens "$MAXT" --carte "$CARTE" \
        --chauffe-min-s "$NSYS_ATTENTE_S" --chauffe-max-s "$NSYS_ATTENTE_S" --fenetre-s $((NSYS_DUREE_S + 30)) --vidage-max-s 60 \
        --facteur-reflexion "$FACTEUR_REFLEXION" --traces non --sortie "$N/charge" > "$N/moteur.log" 2>&1 &
      charge=$!
      sleep "$NSYS_ATTENTE_S"; actif
      nsys start --session=reperage --output="$N/palier-haut" > "$N/start.log" 2>&1
      sleep "$NSYS_DUREE_S"
      nsys stop --session=reperage > "$N/stop.log" 2>&1
      wait "$charge"
      ls "$N"/palier-haut* > /dev/null 2>&1 && { marquer nsys; echo pris > "$N/etat.txt"; journal "trace prise : $(ls "$N"/palier-haut* | head -1)"; } \
        || { echouer nsys "pas de fichier de trace (voir nsys/start.log, stop.log)"; echo echec > "$N/etat.txt"; }
    else
      echouer nsys "le service sous nsys ne démarre pas (voir nsys/vllm.log)"; echo echec > "$N/etat.txt"
    fi
    servir_arreter
  fi
fi

# ------------------------------------------------------------------------------------------- 5. fin
py -m charge.reperage_outils resume "$SEANCE"
terminer_seance "résumé dans $SEANCE/resume.txt"
