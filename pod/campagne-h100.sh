#!/usr/bin/env bash
# La campagne officielle sur H100 (protocole v7, § 16.5), côté machine louée : une des deux machines (le Mac les lance,
# pod/campagne-h100-mac.sh ; à sec : pod/campagne-h100-a-sec.sh). Tâches de **test**, **graine officielle** (posée par le
# Mac dans $W/graines, son empreinte commitée avant), robots répartis (liste figée) partout, calme compris.
# Deux machines **décalées** (§ 6, Fable B2) : ORDRE=reference,finale sur A, ORDRE=finale,reference sur B ; la capacité
# des robots se mesure une fois, sur A, contre 1,3 × (d5 de la référence + d5 de la finale) (CAPACITE_MESURER=0 sur B).
# Pour chaque configuration : manifeste et santé ; qualité au calme sur les 90 tâches de test × 4 passages (360) ; la
# grille du § 16.4 bis avec la règle d'arrêt (paliers officiels : chauffe fixe de 10 min, fenêtre de 15 min, vidage).
# - Référence : servir-gemma.sh, 4 096 × 32, ni gabarit figé ni hôte ; grille 22, 25, 28, 30, 33/min.
# - Finale (protocole v8, 16/11 ; la pile mesurée des séances ultime et limite512, mesures/limite512-h100-16-11.md) :
#   gabarit, hôte 400 Gio, connecteur simple avec le correctif de priorité (kernel/offload_hote/patcher.py,
#   AGENT_OFFLOAD_PRIO=normale), poids FP8 et cache BF16, place 0,97, rétention du préfixe 32 (f1), morceaux de
#   préremplissage de 512 (--max-num-batched-tokens 512 --enable-chunked-prefill --long-prefill-token-threshold 256),
#   64 séquences, « video » 0 (cache AOT vidé), MTP à 3 tokens avec disable_eagle_block_drop, sans agent allégé ;
#   grille DEBITS_FINALE de 7 débits (§ 6 : départ au centre ; sans elle, rien ne démarre).
# Puis la qualité de la finale contre la référence, appariée (qualite-finale.json), resume.json, resume.txt, FIN.
set -uo pipefail

ICI="$(cd "$(dirname "$0")" && pwd)"
DEPOT="$(cd "$ICI/.." && pwd)"
W="${W:-/workspace}"
SEANCE="${SEANCE:-$W/seance}"
ETAPES="$SEANCE/etapes"
VTAU="${VTAU:-$W/venv-tau}"
MODELES=gemma
NOM_SEANCE="${NOM_SEANCE:-campagne}"
DUREE_MAX_MIN="${DUREE_MAX_MIN:-540}"   # § 16.5 (v8) : ~6 à 7 h 30 par machine (2 × 360 au calme, 2 à 4 paliers de 37 min par configuration, le pire à 6) ; minuterie à 9 h
A_SEC="${A_SEC:-0}"
MODELE_TEST="${MODELE_TEST:-}"
MANIFESTE_BLOQUANT="${MANIFESTE_BLOQUANT:-1}"
ATTENTE_COPIE_MIN="${ATTENTE_COPIE_MIN:-20}"
PORT_VLLM="${PORT_VLLM:-8000}"
PORT_MCP="${PORT_MCP:-8765}"
CARTE="${CARTE:-nvidia-smi}"
MBT="${MBT:-4096}"; MNS="${MNS:-64}"; PREFIXE_BLOQUANT="${PREFIXE_BLOQUANT:-1}"
# L'hôte (E3 v9, banc/kernel-plan.md §2.8) : 400 Gio si la mémoire du conteneur dépasse 500 Gio, pour que la base
# soit comparable à la marche 4 du 09/11 ; sinon 200. Choisi au premier lancement, puis gardé dans reglages.env.
memoire_conteneur() {   # octets ; MEMOIRE_OCTETS la remplace (répétitions à sec)
  local m="${MEMOIRE_OCTETS:-}" f
  if [ -z "$m" ]; then
    for f in /sys/fs/cgroup/memory.max /sys/fs/cgroup/memory/memory.limit_in_bytes; do [ -r "$f" ] && { m=$(cat "$f"); break; }; done
    if [ -z "$m" ] || [ "$m" = max ] || [ "$m" -gt $((1 << 50)) ] 2>/dev/null; then m=$(awk '/MemTotal/ {print $2 * 1024}' /proc/meminfo 2>/dev/null); fi
  fi
  echo "${m:-0}"
}
# Fable B3 : la configuration figée ne dépend pas de la machine louée. Hôte à 400 Gio, connecteur simple toujours (celui
# qui a été mesuré), et une machine dont le conteneur a moins de 500 Gio de mémoire arrête la séance (louer_vast.py
# --seance campagne filtre les offres de même).
HOTE_GIO="${HOTE_GIO:-400}"; HOTE_CONNECTEUR=simple
HOTE_GIO_RAISON="hôte figé à $HOTE_GIO Gio, connecteur simple (protocole v7, § 16.2)"
SHM_MIN_GIO="${SHM_MIN_GIO:-$((HOTE_GIO + 20))}"
MEMOIRE_MIN_GIO="${MEMOIRE_MIN_GIO:-500}"
PREFIXE_ATTENDU="${PREFIXE_ATTENDU:-5568}"
# Les grilles du § 16.4 bis, d1 à d5, jouées avec la règle d'arrêt (pod/marches-commun.sh, paliers_grille) : celle de la
# finale est centrée sur sa limite mesurée au repérage d'avant gel (11 021, 183,7/min ; 10 798 avec la règle du § 6,
# encadrée aussi), commitée avec le gel. Une grille mal écrite arrête la séance avant tout service.
DEBITS_REFERENCE="${DEBITS_REFERENCE:-grille:22,25,28,30,33}"
DEBITS_FINALE="${DEBITS_FINALE:-grille:174,185,195,205,215,226,236}"   # v8 : 0,85 L à 1,15 L par pas de 5 %, L = 205/min
# la finale du protocole v8 (§ 16.2) : morceaux de 512, seuil long de 256, place 0,97, rétention 32
MBT_FINALE="${MBT_FINALE:-512}"; SEUIL_LONG_FINALE="${SEUIL_LONG_FINALE:-256}"; PLACE_FINALE="${PLACE_FINALE:-0.97}"
RETENTION_FINALE="${RETENTION_FINALE:-32}"; MNS_FINALE="${MNS_FINALE:-64}"
VARIANTE_FINALE="${VARIANTE_FINALE-}"     # D2 non (repérage d'avant gel du 10/11) : la finale sans l'agent allégé
ORDRE="${ORDRE:-reference,finale}"        # A : reference,finale ; B : finale,reference (machines décalées, § 6)
CAPACITE_MESURER="${CAPACITE_MESURER:-1}" # 0 sur B : A la mesure pour la somme des deux machines ; CAPACITE_JUGEE dit son verdict
PARTIE="${PARTIE:-test}"
# la graine se lit là où le Mac l'a posée sur la machine ($W/graines), jamais d'après le GRAINES_DIR du Mac
GRAINES_DIR="${GRAINES_MACHINE:-$W/graines}"; export GRAINES_DIR
GRAINE="${GRAINE:-officielle:officielle}"
N_CALME="${N_CALME:-360}"; CONCURRENCE="${CONCURRENCE:-16}"   # § 16.5 : les 90 tâches de test × 4 passages
_robots_figes='{"fournisseur": "openai,azure,amazon-bedrock"}'   # la liste figée (kernel-plan §2.13 (4) B)
ROBOT_IA_JSON="${ROBOT_IA_JSON:-$_robots_figes}"
ARRET_P95_S="${ARRET_P95_S:-30}"
# Fable I10 : en campagne, chauffe fixe de 10 minutes, sans sortie anticipée par la règle de stabilité
CHAUFFE_MIN_S="${CHAUFFE_MIN_S:-600}"; CHAUFFE_MAX_S="${CHAUFFE_MAX_S:-600}"; STABILITE_S="${STABILITE_S:-120}"
FENETRE_S="${FENETRE_S:-900}"; VIDAGE_MAX_S="${VIDAGE_MAX_S:-1800}"; FACTEUR_REFLEXION="${FACTEUR_REFLEXION:-1}"
ROBOT="${ROBOT:-ia}"; ROBOTS_IA="${ROBOTS_IA:-0}"
BENCH_S="${BENCH_S:-180}"
N_ENREGISTRE="${N_ENREGISTRE:-200}"; N_CALME_ASTERISQUE="${N_CALME_ASTERISQUE:-90}"; CONCURRENCE_CALME="${CONCURRENCE_CALME:-16}"
N_ACCORD="${N_ACCORD:-400}"
# protocole v7 § 4 et § 6 : la capacité des robots répartis doit tenir 1,3 × (d5 de la référence + d5 de la finale),
# les deux machines jouant en même temps (33 + 220/min : 24 appels/s)
CAPACITE_PALIERS="${CAPACITE_PALIERS:-10:30,20:45,30:45}"
CAPACITE_URL="${CAPACITE_URL:-}"
FOURNISSEURS_REPARTIS="${FOURNISSEURS_REPARTIS:-openai,azure,amazon-bedrock}"
REJEU_OUTIL="${REJEU_OUTIL:-$DEPOT/outils/rejeu_force.py}"   # les configurations sont des noms de son CONFIGS
REJEU_MAX_S="${REJEU_MAX_S:-2400}"; REJEU_PYTHON="${REJEU_PYTHON:-$W/venv/bin/python}"
# l'outil de rejeu, dans son environnement exact : le venv de vLLM en tête du PATH (ninja pour les kernels JIT)
REJEU_CMD=(env "PATH=$W/venv/bin:$PATH" "$REJEU_PYTHON" "$REJEU_OUTIL")
ninja_pour_le_rejeu() {   # vérifié avant chaque rejeu, dans le même environnement ; journal et code 1 s'il manque
  local n; n=$(PATH="$W/venv/bin:$PATH" command -v ninja 2>/dev/null)
  if [ -n "$n" ] && PATH="$W/venv/bin:$PATH" ninja --version > /dev/null 2>&1; then journal "rejeu : ninja trouvé ($n)"; return 0; fi
  journal "rejeu : ninja INTROUVABLE dans l'environnement du rejeu (PATH avec $W/venv/bin) : rejeu sauté"; return 1
}
MTP_DEPOT="google/gemma-4-31B-it-assistant"; MTP_REVISION="627c5ec1458b9086b841a91e0512fd31fd2fbbf1"
ARGS_MOTEUR=(--limit-mm-per-prompt '{"image":0,"audio":0,"video":0}')
ARGS_MOTEUR_REPLI=(--attention-backend FLASH_ATTN)   # repli demandé par l'orchestrateur (E3 v11 le juge à abandonner)
# D1 oui (repérage d'avant gel du 10/11) : disable_eagle_block_drop garde le bloc final du cache du préfixe
DISABLE_EAGLE_BLOCK_DROP="${DISABLE_EAGLE_BLOCK_DROP:-1}"
_drop=""; [ "$DISABLE_EAGLE_BLOCK_DROP" = 1 ] && _drop=',"disable_eagle_block_drop":true'   # JSON sans barre oblique (répétition du 10/11)
ARGS_MTP=(--speculative-config "{\"method\":\"mtp\",\"model\":\"$MTP_DEPOT\",\"revision\":\"$MTP_REVISION\",\"num_speculative_tokens\":3$_drop}")
# texte de 2 % des conversations (tirées par graine) et de toutes celles qui ont une action grave, avec leur verdict
TEXTES="${TEXTES:-$SEANCE/conversations-texte.jsonl}"
# Réglages persistants : écrits dans la séance au premier lancement, relus à la reprise (pod/reglages-seance.sh)
REGLAGES_NOMS="DUREE_MAX_MIN MBT MBT_FINALE SEUIL_LONG_FINALE PLACE_FINALE RETENTION_FINALE MNS_FINALE HOTE_GIO SHM_MIN_GIO MEMOIRE_MIN_GIO PREFIXE_ATTENDU PREFIXE_BLOQUANT ARRET_P95_S CHAUFFE_MIN_S CHAUFFE_MAX_S STABILITE_S FENETRE_S VIDAGE_MAX_S FACTEUR_REFLEXION ROBOT ROBOTS_IA BENCH_S N_CALME CONCURRENCE CARTE DEBITS_REFERENCE DEBITS_FINALE VARIANTE_FINALE ORDRE CAPACITE_MESURER PARTIE GRAINE ROBOT_IA_JSON DISABLE_EAGLE_BLOCK_DROP CAPACITE_PALIERS"
# shellcheck source=reglages-seance.sh
source "$ICI/reglages-seance.sh"
REGLAGE=(--max-num-batched-tokens "$MBT" --max-num-seqs 32)
export FICHIER_ACTIVITE="${FICHIER_ACTIVITE:-$W/activite}"
mkdir -p "$ETAPES"
rm -f "$SEANCE/FIN" "$SEANCE/COPIE_OK"

# shellcheck source=marches-commun.sh
source "$ICI/marches-commun.sh"
journal "$HOTE_GIO_RAISON"
case "$DEBITS_FINALE" in grille:*,*,*,*,*) ;; *)   # avant tout service : rien ne se paie pour rien
  journal "ARRÊT : la grille de la finale n'est pas écrite (DEBITS_FINALE=$DEBITS_FINALE ; § 6 : grille:d1,…,dn, 5 à 9 débits)"
  terminer_seance "grille de la finale absente"; exit 1 ;; esac
if [ "$HOTE_MODE" != simple ] || [ "$HOTE_GIO" != 400 ]; then
  journal "ARRÊT : machine non conforme pour la campagne ($HOTE_RAISON ; hôte $HOTE_GIO Gio) : il faut au moins $MEMOIRE_MIN_GIO Gio de mémoire de conteneur"
  terminer_seance "machine non conforme"; exit 1
fi
[ "$HOTE_MODE" = saute ] && journal "ATTENTION : $HOTE_RAISON ; la base de cette séance suppose l'hôte : séance jouée sans lui, à recaler"

# ------------------------------------------------------------------------------------------- 0. tête MTP, robots
if ! fait poids-mtp; then
  journal "téléchargement de la tête MTP $MTP_DEPOT @ $MTP_REVISION"
  if "$W/venv/bin/hf" download "$MTP_DEPOT" --revision "$MTP_REVISION" > "$SEANCE/hf-mtp.log" 2>&1; then marquer poids-mtp
  else echouer poids-mtp "téléchargement (voir hf-mtp.log) : la marche MTP échouera au démarrage"; fi
fi
# La capacité des robots répartis (la liste figée), mesurée pendant le démarrage de la référence ; bloquante (§ 4)
CAPACITE_PID=""
if [ "$CAPACITE_MESURER" != 1 ]; then
  journal "capacité des robots : mesurée sur l'autre machine, pour la somme des deux (${CAPACITE_JUGEE:-verdict non transmis})"
elif [ "$ROBOT" = ia ] || [ -n "$CAPACITE_URL" ]; then
  if ! fait capacite-robots; then
    journal "capacité des robots répartis (en fond) : paliers $CAPACITE_PALIERS appels/s"
    ( py -m charge.capacite_robots --paliers "$CAPACITE_PALIERS" --plafond-usd 0.25 --fournisseur openai,azure,amazon-bedrock \
        ${CAPACITE_URL:+--url "$CAPACITE_URL"} --sortie "$SEANCE/capacite-repli.json" > "$SEANCE/capacite-robots.log" 2>&1
      py -c "import json; json.dump({'essais': [json.load(open('$SEANCE/capacite-repli.json'))]}, open('$SEANCE/capacite-robots.json', 'w'))" ) &
    CAPACITE_PID=$!
  fi
fi
action_capacite() {
  [ "$CAPACITE_MESURER" = 1 ] || return 0
  attendre_capacite
  local somme=$(( ${DEBITS_REFERENCE##*,} + ${DEBITS_FINALE##*,} )) v
  v=$(py -m charge.marches_outils capacite_suffit "$SEANCE/capacite-robots.json" "$somme") && { journal "capacité des robots (somme des deux machines, $somme/min) : $v"; return 0; }
  journal "ARRÊT : capacité des robots (somme des deux machines, $somme/min) $v (protocole v7 § 4)"
  servir_arreter; terminer_seance "capacité des robots insuffisante"; exit 1
}
# La graine officielle : posée par le Mac, son empreinte vérifiée ici aussi (charge.calendrier) et écrite au journal
if [ "${GRAINE%%:*}" = officielle ]; then
  e=$(py -c "from charge import calendrier as c; print(c.empreinte(c.lire_graine('${GRAINE#*:}')))" 2>&1) \
    || { journal "ARRÊT : graine officielle absente de $GRAINES_DIR ($e)"; terminer_seance "graine absente"; exit 1; }
  journal "graine officielle « ${GRAINE#*:} » lue dans $GRAINES_DIR, empreinte $e"
fi
attendre_capacite() {
  [ -n "$CAPACITE_PID" ] || return 0
  if wait "$CAPACITE_PID"; then marquer capacite-robots; else echouer capacite-robots "voir capacite-robots.log ; robots IA gardés"; fi
  CAPACITE_PID=""
  journal "capacité des robots : $(py -c "
import json; c=json.load(open('$SEANCE/capacite-robots.json'))
print(' ; '.join(e['fournisseur'] + ' ' + ', '.join(f\"{p['debit_demande_s']:g}/s {p['reussis']}/{p['envoyes']} p50 {p['latence_s']['p50']} s p99 {p['latence_s']['p99']} s\" for p in e['paliers']) + f\" ({e['cout_total_usd']} \$)\" for e in c['essais']))" 2>&1)"
}
# robots_pour <débits> : remplit PALIERS_EN_PLUS selon la capacité mesurée (le palier le plus haut de la marche décide,
# et le choix est écrit dans robots-choisis.json et le journal)
robots_pour() {
  local haut=${1##*,} choix
  PALIERS_EN_PLUS=()
  [ -f "$SEANCE/capacite-robots.json" ] || [ "$ROBOT" = ia ] || return 0
  choix=$(py -m charge.marches_outils robots "$SEANCE/capacite-robots.json" "$haut" "$REPARTIR_AU_DESSUS")
  # (à sec, robots scriptés : le choix est calculé et écrit, pas appliqué)
  [ "$ROBOT" = ia ] && case "$choix" in
    ia) ;;
    ia:*) PALIERS_EN_PLUS=(--robot-ia "{\"fournisseur\": \"${choix#ia:}\"}") ;;
    scripte) PALIERS_EN_PLUS=(--robot scripte --robot-latence-s 1.55) ;;
  esac
  journal "robots pour $1/min : $choix"
  py - "$SEANCE/robots-choisis.json" "$1" "$choix" <<'EOF'
import json, os, sys
p, d, c = sys.argv[1:]
r = json.load(open(p)) if os.path.exists(p) else {}
r[d] = c
json.dump(r, open(p, "w"), ensure_ascii=False, indent=1)
EOF
}

# ------------------------------------------------------------------------------------------- actions des marches
action_enregistrer() {   # 200 conversations de développement, au calme, avec leurs tokens (format d'E3)
  local d="$1" R="$SEANCE/rejeu"
  if [ -s "$R/conversations.jsonl" ] && [ ! -f "$R/enregistre-ici" ]; then   # envoyé par le Mac (E3 v11 : celui du 09/11)
    journal "base : enregistrement réutilisé : $(grep -c '"type": "appel"' "$R/conversations.jsonl") appels, $(du -h "$R/conversations.jsonl" | cut -f1) (rejeu/conversations.jsonl envoyé)"
    return 0
  fi
  mkdir -p "$R"; rm -f "$R/conversations.jsonl"; touch "$R/enregistre-ici"
  # en-tête du format d'E3 : la ligne de service exacte (script, arguments ajoutés), l'empreinte du gabarit servi
  py - "$R/conversations.jsonl" "$ICI/tool_chat_template_gemma4_outils_figes.jinja" "$(script_service gemma-figes)" \
     --enable-prompt-tokens-details "${REGLAGE[@]}" "${ARGS_HOTE[@]}" ${ARGS_EN_PLUS[@]+"${ARGS_EN_PLUS[@]}"} <<'EOF2'
import hashlib, json, sys, time
from charge import calendrier as cal
sortie, gabarit, *service = sys.argv[1:]
json.dump({"type": "entete", "modele": "google/gemma-4-31B-it", "revision": "842da3794eaa0b77d5f08bae87a17459d91ff475",
           "vllm": "0.32.0", "service": service, "gabarit_sha256": hashlib.sha256(open(gabarit, "rb").read()).hexdigest(),
           "partie": "dev", "graine": cal.GRAINE_DEV, "date": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime())},
          open(sortie, "w"), ensure_ascii=False)
open(sortie, "a").write("\n")
EOF2
  calme "$d/enregistrement" "$N_ENREGISTRE" "$CONCURRENCE_CALME" --tokens "$R/conversations.jsonl" || return 1
  journal "base : enregistrement : $(grep -c '"type": "appel"' "$R/conversations.jsonl") appels de $N_ENREGISTRE conversations, $(du -h "$R/conversations.jsonl" | cut -f1) ; $(py -m charge.marches_outils calme "$d/enregistrement")"
}
# Le cache de compilation AOT de vLLM 0.32.0 (VLLM_CACHE_ROOT, ~/.cache/vllm par défaut ; envs.py l. 34) :
# torch_compile_cache/torch_aot_compile/<empreinte> (compilation/decorators.py, l. 550-568). Le 09/11, la marche
# « moteur » y a rechargé le graphe compilé pour la base, qui attendait d'autres entrées. Vidé avant chaque marche
# après la base (environ 45 s de compilation en plus). À sec, jamais celui du Mac : un dossier de la répétition.
CACHE_VLLM="${VLLM_CACHE_ROOT:-$( [ "$A_SEC" = 1 ] && echo "$W/vllm-cache" || echo "$HOME/.cache/vllm")}"
vider_cache_compilation() {
  local c="$CACHE_VLLM/torch_compile_cache/torch_aot_compile"
  if [ -d "$c" ]; then journal "cache de compilation AOT vidé avant la marche $1 ($(du -sh "$c" 2>/dev/null | cut -f1), $c)"; rm -rf "$c"
  else journal "cache de compilation AOT absent avant la marche $1 ($c)"; fi
}
action_accord() {        # accord glouton sur les prompts enregistrés, au lot de 32
  local d="$1"
  [ -s "$SEANCE/rejeu/conversations.jsonl" ] || { journal "accord glouton : pas d'enregistrement"; return 1; }
  py -m charge.accord_glouton jouer --enregistrement "$SEANCE/rejeu/conversations.jsonl" --url "http://127.0.0.1:$PORT_VLLM" \
    --modele "$ID" --sortie "$d/accord.jsonl" --max-appels "$N_ACCORD" --concurrence 32 > "$d/accord.log" 2>&1 || return 1
  if [ -f "$REF_ACCORD/accord.jsonl" ] && [ "$d" != "$REF_ACCORD" ]; then
    py -m charge.accord_glouton comparer "$REF_ACCORD/accord.jsonl" "$d/accord.jsonl" --sortie "$d/accord.json" > /dev/null
    journal "$(basename "$d") : accord glouton contre $(basename "$REF_ACCORD") : $(cat "$d/accord.json" | tr -d '\n ')"
  else
    journal "$(basename "$d") : accord glouton : $(tail -1 "$d/accord.log")"
  fi
}
action_temoin() {        # E3 v11 : le même accord sur le même service, dans un autre ordre : le bruit glouton sans MTP
  local d="$1"
  py -m charge.accord_glouton jouer --enregistrement "$SEANCE/rejeu/conversations.jsonl" --url "http://127.0.0.1:$PORT_VLLM" \
    --modele "$ID" --sortie "$d/accord-temoin.jsonl" --max-appels "$N_ACCORD" --concurrence 32 --melanger 11 > "$d/accord-temoin.log" 2>&1 || return 1
  py -m charge.accord_glouton comparer "$d/accord.jsonl" "$d/accord-temoin.jsonl" --sortie "$d/accord-temoin.json" > /dev/null
  journal "$(basename "$d") : témoin (même service, autre ordre) : $(tr -d '\n ' < "$d/accord-temoin.json")"
}
action_calme90() {       # 90 conversations au calme : la référence (moteur) et l'astérisque de l'agent allégé
  local d="$1"
  calme "$d/calme" "$N_CALME_ASTERISQUE" "$CONCURRENCE_CALME" || return 1
  journal "$(basename "$d") : calme de $N_CALME_ASTERISQUE : $(py -m charge.marches_outils calme "$d/calme")"
  if [ "$d" != "$SEANCE/m1-moteur" ] && [ -f "$SEANCE/m1-moteur/calme/rapport-calme.json" ]; then
    py - "$SEANCE/m1-moteur/calme" "$d/calme" "$SEANCE/asterisque-allege.json" <<'EOF2'
import json, sys
from charge.marches_outils import calme, comparer_calmes
a = comparer_calmes(calme(sys.argv[1]), calme(sys.argv[2])) or {}
a = {{"reference": "moteur", "gabarit": "agent_allege", "gagnees_par_le_gabarit": "gagnees_par_l_agent_allege",
      "perdues_par_le_gabarit": "perdues_par_l_agent_allege"}.get(k, k): v for k, v in a.items()}
json.dump(a, open(sys.argv[3], "w"), ensure_ascii=False, indent=1)
print(json.dumps(a, ensure_ascii=False))
EOF2
    journal "astérisque de l'agent allégé (contre le moteur, mêmes tâches) : $(cat "$SEANCE/asterisque-allege.json" | tr -d '\n')"
  fi
}
# Le serveur MCP du banc avec (ou sans) la variante d'E1 : il calcule les réponses courtes et les faits ; relancé entre
# deux marches (aucune conversation ouverte). La variante tenue est notée dans $W/mcp.variante.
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
action_spec_avant() { curl -s "http://127.0.0.1:$PORT_VLLM/metrics" > "$1/metrics-avant.prom"; }
apres_mtp() {
  local d="$1"
  curl -s "http://127.0.0.1:$PORT_VLLM/metrics" > "$d/metrics-apres.prom"
  py -m charge.marches_outils spec "$d/metrics-avant.prom" "$d/metrics-apres.prom" > "$d/spec.json"
  journal "mtp : acceptation pendant les paliers : $(cat "$d/spec.json")"
}

# ------------------------------------------------------------------------------------------- 1. les deux configurations
# Les actions : la capacité (sur A, à la première configuration), la santé, la qualité au calme (N_CALME : 90 tâches de
# test × 4 passages), puis la grille et sa règle d'arrêt.
PALIERS_EN_PLUS=()
apres_finale() {
  local d="$1"
  curl -s "http://127.0.0.1:$PORT_VLLM/metrics" > "$d/metrics-apres.prom"
  py -m charge.marches_outils spec "$d/metrics-avant.prom" "$d/metrics-apres.prom" > "$d/spec.json"
  journal "finale : acceptation du MTP : $(cat "$d/spec.json")"
}
PREMIERE="${ORDRE%%,*}"
actions_capacite() { [ "$1" = "$PREMIERE" ] && [ "$CAPACITE_MESURER" = 1 ] && echo capacite; }
jouer_reference() {
  mcp_variante "" || { echouer m1 "serveur MCP"; return 1; }
  unset BANQUE_VARIANTE AGENT_OFFLOAD_PRIO   # la référence n'a pas d'hôte : le correctif ne la touche pas
  REGLAGE=(--max-num-batched-tokens "$MBT" --max-num-seqs 32)
  ARGS_EN_PLUS=()
  # shellcheck disable=SC2046
  marche 1 reference gemma 0 "$DEBITS_REFERENCE" $(actions_capacite reference) sante calme
}
# Le correctif de l'hôte (priorité normale des transferts), mesuré dans toutes les séances depuis le cumul du 12/11 :
# appliqué une fois au paquet vLLM de la machine ; sans effet tant que AGENT_OFFLOAD_PRIO n'est pas posé.
correctif_hote() {
  fait correctif-hote && return 0
  if [ "$A_SEC" = 1 ]; then journal "correctif de l'hôte : simulé (à sec)"; marquer correctif-hote; return 0; fi
  local paquet
  paquet=$("$W/venv/bin/python" -c 'import importlib.util; print(next(iter(importlib.util.find_spec("vllm").submodule_search_locations)))') || return 1
  "$W/venv/bin/python" "$DEPOT/kernel/offload_hote/patcher.py" appliquer --vllm "$paquet" > "$SEANCE/patch-hote.log" 2>&1 || return 1
  journal "correctif de l'hôte appliqué : $(tr '\n' ';' < "$SEANCE/patch-hote.log" | cut -c1-300)"
  marquer correctif-hote
}
jouer_finale() {
  correctif_hote || { echouer m2 "correctif de l'hôte (voir patch-hote.log)"; return 1; }
  export AGENT_OFFLOAD_PRIO=normale
  REGLAGE=(--max-num-batched-tokens "$MBT_FINALE" --max-num-seqs "$MNS_FINALE")
  ARGS_EN_PLUS=("${ARGS_MOTEUR[@]}" "${ARGS_MTP[@]}" --prefix-cache-retention-interval "$RETENTION_FINALE"
                --gpu-memory-utilization "$PLACE_FINALE")
  [ "$MBT_FINALE" != 4096 ] && ARGS_EN_PLUS+=(--enable-chunked-prefill --long-prefill-token-threshold "$SEUIL_LONG_FINALE")
  mcp_variante "$VARIANTE_FINALE" || { echouer m2 "serveur MCP avec la variante"; return 1; }
  if [ -n "$VARIANTE_FINALE" ]; then export BANQUE_VARIANTE="$VARIANTE_FINALE"; else unset BANQUE_VARIANTE; fi
  fait m2 || vider_cache_compilation 2
  # shellcheck disable=SC2046
  marche 2 finale gemma-figes 1 "$DEBITS_FINALE" $(actions_capacite finale) prefixe sante calme spec_avant
  if [ -f "$ETAPES/m2.echec" ] && grep -q "ne démarre pas" "$ETAPES/m2.echec"; then
    journal "finale : le service ne démarre pas ; relance sans cache de compilation (VLLM_DISABLE_COMPILE_CACHE=1)"
    rm -f "$ETAPES/m2.echec"; mv "$SEANCE/m2-finale/service" "$SEANCE/m2-finale/service-echec" 2>/dev/null
    export VLLM_DISABLE_COMPILE_CACHE=1
    # shellcheck disable=SC2046
    marche 2 finale gemma-figes 1 "$DEBITS_FINALE" $(actions_capacite finale) prefixe sante calme spec_avant
    unset VLLM_DISABLE_COMPILE_CACHE
  fi
  unset BANQUE_VARIANTE AGENT_OFFLOAD_PRIO
}
case "$ORDRE" in reference,finale|finale,reference) ;; *)
  journal "ARRÊT : ORDRE=$ORDRE (reference,finale ou finale,reference)"; terminer_seance "ordre inconnu"; exit 1 ;; esac
journal "ordre des configurations sur cette machine : $ORDRE (machines décalées, § 6)"
for conf in ${ORDRE//,/ }; do "jouer_$conf"; done

# ------------------------------------------------------------------------------------------- 2. qualité appariée, fin
# La finale contre la référence, sur la même machine, mêmes tâches de test et mêmes graines (§ 8) : différence appariée,
# réussite par scénario de la finale (plancher de 50 %).
if [ -f "$SEANCE/m1-reference/calme/rapport-calme.json" ] && [ -f "$SEANCE/m2-finale/calme/rapport-calme.json" ]; then
  py - "$SEANCE/m1-reference/calme" "$SEANCE/m2-finale/calme" "$SEANCE/qualite-finale.json" <<'EOF2'
import json, sys
from charge.marches_outils import calme, comparer_calmes
ref, cand = calme(sys.argv[1]), calme(sys.argv[2])
a = comparer_calmes(ref, cand) or {}
a = {{"reference": "reference", "gabarit": "finale", "gagnees_par_le_gabarit": "gagnees_par_la_finale",
      "perdues_par_le_gabarit": "perdues_par_la_finale"}.get(k, k): v for k, v in a.items()}
ps = (cand.get("reussite") or {}).get("par_scenario") or {}
a["par_scenario_finale"] = {s: (int(x.split("/")[0]) / int(x.split("/")[1]) if x.split("/")[1] != "0" else None) for s, x in ps.items()}
json.dump(a, open(sys.argv[3], "w"), ensure_ascii=False, indent=1)
EOF2
  journal "qualité au calme, finale contre référence (appariée, tâches de test) : $(tr -d '\n' < "$SEANCE/qualite-finale.json" | cut -c1-400)"
else
  journal "qualité appariée : un des deux calmes manque (voir m1-reference/calme et m2-finale/calme)"
fi
py -m charge.marches_outils resume "$SEANCE" "$PREFIXE_ATTENDU" "m1-reference:référence,m2-finale:finale"
journal "résumé : $(tr '\n' ' ' < "$SEANCE/resume.txt" | cut -c1-800)"
terminer_seance "résumé dans $SEANCE/resume.txt"
