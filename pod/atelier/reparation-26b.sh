#!/usr/bin/env bash
# La séance de réparation du 26B distillé (R16 ; recette : banc/reparation-26b-22-11.md ; page :
# pod/page-depense-reparation-26b.md), une seule commande de l'atelier, lancée par le pilote automatique
# (AUTO_SCRIPT=pod/atelier/reparation-26b.sh, posé par pod/reparation-26b-mac.sh) ; reprenable (chaque mesure finie est
# gardée : relancer saute ce qui est fait). L'installation de l'atelier (pod/atelier/installer.sh, GARDER_ORIGINE=1) a déjà
# fusionné l'adaptateur de la v9 (le TÉMOIN, $FUSION) et gardé les poids d'origine du 26B (la continuation part d'eux).
#   0. préalables : témoin fusionné, poids d'origine présents, jeu de réparation envoyé par le Mac
#      ($W/reparation/donnees.jsonl.xz, lzma de Python : aucun binaire hors de l'image) décompressé et revérifié
#      (REPARATION_SHA256, celui de la porte du jeu), passages ciblés revérifiés (outils.reparation_26b.PASSAGES_SHA256) ;
#   1. TÉMOIN (adaptateur de la v9) servi (configs/reparation-26b.env) : qualité au calme (360 passages de développement,
#      graine 2026, agent maxi, robots IA, textes complets), puis la mesure ciblée (S1-egaree-01 aux 40 graines neuves de
#      banc/passages-reparation-26b-22-11.json) ; acceptation du MTP relevée autour de chaque mesure ;
#   2. CONSIGNE SEULE (REPARATION_CONSIGNE=1), sur le MÊME service : les deux mesures avec la variante maxi,deblocage
#      (mcp_banque/banque/variante.py CONSIGNE_DEBLOCAGE, ajoutée par charge/banc_e1.py ; agent.py, les outils et le
#      serveur MCP ne changent pas) ;
#   3. la CONTINUATION de l'adaptateur (outils/reparation_26b_lora.py : 2 époques, taux 1e-4, borne REPARATION_DUREE_MIN
#      ramenée à ce que l'échéance laisse), sur les poids d'ORIGINE ; code 3 (adaptateur partiel) : jamais fusionné ; puis la
#      fusion dans des copies ($W/../gemma-4-26B-A4B-repare) ; le témoin effacé d'abord si le disque manque ;
#   4. RÉPARÉ servi (FUSION=le réparé) : les deux mesures ;
#   5. le verdict PROVISOIRE (python -m outils.reparation_26b juger : sans relecture ni contrôle sémantique, faits sur le
#      Mac après la copie, il ne peut pas dire « réparé ») et le fichier à relire, le bilan, puis la FERMETURE de l'atelier.
# Recette v2 (banc/reparation-26b-v2-23-11.md ; REPARATION_RECETTE=v2 dans pod/reparation-26b-mac.sh) : pas de bras consigne,
# la continuation par REPARATION_EPOQUES, REPARATION_LR, REPARATION_CHAUFFE, et une MESURE DE DÉRIVE de chaque bras
# (REPARATION_DERIVE=1 : 40 passages de banc/passages-reparation-26b-v2-derive-23-11.json, après la ciblée), jugée par
# outils.reparation_26b_v2 (C1 à C5 inchangés, puis C6). Sans ces variables, la séance est exactement celle de la v1.
# Le plafond des robots : ROBOTS_PLAFOND_USD (0,80 $ posé par le lanceur), registre charge.budget_robots comme
# qualite_calme.sh ; chaque mesure est refusée si le reste ne la paie pas, arrêtée par le guetteur au plafond.
set -uo pipefail
source "$(cd "$(dirname "$0")" && pwd)/commun.sh"
export HF_HOME="${HF_HOME:-$W/hf}" HF_HUB_DISABLE_XET=1
R="$AT/reparation"; mkdir -p "$R"
CF="${REPARATION_CONFIG:-$ATELIER_ICI/configs/reparation-26b.env}"
SNAP26="$HF_HOME/hub/models--google--gemma-4-26B-A4B-it/snapshots/4d7ae4984b7db7de8f8457170b3f1a419ee76d52"
TEMOIN="${FUSION:-$(dirname "$HF_HOME")/gemma-4-26B-A4B-distille}"; REPARE="$(dirname "$HF_HOME")/gemma-4-26B-A4B-repare"
JEU_D="$W/reparation"; JEU="$JEU_D/donnees.jsonl"; ENTR="$R/entrainement"
PASSAGES="$DEPOT/banc/passages-reparation-26b-22-11.json"
N_Q="${N_QUALITE:-360}"; K_Q="${CONCURRENCE_QUALITE:-16}"; N_C=40
ROBOT="${ROBOT_QUALITE:-ia}"; ROBOTS_IA="${ROBOTS_IA_QUALITE:-0}"; COUT_CONV_USD="${COUT_CONV_USD:-0.0006}"
DUREE_MIN="${REPARATION_DUREE_MIN:-35}"; APRES_MIN="${REPARATION_APRES_MIN:-35}"   # après l'entraînement : fusion 5, réparé 25, marge 5
CONSIGNE="${REPARATION_CONSIGNE:-1}"
# (recette v2, banc/reparation-26b-v2-23-11.md) les réglages de la continuation et la mesure de dérive (C6), posés par
# pod/reparation-26b-mac.sh quand REPARATION_RECETTE=v2 ; leurs DÉFAUTS sont exactement la v1 (2 époques, 1e-4, chauffe
# 0,05 = celle de pod/distiller_26b.py, pas de mesure de dérive, verdict de outils.reparation_26b)
EPOQUES="${REPARATION_EPOQUES:-2}"; LR="${REPARATION_LR:-1e-4}"; CHAUFFE="${REPARATION_CHAUFFE:-0.05}"
DERIVE="${REPARATION_DERIVE:-0}"; N_D=40; PASSAGES_DERIVE="$DEPOT/banc/passages-reparation-26b-v2-derive-23-11.json"
MESURES_BRAS="calme cible"; [ "$DERIVE" = 1 ] && MESURES_BRAS="calme cible derive"
PY_E="$W/venv/bin/python"; SIM=(); JUGER_A_SEC=()
[ "$A_SEC" = 1 ] && { PY_E="$VTAU/bin/python"; SIM=(--simuler); JUGER_A_SEC=(--a-sec); }
copier() { local f_; for f_ in "$@"; do [ -e "$f_" ] && echo "${f_#$SEANCE/}" >> "$SEANCE/a-copier.txt"; done; return 0; }
libre_go() {
  # à sec seulement : REPARATION_LIBRE_A_SEC=50_200 rend 50 puis 200 (la branche « témoin effacé » jouée)
  if [ "$A_SEC" = 1 ] && [ -n "${REPARATION_LIBRE_A_SEC:-}" ]; then
    local f_="$R/libre-a-sec"; [ -f "$f_" ] || echo "${REPARATION_LIBRE_A_SEC//_/ }" > "$f_"
    set -- $(cat "$f_"); echo "$1"; [ $# -gt 1 ] && { shift; echo "$*" > "$f_"; }; return 0
  fi
  [ -n "${X30_LIBRE_GO_FORCE:-}" ] && { echo "$X30_LIBRE_GO_FORCE"; return; }; df -Pk "$W" 2>/dev/null | awk 'NR == 2 {printf "%d", $4 / 1048576}'; }
prendre_verrou reparation-26b || exit 3
journal "réparation : début (témoin $TEMOIN ; origine $SNAP26 ; réparé $REPARE ; consigne seule : $CONSIGNE ; robots $ROBOT, plafond ${ROBOTS_PLAFOND_USD:-?} \$)"

ko() { echo "$1" > "$ETAPES/reparation.arret"; journal "réparation : ARRÊT : $1"; bilan; fermer; exit 0; }
fermer() { printf '%s\n' "réparation finie ou arrêtée (pod/atelier/reparation-26b.sh)" > "$AT/FERMER"; }

# ------------------------------------------------------------------------------- les robots (comme qualite_calme.sh)
export ROBOTS_BUDGET_FICHIER="$R/budget-robots.json" ROBOTS_PLAFOND_USD="${ROBOTS_PLAFOND_USD:-0.80}" ROBOTS_APPEL_MAX_S="${ROBOTS_APPEL_MAX_S:-150}"
cout() { py -c "import sys; from charge.x30 import cout_robots; print(cout_robots([sys.argv[1]])['total_usd'])" "$R"; }
reg() { py -c "import json, sys; d = json.load(open(sys.argv[1])); print(round(d['depense_usd'] + sum(x['usd'] for x in d['reserve'].values()), 6))" "$ROBOTS_BUDGET_FICHIER"; }
py -m charge.budget_robots initialiser "$ROBOTS_BUDGET_FICHIER" "$(cout)" > /dev/null
py -m charge.budget_robots assainir "$ROBOTS_BUDGET_FICHIER" > /dev/null
MAXT=$(py -c "from mcp_banque.banque.agent import MAX_TOKENS; print(MAX_TOKENS)")

# mesurer <dossier> <variante> <n> [arguments de charge.calme en plus] : une mesure au calme sur le service en cours,
# textes complets, relevés /metrics avant et après (acceptation du MTP), coût des robots borné ; gardée si finie
mesurer() {
  local D="$1" var="$2" n="$3"; shift 3
  [ -f "$D/rapport-calme.json" ] && { journal "réparation : $(basename "$(dirname "$D")")/$(basename "$D") déjà mesuré"; return 0; }
  local deja est ID pc c plafond=0 r
  deja=$(reg); est=$(python3 -c "print(round($n * $COUT_CONV_USD, 4))")
  if [ "$ROBOT" = ia ] && ! python3 -c "import sys; sys.exit(0 if $deja + $est <= $ROBOTS_PLAFOND_USD else 1)"; then
    journal "réparation : $D REFUSÉ : robots $deja \$ au registre + $est \$ estimés > $ROBOTS_PLAFOND_USD \$"; return 3
  fi
  tient_min $(( ${EST_QUALITE_MIN:-12} + ${FERMETURE_S:-300} / 60 )) "réparation : mesure $(basename "$D")" || return 4   # avant la fermeture
  ID=$(py -c "import json, sys; print(json.load(open(sys.argv[1]))['id'])" "$AT/service.json") || return 5
  rm -rf "$D"; mkdir -p "$D"
  curl -s --max-time 20 "http://127.0.0.1:$PORT_VLLM/metrics" > "$D/metrics-avant.prom" 2>/dev/null
  journal "réparation : $(basename "$(dirname "$D")")/$(basename "$D") : $n passages, variante $var, $K_Q à la fois, robot $ROBOT ($*)"
  local ARGS_ROBOT=(--robot "$ROBOT"); [ "$ROBOT" = scripte ] && ARGS_ROBOT+=(--robots-ia "$ROBOTS_IA")
  ( cd "$DEPOT" && BANQUE_VARIANTE="$var" BANQUE_MCP_URL="http://127.0.0.1:$PORT_MCP/mcp" PYTHONPATH="$DEPOT" exec "$VTAU/bin/python" -m charge.calme \
      --banc e1 --url "http://127.0.0.1:$PORT_VLLM" --modele "$ID" --n "$n" --concurrence "$K_Q" --partie dev --graine 2026 \
      "${ARGS_ROBOT[@]}" ${ROBOT_IA_JSON:+--robot-ia "$ROBOT_IA_JSON"} --max-tokens "$MAXT" --carte "$CARTE" --traces non \
      --textes "$D/textes.jsonl" --part-textes 1 --sortie "$D" "$@" ) > "$D.log" 2>&1 < /dev/null &
  pc=$!
  while kill -0 "$pc" 2>/dev/null; do
    actif; sleep "${GUET_S:-10}"
    c=$(reg)
    if python3 -c "import sys; sys.exit(0 if $c >= $ROBOTS_PLAFOND_USD - 0.01 else 1)"; then
      journal "réparation : PLAFOND DES ROBOTS atteint ($c \$) : mesure arrêtée"; tuer_arbre "$pc"; plafond=1; break
    fi
  done
  wait "$pc"; r=$?
  py -m charge.budget_robots assainir "$ROBOTS_BUDGET_FICHIER" > /dev/null
  curl -s --max-time 20 "http://127.0.0.1:$PORT_VLLM/metrics" > "$D/metrics-apres.prom" 2>/dev/null
  py -m charge.marches_outils spec "$D/metrics-avant.prom" "$D/metrics-apres.prom" > "$D/spec.json" 2>/dev/null || rm -f "$D/spec.json"
  if [ "$plafond" = 1 ] || [ ! -f "$D/rapport-calme.json" ]; then
    journal "réparation : $D INCOMPLÈTE (code $r, robots $(reg) \$)"; mv "$D" "$D.incomplet-$(date +%s)"; return 6
  fi
  cp "$AT/service.json" "$D/service.json" 2>/dev/null
  journal "réparation : $(basename "$(dirname "$D")")/$(basename "$D") : $(py -m charge.marches_outils calme "$D" 2>/dev/null | cut -c1-240) ; MTP $(cut -c1-120 < "$D/spec.json" 2>/dev/null) ; robots $(reg) \$"
  copier "$D/textes.jsonl" "$D/rapport-calme.json" "$D/journal.jsonl" "$D/spec.json" "$D/service.json" "$D.log"
  return 0
}
servir() {   # servir <dossier des poids> : le service de la séance sur ces poids (la carte libre avant)
  bash "$ATELIER_ICI/servir.sh" arreter > "$R/arret-service.log" 2>&1 || return 1
  FUSION="$1" bash "$ATELIER_ICI/servir.sh" demarrer "$CF" >> "$R/service.log" 2>&1
}
bilan() {
  { echo "== réparation du 26B distillé (pod/atelier/reparation-26b.sh)"
    for b_ in temoin consigne repare; do for m_ in $MESURES_BRAS; do
      d_="$R/$b_/$m_"; [ -f "$d_/rapport-calme.json" ] && echo "$b_/$m_ : $(py -m charge.marches_outils calme "$d_" 2>/dev/null | cut -c1-200) ; MTP $(cut -c1-90 < "$d_/spec.json" 2>/dev/null)" || echo "$b_/$m_ : non mesuré"
    done; done
    echo "== entraînement"; tail -1 "$R/entrainement.log" 2>/dev/null; cat "$R/fusion.log" 2>/dev/null | tail -1
    echo "== arrêt"; cat "$ETAPES/reparation.arret" 2>/dev/null || echo "aucun"
    echo "== verdict provisoire (sans relecture ni contrôle sémantique : jamais « réparé » ici)"
    py -c "import json, sys; d = json.load(open(sys.argv[1])); print(d['verdict'], '|', json.dumps({k: d.get(k) for k in ('raison', 'a_sec')}, ensure_ascii=False)); b = d.get('bras_consigne'); print('bras consigne :', b['verdict'] if b else 'absent'); c = d.get('C6_derive'); c and print('C6 dérive :', json.dumps(c['regles']), '| indicateurs', json.dumps(c['indicateurs']))" "$R/verdict-provisoire.json" 2>/dev/null || echo "non calculé"
  } > "$R/bilan.txt"
  copier "$R/bilan.txt" "$R/verdict-provisoire.json" "$R/relecture-blocages-repare.txt" "$R/relecture-blocages-consigne.txt" \
         "$R/service.log" "$R/arret-service.log" "$R/fusion.json" "$R/budget-robots.json"
  while IFS= read -r l_; do journal "réparation : BILAN : $l_"; done < "$R/bilan.txt"
}

# ------------------------------------------------------------------------------- 0. préalables
# (contre-relecture du 22/11) le témoin n'est exigé que tant qu'une de ses mesures manque : il peut avoir été effacé
# (disque) avant la fusion du réparé, et une relance doit alors reprendre au réparé
temoin_requis() { [ ! -f "$R/temoin/cible/rapport-calme.json" ] || [ ! -f "$R/temoin/calme/rapport-calme.json" ] \
  || { [ "$DERIVE" = 1 ] && [ ! -f "$R/temoin/derive/rapport-calme.json" ]; } \
  || { [ "$CONSIGNE" = 1 ] && { [ ! -f "$R/consigne/calme/rapport-calme.json" ] || [ ! -f "$R/consigne/cible/rapport-calme.json" ]; } \
       && [ ! -f "$ETAPES/reparation-consigne.sautee" ]; }; }
# (relecture du 22/11) les DEUX mesures du bras consigne comptent : une ciblée ratée est refaite à la reprise
# un bras consigne inachevé ne bloque jamais le réparé : témoin effacé (disque) mais ses propres mesures faites → bras sauté
# (relecture de Sol du 23/11) en v2, la mesure de dérive du témoin fait partie de SES mesures : effacé sans elle, aucun
# verdict C6 n'est possible ; on le dit tel quel, au lieu d'annoncer l'abandon du bras consigne
if [ "$DERIVE" = 1 ] && [ ! -f "$R/temoin/derive/rapport-calme.json" ] && [ ! -f "$TEMOIN/fusion.json" ] \
   && [ -f "$R/temoin/cible/rapport-calme.json" ] && [ -f "$R/temoin/calme/rapport-calme.json" ]; then
  ko "témoin effacé avant sa mesure de dérive : C6 impossible, la séance ne peut pas conclure"
fi
if [ -f "$R/temoin/cible/rapport-calme.json" ] && [ -f "$R/temoin/calme/rapport-calme.json" ] && [ ! -f "$TEMOIN/fusion.json" ] && temoin_requis; then
  echo "témoin effacé avant la fin du bras consigne : bras abandonné à la reprise" > "$ETAPES/reparation-consigne.sautee"
  journal "réparation : consigne seule SAUTÉE (témoin effacé, ses mesures faites) : le réparé passe d'abord"
fi
if temoin_requis; then fait fusion && [ -f "$TEMOIN/fusion.json" ] || ko "témoin absent (fusion de l'adaptateur de la v9 non faite)"; fi
fait origine-supprimee && ko "l'installation a effacé les poids d'origine (GARDER_ORIGINE=1 exigé) : la continuation part d'eux"
[ -f "$SNAP26/config.json" ] || ko "poids d'origine du 26B absents ($SNAP26) : GARDER_ORIGINE=1 exigé à l'installation"
[ -n "${REPARATION_SHA256:-}" ] || ko "REPARATION_SHA256 vide (donnée par le Mac)"
if [ ! -s "$JEU" ] || [ "$(sha "$JEU")" != "$REPARATION_SHA256" ]; then
  [ -s "$JEU.xz" ] || ko "jeu de réparation absent ($JEU.xz)"
  py -c "import lzma, shutil, sys; shutil.copyfileobj(lzma.open(sys.argv[1]), open(sys.argv[2] + '.tmp', 'wb')); import os; os.replace(sys.argv[2] + '.tmp', sys.argv[2])" "$JEU.xz" "$JEU" \
    || ko "jeu de réparation : décompression (lzma) en échec"
fi
h=$(sha "$JEU"); [ "$h" = "$REPARATION_SHA256" ] || ko "jeu de réparation d'une autre empreinte (${h:-absent} au lieu de $REPARATION_SHA256)"
hp=$(sha "$PASSAGES"); [ "$hp" = "$(py -c "from outils.reparation_26b import PASSAGES_SHA256; print(PASSAGES_SHA256)")" ] || ko "passages ciblés d'une autre empreinte ($hp)"
if [ "$DERIVE" = 1 ]; then
  hd=$(sha "$PASSAGES_DERIVE"); [ "$hd" = "$(py -c "from outils.reparation_26b_v2 import PASSAGES_DERIVE_SHA256; print(PASSAGES_DERIVE_SHA256)")" ] || ko "passages de dérive d'une autre empreinte ($hd)"
  journal "réparation : 0. recette v2 : passages de dérive vérifiés ($hd) ; continuation $EPOQUES époque(s), taux $LR, chauffe $CHAUFFE"
fi
journal "réparation : 0. jeu vérifié (sha256 $h, celui de la porte du jeu), passages ciblés vérifiés ($hp)"

# ------------------------------------------------------------------------------- 1 et 2. le témoin, puis la consigne seule
if temoin_requis; then
  journal "réparation : 1. TÉMOIN (adaptateur de la v9) servi"
  servir "$TEMOIN" || ko "service du témoin refusé (voir atelier/reparation/service.log)"
  # la ciblée d'abord (le critère C1), puis le calme
  mesurer "$R/temoin/cible" maxi "$N_C" --passages "$PASSAGES" || ko "témoin : mesure ciblée non mesurée"
  if [ "$DERIVE" = 1 ]; then mesurer "$R/temoin/derive" maxi "$N_D" --passages "$PASSAGES_DERIVE" || ko "témoin : mesure de dérive non mesurée"; fi
  mesurer "$R/temoin/calme" maxi "$N_Q" || ko "témoin : qualité au calme non mesurée"
  if [ "$CONSIGNE" = 1 ] && [ ! -f "$ETAPES/reparation-consigne.sautee" ]; then
    # le bras secondaire ne mange jamais ce que le réparé demande : robots de ses deux mesures ET de celles du réparé
    # payables sous le plafond, et le temps de tout le reste (consigne 15, entraînement 35, fusion 5, réparé 25, fin 5)
    besoin=$(python3 -c "print(round(2 * ($N_Q + $N_C) * $COUT_CONV_USD, 4))")
    if [ "$ROBOT" = ia ] && ! python3 -c "import sys; sys.exit(0 if $(reg) + $besoin <= $ROBOTS_PLAFOND_USD else 1)"; then
      echo "robots : $(reg) \$ + $besoin \$ (consigne et réparé) > $ROBOTS_PLAFOND_USD \$" > "$ETAPES/reparation-consigne.sautee"
    elif [ $(( $(reste_s) - ${FERMETURE_S:-300} )) -lt $(( (15 + DUREE_MIN + 5 + 25 + 5) * 60 )) ]; then
      echo "temps : $(( ($(reste_s) - ${FERMETURE_S:-300}) / 60 )) min avant la fermeture, $(( 15 + DUREE_MIN + 35 )) exigées" > "$ETAPES/reparation-consigne.sautee"
    fi
    if [ -f "$ETAPES/reparation-consigne.sautee" ]; then
      journal "réparation : 2. consigne seule SAUTÉE ($(cat "$ETAPES/reparation-consigne.sautee")) : le réparé passe d'abord"
    else
      journal "réparation : 2. CONSIGNE SEULE (variante maxi,deblocage), même service"
      mesurer "$R/consigne/cible" maxi,deblocage "$N_C" --passages "$PASSAGES" || journal "réparation : consigne seule : mesure ciblée non mesurée (le reste continue)"
      mesurer "$R/consigne/calme" maxi,deblocage "$N_Q" || journal "réparation : consigne seule : qualité au calme non mesurée (le reste continue)"
    fi
  fi
fi

# ------------------------------------------------------------------------------- 3. la continuation et la fusion
if ! fait reparation-fusion; then
  journal "réparation : 3. continuation de l'adaptateur de la v9 ($ADAPTATEUR_SHA256) sur le jeu"
  bash "$ATELIER_ICI/servir.sh" arreter > "$R/arret-service.log" 2>&1 || ko "la carte n'est pas libérée (servir.sh arreter)"
  m_=$(memoire_carte_mio); case "$m_" in ''|*[!0-9]*) m_=99999 ;; esac
  [ "$m_" -lt 2048 ] || ko "la carte n'est pas libre ($m_ Mio utilisés)"
  # le temps jusqu'à la FERMETURE de l'atelier (fin_seance − FERMETURE_S, pod/x30-26b.sh), pas jusqu'à fin_seance ;
  # sous 28 min, l'entraînement (≈ 22 min mesurées sur le jeu, plus le chargement) finirait partiel : refusé d'avance
  r_=$(( ($(reste_s) - ${FERMETURE_S:-300}) / 60 )); borne=$(( r_ - APRES_MIN - 5 )); [ "$borne" -gt "$DUREE_MIN" ] && borne=$DUREE_MIN
  [ "$borne" -ge "${REPARATION_BORNE_MIN_MIN:-28}" ] || ko "temps : $r_ min avant la fermeture de l'atelier, $borne min d'entraînement possibles (< ${REPARATION_BORNE_MIN_MIN:-28})"
  rm -rf "$ENTR"; mkdir -p "$ENTR"; actif
  ( timeout -k 30 $(( (borne + 15) * 60 )) env PYTORCH_CUDA_ALLOC_CONF=expandable_segments:True HF_HUB_OFFLINE=1 PYTHONPATH="$DEPOT" \
      "$PY_E" "$DEPOT/outils/reparation_26b_lora.py" --initial "$W/adaptateur26" --sha256-initial "$ADAPTATEUR_SHA256" -- \
      --donnees "$JEU" --modele "$SNAP26" --sortie "$ENTR" --epoques "$EPOQUES" --lr "$LR" --chauffe "$CHAUFFE" --accumulation 16 --rang 32 --alpha 32 \
      --duree-max-min "$borne" ${SIM[@]+"${SIM[@]}"} ) > "$R/entrainement.log" 2>&1 < /dev/null &
  p=$!; while kill -0 "$p" 2>/dev/null; do actif; sleep "${REPARATION_PERIODE_S:-30}"; done; wait "$p"; re=$?
  copier "$ENTR/adaptateur.safetensors" "$ENTR/adaptateur.json" "$ENTR/entrainement.jsonl" "$R/entrainement.log"
  journal "réparation : entraînement fini (code $re ; $(tail -1 "$ENTR/entrainement.jsonl" 2>/dev/null | cut -c1-200))"
  [ "$re" = 3 ] && ko "adaptateur PARTIEL (borne de durée ou époques manquantes) : jamais fusionné ; $(tail -1 "$R/entrainement.log" | cut -c1-200)"
  [ "$re" = 0 ] && [ -s "$ENTR/adaptateur.safetensors" ] || ko "entraînement en échec (code $re ; $(tail -2 "$R/entrainement.log" | tr '\n' ' ' | cut -c1-300))"
  l_=$(libre_go); case "$l_" in ''|*[!0-9]*) l_=0 ;; esac
  if [ "$l_" -lt 60 ]; then
    journal "réparation : disque : $l_ Gio libres < 60 : le témoin fusionné (mesuré) est effacé pour la fusion du réparé"
    rm -rf "$TEMOIN"; l_=$(libre_go); case "$l_" in ''|*[!0-9]*) l_=0 ;; esac
  fi
  [ "$l_" -ge 60 ] || ko "disque : $l_ Gio libres pour la fusion du réparé, 60 exigés"
  rm -rf "$REPARE"; actif
  ( timeout -k 30 1800 env HF_HUB_OFFLINE=1 PYTHONPATH="$DEPOT" "$PY_E" "$ICI/distiller_26b.py" fusionner --modele "$SNAP26" \
      --adaptateur "$ENTR" --sortie "$REPARE" ${SIM[@]+"${SIM[@]}"} ) > "$R/fusion.log" 2>&1 < /dev/null &
  p=$!; while kill -0 "$p" 2>/dev/null; do actif; sleep 10; done
  wait "$p" || { rm -rf "$REPARE"; ko "fusion du réparé en échec ($(tail -2 "$R/fusion.log" | tr '\n' ' ' | cut -c1-300) ; fusion partielle effacée)"; }
  [ -f "$REPARE/fusion.json" ] || ko "fusion du réparé sans fusion.json"
  cp "$REPARE/fusion.json" "$R/fusion.json"
  marquer reparation-fusion
  journal "réparation : RÉPARÉ PRÊT ($REPARE : $(tail -1 "$R/fusion.log" | cut -c1-240))"
fi

# ------------------------------------------------------------------------------- 4. le réparé
if [ ! -f "$R/repare/cible/rapport-calme.json" ] || [ ! -f "$R/repare/calme/rapport-calme.json" ] \
   || { [ "$DERIVE" = 1 ] && [ ! -f "$R/repare/derive/rapport-calme.json" ]; }; then
  journal "réparation : 4. RÉPARÉ servi"
  servir "$REPARE" || ko "service du réparé refusé (voir atelier/reparation/service.log)"
  mesurer "$R/repare/cible" maxi "$N_C" --passages "$PASSAGES" || ko "réparé : mesure ciblée non mesurée"
  if [ "$DERIVE" = 1 ]; then mesurer "$R/repare/derive" maxi "$N_D" --passages "$PASSAGES_DERIVE" || ko "réparé : mesure de dérive non mesurée"; fi
  mesurer "$R/repare/calme" maxi "$N_Q" || ko "réparé : qualité au calme non mesurée"
fi
bash "$ATELIER_ICI/servir.sh" arreter > "$R/arret-service.log" 2>&1 || journal "réparation : ATTENTION : arrêt du service en échec"

# ------------------------------------------------------------------------------- 5. le verdict provisoire, le bilan, la fermeture
CONS=(); [ -f "$R/consigne/calme/rapport-calme.json" ] && [ -f "$R/consigne/cible/rapport-calme.json" ] && CONS=(--consigne "$R/consigne/calme" --cible-consigne "$R/consigne/cible")
if [ "$DERIVE" = 1 ]; then   # recette v2 : C1 à C5 de la v1, inchangés, puis C6 (outils.reparation_26b_v2 juger)
  py -m outils.reparation_26b_v2 juger --temoin "$R/temoin/calme" --repare "$R/repare/calme" --cible-temoin "$R/temoin/cible" \
    --cible-repare "$R/repare/cible" --derive-temoin "$R/temoin/derive" --derive-repare "$R/repare/derive" \
    ${JUGER_A_SEC[@]+"${JUGER_A_SEC[@]}"} --json "$R/verdict-provisoire.json" > "$R/juger.log" 2>&1
else
py -m outils.reparation_26b juger --temoin "$R/temoin/calme" --repare "$R/repare/calme" --cible-temoin "$R/temoin/cible" \
  --cible-repare "$R/repare/cible" ${CONS[@]+"${CONS[@]}"} ${JUGER_A_SEC[@]+"${JUGER_A_SEC[@]}"} --json "$R/verdict-provisoire.json" > "$R/juger.log" 2>&1
fi
journal "réparation : 5. verdict provisoire (code $?) : $(py -c "import json, sys; d = json.load(open(sys.argv[1])); print(d['verdict'])" "$R/verdict-provisoire.json" 2>/dev/null)"
py -m outils.reparation_26b a-relire --repare "$R/repare/calme" --cible-repare "$R/repare/cible" --sortie "$R/relecture-blocages-repare.txt" > /dev/null 2>&1
[ ${#CONS[@]} -gt 0 ] && py -m outils.reparation_26b a-relire --repare "$R/consigne/calme" --cible-repare "$R/consigne/cible" --sortie "$R/relecture-blocages-consigne.txt" > /dev/null 2>&1
bilan
journal "réparation : fini : fermeture de l'atelier (bilan : atelier/reparation/bilan.txt)"
fermer
exit 0
