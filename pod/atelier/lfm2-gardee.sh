#!/usr/bin/env bash
# La séance « LFM2 gardé » du 23/11 (page : pod/page-depense-lfm2-gardee.md ; règle de lecture, écrite avant tout résultat :
# banc/regle-lecture-lfm2-gardee-23-11.md ; règles : charge/lfm2_gardee.py), une seule commande de l'atelier, lancée par le
# pilote automatique (AUTO_SCRIPT=pod/atelier/lfm2-gardee.sh, posé par pod/lfm2-gardee-mac.sh) ; reprenable (chaque mesure
# finie est gardée : relancer saute ce qui est fait). L'atelier ouvre sans le 26B (SFT_SANS_26B=1) et installe LFM2 brut
# (CANDIDATS=lfm2-8b-a1b), comme à la location 3.
#   0. préalables : LFM2 brut prêt (attente bornée) ; l'adaptateur de l'époque 5 de la location 3, envoyé par le Mac
#      ($W/lfm2-e5/), revérifié ici (sha256 épinglé f5bd0a8c…, entraînement fini de 5 époques sur le corpus v3) ;
#   1. la fusion dans $W/lfm2-8b-a1b-sft (pod/sft_lfm2.py fusionner, la carte libre, gabarit vérifié) ; ses écarts relatifs
#      doivent être ceux de la fusion de l'époque 5 à la location 3 (charge.lfm2_gardee fusion) ;
#   2. le service de la location 3 (configs/qualite-lfm2-sft.env : une instance, BF16, analyseur lfm2) et un serveur MCP
#      DÉDIÉ en variante « maxi », sondé (charge.sonde_mcp), comme pod/atelier/qualite_calme.sh ;
#   3. le calme GARDÉ (la mesure qui tranche) : 360 passages de développement, graine 2026 (les 360 de la référence,
#      banc/passages-lfm2-gardee-23-11.json), 16 à la fois, robots IA, textes complets, AGENT_CONTROLE_ENVOI=1 et
#      AGENT_CONTROLE_ACTIONS=1 ; prouvés par l'en-tête du journal (charge.lfm2_gardee controles), sinon arrêt ; incomplet
#      (tombées pour le robot au-delà de 5 %, passages manquants) : gardé à part et rejoué UNE fois ;
#   4. (GARDEE_SECOND_CALME=1, défaut) le calme ENVOI SEUL, sur le même service : AGENT_CONTROLE_ENVOI=1,
#      AGENT_CONTROLE_ACTIONS=0, descriptif (isoler l'effet du contrôle des actions), sauté si le temps ou les robots manquent ;
#   5. le bilan (atelier/gardee/bilan.txt), puis la FERMETURE de l'atelier. Le verdict se calcule sur le Mac, après la
#      relecture (lecteur Sonnet puis contradicteur Opus) : jamais ici.
# Le plafond des robots : ROBOTS_PLAFOND_USD (0,60 $ posé par le lanceur), registre charge.budget_robots comme
# qualite_calme.sh ; chaque calme est refusé si le reste ne le paie pas, arrêté par le guetteur au plafond.
set -uo pipefail
source "$(cd "$(dirname "$0")" && pwd)/commun.sh"
export HF_HOME="${HF_HOME:-$W/hf}" HF_HUB_DISABLE_XET=1
G="$AT/gardee"; mkdir -p "$G"
CF="${GARDEE_CONFIG:-$ATELIER_ICI/configs/qualite-lfm2-sft.env}"
BASE_C=lfm2-8b-a1b; SFT_C=lfm2-8b-a1b-sft
AD="$W/lfm2-e5"
N_Q="${N_QUALITE:-360}"; K_Q="${CONCURRENCE_QUALITE:-16}"
ROBOT="${ROBOT_QUALITE:-ia}"; ROBOTS_IA="${ROBOTS_IA_QUALITE:-0}"; COUT_CONV_USD="${COUT_CONV_USD:-0.0006}"
SECOND="${GARDEE_SECOND_CALME:-1}"
VARIANTE_Q=maxi; PORT_MQ="${PORT_MCP_QUALITE:-$((PORT_MCP + 10))}"; URL_MQ="http://127.0.0.1:$PORT_MQ/mcp"
PY_E="$W/venv/bin/python"; SIM=(); [ "$A_SEC" = 1 ] && { PY_E="$VTAU/bin/python"; SIM=(--simuler); }
copier() { local f_; for f_ in "$@"; do [ -e "$f_" ] && echo "${f_#$SEANCE/}" >> "$SEANCE/a-copier.txt"; done; return 0; }
fermer() { printf '%s\n' "lfm2-gardee fini ou arrêté (pod/atelier/lfm2-gardee.sh)" > "$AT/FERMER"; }
case "$SECOND" in 0|1) ;; *) journal "lfm2-gardee : REFUS : GARDEE_SECOND_CALME vaut 0 ou 1 (pas « $SECOND »)"; fermer; exit 2 ;; esac
prendre_verrou lfm2-gardee || exit 3
SNAP=$(py -m charge.x30 candidat "$BASE_C" snapshot --hf-home "$HF_HOME"); FUS=$(py -m charge.x30 candidat "$SFT_C" snapshot --hf-home "$HF_HOME")
journal "lfm2-gardee : début (LFM2 brut $SNAP ; gardé $FUS ; $N_Q passages, graine 2026 ; second calme (envoi seul) : $SECOND ; robots $ROBOT, plafond ${ROBOTS_PLAFOND_USD:-?} \$)"

# ------------------------------------------------------------------------------- les robots (comme qualite_calme.sh)
export ROBOTS_BUDGET_FICHIER="$G/budget-robots.json" ROBOTS_PLAFOND_USD="${ROBOTS_PLAFOND_USD:-0.60}" ROBOTS_APPEL_MAX_S="${ROBOTS_APPEL_MAX_S:-150}"
cout() { py -c "import sys; from charge.x30 import cout_robots; print(cout_robots([sys.argv[1]])['total_usd'])" "$G"; }
reg() { py -c "import json, sys; d = json.load(open(sys.argv[1])); print(round(d['depense_usd'] + sum(x['usd'] for x in d['reserve'].values()), 6))" "$ROBOTS_BUDGET_FICHIER"; }
py -m charge.budget_robots initialiser "$ROBOTS_BUDGET_FICHIER" "$(cout)" > /dev/null
py -m charge.budget_robots assainir "$ROBOTS_BUDGET_FICHIER" > /dev/null
MAXT=$(py -c "from mcp_banque.banque.agent import MAX_TOKENS; print(MAX_TOKENS)")

# ------------------------------------------------------------------------------- le serveur MCP dédié (variante maxi)
mq_pid=""
arreter_mq() {
  [ -n "$mq_pid" ] || return 0
  tuer_arbre "$mq_pid"
  ( exec 9>&-; sleep 15; kill -KILL "$mq_pid" 2>/dev/null ) & local g_=$!
  wait "$mq_pid" 2>/dev/null; kill "$g_" 2>/dev/null; wait "$g_" 2>/dev/null
  journal "lfm2-gardee : serveur MCP dédié arrêté (port $PORT_MQ)"; mq_pid=""
}
trap arreter_mq EXIT
demarrer_mq() {
  [ -n "$mq_pid" ] && kill -0 "$mq_pid" 2>/dev/null && return 0
  if curl -s -m 5 -o /dev/null "$URL_MQ"; then journal "lfm2-gardee : le port $PORT_MQ du serveur MCP dédié est déjà pris"; return 5; fi
  ( exec 9>&-; unset X30_VERROU_TENU X30_VERROU_FD; cd "$DEPOT" && BANQUE_VARIANTE="$VARIANTE_Q" PYTHONPATH="$DEPOT" exec "$VTAU/bin/python" -m mcp_banque.serveur --domaine banque \
      --port "$PORT_MQ" --delai-outil 0.3 --variante "$VARIANTE_Q" ) >> "$G/mcp-qualite.log" 2>&1 < /dev/null &
  mq_pid=$!
  for _ in $(seq 90); do curl -s -m 5 -o /dev/null "$URL_MQ" && break; kill -0 "$mq_pid" 2>/dev/null || break; sleep 1; done
  local s_ c_; s_=$(py -m charge.sonde_mcp "$URL_MQ" --attendu "$VARIANTE_Q" 2>/dev/null); c_=$?
  printf '%s\n' "$s_" > "$G/mcp-variante.json"; copier "$G/mcp-variante.json"
  journal "lfm2-gardee : serveur MCP dédié (variante « $VARIANTE_Q », port $PORT_MQ) : sonde $s_"
  [ "$c_" = 0 ] || { journal "lfm2-gardee : le serveur MCP dédié n'est pas de la variante « $VARIANTE_Q » (code $c_)"; return 5; }
}

# mesurer <dossier> <envoi 0|1> <actions 0|1> : un calme sur le service en cours, les contrôles de l'agent posés EXPLICITEMENT
# (jamais hérités), textes complets ; gardé seulement s'il est complet et si l'en-tête prouve les contrôles voulus. Codes :
# 0 gardé ; 3 robots ; 4 temps ; 5 service ou MCP ; 6 incomplet (mis à part) ; 7 contrôles non prouvés (mis à part)
mesurer() {
  local D="$1" ce="$2" ca="$3"
  # (Sol, 23/11, P1) « fait » seulement avec la marque VALIDE, écrite après TOUTES les vérifications ; un calme interrompu
  # entre son rapport et ses vérifications est mis à part à la reprise, jamais repris tel quel
  [ -f "$D/VALIDE" ] && { journal "lfm2-gardee : $(basename "$(dirname "$D")") déjà mesuré et validé"; return 0; }
  [ -d "$D" ] && { k_="$D.non-valide-$(date +%s)"; mv "$D" "$k_"; [ ! -f "$D.log" ] || mv "$D.log" "$k_.log"; copier "$k_" "$k_.log"; journal "lfm2-gardee : $D sans marque VALIDE (reprise) : mis à part ($k_)"; }
  local deja est ID pc c plafond=0 r e_ k_
  deja=$(reg); est=$(python3 -c "print(round($N_Q * $COUT_CONV_USD, 4))")
  if [ "$ROBOT" = ia ] && ! python3 -c "import sys; sys.exit(0 if $deja + $est <= $ROBOTS_PLAFOND_USD else 1)"; then
    journal "lfm2-gardee : $D REFUSÉ : robots $deja \$ au registre + $est \$ estimés > $ROBOTS_PLAFOND_USD \$"; return 3
  fi
  demarrer_mq || return 5
  ID=$(py -c "import json, sys; print(json.load(open(sys.argv[1]))['id'])" "$AT/service.json") || return 5
  # (Sol, passes 2 et 3) la garde de temps JUSTE avant le lancement (après le MCP et sa sonde) : la borne entière du calme
  # (GARDEE_CALME_MAX_MIN), 1 min pour la fin forcée (timeout -k 30) et les vérifications d'après, la fermeture de l'atelier
  # (FERMETURE_S) et 2 min de marge ; un calme parti n'est donc jamais coupé par la fin de séance
  tient_min $(( ${GARDEE_CALME_MAX_MIN:-25} + 1 + ${FERMETURE_S:-300} / 60 + 2 )) "lfm2-gardee : calme $(basename "$(dirname "$D")")" || return 4
  rm -rf "$D"; mkdir -p "$D"
  journal "lfm2-gardee : $(basename "$(dirname "$D")") : $N_Q passages de développement, graine 2026, $K_Q à la fois, robot $ROBOT, AGENT_CONTROLE_ENVOI=$ce AGENT_CONTROLE_ACTIONS=$ca (robots : déjà $deja \$, estimé $est \$)"
  local ARGS_ROBOT=(--robot "$ROBOT"); [ "$ROBOT" = scripte ] && ARGS_ROBOT+=(--robots-ia "$ROBOTS_IA")
  ( cd "$DEPOT" && AGENT_CONTROLE_ENVOI="$ce" AGENT_CONTROLE_ACTIONS="$ca" BANQUE_VARIANTE="$VARIANTE_Q" BANQUE_MCP_URL="$URL_MQ" PYTHONPATH="$DEPOT" \
      exec timeout -k 30 $(( ${GARDEE_CALME_MAX_MIN:-25} * 60 )) "$VTAU/bin/python" -m charge.calme --banc e1 --url "http://127.0.0.1:$PORT_VLLM" --modele "$ID" --n "$N_Q" --concurrence "$K_Q" \
      --partie dev --graine 2026 "${ARGS_ROBOT[@]}" ${ROBOT_IA_JSON:+--robot-ia "$ROBOT_IA_JSON"} --max-tokens "$MAXT" --carte "$CARTE" \
      --traces non --textes "$D/textes.jsonl" --part-textes 1 --sortie "$D" ) > "$D.log" 2>&1 < /dev/null &
  pc=$!
  while kill -0 "$pc" 2>/dev/null; do
    actif; sleep "${GUET_S:-10}"
    c=$(reg)
    if python3 -c "import sys; sys.exit(0 if $c >= $ROBOTS_PLAFOND_USD - 0.01 else 1)"; then
      journal "lfm2-gardee : PLAFOND DES ROBOTS atteint ($c \$) : calme arrêté"; tuer_arbre "$pc"; plafond=1; break
    fi
  done
  wait "$pc"; r=$?
  py -m charge.budget_robots assainir "$ROBOTS_BUDGET_FICHIER" > /dev/null
  cp "$AT/service.json" "$D/service.json" 2>/dev/null
  # (Sol, passe 2) le calme doit avoir FINI normalement (code 0) : un timeout ou une erreur n'est jamais validé, même si ses
  # fichiers paraissent complets
  if [ "$plafond" = 1 ] || [ "$r" != 0 ] || [ ! -f "$D/rapport-calme.json" ]; then
    journal "lfm2-gardee : $D INCOMPLET (code $r, robots $(reg) \$) : mis à part"; k_="$D.incomplet-$(date +%s)"; mv "$D" "$k_"; copier "$k_/journal.jsonl" "$D.log"; return 6
  fi
  # les contrôles voulus, prouvés par l'en-tête du journal ; sinon le calme ne dit rien de ce qu'on mesure
  e_=$(py -m charge.lfm2_gardee controles "$D" --envoi "$ce" --actions "$ca" 2>&1)
  if [ $? != 0 ]; then
    journal "lfm2-gardee : $D : CONTRÔLES NON PROUVÉS ($e_) : mis à part"; k_="$D.controles-non-prouves-$(date +%s)"; mv "$D" "$k_"; copier "$k_/journal.jsonl" "$k_/textes.jsonl" "$D.log"; return 7
  fi
  # complet : les N_Q premiers passages épinglés, une fois chacun, au journal et aux textes, partie dev, graine 2026
  e_=$(py -m charge.lfm2_gardee calme "$D" --n "$N_Q" 2>&1)
  if [ $? != 0 ]; then
    journal "lfm2-gardee : $D INCOMPLET ($e_) : mis à part"; k_="$D.incomplet-$(date +%s)"; mv "$D" "$k_"; copier "$k_/journal.jsonl" "$k_/textes.jsonl" "$D.log"; return 6
  fi
  py -m charge.lfm2_gardee bilan "$D" > "$D/bilan-controles.json" 2>/dev/null
  journal "lfm2-gardee : $(basename "$(dirname "$D")") : $(py -m charge.marches_outils calme "$D" 2>/dev/null | cut -c1-240) ; contrôles prouvés ($ce, $ca) : $(cut -c1-300 < "$D/bilan-controles.json") ; robots $(reg) \$"
  printf '%s\n' "validé $(date -u +%Y-%m-%dT%H:%M:%SZ) : contrôles ($ce, $ca) prouvés, sans erreur interne ; calme complet" > "$D/VALIDE.tmp" \
    && mv "$D/VALIDE.tmp" "$D/VALIDE" && [ -s "$D/VALIDE" ] || { journal "lfm2-gardee : $D : marque VALIDE non écrite (disque ?)"; return 5; }
  copier "$D/textes.jsonl" "$D/rapport-calme.json" "$D/journal.jsonl" "$D/service.json" "$D/bilan-controles.json" "$D/VALIDE" "$D.log"
  return 0
}
bilan() {
  { echo "== LFM2 gardé (pod/atelier/lfm2-gardee.sh) : verdict sur le Mac après relecture, jamais ici"
    for b_ in garde envoi; do d_="$G/$b_/calme"
      [ -f "$d_/VALIDE" ] && echo "$b_ : $(py -m charge.marches_outils calme "$d_" 2>/dev/null | cut -c1-200) ; contrôles $(cut -c1-300 < "$d_/bilan-controles.json" 2>/dev/null)" || echo "$b_ : non mesuré"
    done
    echo "== fusion"; cat "$G/fusion-verifiee.json" 2>/dev/null || echo "non faite"
    echo "== arrêt"; cat "$ETAPES/gardee.arret" 2>/dev/null || echo "aucun"
  } > "$G/bilan.txt"
  copier "$G/bilan.txt" "$G/fusion.json" "$G/fusion.log" "$G/fusion-verifiee.json" "$G/adaptateur-verifie.json" "$G/budget-robots.json" "$G/mcp-qualite.log" "$G/service.log"
  while IFS= read -r l_; do journal "lfm2-gardee : BILAN : $l_"; done < "$G/bilan.txt"
}
ko() { echo "$1" > "$ETAPES/gardee.arret"; journal "lfm2-gardee : ARRÊT : $1"; arreter_mq; bilan; fermer; exit 0; }

# ------------------------------------------------------------------------------- 0. préalables
fin_c=$(( $(date +%s) + ${GARDEE_ATTENTE_CANDIDAT_MIN:-30} * 60 ))
while ! fait "candidat-$BASE_C" && [ ! -f "$ETAPES/candidat-$BASE_C.incompatible" ] && [ ! -f "$ETAPES/candidats.fini" ] && [ "$(date +%s)" -lt "$fin_c" ] \
      && { p_=$(cat "$ETAPES/candidats.pid" 2>/dev/null); [ -z "$p_" ] || kill -0 "$p_" 2>/dev/null; }; do
  actif; sleep "${GARDEE_PERIODE_S:-30}"
done
fait "candidat-$BASE_C" || ko "LFM2 brut indisponible ($(cat "$ETAPES/candidat-$BASE_C.incompatible" 2>/dev/null || echo "non installé"))"
journal "lfm2-gardee : 0. LFM2 brut prêt"
va_=$(py -m charge.lfm2_gardee adaptateur "$AD" 2>&1) || ko "adaptateur de l'époque 5 non conforme ($AD : $(printf '%s' "$va_" | cut -c1-300))"
printf '%s\n' "$va_" > "$G/adaptateur-verifie.json"
journal "lfm2-gardee : 0. adaptateur de l'époque 5 vérifié ($(printf '%s' "$va_" | cut -c1-120))"
# (Sol, 23/11, P1) les deux contrôles répondent juste ICI, avec le code et l'environnement de la machine (sans le cache du
# Mac) : une écriture interdite bloquée, la même permise passée, rien de grave sur une question banale ; sinon arrêt
at_=$(cd "$DEPOT" && py -m charge.lfm2_gardee autotest 2>&1 | tail -1) || ko "contrôles de l'agent en défaut sur la machine ($(printf '%s' "$at_" | cut -c1-300))"
printf '%s\n' "$at_" > "$G/autotest-controles.json"; copier "$G/autotest-controles.json"
journal "lfm2-gardee : 0. contrôles de l'agent vérifiés sur la machine ($at_)"

# ------------------------------------------------------------------------------- 1. la fusion
if ! fait gardee-fusion; then
  journal "lfm2-gardee : 1. fusion de l'adaptateur de l'époque 5 dans $FUS (la carte libre)"
  bash "$ATELIER_ICI/servir.sh" arreter > "$G/arret-service.log" 2>&1 || ko "la carte n'est pas libérée (servir.sh arreter)"
  m_=$(memoire_carte_mio); case "$m_" in ''|*[!0-9]*) m_=99999 ;; esac
  [ "$m_" -lt 2048 ] || ko "la carte n'est pas libre ($m_ Mio utilisés)"
  l_=$(df -Pk "$W" 2>/dev/null | awk 'NR == 2 {printf "%d", $4 / 1048576}'); [ -n "${X30_LIBRE_GO_FORCE:-}" ] && l_=$X30_LIBRE_GO_FORCE
  [ "${l_:-0}" -ge 20 ] || ko "disque : ${l_:-?} Gio libres pour la fusion, 20 exigés"
  rm -rf "$FUS"; actif
  if [ -f "$G/fusion.log" ]; then k_="$G/fusion-$(date +%s).log"; mv "$G/fusion.log" "$k_"; copier "$k_"; fi
  ( timeout -k 30 1800 env HF_HUB_OFFLINE=1 PYTHONPATH="$DEPOT" "$PY_E" "$ICI/sft_lfm2.py" fusionner --modele "$SNAP" --adaptateur "$AD" --sortie "$FUS" ${SIM[@]+"${SIM[@]}"} ) > "$G/fusion.log" 2>&1 < /dev/null &
  p=$!; while kill -0 "$p" 2>/dev/null; do actif; sleep 10; done
  wait "$p" || { rm -rf "$FUS"; ko "fusion en échec ($(tail -2 "$G/fusion.log" | tr '\n' ' ' | cut -c1-300) ; fusion partielle effacée)"; }
  [ -f "$FUS/config.json" ] && [ -f "$FUS/fusion.json" ] || { rm -rf "$FUS"; ko "fusion sans config.json ou fusion.json"; }
  cp "$FUS/fusion.json" "$G/fusion.json"
  g_=$(sha "$FUS/chat_template.jinja"); ga_=$(py -m charge.x30 candidat "$SFT_C" gabarit_sha256)
  [ "$g_" = "$ga_" ] || { rm -rf "$FUS"; ko "gabarit de la fusion d'une autre empreinte (${g_:-absent} au lieu de $ga_)"; }
  if [ "$A_SEC" = 1 ]; then
    echo '{"ok": true, "a_sec": "fusion simulée : écarts non vérifiés"}' > "$G/fusion-verifiee.json"
  else
    vf_=$(py -m charge.lfm2_gardee fusion "$FUS/fusion.json" 2>&1) || { printf '%s\n' "$vf_" > "$G/fusion-verifiee.json"; rm -rf "$FUS"; ko "la fusion ne redonne pas celle de l'époque 5 de la location 3 ($(printf '%s' "$vf_" | cut -c1-300))"; }
    printf '%s\n' "$vf_" > "$G/fusion-verifiee.json"
  fi
  marquer "candidat-$SFT_C"; marquer gardee-fusion
  journal "lfm2-gardee : LFM2 GARDÉ PRÊT ($FUS : $(cut -c1-200 < "$G/fusion-verifiee.json"))"
fi

# ------------------------------------------------------------------------------- 2 à 4. le service et les calmes
# le service lancé ICI (marque $G/servi : l'identifiant de service.json au démarrage) et toujours vivant : pas relancé
servi() { [ -f "$G/servi" ] && [ -f "$AT/service.json" ] && [ "$(cat "$G/servi")" = "$(py -c "import json, sys; print(json.load(open(sys.argv[1])).get('id'))" "$AT/service.json" 2>/dev/null)" ] \
          && curl -sf -m 5 -o /dev/null "http://127.0.0.1:$PORT_VLLM/health"; }
servir_garde() {
  servi && return 0
  rm -f "$G/servi"
  bash "$ATELIER_ICI/servir.sh" arreter >> "$G/arret-service.log" 2>&1 || return 1
  bash "$ATELIER_ICI/servir.sh" demarrer "$CF" >> "$G/service.log" 2>&1 || return 1
  py -c "import json, sys; print(json.load(open(sys.argv[1]))['id'])" "$AT/service.json" > "$G/servi" 2>/dev/null
}
if [ ! -f "$G/garde/calme/VALIDE" ] || { [ "$SECOND" = 1 ] && [ ! -f "$G/envoi/calme/VALIDE" ] && [ ! -f "$ETAPES/gardee-envoi.sautee" ]; }; then
  journal "lfm2-gardee : 2. LFM2 gardé servi ($(basename "$CF"))"
  servir_garde || ko "service de LFM2 gardé refusé (voir atelier/gardee/service.log)"
fi
if [ ! -f "$G/garde/calme/VALIDE" ]; then
  journal "lfm2-gardee : 3. calme GARDÉ (les deux contrôles)"
  rc_=1
  deja_=0
  for incomplet_ in "$G"/garde/calme.incomplet-*; do [ ! -d "$incomplet_" ] || deja_=$((deja_ + 1)); done
  [ "$deja_" -lt 2 ] || ko "calme gardé incomplet deux fois (essais comptés sur toutes les relances)"
  for essai_ in $(seq $((deja_ + 1)) 2); do
    mesurer "$G/garde/calme" 1 1; rc_=$?
    [ "$rc_" = 0 ] && break
    [ "$rc_" = 6 ] && [ "$essai_" = 1 ] && { journal "lfm2-gardee : calme gardé incomplet : rejoué une fois"; servir_garde || ko "service refusé avant le second essai"; continue; }
    break
  done
  [ "$rc_" = 0 ] || ko "calme gardé non mesuré (code $rc_ : 3 robots, 4 temps, 5 service ou MCP, 6 incomplet deux fois, 7 contrôles non prouvés)"
fi
if [ "$SECOND" = 1 ] && [ ! -f "$G/envoi/calme/VALIDE" ] && [ ! -f "$ETAPES/gardee-envoi.sautee" ]; then
  journal "lfm2-gardee : 4. calme ENVOI SEUL (descriptif : l'effet du contrôle des actions)"
  servir_garde || ko "service refusé avant le calme envoi seul"
  mesurer "$G/envoi/calme" 1 0; rc_=$?
  [ "$rc_" = 0 ] || { echo "code $rc_ (3 robots, 4 temps, 5 service ou MCP, 6 incomplet, 7 contrôles non prouvés)" > "$ETAPES/gardee-envoi.sautee"; journal "lfm2-gardee : calme envoi seul non mesuré, code $rc_ (descriptif : la séance continue)"; }
fi
arreter_mq
bash "$ATELIER_ICI/servir.sh" arreter >> "$G/arret-service.log" 2>&1 || journal "lfm2-gardee : ATTENTION : arrêt du service en échec"

# ------------------------------------------------------------------------------- 5. le bilan et la fermeture
bilan
journal "lfm2-gardee : fini : fermeture de l'atelier (bilan : atelier/gardee/bilan.txt)"
fermer
exit 0
