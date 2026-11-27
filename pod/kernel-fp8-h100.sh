#!/usr/bin/env bash
# La voie du kernel « FP8 réparé » sur H100 (E3 v18, banc/kernel-plan.md §2.16), côté machine louée.
# Page de dépense : pod/page-depense-kernel-fp8-h100.md. Lanceur du Mac : pod/kernel-fp8-h100-mac.sh ; répétition à
# sec : pod/kernel-fp8-h100-a-sec.sh (A_SEC=1 : faux vllm, faux noyau pod/a-sec-h100/python-kernel).
#
# Les décisions sont prises par kernel/fa4_fp8_pages/decisions.py, écrites d'avance, chacune journalisée avant la suite :
#   K0  copie des noyaux CuTe de FA4 installés, corrigée par kernel/fa4_fp8_pages/patcher.py (ancres vérifiées) ;
#   K1  banc de l'attention (temps : FA4 BF16, Triton FP8, FA4 FP8 à pages de 64, FA3 FP8) et banc de vitesse du
#       service (vllm bench serve) : moteur BF16 contre Triton FP8. **Point d'arrêt n°1** : Triton FP8 à 10 % de FA4
#       au décodage et au préremplissage -> VOIE=triton, on saute K2 ;
#   K2  (VOIE=noyau) sorties de la couche pleine, noyau d'origine à pages de 64 puis noyau corrigé à pages de 32 (sous
#       le greffon) ; comparer : au bit près (ou 1 ulp sur 0,01 % au plus), invariant au lot, pas plus de 5 % plus lent ;
#   K3  service FP8 réparé (greffon, --block-size 16) : « kv lcm block sizes 32 » au journal, puis rejeu forcé des 200
#       conversations, config fp8-pages32 (ou fp8-triton) contre fp8 : « équivalent » ;
#   K4  configuration finale contre finale + FP8 réparé, même machine, mêmes règles de grille (protocole v7 § 6) ; qualité
#       au calme (4 passages) du FP8 réparé. **Seuil écrit d'avance** : gain > 5 % et perte cumulée ≤ 3 points, sinon
#       le FP8 reste écarté du chiffre.
# Un échec à K2 ou K3 arrête la séance (on ne débogue jamais sur une carte louée : protocole § 11).
set -uo pipefail

ICI="$(cd "$(dirname "$0")" && pwd)"
DEPOT="$(cd "$ICI/.." && pwd)"
W="${W:-/workspace}"
SEANCE="${SEANCE:-$W/seance}"
ETAPES="$SEANCE/etapes"
VTAU="${VTAU:-$W/venv-tau}"
MODELES=gemma
NOM_SEANCE="${NOM_SEANCE:-kernel-fp8}"
DUREE_MAX_MIN="${DUREE_MAX_MIN:-360}"   # environ 5 h 25 prévues ; minuterie à 6 h
A_SEC="${A_SEC:-0}"
MODELE_TEST="${MODELE_TEST:-}"
MANIFESTE_BLOQUANT="${MANIFESTE_BLOQUANT:-1}"
ATTENTE_COPIE_MIN="${ATTENTE_COPIE_MIN:-20}"
PORT_VLLM="${PORT_VLLM:-8000}"; PORT_MCP="${PORT_MCP:-8765}"; CARTE="${CARTE:-nvidia-smi}"
MBT="${MBT:-4096}"; MNS="${MNS:-64}"; PREFIXE_BLOQUANT="${PREFIXE_BLOQUANT:-1}"; PREFIXE_ATTENDU="${PREFIXE_ATTENDU:-5568}"
HOTE_GIO="${HOTE_GIO:-400}"; SHM_MIN_GIO="${SHM_MIN_GIO:-99999}"; MEMOIRE_MIN_GIO="${MEMOIRE_MIN_GIO:-500}"   # protocole v7 § 2 (F-B3) : 400 Gio, connecteur simple toujours
# La configuration finale retenue au repérage d'avant gel du 10/11 (protocole § 16.4 : D1 oui, D2 non) et sa limite
# mesurée : MTP avec le bloc gardé, sans agent allégé, 11 021 clients/h.
MTP_DEPOT="google/gemma-4-31B-it-assistant"; MTP_REVISION="627c5ec1458b9086b841a91e0512fd31fd2fbbf1"
# (un défaut entre accolades dans ${X:-…} : bash arrête l'expansion à la première « } », et ajoute la seconde à une
# valeur venue de l'environnement ; d'où le défaut dans une variable à part)
_spec_defaut="{\"method\":\"mtp\",\"model\":\"$MTP_DEPOT\",\"revision\":\"$MTP_REVISION\",\"num_speculative_tokens\":3,\"disable_eagle_block_drop\":true}"
SPEC_FINALE="${SPEC_FINALE:-$_spec_defaut}"
VARIANTE_FINALE="${VARIANTE_FINALE:-}"            # « allege » si la décision D2 l'a retenue
LIMITE_FINALE_H="${LIMITE_FINALE_H:-11021}"
GAIN_PREDIT_FP8="${GAIN_PREDIT_FP8:-1.08}"         # E3 v18 : ×1,08 (×1,04 si la granularité reste à 64, ×1,11 au mieux)
ARRET_P95_S="${ARRET_P95_S:-30}"
CHAUFFE_MIN_S="${CHAUFFE_MIN_S:-240}"; CHAUFFE_MAX_S="${CHAUFFE_MAX_S:-600}"; STABILITE_S="${STABILITE_S:-120}"
FENETRE_S="${FENETRE_S:-600}"; VIDAGE_MAX_S="${VIDAGE_MAX_S:-900}"; FACTEUR_REFLEXION="${FACTEUR_REFLEXION:-1}"
ROBOT="${ROBOT:-ia}"; ROBOTS_IA="${ROBOTS_IA:-0}"; BENCH_S="${BENCH_S:-180}"
N_CALME="${N_CALME:-360}"; CONCURRENCE="${CONCURRENCE:-16}"   # 4 passages des 90 tâches de développement
# robots répartis (protocole v7 § 4) ; la capacité se vérifie avant de louer (E2), à 1,3 × le plus haut palier
_robots_defaut='{"fournisseur": "openai,azure,amazon-bedrock"}'
ROBOT_IA_JSON="${ROBOT_IA_JSON:-$_robots_defaut}"
REJEU_MAX_S="${REJEU_MAX_S:-2400}"; REJEU_PYTHON="${REJEU_PYTHON:-$W/venv/bin/python}"
KDIR="$DEPOT/kernel/fa4_fp8_pages"
CUTE_CORRIGE="$W/fa4_pages/cute"
GREFFON_ENV=(PYTHONPATH="$KDIR/greffon${PYTHONPATH:+:$PYTHONPATH}" AGENT_FA4_FP8_PAGE=32 AGENT_FA4_CUTE_DIR="$CUTE_CORRIGE")
REGLAGES_NOMS="DUREE_MAX_MIN MBT MNS HOTE_GIO SHM_MIN_GIO MEMOIRE_MIN_GIO PREFIXE_ATTENDU SPEC_FINALE VARIANTE_FINALE LIMITE_FINALE_H GAIN_PREDIT_FP8 ARRET_P95_S CHAUFFE_MIN_S CHAUFFE_MAX_S STABILITE_S FENETRE_S VIDAGE_MAX_S ROBOT BENCH_S N_CALME CONCURRENCE REJEU_MAX_S"
# shellcheck source=reglages-seance.sh
source "$ICI/reglages-seance.sh"
REGLAGE=(--max-num-batched-tokens "$MBT" --max-num-seqs "$MNS")
export FICHIER_ACTIVITE="${FICHIER_ACTIVITE:-$W/activite}"
mkdir -p "$ETAPES"; rm -f "$SEANCE/FIN" "$SEANCE/COPIE_OK"
export VLLM_USE_SIMPLE_KV_OFFLOAD=1                     # protocole v7 § 2 : le connecteur mesuré, quelle que soit la machine
# shellcheck source=marches-commun.sh
source "$ICI/marches-commun.sh"
HOTE_MODE=simple

ARGS_MOTEUR=(--limit-mm-per-prompt '{"image":0,"audio":0,"video":0}')
ARGS_FINALE=("${ARGS_MOTEUR[@]}" --speculative-config "$SPEC_FINALE")
ARGS_FP8_NOYAU=(--kv-cache-dtype fp8 --block-size 16)
ARGS_FP8_TRITON=(--kv-cache-dtype fp8 --block-size 16 --attention-backend TRITON_ATTN)
dec() { py -c "import sys, json; sys.path.insert(0, '$KDIR'); import decisions; print(json.dumps($1, ensure_ascii=False))"; }
# la grille du § 16.4 bis (d1 à d5 = 0,80 L à 1,20 L), jouée avec la règle d'arrêt (pod/marches-commun.sh, paliers_grille)
grille() { py -c "L=$1/60; print('grille:' + ','.join(str(round(L*f)) for f in (0.80, 0.90, 1.00, 1.10, 1.20)))"; }
avec_greffon() { env "${GREFFON_ENV[@]}" "$@"; }

# ------------------------------------------------------------------------------------------- K0. la copie corrigée
if ! fait k0; then
  CUTE_SRC=$("$W/venv/bin/python" -c "import importlib.util, os; s = importlib.util.find_spec('vllm.vllm_flash_attn'); print(os.path.join(os.path.dirname(s.origin), 'cute'))")
  if "$W/venv/bin/python" "$KDIR/patcher.py" "$CUTE_SRC" "$CUTE_CORRIGE" > "$SEANCE/k0.log" 2>&1; then marquer k0; journal "K0 : copie corrigée dans $CUTE_CORRIGE"
  else echouer k0 "correctif refusé (voir k0.log) : version de FA4 différente de 9cd61de"; fi
fi

# ------------------------------------------------------------------------------------------- K1. point d'arrêt n°1
VOIE="${VOIE:-}"
if ! fait k1; then
  mkdir -p "$SEANCE/k1"; actif
  "$W/venv/bin/python" "$KDIR/banc_attention.py" temps --sortie "$SEANCE/k1/attention.json" > "$SEANCE/k1/attention.log" 2>&1
  for v in bf16 triton; do   # banc de vitesse du service, même profil que la santé, sans MTP (attention seule en jeu)
    [ "$v" = bf16 ] && ARGS_EN_PLUS=("${ARGS_MOTEUR[@]}") || ARGS_EN_PLUS=("${ARGS_MOTEUR[@]}" "${ARGS_FP8_TRITON[@]}")
    servir "$SEANCE/k1/service-$v" gemma-figes 1 && \
      timeout $((BENCH_S + 300)) "$W/venv/bin/vllm" bench serve --backend openai-chat --base-url "http://127.0.0.1:$PORT_VLLM" \
        --endpoint /v1/chat/completions --model "$ID" --dataset-name random --random-input-len 3000 --random-output-len 200 \
        --request-rate 2 --num-prompts $((BENCH_S * 2)) --seed 0 --save-result --result-dir "$SEANCE/k1" \
        --result-filename "vitesse-$v.json" > "$SEANCE/k1/vitesse-$v.log" 2>&1
    servir_arreter
  done
  VOIE=$(py -c "import json; d = json.load(open('$SEANCE/k1/attention.json')).get('decision_k1') or {}; print(d.get('voie', 'noyau'))")
  echo "$VOIE" > "$SEANCE/k1/voie"; marquer k1
  journal "K1 : décision n°1 : $(cat "$SEANCE/k1/attention.json" | py -c "import json,sys; print(json.dumps(json.load(sys.stdin).get('decision_k1'), ensure_ascii=False))")"
fi
VOIE=$(cat "$SEANCE/k1/voie")

# ------------------------------------------------------------------------------------------- K2. le noyau, au bit près
if [ "$VOIE" = noyau ] && ! fait k2; then
  mkdir -p "$SEANCE/k2"; actif
  "$W/venv/bin/python" "$KDIR/banc_attention.py" sorties --moteur fa4_fp8 --page-pleine 64 --sortie "$SEANCE/k2/ref64.pt" > "$SEANCE/k2/ref.log" 2>&1
  avec_greffon "$W/venv/bin/python" "$KDIR/banc_attention.py" sorties --moteur fa4_fp8 --page-pleine 32 --sortie "$SEANCE/k2/cand32.pt" > "$SEANCE/k2/cand.log" 2>&1
  if "$W/venv/bin/python" "$KDIR/banc_attention.py" comparer "$SEANCE/k2/ref64.pt" "$SEANCE/k2/cand32.pt" --sortie "$SEANCE/k2/k2.json" > "$SEANCE/k2/comparer.log" 2>&1; then
    marquer k2; journal "K2 : $(tail -1 "$SEANCE/k2/comparer.log")"
  else
    echouer k2 "noyau refusé : $(tail -1 "$SEANCE/k2/comparer.log") ; séance arrêtée"; terminer_seance "K2 refusé"; exit 0
  fi
fi

# ------------------------------------------------------------------------------------------- K3. dans vLLM, et rejeu forcé
CONF_FP8=$([ "$VOIE" = noyau ] && echo fp8-pages32 || echo fp8-triton)
if ! fait k3; then
  mkdir -p "$SEANCE/k3"; actif
  if [ "$VOIE" = noyau ]; then
    ARGS_EN_PLUS=("${ARGS_MOTEUR[@]}" "${ARGS_FP8_NOYAU[@]}")
    export "${GREFFON_ENV[@]}"; servir "$SEANCE/k3/service" gemma-figes 1; servir_arreter
    unset AGENT_FA4_FP8_PAGE AGENT_FA4_CUTE_DIR
  else
    ARGS_EN_PLUS=("${ARGS_MOTEUR[@]}" "${ARGS_FP8_TRITON[@]}"); servir "$SEANCE/k3/service" gemma-figes 1; servir_arreter
  fi
  R="$SEANCE/rejeu"; E="$R/conversations.jsonl"   # l'enregistrement du 09/11, envoyé avec la séance
  rejouer() { env "PATH=$W/venv/bin:$PATH" timeout "$REJEU_MAX_S" "$REJEU_PYTHON" "$DEPOT/outils/rejeu_force.py" rejouer --entree "$E" "$@" >> "$R/rejeu.log" 2>&1; }
  # la base est le FP8 d'origine (pages de 64, le même calcul) : deux passages et le lot de 1 font ses bruits
  rejouer --config fp8 --lot 32 --sortie "$R/base-a.jsonl"
  rejouer --config fp8 --lot 32 --sortie "$R/base-b.jsonl"
  rejouer --config fp8 --lot 1 --n 50 --sortie "$R/base-lot1.jsonl"
  if [ "$VOIE" = noyau ]; then lanceur=avec_greffon; else lanceur=env; fi
  $lanceur "PATH=$W/venv/bin:$PATH" timeout "$REJEU_MAX_S" "$REJEU_PYTHON" "$DEPOT/outils/rejeu_force.py" rejouer --entree "$E" --config "$CONF_FP8" --lot 32 --sortie "$R/$CONF_FP8.jsonl" >> "$R/rejeu.log" 2>&1
  "$REJEU_PYTHON" "$DEPOT/outils/rejeu_force.py" juger --base "$R/base-a.jsonl" --candidat "$R/$CONF_FP8.jsonl" \
    --bruit "$R/base-b.jsonl" "$R/base-lot1.jsonl" --sortie "$R/verdict-$CONF_FP8.json" > "$R/juger.log" 2>&1
  verdict=$(py -c "import json; print(json.load(open('$R/verdict-$CONF_FP8.json'))['verdict'])" 2>/dev/null || echo absent)
  d=$(dec "decisions.k3(open('$SEANCE/k3/service/vllm.log').read(), '$verdict')")
  journal "K3 : $d"
  if py -c "import json,sys; sys.exit(0 if json.loads('''$d''')['suite'] else 1)"; then marquer k3
  else echouer k3 "$d ; séance arrêtée"; terminer_seance "K3 refusé"; exit 0; fi
fi

# ------------------------------------------------------------------------------------------- K4. sur la configuration finale
GR_FINALE=$(grille "$LIMITE_FINALE_H"); GR_FP8=$(grille "$(py -c "print($LIMITE_FINALE_H * $GAIN_PREDIT_FP8)")")
journal "K4 : grilles (d1 à d5, règle d'arrêt) : finale $GR_FINALE ; finale + FP8 réparé $GR_FP8"
[ -n "$VARIANTE_FINALE" ] && export BANQUE_VARIANTE="$VARIANTE_FINALE"
ARGS_EN_PLUS=("${ARGS_FINALE[@]}"); marche 1 finale gemma-figes 1 "$GR_FINALE" prefixe
if [ "$VOIE" = noyau ]; then
  ARGS_EN_PLUS=("${ARGS_FINALE[@]}" "${ARGS_FP8_NOYAU[@]}"); export "${GREFFON_ENV[@]}"
  marche 2 fp8 gemma-figes 1 "$GR_FP8" prefixe calme; unset AGENT_FA4_FP8_PAGE AGENT_FA4_CUTE_DIR
else
  ARGS_EN_PLUS=("${ARGS_FINALE[@]}" "${ARGS_FP8_TRITON[@]}"); marche 2 fp8 gemma-figes 1 "$GR_FP8" prefixe calme
fi
lim() { py -c "import json; print(json.load(open('$SEANCE/$1/limite.json'))['limite_tour_p95_10s'].get('limite') or 0)"; }
journal "K4 : seuil écrit d'avance : $(dec "decisions.k4($(lim m1-finale) or 1, $(lim m2-fp8), float('${PERTE_FP8_POINTS:-0}'))")"
journal "K4 : la perte au calme se lit dans m2-fp8/calme contre la référence du repérage d'avant gel (même 4 passages)"
terminer_seance "voie du kernel : K1 $VOIE ; résumé dans seance.log"
