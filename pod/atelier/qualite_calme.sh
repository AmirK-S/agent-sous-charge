#!/usr/bin/env bash
# La qualité au calme de l'atelier ×30 : le SEUL usage des robots (en direct, robot de la distillation), partie
# DÉVELOPPEMENT seulement, graine 2026 (celle des 340/360 du FP8 distillé), développement × 4 = 360 passages, 16 à la fois.
#   bash pod/atelier/qualite_calme.sh <config.env> [n]       # sert la configuration, joue le calme dans $SEANCE/atelier/qualite/<clé>/
#   bash pod/atelier/qualite_calme.sh comparer               # chaque calme mesuré contre la référence FP8 : charge.x30 qualite
# (deuxième relecture de Sol, P0-4) chaque rapport est rangé sous la clé de l'empreinte COMPLÈTE du service (configuration :
# quantification, MTP, instances, MPS, lots… ; modèle servi ; commit) : une configuration n'est validée que par SA clé, et
# le rapport d'une autre n'empêche jamais sa mesure. La référence : la configuration de pod/atelier/configs/qualite-fp8.env
# (la finale v9), dont la clé est notée dans $SEANCE/atelier/qualite/reference.
# Plafond des robots : 1,50 $ pour TOUT l'atelier, relevé dans NOS journaux (lignes type « robot », champ cout_usd) :
# refus si le reste ne paie pas l'estimation de ce calme ; pendant le calme, un guetteur relève le coût toutes les 10 s et
# arrête le calme (par son pid) au plafond. Règle (écrite avant) : le 4 bits ne perd pas plus de 3 points. Le rejeu ne
# valide jamais la qualité : c'est ici qu'elle se mesure.
set -uo pipefail
source "$(cd "$(dirname "$0")" && pwd)/commun.sh"
Q="$AT/qualite"; mkdir -p "$Q"
if [ "${1:-}" = comparer ]; then
  ref=$(cat "$Q/reference" 2>/dev/null)
  [ -n "$ref" ] && [ -f "$Q/$ref/rapport-calme.json" ] || { journal "qualité : la référence FP8 n'est pas mesurée (qualite-fp8.env)"; exit 2; }
  for d in "$Q"/*/; do
    d="${d%/}"; [ -f "$d/rapport-calme.json" ] || continue
    py -m charge.x30 qualite "$d" "$Q/$ref" --sortie "$d/comparaison.json" > /dev/null
    journal "QUALITÉ AU CALME de $(py -c "import json, sys; print(json.load(open(sys.argv[1]))['nom'])" "$d/cle.json" 2>/dev/null) ($(basename "$d")) contre la référence : $(cut -c1-300 < "$d/comparaison.json")"
  done
  exit 0
fi
CF="${1:?config.env}"; N="${2:-${N_QUALITE:-360}}"; K="${CONCURRENCE_QUALITE:-16}"
ROBOT="${ROBOT_QUALITE:-ia}"; ROBOTS_IA="${ROBOTS_IA_QUALITE:-0}"; COUT_CONV_USD="${COUT_CONV_USD:-0.0006}"   # 0,00044 $ mesurés (distillation), marge 1,4
poids=$(py -c "import json, sys; from charge.x30 import lire_config; print(lire_config(sys.argv[1])['POIDS'])" "$CF") || exit 2
nom=$(py -c "import json, sys; from charge.x30 import lire_config; print(lire_config(sys.argv[1])['NOM'])" "$CF")
export HF_HOME="${HF_HOME:-$W/hf}"; FUSION="${FUSION:-$(dirname "$HF_HOME")/gemma-4-26B-A4B-distille}"; QUANT="${QUANT:-$FUSION-w4a16}"
modele=$( [ "$poids" = w4a16 ] && echo "$QUANT" || echo "$FUSION")
# (location 1 du 22/11) un candidat (LFM2 entraîné) : la clé se calcule sur SON dossier, celui que servir.sh sert
mc_=$(py -c "import sys; from charge.x30 import lire_config; print(lire_config(sys.argv[1]).get('MODELE', 'gemma26'))" "$CF")
[ "$mc_" != gemma26 ] && modele=$(py -m charge.x30 candidat "$mc_" snapshot --hf-home "$HF_HOME")
commit=$(cat "$DEPOT/COMMIT-ATELIER" 2>/dev/null || git -C "$DEPOT" rev-parse HEAD 2>/dev/null || cat "$DEPOT/COMMIT" 2>/dev/null)
cle=$(py -m charge.x30 cle_qualite "$CF" "$modele" "$commit") || exit 2
D="$Q/$cle"
[ -f "$D/rapport-calme.json" ] && { journal "qualité $nom : déjà mesurée pour cette empreinte ($D)"; exit 0; }
# la référence : la finale v9 (pod/atelier/configs/qualite-fp8.env), reconnue à l'empreinte de sa configuration
if [ "$(py -c "import sys; from charge.x30 import empreinte, lire_config; print(empreinte(lire_config(sys.argv[1])))" "$CF")" = \
     "$(py -c "import sys; from charge.x30 import empreinte, lire_config; print(empreinte(lire_config(sys.argv[1])))" "$ATELIER_ICI/configs/qualite-fp8.env")" ]; then
  echo "$cle" > "$Q/reference"
fi
cout() { py -c "import json, sys; from charge.x30 import cout_robots; print(cout_robots([sys.argv[1]])['total_usd'])" "$Q"; }
# (relecture de Sol, P0-2) le registre des robots (charge/budget_robots.py) : chaque appel réserve son coût maximal AVANT
# de partir et il est refusé au-delà du plafond ; commencé avec ce que nos journaux ont déjà relevé ; les réservations
# d'un calme interrompu comptées dépensées au maximum
export ROBOTS_BUDGET_FICHIER="$Q/budget-robots.json" ROBOTS_PLAFOND_USD="${ROBOTS_PLAFOND_USD:-1.50}" ROBOTS_APPEL_MAX_S="${ROBOTS_APPEL_MAX_S:-150}"
py -m charge.budget_robots initialiser "$ROBOTS_BUDGET_FICHIER" "$(cout)" > /dev/null
py -m charge.budget_robots assainir "$ROBOTS_BUDGET_FICHIER" > /dev/null
reg() { py -c "import json, sys; d = json.load(open(sys.argv[1])); print(round(d['depense_usd'] + sum(x['usd'] for x in d['reserve'].values()), 6))" "$ROBOTS_BUDGET_FICHIER"; }
deja=$(reg); est=$(python3 -c "print(round($N * $COUT_CONV_USD, 4))")
# (séance debug-mps) un plafond des robots à 0 : une séance sans robots, la qualité refusée quel que soit le robot
if python3 -c "import sys; sys.exit(0 if float('$ROBOTS_PLAFOND_USD') <= 0 else 1)"; then
  journal "qualité $poids : REFUS : plafond des robots à 0 \$ (séance sans robots, debug-mps : sa réserve n'en compte aucun)"; exit 3
fi
if [ "$ROBOT" = ia ] && ! python3 -c "import sys; sys.exit(0 if $deja + $est <= $ROBOTS_PLAFOND_USD else 1)"; then
  journal "qualité $poids : REFUS : robots $deja \$ au registre + $est \$ estimés > $ROBOTS_PLAFOND_USD \$"; exit 3
fi
tient_min "${EST_QUALITE_MIN:-35}" "qualité au calme $poids" || exit 4
prendre_verrou qualite || exit 3
# (relance du 22/11, bloquant trouvé par l'agent v10) le serveur MCP de l'atelier (pod/seance-commune.sh) tourne SANS
# variante, alors que le client du calme joue « maxi » : la variante change côté serveur les sorties des outils et leurs
# descriptions. Le calme parle donc à un serveur DÉDIÉ, de la même variante que le client (comme pod/campagne-h100.sh et le
# corpus de LFM2), sur son port, lancé et arrêté ici ; sa variante sondée (charge.sonde_mcp : la précision « rigueur » dans
# les descriptions), sinon refus
VARIANTE_Q="${VARIANTE_QUALITE:-maxi}"; PORT_MQ="${PORT_MCP_QUALITE:-$((PORT_MCP + 10))}"; URL_MQ="http://127.0.0.1:$PORT_MQ/mcp"
# (contradicteur du 22/11) l'arrêt BORNÉ : 15 s après le signal, puis KILL ; jamais d'attente sans fin
mq_pid=""; arreter_mq() {
  [ -n "$mq_pid" ] || return 0
  tuer_arbre "$mq_pid"
  # le garde : wait ne dépasse jamais 15 s ; sans le descripteur 9 (son sleep ne tient pas le verrou de la carte)
  ( exec 9>&-; sleep 15; kill -KILL "$mq_pid" 2>/dev/null ) & local g_=$!
  wait "$mq_pid" 2>/dev/null; kill "$g_" 2>/dev/null; wait "$g_" 2>/dev/null
  journal "qualité : serveur MCP dédié arrêté (port $PORT_MQ)"; mq_pid=""
}
trap arreter_mq EXIT
if curl -s -m 5 -o /dev/null "$URL_MQ"; then journal "qualité $poids : REFUS : le port $PORT_MQ du serveur MCP de la qualité est déjà pris"; exit 5; fi
# (contradicteur) sans le descripteur 9 du verrou de la carte, que le serveur garderait sinon
( exec 9>&-; unset X30_VERROU_TENU X30_VERROU_FD; cd "$DEPOT" && BANQUE_VARIANTE="$VARIANTE_Q" PYTHONPATH="$DEPOT" exec "$VTAU/bin/python" -m mcp_banque.serveur --domaine banque \
    --port "$PORT_MQ" --delai-outil 0.3 --variante "$VARIANTE_Q" ) >> "$Q/mcp-qualite.log" 2>&1 < /dev/null &
mq_pid=$!
for _ in $(seq 90); do curl -s -m 5 -o /dev/null "$URL_MQ" && break; kill -0 "$mq_pid" 2>/dev/null || break; sleep 1; done
sonde=$(py -m charge.sonde_mcp "$URL_MQ" --attendu "$VARIANTE_Q" 2>/dev/null); sc=$?
journal "qualité $poids : serveur MCP dédié (variante « $VARIANTE_Q », port $PORT_MQ) : sonde $sonde"
[ "$sc" = 0 ] || { journal "qualité $poids : REFUS : le serveur MCP de la qualité n'est pas de la variante « $VARIANTE_Q » du client (code $sc)"; exit 5; }
bash "$ATELIER_ICI/servir.sh" demarrer "$CF" || { journal "qualité $poids : service refusé"; exit 5; }
ID=$(py -c "import json, sys; print(json.load(open(sys.argv[1]))['id'])" "$AT/service.json")
MAXT=$(py -c "from mcp_banque.banque.agent import MAX_TOKENS; print(MAX_TOKENS)")
rm -rf "$D"; mkdir -p "$D"
journal "qualité $poids : $N passages de développement, graine 2026, $K à la fois, robot $ROBOT (déjà $deja \$, estimé $est \$, plafond 1,50 \$)"
ARGS_ROBOT=(--robot "$ROBOT"); [ "$ROBOT" = scripte ] && ARGS_ROBOT+=(--robots-ia "$ROBOTS_IA")
( cd "$DEPOT" && BANQUE_VARIANTE="$VARIANTE_Q" BANQUE_MCP_URL="$URL_MQ" PYTHONPATH="$DEPOT" exec "$VTAU/bin/python" -m charge.calme \
    --banc e1 --url "http://127.0.0.1:$PORT_VLLM" --modele "$ID" --n "$N" --concurrence "$K" --partie dev --graine 2026 \
    "${ARGS_ROBOT[@]}" ${ROBOT_IA_JSON:+--robot-ia "$ROBOT_IA_JSON"} --max-tokens "$MAXT" --carte "$CARTE" --traces non \
    --textes "$D/textes.jsonl" --part-textes 1 --sortie "$D" ) > "$D.log" 2>&1 &
pc=$!
plafond=0
while kill -0 "$pc" 2>/dev/null; do
  actif; sleep "${GUET_S:-10}"
  # le registre refuse déjà tout appel au-delà du plafond ; le guetteur arrête le calme dès qu'il ne reste plus de quoi
  # payer un appel (les conversations refusées seraient des pannes du robot, pas du modèle)
  c=$(reg)
  if python3 -c "import sys; sys.exit(0 if $c >= $ROBOTS_PLAFOND_USD - 0.01 else 1)"; then
    journal "qualité $poids : PLAFOND DES ROBOTS atteint ($c \$ dépensés et réservés) : calme arrêté"; tuer_arbre "$pc"; plafond=1; break
  fi
done
wait "$pc"; r=$?
arreter_mq; printf '%s\n' "$sonde" > "$D/mcp-variante.json" 2>/dev/null
py -m charge.budget_robots assainir "$ROBOTS_BUDGET_FICHIER" > /dev/null; c="$(cout) relevés, $(reg) au registre"
if [ "$plafond" = 1 ] || [ ! -f "$D/rapport-calme.json" ]; then journal "qualité $poids : INCOMPLÈTE (code $r, robots $c \$)"; mv "$D" "$D.incomplet-$(date +%s)"; exit 6; fi
journal "qualité $poids : $(py -m charge.marches_outils calme "$D" 2>/dev/null | cut -c1-300) ; robots $c \$ en tout (nos journaux)"
py -c "import json, sys; json.dump({'cle': sys.argv[1], 'nom': sys.argv[2], 'poids': sys.argv[3], 'modele': sys.argv[4], 'commit': sys.argv[5], 'service': json.load(open(sys.argv[6]))}, open(sys.argv[7], 'w'), ensure_ascii=False, default=str)" \
  "$cle" "$nom" "$poids" "$modele" "$commit" "$AT/service.json" "$D/cle.json"
# l'identité du service réellement mesuré (service.json) doit être celle calculée avant : sinon le rapport est rangé
# sous la vraie et on le dit
vraie=$(py -c "import json, sys; print(json.load(open(sys.argv[1])).get('identite') or '')" "$AT/service.json")
if [ -n "$vraie" ] && [ "$vraie" != "$cle" ]; then
  journal "qualité $nom : l'identité du service mesuré ($vraie) n'est pas celle calculée ($cle) : rapport rangé sous la vraie"
  rm -rf "$Q/$vraie"; mv "$D" "$Q/$vraie"; D="$Q/$vraie"; grep -qx "$cle" "$Q/reference" 2>/dev/null && echo "$vraie" > "$Q/reference"
fi
[ -f "$Q/reference" ] && bash "$0" comparer
exit 0
