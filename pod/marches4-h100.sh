#!/usr/bin/env bash
# La séance « MTP et agent allégé » sur H100 (E3 v13, banc/kernel-plan.md §2.12), côté machine louée.
# Lancé et suivi depuis le Mac par pod/marches4-h100-mac.sh. Répétition à sec : pod/marches4-h100-a-sec.sh.
# Outils communs : pod/marches-commun.sh. Copie de pod/marches2-h100.sh sans le FP8.
#
# Partout : servir-gemma-outils-figes.sh + --enable-prompt-tokens-details + --max-num-batched-tokens 4096
# --max-num-seqs 64 + moteur « video » 0 (cache de compilation AOT vidé avant chaque service) + l'hôte (400 Gio si le
# conteneur dépasse 500 Gio), sans FP8 ; robot IA, patience 30 s ; arrêt d'une marche au premier palier qui dépasse
# 30 s au p95, qui dérive, ou dont la file dépasse le lot. Robots : au-dessus de 100/min, répartis entre OpenAI, Azure
# et Amazon Bedrock (chaque conversation met un fournisseur différent en premier) ; capacité mesurée au début.
# 0. Étapes communes (ninja compris), tête MTP, place de l'hôte ; capacité des robots (OpenAI seul et répartis)
#    pendant le démarrage du moteur. L'enregistrement des 200 conversations du 09/11 est réutilisé s'il est envoyé.
# 1. Moteur : contrôle du préfixe, santé, accord glouton deux fois (référence et témoin), 90 conversations au calme
#    (la référence de l'astérisque), palier de contrôle à 104/min.
# 2. MTP : acceptation par position, accord glouton contre le moteur, paliers 130, 145, 160/min ; service arrêté,
#    rejeu forcé : vers-rejeu, rejouer --config moteur --lot 32, marges contre l'accord du moteur.
# 3. Agent allégé (BANQUE_VARIANTE=allege d'E1 : serveur MCP relancé avec la variante, consignes, lectures en
#    parallèle et chaînage dans le moteur de charge), sans MTP : 90 conversations au calme comparées au moteur, tâche
#    par tâche (astérisque : l'agent change), paliers 135, 150, 165/min.
# 4. Agent allégé + MTP : paliers 175, 190, 210/min.
# 5. resume.json, resume.txt, FIN ; la machine attend la copie finale du Mac (COPIE_OK).
set -uo pipefail

ICI="$(cd "$(dirname "$0")" && pwd)"
DEPOT="$(cd "$ICI/.." && pwd)"
W="${W:-/workspace}"
SEANCE="${SEANCE:-$W/seance}"
ETAPES="$SEANCE/etapes"
VTAU="${VTAU:-$W/venv-tau}"
MODELES=gemma
NOM_SEANCE="${NOM_SEANCE:-marches4}"
DUREE_MAX_MIN="${DUREE_MAX_MIN:-330}"   # E3 v13 : ~5 h ; minuterie à 5 h 30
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
if [ -z "${HOTE_GIO:-}" ]; then
  _mem=$(memoire_conteneur)
  if [ "$_mem" -gt $((500 * 1073741824)) ]; then HOTE_GIO=400; else HOTE_GIO=200; fi
  HOTE_GIO_RAISON="hôte à $HOTE_GIO Gio : mémoire du conteneur $((_mem / 1073741824)) Gio ($( [ "$HOTE_GIO" = 400 ] && echo "> 500" || echo "≤ 500") Gio)"
else
  HOTE_GIO_RAISON="hôte à $HOTE_GIO Gio : donné par l'environnement"
fi
SHM_MIN_GIO="${SHM_MIN_GIO:-$((HOTE_GIO + 20))}"
MEMOIRE_MIN_GIO="${MEMOIRE_MIN_GIO:-260}"
PREFIXE_ATTENDU="${PREFIXE_ATTENDU:-5568}"
# Débits d'E3 v13 (§2.12 (4)) : le premier sous le coin bas de la fourchette, le dernier au centre
DEBITS_MOTEUR="${DEBITS_MOTEUR:-104}"
DEBITS_MTP="${DEBITS_MTP:-130,145,160}"
DEBITS_ALLEGE="${DEBITS_ALLEGE:-135,150,165}"
DEBITS_CUMUL="${DEBITS_CUMUL:-175,190,210}"
VARIANTE_ALLEGE="${VARIANTE_ALLEGE:-allege}"
REPARTIR_AU_DESSUS="${REPARTIR_AU_DESSUS:-100}"   # robots répartis au-dessus de ce débit (clients/min)
ARRET_P95_S="${ARRET_P95_S:-30}"
CHAUFFE_MIN_S="${CHAUFFE_MIN_S:-240}"; CHAUFFE_MAX_S="${CHAUFFE_MAX_S:-600}"; STABILITE_S="${STABILITE_S:-120}"
FENETRE_S="${FENETRE_S:-600}"; VIDAGE_MAX_S="${VIDAGE_MAX_S:-900}"; FACTEUR_REFLEXION="${FACTEUR_REFLEXION:-1}"
ROBOT="${ROBOT:-ia}"; ROBOTS_IA="${ROBOTS_IA:-0}"
BENCH_S="${BENCH_S:-180}"; N_CALME="${N_CALME:-20}"; CONCURRENCE="${CONCURRENCE:-2}"
N_ENREGISTRE="${N_ENREGISTRE:-200}"; N_CALME_ASTERISQUE="${N_CALME_ASTERISQUE:-90}"; CONCURRENCE_CALME="${CONCURRENCE_CALME:-16}"
N_ACCORD="${N_ACCORD:-400}"
CAPACITE_PALIERS="${CAPACITE_PALIERS:-9:30,18:45,25:30}"; CAPACITE_URL="${CAPACITE_URL:-}"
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
ARGS_MTP=(--speculative-config "{\"method\":\"mtp\",\"model\":\"$MTP_DEPOT\",\"revision\":\"$MTP_REVISION\",\"num_speculative_tokens\":3}")
# texte de 2 % des conversations (tirées par graine) et de toutes celles qui ont une action grave, avec leur verdict
TEXTES="${TEXTES:-$SEANCE/conversations-texte.jsonl}"
# Réglages persistants : écrits dans la séance au premier lancement, relus à la reprise (pod/reglages-seance.sh)
REGLAGES_NOMS="DUREE_MAX_MIN MBT MNS HOTE_GIO SHM_MIN_GIO MEMOIRE_MIN_GIO PREFIXE_ATTENDU PREFIXE_BLOQUANT ARRET_P95_S CHAUFFE_MIN_S CHAUFFE_MAX_S STABILITE_S FENETRE_S VIDAGE_MAX_S FACTEUR_REFLEXION ROBOT ROBOTS_IA BENCH_S N_CALME CONCURRENCE CARTE DEBITS_MOTEUR DEBITS_MTP DEBITS_ALLEGE DEBITS_CUMUL VARIANTE_ALLEGE REPARTIR_AU_DESSUS N_ENREGISTRE N_CALME_ASTERISQUE CONCURRENCE_CALME N_ACCORD CAPACITE_PALIERS FOURNISSEURS_REPARTIS REJEU_MAX_S"
# shellcheck source=reglages-seance.sh
source "$ICI/reglages-seance.sh"
REGLAGE=(--max-num-batched-tokens "$MBT" --max-num-seqs "$MNS")
export FICHIER_ACTIVITE="${FICHIER_ACTIVITE:-$W/activite}"
mkdir -p "$ETAPES"
rm -f "$SEANCE/FIN" "$SEANCE/COPIE_OK"

# shellcheck source=marches-commun.sh
source "$ICI/marches-commun.sh"
journal "$HOTE_GIO_RAISON"
[ "$HOTE_MODE" = saute ] && journal "ATTENTION : $HOTE_RAISON ; la base de cette séance suppose l'hôte : séance jouée sans lui, à recaler"

# ------------------------------------------------------------------------------------------- 0. tête MTP, robots
if ! fait poids-mtp; then
  journal "téléchargement de la tête MTP $MTP_DEPOT @ $MTP_REVISION"
  if "$W/venv/bin/hf" download "$MTP_DEPOT" --revision "$MTP_REVISION" > "$SEANCE/hf-mtp.log" 2>&1; then marquer poids-mtp
  else echouer poids-mtp "téléchargement (voir hf-mtp.log) : la marche MTP échouera au démarrage"; fi
fi
CAPACITE_PID=""
if [ "$ROBOT" = ia ] || [ -n "$CAPACITE_URL" ]; then
  if ! fait capacite-robots; then
    journal "capacité des robots (en fond, pendant le démarrage du moteur) : paliers $CAPACITE_PALIERS appels/s, OpenAI seul puis répartis ($FOURNISSEURS_REPARTIS)"
    ( r=0
      py -m charge.capacite_robots --paliers "$CAPACITE_PALIERS" --plafond-usd 0.18 ${CAPACITE_URL:+--url "$CAPACITE_URL"} \
        --sortie "$SEANCE/capacite-openai.json" > "$SEANCE/capacite-robots.log" 2>&1 || r=1
      py -m charge.capacite_robots --paliers "$CAPACITE_PALIERS" --plafond-usd 0.18 --fournisseur "$FOURNISSEURS_REPARTIS" \
        ${CAPACITE_URL:+--url "$CAPACITE_URL"} --sortie "$SEANCE/capacite-repli.json" >> "$SEANCE/capacite-robots.log" 2>&1 || r=1
      py - "$SEANCE" <<'EOF'
import json, os, sys
s = sys.argv[1]; e = []
for n in ("capacite-openai.json", "capacite-repli.json"):
    p = os.path.join(s, n)
    if os.path.exists(p):
        e.append(json.load(open(p)))
json.dump({"essais": e}, open(os.path.join(s, "capacite-robots.json"), "w"), ensure_ascii=False, indent=1)
EOF
      exit $r ) &
    CAPACITE_PID=$!
  fi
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

# ------------------------------------------------------------------------------------------- 1. moteur
PALIERS_EN_PLUS=()
ARGS_EN_PLUS=("${ARGS_MOTEUR[@]}")
REF_ACCORD="$SEANCE/m1-moteur"; REF_CONFIG=moteur
mcp_variante "" || { terminer_seance "serveur MCP"; exit 1; }
unset BANQUE_VARIANTE
action_capacite() { attendre_capacite; robots_pour "$DEBITS_MOTEUR"; }
fait m1 || vider_cache_compilation 1
marche 1 moteur gemma-figes 1 "$DEBITS_MOTEUR" prefixe capacite sante enregistrer accord temoin calme90
if [ -f "$ETAPES/m1-prefixe.echec" ]; then
  journal "ARRÊT DE LA SÉANCE : le gabarit n'agit pas ; rien d'autre n'est joué (voir m1-moteur/prefixe.json)"
  attendre_capacite
  py -m charge.marches_outils resume "$SEANCE" "$PREFIXE_ATTENDU" "m1-moteur:moteur"
  terminer_seance "arrêt : gabarit inactif"; exit 1
fi
if [ -f "$ETAPES/m1.echec" ] && grep -q "ne démarre pas" "$ETAPES/m1.echec"; then
  journal "moteur : le service « video » 0 ne démarre pas ; relance sans cache de compilation (VLLM_DISABLE_COMPILE_CACHE=1, gardé pour la suite)"
  rm -f "$ETAPES/m1.echec"; mv "$SEANCE/m1-moteur/service" "$SEANCE/m1-moteur/service-echec" 2>/dev/null
  export VLLM_DISABLE_COMPILE_CACHE=1
  marche 1 moteur gemma-figes 1 "$DEBITS_MOTEUR" prefixe capacite sante enregistrer accord temoin calme90
fi
attendre_capacite

# ------------------------------------------------------------------------------------------- 2. MTP
# marche_mtp <n°> <nom> <débits> [actions] : le MTP, avec sa relance en FLASH_ATTN si le service ne démarre pas
marche_mtp() {
  local n="$1" nom="$2" debits="$3"; shift 3
  robots_pour "$debits"
  ARGS_EN_PLUS=("${ARGS_MOTEUR[@]}" "${ARGS_MTP[@]}")
  fait "m$n" || vider_cache_compilation "$n"
  marche "$n" "$nom" gemma-figes 1 "$debits" "$@"
  if [ -f "$ETAPES/m$n.echec" ] && grep -q "ne démarre pas" "$ETAPES/m$n.echec"; then
    journal "$nom : le service ne démarre pas ; relance avec --attention-backend FLASH_ATTN (même moteur pour la cible et le brouillon)"
    rm -f "$ETAPES/m$n.echec"; mv "$SEANCE/m$n-$nom/service" "$SEANCE/m$n-$nom/service-echec" 2>/dev/null
    ARGS_EN_PLUS+=(--attention-backend FLASH_ATTN)
    marche "$n" "$nom" gemma-figes 1 "$debits" "$@"
  fi
}
apres_cumul() { apres_mtp "$@"; }
marche_mtp 2 mtp "$DEBITS_MTP" spec_avant accord

# la preuve du MTP (E3 v11/v13), service arrêté : rejouer sous le moteur les tokens choisis par le MTP, puis marges
if ! fait rejeu-mtp && [ -f "$REJEU_OUTIL" ] && [ -s "$SEANCE/m2-mtp/accord.jsonl" ] && [ -s "$REF_ACCORD/accord.jsonl" ] \
   && { ninja_pour_le_rejeu || { echouer rejeu-mtp "ninja introuvable dans l'environnement du rejeu"; false; }; }; then
  R="$SEANCE/rejeu"; actif
  ( while true; do actif; sleep 60; done ) & veille=$!
  journal "preuve du MTP (service arrêté) : vers-rejeu, rejouer --config $REF_CONFIG sur les tokens du MTP, marges"
  if "${REJEU_CMD[@]}" vers-rejeu --enregistrement "$R/conversations.jsonl" --accord "$SEANCE/m2-mtp/accord.jsonl" \
       --sortie "$R/mtp-tokens.jsonl" >> "$R/rejeu.log" 2>&1 \
     && { rm -f "$R/ref-sur-mtp.jsonl"; timeout "$REJEU_MAX_S" "${REJEU_CMD[@]}" rejouer --entree "$R/mtp-tokens.jsonl" \
            --config "$REF_CONFIG" --lot 32 --sortie "$R/ref-sur-mtp.jsonl" >> "$R/rejeu.log" 2>&1; [ -s "$R/ref-sur-mtp.jsonl" ]; } \
     && "${REJEU_CMD[@]}" marges --rejeu "$R/ref-sur-mtp.jsonl" --reference "$REF_ACCORD/accord.jsonl" \
            --candidat "$SEANCE/m2-mtp/accord.jsonl" --sortie "$R/marges-mtp.json" >> "$R/rejeu.log" 2>&1; then
    marquer rejeu-mtp; journal "preuve du MTP : $(head -c 400 "$R/marges-mtp.json" | tr -d '\n')"
  else
    echouer rejeu-mtp "voir rejeu/rejeu.log ($(tail -1 "$R/rejeu.log" | cut -c1-160))"
  fi
  kill "$veille" 2>/dev/null
fi


# ------------------------------------------------------------------------------------------- 3. agent allégé
# La variante d'E1 pour tout ce qui suit : le serveur MCP (réponses courtes, faits calculés) et le moteur de charge
# (consignes, lectures en parallèle, chaînage), qui la lisent dans BANQUE_VARIANTE.
mcp_variante "$VARIANTE_ALLEGE" || { echouer m3 "serveur MCP avec la variante"; }
export BANQUE_VARIANTE="$VARIANTE_ALLEGE"
robots_pour "$DEBITS_ALLEGE"
ARGS_EN_PLUS=("${ARGS_MOTEUR[@]}")
fait m3 || vider_cache_compilation 3
marche 3 allege gemma-figes 1 "$DEBITS_ALLEGE" calme90

# ------------------------------------------------------------------------------------------- 4. agent allégé + MTP
marche_mtp 4 cumul "$DEBITS_CUMUL" spec_avant
unset BANQUE_VARIANTE

# ------------------------------------------------------------------------------------------- 5. fin
py -m charge.marches_outils resume "$SEANCE" "$PREFIXE_ATTENDU" "m1-moteur:moteur video 0,m2-mtp:MTP,m3-allege:agent allégé,m4-cumul:agent allégé + MTP"
journal "résumé : $(tr '\n' ' ' < "$SEANCE/resume.txt" | cut -c1-800)"
terminer_seance "résumé dans $SEANCE/resume.txt"
