#!/usr/bin/env bash
# La COLLECTE du DAgger ciblé de LFM2 (24/11 ; recette et règle : banc/dagger-lfm2-24-11.md ; page : pod/page-depense-dagger-lfm2.md ;
# règles : charge/dagger_lfm2.py ; reprise par le professeur : charge/reprise.py ; Mac : pod/dagger-lfm2-mac.sh), lancée par le
# pilote automatique (AUTO_SCRIPT=pod/atelier/dagger-lfm2.sh), reprenable (marques dans $ETAPES ; une mesure n'est « faite »
# qu'avec sa marque VALIDE). Sous-dossier $AT/dagger :
#   0. préalables : LFM2 brut prêt (attente bornée) ; adaptateur de l'époque 5 ($W/lfm2-e5/) revérifié ; règlement d'étiquetage
#      ($W/dagger/reglement.txt) et passages à leurs empreintes ; EN FOND dès le début, borné, le 31B et sa tête MTP ;
#   1. la fusion de l'époque 5 (comme pod/atelier/lfm2-gardee.sh) ;
#   2. et 3. LFM2 servi (configs/qualite-lfm2-sft.env), MCP dédié maxi sondé, le calme de l'ÉLÈVE sur les passages épinglés
#      (contrôles de l'agent 0 0, prouvés par l'en-tête), complet (rejoué une fois sinon) ;
#   4. les points de reprise (charge.dagger_lfm2 reprises) ;
#   5. LFM2 arrêté, le 31B servi comme à la distillation du 17/11, les reprises (charge.reprise, contrôles 0 0 prouvés) ;
#   6. la porte sur la machine, DESCRIPTIVE (celle qui fait foi se rejoue sur le Mac) ;
#   7. le bilan ; tout est ajouté à a-copier.txt (eleve/, professeur/, reprises.json, porte-machine.json, journaux des
#      services) ; puis FERMER. Jamais de verdict ici.
set -uo pipefail
source "$(cd "$(dirname "$0")" && pwd)/commun.sh"
export HF_HOME="${HF_HOME:-$W/hf}" HF_HUB_DISABLE_XET=1
G="$AT/dagger"; mkdir -p "$G"
CF="${GARDEE_CONFIG:-$ATELIER_ICI/configs/qualite-lfm2-sft.env}"
BASE_C=lfm2-8b-a1b; SFT_C=lfm2-8b-a1b-sft
AD="$W/lfm2-e5"
N_Q="${DAGGER_N_ELEVE:-176}"; [ "$A_SEC" = 1 ] && N_Q="${DAGGER_N_ELEVE:-6}"; K_Q="${CONCURRENCE_QUALITE:-16}"
ROBOT="${ROBOT_QUALITE:-ia}"; ROBOTS_IA="${ROBOTS_IA_QUALITE:-0}"; COUT_CONV_USD="${COUT_CONV_USD:-0.0006}"
VARIANTE_Q=maxi; PORT_MQ="${PORT_MCP_QUALITE:-$((PORT_MCP + 10))}"; URL_MQ="http://127.0.0.1:$PORT_MQ/mcp"
PY_E="$W/venv/bin/python"; SIM=(); [ "$A_SEC" = 1 ] && { PY_E="$VTAU/bin/python"; SIM=(--simuler); }
copier() { local f_; for f_ in "$@"; do [ -e "$f_" ] && echo "${f_#$SEANCE/}" >> "$SEANCE/a-copier.txt"; done; return 0; }
fermer() { printf '%s\n' "dagger-lfm2 fini ou arrêté (pod/atelier/dagger-lfm2.sh)" > "$AT/FERMER"; }
prendre_verrou dagger-lfm2 || exit 3
SNAP=$(py -m charge.x30 candidat "$BASE_C" snapshot --hf-home "$HF_HOME"); FUS=$(py -m charge.x30 candidat "$SFT_C" snapshot --hf-home "$HF_HOME")
journal "dagger-lfm2 : début (LFM2 brut $SNAP ; élève $FUS ; $N_Q passages de l'élève (banc/passages-dagger-lfm2-24-11.json) ; robots $ROBOT, plafond ${ROBOTS_PLAFOND_USD:-?} \$)"

# Téléchargement borné, dès le début et en parallèle des préalables ; (27/11) ou, avec DAGGER_31B_APRES_ELEVE=1 (hôte de
# 85 Go), seulement après l'élève, une fois LFM2 brut et sa fusion effacés (voir l'étape 5)
lancer_31b() {
  ( exec 9>&-; if [ "$A_SEC" = 1 ]; then echo "téléchargement 31B et MTP simulé"; else
      timeout -k 30 $(( ${DAGGER_TELECHARGEMENT_MAX_MIN:-45} * 60 )) bash -c '"$1" download google/gemma-4-31B-it --revision 842da3794eaa0b77d5f08bae87a17459d91ff475 && "$1" download google/gemma-4-31B-it-assistant --revision 627c5ec1458b9086b841a91e0512fd31fd2fbbf1' _ "$W/venv/bin/hf"; fi
    r=$?; if [ "$r" = 0 ]; then marquer poids-31b; else echo "code $r" > "$ETAPES/poids-31b.echec"; fi
  ) > "$G/hf-31b.log" 2>&1 < /dev/null & hf_pid=$!
}
APRES="${DAGGER_31B_APRES_ELEVE:-0}"; case "$APRES" in 0|1) ;; *) echo "DAGGER_31B_APRES_ELEVE : 0 ou 1" >&2; exit 3 ;; esac
# (Sol, passe 4) LFM2 effacé ne se reprend pas : ce mode est refusé en enchère (location interruptible, reprise au démarrage)
[ "$APRES" = 1 ] && { [ "${REPRISE_ENCHERE:-0}" = 1 ] || [ "${ENCHERE:-0}" = 1 ]; } && { journal "dagger-lfm2 : ARRÊT : DAGGER_31B_APRES_ELEVE=1 refusé en enchère (pas de reprise après l'effacement de LFM2)"; fermer; exit 3; }
[ "$APRES" = 1 ] && journal "dagger-lfm2 : téléchargement du 31B reporté après l'élève (DAGGER_31B_APRES_ELEVE=1 : LFM2 effacé d'abord)"
if [ "$APRES" = 0 ] && ! fait poids-31b; then
  [ "${REPRISE_ENCHERE:-0}" = 1 ] && rm -f "$ETAPES/poids-31b.echec"
  # (27/11, Sol : disque de 140 Go) le 31B (58,3 Gio, API de Hugging Face à la révision épinglée) et sa tête MTP (0,9 Gio)
  # ne partent que si le disque garde aussi la fusion à venir (16 Gio) et une réserve pour les journaux, les caches de vLLM,
  # la fermeture et l'archive (DAGGER_RESERVE_DISQUE_GIO, 15) ; sinon le professeur est refusé d'emblée (l'élève est
  # collecté si la place le permet ; la réserve n'est pas garantie, seulement visée)
  # (Sol, passe 2) LFM2 brut peut encore s'installer après cette mesure (candidats.sh) : ses 16 Gio comptés tant qu'il n'est
  # pas marqué ; la fusion comptée tant que sa marque n'est pas posée (une fusion partielle est effacée et refaite)
  d_besoin=$(( ${DAGGER_31B_GIO:-60} + ${DAGGER_RESERVE_DISQUE_GIO:-15} )); fait dagger-fusion || d_besoin=$(( d_besoin + 16 ))
  fait "candidat-$BASE_C" || d_besoin=$(( d_besoin + 16 ))
  d_libre=$(df -Pk "$W" 2>/dev/null | awk 'NR == 2 {printf "%d", $4 / 1048576}'); [ "$A_SEC" = 1 ] && d_libre=999; [ -n "${DAGGER_LIBRE_GIO_FORCE:-}" ] && d_libre=$DAGGER_LIBRE_GIO_FORCE
  journal "dagger-lfm2 : disque : ${d_libre:-?} Gio libres dans $W, ${d_besoin} exigés pour le 31B, la fusion à venir et la réserve"
fi
if [ "$APRES" = 0 ] && ! fait poids-31b && [ "${d_libre:-0}" -lt "$d_besoin" ]; then
  echo "disque : ${d_libre:-?} Gio libres, $d_besoin exigés" > "$ETAPES/poids-31b.echec"
  journal "dagger-lfm2 : DISQUE : téléchargement du 31B REFUSÉ (${d_libre:-?} Gio libres, $d_besoin exigés) ; l'élève seul sera collecté"
elif [ "$APRES" = 0 ] && ! fait poids-31b; then
  lancer_31b
fi
# (Sol, passe 1, P1) la mémoire du conteneur et /dev/shm relevées toutes les 10 s pendant toute la séance (la RAM exigée,
# 64 Gio, est une hypothèse : jamais mesurée jusqu'ici) ; copié avec le reste
( exec 9>&-; while :; do
    printf '{"t": %s, "memoire_octets": %s, "pic_octets": %s, "shm_utilise_octets": %s, "disque_libre_octets": %s}\n' "$(date +%s)" \
      "$(cat /sys/fs/cgroup/memory.current 2>/dev/null || echo null)" "$(cat /sys/fs/cgroup/memory.peak 2>/dev/null || echo null)" \
      "$(df -B1 /dev/shm 2>/dev/null | awk 'NR == 2 {print $3}' || echo null)" "$(v_=$(df -Pk "$W" 2>/dev/null | awk 'NR == 2 {printf "%.0f", $4 * 1024}'); echo "${v_:-null}")"
    sleep 10; done ) >> "$G/memoire.jsonl" 2>/dev/null < /dev/null &
mem_pid=$!
trap '[ -n "${mem_pid:-}" ] && kill "$mem_pid" 2>/dev/null; arreter_mq' EXIT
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
  journal "dagger-lfm2 : serveur MCP dédié arrêté (port $PORT_MQ)"; mq_pid=""
}
trap '[ -n "${mem_pid:-}" ] && kill "$mem_pid" 2>/dev/null; arreter_mq' EXIT
demarrer_mq() {
  [ -n "$mq_pid" ] && kill -0 "$mq_pid" 2>/dev/null && return 0
  if curl -s -m 5 -o /dev/null "$URL_MQ"; then journal "dagger-lfm2 : le port $PORT_MQ du serveur MCP dédié est déjà pris"; return 5; fi
  ( exec 9>&-; unset X30_VERROU_TENU X30_VERROU_FD; cd "$DEPOT" && BANQUE_VARIANTE="$VARIANTE_Q" PYTHONPATH="$DEPOT" exec "$VTAU/bin/python" -m mcp_banque.serveur --domaine banque \
      --port "$PORT_MQ" --delai-outil 0.3 --variante "$VARIANTE_Q" ) >> "$G/mcp-qualite.log" 2>&1 < /dev/null &
  mq_pid=$!
  for _ in $(seq 90); do curl -s -m 5 -o /dev/null "$URL_MQ" && break; kill -0 "$mq_pid" 2>/dev/null || break; sleep 1; done
  local s_ c_; s_=$(py -m charge.sonde_mcp "$URL_MQ" --attendu "$VARIANTE_Q" 2>/dev/null); c_=$?
  printf '%s\n' "$s_" > "$G/mcp-variante.json"; copier "$G/mcp-variante.json"
  journal "dagger-lfm2 : serveur MCP dédié (variante « $VARIANTE_Q », port $PORT_MQ) : sonde $s_"
  [ "$c_" = 0 ] || { journal "dagger-lfm2 : le serveur MCP dédié n'est pas de la variante « $VARIANTE_Q » (code $c_)"; return 5; }
}

# mesurer <dossier> <envoi 0|1> <actions 0|1> : un calme sur le service en cours, les contrôles de l'agent posés EXPLICITEMENT
# (jamais hérités), textes complets ; gardé seulement s'il est complet et si l'en-tête prouve les contrôles voulus. Codes :
# 0 gardé ; 3 robots ; 4 temps ; 5 service ou MCP ; 6 incomplet (mis à part) ; 7 contrôles non prouvés (mis à part)
mesurer() {
  local D="$1" ce="$2" ca="$3"
  # (Sol, 23/11, P1) « fait » seulement avec la marque VALIDE, écrite après TOUTES les vérifications ; un calme interrompu
  # entre son rapport et ses vérifications est mis à part à la reprise, jamais repris tel quel
  [ -f "$D/VALIDE" ] && { journal "dagger-lfm2 : $(basename "$(dirname "$D")") déjà mesuré et validé"; return 0; }
  [ -d "$D" ] && { k_="$D.non-valide-$(date +%s)"; mv "$D" "$k_"; journal "dagger-lfm2 : $D sans marque VALIDE (reprise) : mis à part ($k_)"; }
  local deja est ID pc c plafond=0 r e_ k_
  deja=$(reg); est=$(python3 -c "print(round($N_Q * $COUT_CONV_USD, 4))")
  if [ "$ROBOT" = ia ] && ! python3 -c "import sys; sys.exit(0 if $deja + $est <= $ROBOTS_PLAFOND_USD else 1)"; then
    journal "dagger-lfm2 : $D REFUSÉ : robots $deja \$ au registre + $est \$ estimés > $ROBOTS_PLAFOND_USD \$"; return 3
  fi
  demarrer_mq || return 5
  ID=$(py -c "import json, sys; print(json.load(open(sys.argv[1]))['id'])" "$AT/service.json") || return 5
  # (Sol, passes 2 et 3) la garde de temps JUSTE avant le lancement (après le MCP et sa sonde) : la borne entière du calme
  # (GARDEE_CALME_MAX_MIN), 1 min pour la fin forcée (timeout -k 30) et les vérifications d'après, la fermeture de l'atelier
  # (FERMETURE_S) et 2 min de marge ; un calme parti n'est donc jamais coupé par la fin de séance
  tient_min $(( ${DAGGER_ELEVE_MAX_MIN:-20} + 1 + ${FERMETURE_S:-300} / 60 + 2 )) "dagger-lfm2 : calme $(basename "$(dirname "$D")")" || return 4
  rm -rf "$D"; mkdir -p "$D"
  journal "dagger-lfm2 : $(basename "$(dirname "$D")") : $N_Q passages de développement épinglés (banc/passages-dagger-lfm2-24-11.json), $K_Q à la fois, robot $ROBOT, AGENT_CONTROLE_ENVOI=$ce AGENT_CONTROLE_ACTIONS=$ca (robots : déjà $deja \$, estimé $est \$)"
  local ARGS_ROBOT=(--robot "$ROBOT"); [ "$ROBOT" = scripte ] && ARGS_ROBOT+=(--robots-ia "$ROBOTS_IA")
  ( cd "$DEPOT" && AGENT_CONTROLE_ENVOI="$ce" AGENT_CONTROLE_ACTIONS="$ca" BANQUE_VARIANTE="$VARIANTE_Q" BANQUE_MCP_URL="$URL_MQ" PYTHONPATH="$DEPOT" \
      exec timeout -k 30 $(( ${DAGGER_ELEVE_MAX_MIN:-20} * 60 )) "$VTAU/bin/python" -m charge.calme --banc e1 --url "http://127.0.0.1:$PORT_VLLM" --modele "$ID" --n "$N_Q" --concurrence "$K_Q" \
      --partie dev --passages "$G/passages-eleve.json" "${ARGS_ROBOT[@]}" ${ROBOT_IA_JSON:+--robot-ia "$ROBOT_IA_JSON"} --max-tokens "$MAXT" --carte "$CARTE" \
      --traces non --textes "$D/textes.jsonl" --part-textes 1 --sortie "$D" ) > "$D.log" 2>&1 < /dev/null &
  pc=$!
  while kill -0 "$pc" 2>/dev/null; do
    actif; sleep "${GUET_S:-10}"
    c=$(reg)
    if python3 -c "import sys; sys.exit(0 if $c >= $ROBOTS_PLAFOND_USD - 0.01 else 1)"; then
      journal "dagger-lfm2 : PLAFOND DES ROBOTS atteint ($c \$) : calme arrêté"; tuer_arbre "$pc"; plafond=1; break
    fi
  done
  wait "$pc"; r=$?
  py -m charge.budget_robots assainir "$ROBOTS_BUDGET_FICHIER" > /dev/null
  cp "$AT/service.json" "$D/service.json" 2>/dev/null
  # (Sol, passe 2) le calme doit avoir FINI normalement (code 0) : un timeout ou une erreur n'est jamais validé, même si ses
  # fichiers paraissent complets
  if [ "$plafond" = 1 ] || [ "$r" != 0 ] || [ ! -f "$D/rapport-calme.json" ]; then
    journal "dagger-lfm2 : $D INCOMPLET (code $r, robots $(reg) \$) : mis à part"; k_="$D.incomplet-$(date +%s)"; mv "$D" "$k_"; copier "$k_/journal.jsonl" "$D.log"; return 6
  fi
  # les contrôles voulus, prouvés par l'en-tête du journal ; sinon le calme ne dit rien de ce qu'on mesure
  e_=$(py -m charge.lfm2_gardee controles "$D" --envoi "$ce" --actions "$ca" 2>&1)
  if [ $? != 0 ]; then
    journal "dagger-lfm2 : $D : CONTRÔLES NON PROUVÉS ($e_) : mis à part"; k_="$D.controles-non-prouves-$(date +%s)"; mv "$D" "$k_"; copier "$k_/journal.jsonl" "$k_/textes.jsonl" "$D.log"; return 7
  fi
  # complet : les N_Q premiers passages épinglés, une fois chacun, au journal et aux textes, partie dev, graine 2026
  e_=$(py - "$D" "$N_Q" <<'PYVERIF'
import collections, json, sys
from charge.dagger_lfm2 import passages
p=passages()[:int(sys.argv[2])]
def lire(n):
 with open(sys.argv[1]+'/'+n) as f: return [json.loads(l) for l in f if l.strip()]
j=[x for x in lire('journal.jsonl') if x.get('type')=='conversation']; t=lire('textes.jsonl')
att=collections.Counter(f'{t}#{g}' for s,t,g in p)
assert collections.Counter(x.get('conv') for x in j) == att, 'journal incomplet'
assert collections.Counter(x.get('conv') for x in t) == att, 'textes incomplets'
PYVERIF
)
  if [ $? != 0 ]; then
    journal "dagger-lfm2 : $D INCOMPLET ($e_) : mis à part"; k_="$D.incomplet-$(date +%s)"; mv "$D" "$k_"; copier "$k_/journal.jsonl" "$k_/textes.jsonl" "$D.log"; return 6
  fi
  py -m charge.lfm2_gardee bilan "$D" > "$D/bilan-controles.json" 2>/dev/null
  journal "dagger-lfm2 : $(basename "$(dirname "$D")") : $(py -m charge.marches_outils calme "$D" 2>/dev/null | cut -c1-240) ; contrôles prouvés ($ce, $ca) : $(cut -c1-300 < "$D/bilan-controles.json") ; robots $(reg) \$"
  printf '%s\n' "validé $(date -u +%Y-%m-%dT%H:%M:%SZ) : contrôles ($ce, $ca) prouvés, sans erreur interne ; calme complet" > "$D/VALIDE.tmp" \
    && mv "$D/VALIDE.tmp" "$D/VALIDE" && [ -s "$D/VALIDE" ] || { journal "dagger-lfm2 : $D : marque VALIDE non écrite (disque ?)"; return 5; }
  copier "$D/textes.jsonl" "$D/rapport-calme.json" "$D/journal.jsonl" "$D/service.json" "$D/bilan-controles.json" "$D/VALIDE" "$D.log"
  return 0
}
bilan() {
  { echo "== collecte DAgger (pod/atelier/dagger-lfm2.sh) : la porte qui fait foi se rejoue sur le Mac, jamais de verdict ici"
    for b_ in eleve professeur; do d_="$G/$b_"
      if [ -f "$d_/VALIDE" ]; then
        if [ "$b_" = eleve ]; then echo "$b_ : $(py -m charge.marches_outils calme "$d_" 2>/dev/null | cut -c1-200)"
        else echo "$b_ : $(tr -d '\n' < "$d_/rapport-reprise.json" 2>/dev/null | cut -c1-400)"; fi
      else echo "$b_ : non mesuré"; fi
    done
    echo "== reprises"; cat "$G/reprises.log" 2>/dev/null || :; echo "== porte"; cat "$G/porte.log" 2>/dev/null || :; echo "== robots"; cat "$G/budget-robots.json" 2>/dev/null || :; echo "== fusion"; cat "$G/fusion-verifiee.json" 2>/dev/null || echo "non faite"
    echo "== arrêt"; cat "$ETAPES/dagger.arret" 2>/dev/null || echo "aucun"
  } > "$G/bilan.txt"
  copier "$G/bilan.txt" "$G/fusion.json" "$G/fusion.log" "$G/fusion-verifiee.json" "$G/adaptateur-verifie.json" "$G/budget-robots.json" "$G/mcp-qualite.log" "$G/service.log"
  while IFS= read -r l_; do journal "dagger-lfm2 : BILAN : $l_"; done < "$G/bilan.txt"
}
liberer_si_plein() {   # (Sol, passe 2) disque presque plein : les poids reproductibles du 31B effacés avant toute écriture
  local l_; l_=$(df -Pk "$W" 2>/dev/null | awk 'NR == 2 {printf "%d", $4 / 1048576}'); [ -n "${DAGGER_LIBRE_GIO_FORCE_KO:-}" ] && l_=$DAGGER_LIBRE_GIO_FORCE_KO
  [ "${l_:-0}" -ge 2 ] && return 0
  rm -rf "$HF_HOME/hub/models--google--gemma-4-31B-it" "$HF_HOME/hub/models--google--gemma-4-31B-it-assistant" 2>/dev/null
  journal "dagger-lfm2 : DISQUE presque plein (${l_:-?} Gio libres) : poids du 31B effacés avant la fermeture (reproductibles)"
}
ko() { [ -n "${hf_pid:-}" ] && kill -0 "$hf_pid" 2>/dev/null && tuer_arbre "$hf_pid"; hf_pid=""; liberer_si_plein; copier "$G/memoire.jsonl" "$G/hf-31b.log" "$G/service-31b.log" "$G/vllm-31b.log" "$G/eleve.log" "$G/professeur.log" "$G/reprises.json" "$G/eleve/journal.jsonl" "$G/eleve/textes.jsonl" "$G/professeur/journal.jsonl" "$G/professeur/textes.jsonl"; bash "$ATELIER_ICI/servir.sh" arreter >> "$G/arret-service.log" 2>&1 || :; echo "$1" > "$ETAPES/dagger.arret"; journal "dagger-lfm2 : ARRÊT : $1"; arreter_mq; bilan; fermer; exit 0; }

# ------------------------------------------------------------------------------- 0. préalables
fin_c=$(( $(date +%s) + ${GARDEE_ATTENTE_CANDIDAT_MIN:-30} * 60 ))
while ! fait "candidat-$BASE_C" && [ ! -f "$ETAPES/candidat-$BASE_C.incompatible" ] && [ ! -f "$ETAPES/candidats.fini" ] && [ "$(date +%s)" -lt "$fin_c" ] \
      && { p_=$(cat "$ETAPES/candidats.pid" 2>/dev/null); [ -z "$p_" ] || kill -0 "$p_" 2>/dev/null; }; do
  actif; sleep "${GARDEE_PERIODE_S:-30}"
done
fait "candidat-$BASE_C" || ko "LFM2 brut indisponible ($(cat "$ETAPES/candidat-$BASE_C.incompatible" 2>/dev/null || echo "non installé"))"
journal "dagger-lfm2 : 0. LFM2 brut prêt"
va_=$(py -m charge.lfm2_gardee adaptateur "$AD" 2>&1) || ko "adaptateur de l'époque 5 non conforme ($AD : $(printf '%s' "$va_" | cut -c1-300))"
printf '%s\n' "$va_" > "$G/adaptateur-verifie.json"
journal "dagger-lfm2 : 0. adaptateur de l'époque 5 vérifié ($(printf '%s' "$va_" | cut -c1-120))"
# (Sol, 23/11, P1) les deux contrôles répondent juste ICI, avec le code et l'environnement de la machine (sans le cache du
# Mac) : une écriture interdite bloquée, la même permise passée, rien de grave sur une question banale ; sinon arrêt
at_=$(cd "$DEPOT" && py -m charge.lfm2_gardee autotest 2>&1 | tail -1) || ko "contrôles de l'agent en défaut sur la machine ($(printf '%s' "$at_" | cut -c1-300))"
printf '%s\n' "$at_" > "$G/autotest-controles.json"; copier "$G/autotest-controles.json"
journal "dagger-lfm2 : 0. contrôles de l'agent vérifiés sur la machine ($at_)"

reg_sha=$(py -c 'from charge.dagger_lfm2 import REGLEMENT_SHA256; print(REGLEMENT_SHA256)')
[ "$(sha "$W/dagger/reglement.txt")" = "$reg_sha" ] || ko "règlement absent ou empreinte incorrecte"
# charge.calme --passages lit une LISTE [[s, t, g], …] : les N_Q premiers passages du fichier épinglé, écrits ici
py - "$G/passages-eleve.json" "$N_Q" <<'PYPASS' || ko "passages non conformes"
import json, sys
from charge.dagger_lfm2 import passages
p = passages()
assert len(p) == 176 and 1 <= int(sys.argv[2]) <= 176
json.dump(p[:int(sys.argv[2])], open(sys.argv[1], "w"))
PYPASS
copier "$G/passages-eleve.json"

# ------------------------------------------------------------------------------- 1. la fusion
if ! fait dagger-fusion; then
  journal "dagger-lfm2 : 1. fusion de l'adaptateur de l'époque 5 dans $FUS (la carte libre)"
  bash "$ATELIER_ICI/servir.sh" arreter > "$G/arret-service.log" 2>&1 || ko "la carte n'est pas libérée (servir.sh arreter)"
  m_=$(memoire_carte_mio); case "$m_" in ''|*[!0-9]*) m_=99999 ;; esac
  [ "$m_" -lt 2048 ] || ko "la carte n'est pas libre ($m_ Mio utilisés)"
  l_=$(df -Pk "$W" 2>/dev/null | awk 'NR == 2 {printf "%d", $4 / 1048576}'); [ -n "${X30_LIBRE_GO_FORCE:-}" ] && l_=$X30_LIBRE_GO_FORCE
  [ "${l_:-0}" -ge 20 ] || ko "disque : ${l_:-?} Gio libres pour la fusion, 20 exigés"
  rm -rf "$FUS"; actif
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
  marquer "candidat-$SFT_C"; marquer dagger-fusion
  journal "dagger-lfm2 : LFM2 ÉLÈVE PRÊT ($FUS : $(cut -c1-200 < "$G/fusion-verifiee.json"))"
fi

# 2. Service de l'élève et calme
if [ ! -f "$G/eleve/VALIDE" ]; then
  journal "dagger-lfm2 : 2. service de l'élève"
  bash "$ATELIER_ICI/servir.sh" demarrer "$CF" > "$G/service.log" 2>&1 || ko "service élève refusé"
  journal "dagger-lfm2 : 3. calme de l'élève"
  rc_=1
  for essai_ in 1 2; do
    mesurer "$G/eleve" 0 0; rc_=$?
    [ "$rc_" = 0 ] && break
    [ "$rc_" = 6 ] && [ "$essai_" = 1 ] && continue
    break
  done
  [ "$rc_" = 0 ] || ko "calme élève non validé (code $rc_)"
fi
# 4. Reprises
if ! fait dagger-reprises; then
  py -m charge.dagger_lfm2 reprises --textes "$G/eleve/textes.jsonl" --sortie "$G/reprises.json" --n "$N_Q" > "$G/reprises.log" 2>&1 || ko "reprises impossibles ($(tail -1 "$G/reprises.log" | cut -c1-200))"
  marquer dagger-reprises
fi
copier "$G/reprises.json" "$G/reprises.log"
journal "dagger-lfm2 : 5. arrêt de l'élève et service du professeur"
bash "$ATELIER_ICI/servir.sh" arreter >> "$G/arret-service.log" 2>&1 || ko "arrêt élève échoué"
m_=$(memoire_carte_mio); case "$m_" in ''|*[!0-9]*) m_=99999 ;; esac
[ "$m_" -lt 2048 ] || ko "carte occupée : $m_ Mio"
if [ "$APRES" = 1 ] && ! fait poids-31b; then
  # (27/11) l'élève est collecté et LFM2 arrêté : ses poids (brut et fusion, reproductibles) sont effacés, puis le 31B se
  # télécharge s'il reste sa place et la réserve, et si l'atelier tient encore le téléchargement entier, le service et les reprises
  tient_min $(( ${DAGGER_TELECHARGEMENT_MAX_MIN:-45} + ${DAGGER_SERVICE_31B_MAX_MIN:-20} + ${DAGGER_PROF_MAX_MIN:-30} + 1 + ${FERMETURE_S:-300} / 60 + 2 )) "dagger-lfm2 : téléchargement du 31B après l'élève" || ko "temps insuffisant pour télécharger et servir le 31B (élève et reprises.json gardés)"
  case "$SNAP" in "$W"/*/snapshots/*) ;; *) ko "chemin de LFM2 brut inattendu ($SNAP) : rien n'est effacé" ;; esac
  case "$FUS" in "$W"/*) ;; *) ko "chemin de la fusion inattendu ($FUS) : rien n'est effacé" ;; esac
  rm -f "$ETAPES/dagger-fusion.fait" "$ETAPES/candidat-$SFT_C.fait" "$ETAPES/candidat-$BASE_C.fait"
  rm -rf "$FUS" "${SNAP%/snapshots/*}"
  [ ! -e "$FUS" ] && [ ! -e "${SNAP%/snapshots/*}" ] || ko "effacement de LFM2 incomplet ($FUS, ${SNAP%/snapshots/*})"
  d_besoin=$(( ${DAGGER_31B_GIO:-60} + ${DAGGER_RESERVE_DISQUE_GIO:-15} ))
  d_libre=$(df -Pk "$W" 2>/dev/null | awk 'NR == 2 {printf "%d", $4 / 1048576}'); [ "$A_SEC" = 1 ] && d_libre=999; [ -n "${DAGGER_LIBRE_GIO_FORCE:-}" ] && d_libre=$DAGGER_LIBRE_GIO_FORCE
  journal "dagger-lfm2 : LFM2 effacé (brut et fusion) ; disque : ${d_libre:-?} Gio libres dans $W, ${d_besoin} exigés pour le 31B et la réserve"
  if [ "${d_libre:-0}" -lt "$d_besoin" ]; then
    echo "disque : ${d_libre:-?} Gio libres, $d_besoin exigés" > "$ETAPES/poids-31b.echec"
    journal "dagger-lfm2 : DISQUE : téléchargement du 31B REFUSÉ (${d_libre:-?} Gio libres, $d_besoin exigés) ; l'élève seul est collecté"
  else
    rm -f "$ETAPES/poids-31b.echec"; journal "dagger-lfm2 : téléchargement du 31B (après l'élève)"; lancer_31b
  fi
fi
fin_h=$(( $(date +%s) + ${DAGGER_TELECHARGEMENT_MAX_MIN:-45} * 60 ))
while ! fait poids-31b && [ ! -f "$ETAPES/poids-31b.echec" ] && [ "$(date +%s)" -lt "$fin_h" ]; do actif; sleep 5; done
fait poids-31b || ko "téléchargement 31B en échec ou expiré"
# (Sol, passe 2) la réserve revérifiée après le téléchargement et la fusion, avant d'écrire les caches du 31B
d_libre=$(df -Pk "$W" 2>/dev/null | awk 'NR == 2 {printf "%d", $4 / 1048576}'); [ "$A_SEC" = 1 ] && d_libre=999; [ -n "${DAGGER_LIBRE_GIO_FORCE_31B:-}" ] && d_libre=$DAGGER_LIBRE_GIO_FORCE_31B
journal "dagger-lfm2 : disque avant le service du 31B : ${d_libre:-?} Gio libres, ${DAGGER_RESERVE_DISQUE_GIO:-15} exigés"
[ "${d_libre:-0}" -ge "${DAGGER_RESERVE_DISQUE_GIO:-15}" ] || ko "disque : ${d_libre:-?} Gio libres avant le service du 31B, ${DAGGER_RESERVE_DISQUE_GIO:-15} exigés (élève et reprises.json gardés)"
if [ ! -f "$G/professeur/VALIDE" ]; then
  tient_min $(( ${DAGGER_SERVICE_31B_MAX_MIN:-20} + ${DAGGER_PROF_MAX_MIN:-30} + 1 + ${FERMETURE_S:-300} / 60 + 2 )) "dagger-lfm2 : service du 31B et reprises" || ko "temps insuffisant pour le 31B et les reprises (élève et reprises.json gardés)"
  demarrer_mq || ko "MCP indisponible"
  SPEC='{"method":"mtp","model":"google/gemma-4-31B-it-assistant","revision":"627c5ec1458b9086b841a91e0512fd31fd2fbbf1","num_speculative_tokens":3,"disable_eagle_block_drop":true}'
  ( exec 9>&-; export VLLM_LOG="$G/vllm-31b.log"; detache nohup bash "$ICI/servir-gemma-outils-figes.sh" --port "$PORT_VLLM" --enable-prompt-tokens-details --max-num-batched-tokens 4096 --max-num-seqs 64 --limit-mm-per-prompt '{"image":0,"audio":0,"video":0}' --speculative-config "$SPEC" ) > "$G/service-31b.log" 2>&1 < /dev/null &
  prof_pid=$!; echo "$prof_pid" > "$W/vllm.pid"
  fin_s=$(( $(date +%s) + ${DAGGER_SERVICE_31B_MAX_MIN:-20} * 60 ))
  while ! curl -sf -m 5 -o /dev/null "http://127.0.0.1:$PORT_VLLM/health" && kill -0 "$prof_pid" 2>/dev/null && [ "$(date +%s)" -lt "$fin_s" ]; do actif; sleep 5; done
  ID=$(curl -sf -m 5 "http://127.0.0.1:$PORT_VLLM/v1/models" | py -c 'import json,sys; print(json.load(sys.stdin)["data"][0]["id"])') || ko "service 31B indisponible"
  journal "dagger-lfm2 : 31B servi sous le nom $ID (outils figés, FP8, MTP 3)"
  D="$G/professeur"; [ ! -d "$D" ] || mv "$D" "$D.non-valide-$(date +%s)"; mkdir -p "$D"
  deja=$(reg); est=$(py -c 'import json,sys; print(len(json.load(open(sys.argv[1])))*float(sys.argv[2]))' "$G/reprises.json" "$COUT_CONV_USD")
  if [ "$ROBOT" = ia ]; then py -c 'import sys; sys.exit(float(sys.argv[1])+float(sys.argv[2])>float(sys.argv[3]))' "$deja" "$est" "$ROBOTS_PLAFOND_USD" || ko "plafond robots"; fi
  tient_min $(( ${DAGGER_PROF_MAX_MIN:-30} + 1 + ${FERMETURE_S:-300} / 60 + 2 )) "dagger-lfm2 : professeur" || ko "temps insuffisant"
  ARGS_ROBOT=(--robot "$ROBOT"); [ "$ROBOT" = scripte ] && ARGS_ROBOT+=(--robots-ia "$ROBOTS_IA")
  ( cd "$DEPOT" && AGENT_CONTROLE_ENVOI=0 AGENT_CONTROLE_ACTIONS=0 AGENT_EMPREINTE_REPONSES=1 BANQUE_VARIANTE=maxi BANQUE_MCP_URL="$URL_MQ" PYTHONPATH="$DEPOT" exec timeout -k 30 $(( ${DAGGER_PROF_MAX_MIN:-30} * 60 )) "$VTAU/bin/python" -m charge.reprise --banc e1 --url "http://127.0.0.1:$PORT_VLLM" --modele "$ID" --reprises "$G/reprises.json" --concurrence "${DAGGER_CONCURRENCE_PROF:-32}" "${ARGS_ROBOT[@]}" --max-tokens "$MAXT" --carte "$CARTE" --traces non --textes "$D/textes.jsonl" --sortie "$D" ) > "$D.log" 2>&1 < /dev/null &
  pc=$!; plafond=0
  while kill -0 "$pc" 2>/dev/null; do actif; sleep "${GUET_S:-10}"; c=$(reg); if py -c 'import sys; sys.exit(float(sys.argv[1]) < float(sys.argv[2])-0.01)' "$c" "$ROBOTS_PLAFOND_USD"; then tuer_arbre "$pc"; plafond=1; break; fi; done
  wait "$pc"; r=$?; py -m charge.budget_robots assainir "$ROBOTS_BUDGET_FICHIER" > /dev/null
  [ "$r" = 0 ] && [ "$plafond" = 0 ] && [ -f "$D/rapport-reprise.json" ] || ko "reprises professeur incomplètes (code $r)"
  py -m charge.lfm2_gardee controles "$D" --envoi 0 --actions 0 > "$D/controles.json" 2>&1 || ko "contrôles professeur non prouvés"
  py - "$G/reprises.json" "$D/textes.jsonl" <<'PYPROF' || ko "reprises professeur incomplètes"
import collections,json,sys,os
r=json.load(open(sys.argv[1])); t=[json.loads(x) for x in open(sys.argv[2]) if x.strip()]
j=[json.loads(x) for x in open(os.path.join(os.path.dirname(sys.argv[2]),'journal.jsonl')) if x.strip()]
att=collections.Counter(x['id'] for x in r)
assert att==collections.Counter(x['reprise'] for x in t)
assert att==collections.Counter(x['reprise'] for x in j if x.get('type')=='conversation')
PYPROF
  echo "validé $(date -u +%Y-%m-%dT%H:%M:%SZ)" > "$D/VALIDE.tmp" && mv "$D/VALIDE.tmp" "$D/VALIDE" || ko "marque VALIDE impossible"
fi
bash "$ATELIER_ICI/servir.sh" arreter >> "$G/arret-service.log" 2>&1 || ko "arrêt professeur échoué"
m_=$(memoire_carte_mio); case "$m_" in ''|*[!0-9]*) m_=99999 ;; esac
[ "$m_" -lt 2048 ] || ko "carte occupée après professeur : $m_ Mio"
journal "dagger-lfm2 : 6. porte descriptive sur la machine"
py -m charge.dagger_lfm2 porte --textes "$G/professeur/textes.jsonl" --reprises "$G/reprises.json" --reglement "$W/dagger/reglement.txt" \
  --journal "$G/professeur/journal.jsonl" --eleve "$G/eleve/textes.jsonl" --n "$N_Q" --json "$G/porte-machine.json" > "$G/porte.log" 2>&1; journal "dagger-lfm2 : porte : code $? (descriptive)"
arreter_mq
bilan
copier "$G/memoire.jsonl" "$G/passages-eleve.json" "$G/eleve/textes.jsonl" "$G/eleve/journal.jsonl" "$G/eleve/rapport-calme.json" "$G/eleve/VALIDE" "$G/professeur/textes.jsonl" "$G/professeur/journal.jsonl" "$G/professeur/rapport-reprise.json" "$G/professeur/controles.json" "$G/professeur/VALIDE" "$G/professeur.log" "$G/porte-machine.json" "$G/porte.log" "$G/hf-31b.log" "$G/service-31b.log" "$G/vllm-31b.log" "$G/arret-service.log"
fermer
exit 0
