#!/usr/bin/env bash
# Le repérage avant le gel (protocole v7, § 16.4 et § 16.4 bis), côté machine louée, dans l'ordre des étapes 1 à 6 ;
# décisions D1 et D2 prises par des règles écrites d'avance (charge.marches_outils decider_drop, decider_variante),
# chacune écrite (decisions.json, journal) avant l'étape suivante. Chaque marche joue sa grille de 5 débits avec la règle
# d'arrêt du § 16.4 bis (d2 ; validé : d3, d4, d5 jusqu'au premier rejeté ; rejeté : d1 et l'on s'arrête ; l'instrument
# se rejoue en fin de marche ; pod/marches-commun.sh, paliers_grille). Lancé par pod/reperage-gel-h100-mac.sh ; à sec :
# pod/reperage-gel-h100-a-sec.sh. Partout : gabarit, hôte 400 Gio, 4 096 × 64, « video » 0 (cache AOT vidé), sans FP8.
# 0. Moteur sans MTP (sans palier) : préfixe, accord glouton et témoin d'ordre (1 600 appels au plus), et la qualité au
#    calme sur 4 passages (360 conversations) : la référence de la condition (c) de D2.
# 1. Robots : capacité à 1,3 × (d5 de la finale + d5 de la référence), mesurée pendant le démarrage du moteur.
# 2. MTP seul : grille 137, 154, 171, 188, 205/min.
# 3. MTP + disable_eagle_block_drop : accord, acceptation par position ; grille 158, 177, 197, 217, 237/min ; service
#    arrêté : rejeu de ses tokens sous le moteur (1 600 appels au plus), marges. D1.
# 4. Agent allégé sur le meilleur service des étapes 2 et 3 : W3 (15 tâches × 4 graines × 2 bras, appariés), puis la
#    grille du cumul (156, 175, 194, 214, 233 ; avec l'option : 174, 196, 218, 240, 262). D2 provisoire, conditions a et b.
# 5. Configuration retenue : qualité au calme, 4 passages (360), contre les 360 du moteur. D2, condition c ; si elle
#    tombe, la configuration sans l'agent allégé est mesurée à son tour.
# 6. Bras témoin du rejeu : les tokens du témoin d'ordre rejoués sous le moteur.
# 7. resume.json, resume.txt, decisions.json, FIN. Environ 4 h (§ 16.4) ; minuterie à 5 h.
set -uo pipefail

ICI="$(cd "$(dirname "$0")" && pwd)"
DEPOT="$(cd "$ICI/.." && pwd)"
W="${W:-/workspace}"
SEANCE="${SEANCE:-$W/seance}"
ETAPES="$SEANCE/etapes"
VTAU="${VTAU:-$W/venv-tau}"
MODELES=gemma
NOM_SEANCE="${NOM_SEANCE:-reperage-gel}"
DUREE_MAX_MIN="${DUREE_MAX_MIN:-300}"   # Fable I11 : ~4 h ; minuterie à 5 h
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
# Les grilles du § 16.4 bis (E3 v17), d1 à d5 ; « grille: » fait jouer la règle d'arrêt
GRILLE_MTP="${GRILLE_MTP:-grille:137,154,171,188,205}"
GRILLE_SANS_DROP="${GRILLE_SANS_DROP:-grille:158,177,197,217,237}"
GRILLE_CUMUL="${GRILLE_CUMUL:-grille:156,175,194,214,233}"
GRILLE_CUMUL_SANS_DROP="${GRILLE_CUMUL_SANS_DROP:-grille:174,196,218,240,262}"
D5_REFERENCE_CAMPAGNE="${D5_REFERENCE_CAMPAGNE:-33}"
N_QUALITE="${N_QUALITE:-360}"                         # Fable I2 : 4 passages des 90 tâches de développement par bras
VARIANTE_ALLEGE="${VARIANTE_ALLEGE:-allege}"
REPARTIR_AU_DESSUS="${REPARTIR_AU_DESSUS:-100}"
# § 16.4 (4) : W3 avec et sans la variante. 60 conversations par bras (15 tâches × 4 graines, les mêmes des deux côtés) :
# un écart de réussite de 18 points se voit à 95 % même sans appariement (erreur type ≈ 9 points à p ≈ 0,6) ; l'appariement
# par tâche et graine (les discordances seules comptent) le resserre.
N_W3="${N_W3:-60}"
ARRET_P95_S="${ARRET_P95_S:-30}"
CHAUFFE_MIN_S="${CHAUFFE_MIN_S:-240}"; CHAUFFE_MAX_S="${CHAUFFE_MAX_S:-600}"; STABILITE_S="${STABILITE_S:-120}"
FENETRE_S="${FENETRE_S:-600}"; VIDAGE_MAX_S="${VIDAGE_MAX_S:-900}"; FACTEUR_REFLEXION="${FACTEUR_REFLEXION:-1}"
ROBOT="${ROBOT:-ia}"; ROBOTS_IA="${ROBOTS_IA:-0}"
BENCH_S="${BENCH_S:-180}"; N_CALME="${N_CALME:-20}"; CONCURRENCE="${CONCURRENCE:-2}"
N_ENREGISTRE="${N_ENREGISTRE:-200}"; N_CALME_ASTERISQUE="${N_CALME_ASTERISQUE:-90}"; CONCURRENCE_CALME="${CONCURRENCE_CALME:-16}"
N_ACCORD="${N_ACCORD:-1600}"   # Fable I5 : 1 600 appels (l'enregistrement en a 1 439)
# protocole v7 § 4 et § 16.4 (5) : au-delà de 1,3 fois le plus haut palier (215/min, soit 20 appels de robot par seconde)
CAPACITE_PALIERS="${CAPACITE_PALIERS:-10:30,20:45,30:45}"   # 1,3 × (262 + 33)/min ≈ 27,5 appels de robot par seconde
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
ARGS_MTP=(--speculative-config "{\"method\":\"mtp\",\"model\":\"$MTP_DEPOT\",\"revision\":\"$MTP_REVISION\",\"num_speculative_tokens\":3}")
# § 16.4 (2) : le bloc final du cache du préfixe gardé avec le MTP. Lu à la source de vLLM 0.32.0 : SpeculativeConfig
# .disable_eagle_block_drop (config/speculative.py, l. 452, défaut False ; use_eagle() couvre « mtp », l. 1948)
ARGS_MTP_SANS_DROP=(--speculative-config "{\"method\":\"mtp\",\"model\":\"$MTP_DEPOT\",\"revision\":\"$MTP_REVISION\",\"num_speculative_tokens\":3,\"disable_eagle_block_drop\":true}")
# texte de 2 % des conversations (tirées par graine) et de toutes celles qui ont une action grave, avec leur verdict
TEXTES="${TEXTES:-$SEANCE/conversations-texte.jsonl}"
# Réglages persistants : écrits dans la séance au premier lancement, relus à la reprise (pod/reglages-seance.sh)
REGLAGES_NOMS="DUREE_MAX_MIN MBT MNS HOTE_GIO SHM_MIN_GIO MEMOIRE_MIN_GIO PREFIXE_ATTENDU PREFIXE_BLOQUANT ARRET_P95_S CHAUFFE_MIN_S CHAUFFE_MAX_S STABILITE_S FENETRE_S VIDAGE_MAX_S FACTEUR_REFLEXION ROBOT ROBOTS_IA BENCH_S N_CALME CONCURRENCE CARTE GRILLE_MTP GRILLE_SANS_DROP GRILLE_CUMUL GRILLE_CUMUL_SANS_DROP D5_REFERENCE_CAMPAGNE N_QUALITE VARIANTE_ALLEGE REPARTIR_AU_DESSUS N_W3 N_ENREGISTRE N_CALME_ASTERISQUE CONCURRENCE_CALME N_ACCORD CAPACITE_PALIERS FOURNISSEURS_REPARTIS REJEU_MAX_S"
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
    journal "robot : $(py -c "from charge.robots import ConfigRobotIA; import json; print(json.dumps(ConfigRobotIA().empreinte()))")"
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

# ------------------------------------------------------------------------------------------- outils des étapes
lim() { py -c "import json; print((json.load(open('$SEANCE/$1/limite.json'))['limite_tour_p95_10s'] or {}).get('limite') or '')" 2>/dev/null; }
apres_spec() {   # l'acceptation du MTP, entre spec_avant et la fin des paliers
  local d="$1"
  curl -s "http://127.0.0.1:$PORT_VLLM/metrics" > "$d/metrics-apres.prom"
  py -m charge.marches_outils spec "$d/metrics-avant.prom" "$d/metrics-apres.prom" > "$d/spec.json"
  journal "$(basename "$d") : acceptation du MTP : $(cat "$d/spec.json")"
}
apres_mtp() { apres_spec "$@"; }
apres_sansdrop() { apres_spec "$@"; }
apres_cumul() { apres_spec "$@"; }
comparer_bras() {   # <calme référence> <calme candidat> <sortie> : appariée, tâche et graine, et réussite par scénario du candidat
  py - "$1" "$2" "$3" <<'EOF2'
import json, sys
from charge.marches_outils import calme, comparer_calmes
ref, cand = calme(sys.argv[1]), calme(sys.argv[2])
a = comparer_calmes(ref, cand) or {}
a = {{"reference": "reference", "gabarit": "candidat", "gagnees_par_le_gabarit": "gagnees", "perdues_par_le_gabarit": "perdues"}.get(k, k): v
     for k, v in a.items()}
ps = (cand.get("reussite") or {}).get("par_scenario") or {}
a["par_scenario_candidat"] = {s: (int(x.split("/")[0]) / int(x.split("/")[1]) if x.split("/")[1] != "0" else None) for s, x in ps.items()}
json.dump(a, open(sys.argv[3], "w"), ensure_ascii=False, indent=1)
EOF2
}
action_qualite_moteur() {
  local d="$1"
  ( unset BANQUE_VARIANTE; calme "$d/qualite" "$N_QUALITE" "$CONCURRENCE_CALME" ) || return 1
  journal "étape 0 : qualité au calme du moteur ($N_QUALITE, 4 passages) : $(py -m charge.marches_outils calme "$d/qualite")"
}
action_w3_sans() {
  local d="$1"
  mcp_variante "" || return 1
  ( unset BANQUE_VARIANTE; calme "$d/w3-sans" "$N_W3" "$CONCURRENCE_CALME" --scenarios W3 ) || return 1
  journal "étape 4 : W3 sans la variante : $(py -m charge.marches_outils calme "$d/w3-sans")"
}
action_w3_avec() {
  local d="$1"
  mcp_variante "$VARIANTE_ALLEGE" || return 1
  ( export BANQUE_VARIANTE="$VARIANTE_ALLEGE"; calme "$d/w3-avec" "$N_W3" "$CONCURRENCE_CALME" --scenarios W3 ) || return 1
  journal "étape 4 : W3 avec la variante : $(py -m charge.marches_outils calme "$d/w3-avec")"
  comparer_bras "$d/w3-sans" "$d/w3-avec" "$SEANCE/w3-allege.json"
  journal "étape 4 : W3, avec contre sans, appariés : $(tr -d '\n' < "$SEANCE/w3-allege.json" | cut -c1-300)"
}
# rejouer_sous_moteur <accord> <étiquette> : vers-rejeu des tokens d'un accord, rejouer --config moteur, marges contre
# l'accord du moteur (service arrêté)
rejouer_sous_moteur() {
  local acc="$1" e="$2" R="$SEANCE/rejeu"
  [ -f "$REJEU_OUTIL" ] && [ -s "$acc" ] && [ -s "$SEANCE/m1-moteur/accord.jsonl" ] || { echouer "rejeu-$e" "rien à rejouer"; return 1; }
  ninja_pour_le_rejeu || { echouer "rejeu-$e" "ninja introuvable dans l'environnement du rejeu"; return 1; }
  actif; ( while true; do actif; sleep 60; done ) & local veille=$!
  journal "rejeu « $e » (service arrêté) : vers-rejeu, rejouer --config moteur, marges contre l'accord du moteur"
  if "${REJEU_CMD[@]}" vers-rejeu --enregistrement "$R/conversations.jsonl" --accord "$acc" --sortie "$R/$e-tokens.jsonl" >> "$R/rejeu.log" 2>&1 \
     && { rm -f "$R/moteur-sur-$e.jsonl"; timeout "$REJEU_MAX_S" "${REJEU_CMD[@]}" rejouer --entree "$R/$e-tokens.jsonl" \
            --config moteur --lot 32 --sortie "$R/moteur-sur-$e.jsonl" >> "$R/rejeu.log" 2>&1; [ -s "$R/moteur-sur-$e.jsonl" ]; } \
     && "${REJEU_CMD[@]}" marges --rejeu "$R/moteur-sur-$e.jsonl" --reference "$SEANCE/m1-moteur/accord.jsonl" \
            --candidat "$acc" --sortie "$R/marges-$e.json" >> "$R/rejeu.log" 2>&1; then
    marquer "rejeu-$e"; journal "rejeu « $e » : $(head -c 400 "$R/marges-$e.json" | tr -d '\n')"
  else
    echouer "rejeu-$e" "voir rejeu/rejeu.log ($(tail -1 "$R/rejeu.log" | cut -c1-160))"
  fi
  kill "$veille" 2>/dev/null
}
# marche_service <n°> <nom> <débits> [actions] : la marche, et sa relance en FLASH_ATTN si le service ne démarre pas
marche_service() {
  local n="$1" nom="$2" debits="$3"; shift 3
  fait "m$n" || vider_cache_compilation "$n"
  marche "$n" "$nom" gemma-figes 1 "$debits" "$@"
  if [ -f "$ETAPES/m$n.echec" ] && grep -q "ne démarre pas" "$ETAPES/m$n.echec"; then
    journal "$nom : le service ne démarre pas ; relance avec --attention-backend FLASH_ATTN"
    rm -f "$ETAPES/m$n.echec"; mv "$SEANCE/m$n-$nom/service" "$SEANCE/m$n-$nom/service-echec" 2>/dev/null
    ARGS_EN_PLUS+=(--attention-backend FLASH_ATTN)
    marche "$n" "$nom" gemma-figes 1 "$debits" "$@"
  fi
}

# ------------------------------------------------------------------------------------------- 0 et 1. moteur, robots
PALIERS_EN_PLUS=()
ARGS_EN_PLUS=("${ARGS_MOTEUR[@]}")
REF_ACCORD="$SEANCE/m1-moteur"; REF_CONFIG=moteur
mcp_variante "" || { terminer_seance "serveur MCP"; exit 1; }
unset BANQUE_VARIANTE
action_capacite() {   # § 16.4, étape 1 : 1,3 × (d5 de la finale + d5 de la référence) ; noté ici, bloquant en campagne
  attendre_capacite
  local haut; haut=$(( ${GRILLE_CUMUL_SANS_DROP##*,} + D5_REFERENCE_CAMPAGNE ))
  journal "étape 1 : capacité des robots contre 1,3 × ($haut/min) : $(py -m charge.marches_outils capacite_suffit "$SEANCE/capacite-robots.json" "$haut")"
  return 0
}
fait m1 || vider_cache_compilation 1
marche 1 moteur gemma-figes 1 "-" prefixe capacite enregistrer accord temoin qualite_moteur -paliers
if [ -f "$ETAPES/m1-prefixe.echec" ]; then
  journal "ARRÊT DE LA SÉANCE : le gabarit n'agit pas (voir m1-moteur/prefixe.json)"
  attendre_capacite
  py -m charge.marches_outils resume "$SEANCE" "$PREFIXE_ATTENDU" "m1-moteur:moteur"
  terminer_seance "arrêt : gabarit inactif"; exit 1
fi
if [ -f "$ETAPES/m1.echec" ] && grep -q "ne démarre pas" "$ETAPES/m1.echec"; then
  journal "moteur : le service « video » 0 ne démarre pas ; relance sans cache de compilation (VLLM_DISABLE_COMPILE_CACHE=1, gardé pour la suite)"
  rm -f "$ETAPES/m1.echec"; mv "$SEANCE/m1-moteur/service" "$SEANCE/m1-moteur/service-echec" 2>/dev/null
  export VLLM_DISABLE_COMPILE_CACHE=1
  marche 1 moteur gemma-figes 1 "-" prefixe capacite enregistrer accord temoin qualite_moteur -paliers
fi
attendre_capacite

# ------------------------------------------------------------------------------------------- 2. MTP seul
robots_pour "$GRILLE_MTP"
ARGS_EN_PLUS=("${ARGS_MOTEUR[@]}" "${ARGS_MTP[@]}")
marche_service 2 mtp "$GRILLE_MTP" spec_avant
journal "étape 2 : limite du MTP seul : $(lim m2-mtp) clients/h"

# ------------------------------------------------------------------------------------------- 3. disable_eagle_block_drop
robots_pour "$GRILLE_SANS_DROP"
ARGS_EN_PLUS=("${ARGS_MOTEUR[@]}" "${ARGS_MTP_SANS_DROP[@]}")
marche_service 3 sansdrop "$GRILLE_SANS_DROP" accord spec_avant
fait rejeu-sansdrop || rejouer_sous_moteur "$SEANCE/m3-sansdrop/accord.jsonl" sansdrop
if decision=$(py -m charge.marches_outils decider_drop "$SEANCE"); then D1=1; else D1=0; fi
journal "D1, disable_eagle_block_drop : $decision"

# ------------------------------------------------------------------------------------------- 4. agent allégé, sur le meilleur service
if [ "$D1" = 1 ]; then ARGS_MTP_RETENU=("${ARGS_MTP_SANS_DROP[@]}"); SERVICE_SANS_VARIANTE=m3-sansdrop; GRILLE_C="$GRILLE_CUMUL_SANS_DROP"
else ARGS_MTP_RETENU=("${ARGS_MTP[@]}"); SERVICE_SANS_VARIANTE=m2-mtp; GRILLE_C="$GRILLE_CUMUL"; fi
robots_pour "$GRILLE_C"
ARGS_EN_PLUS=("${ARGS_MOTEUR[@]}" "${ARGS_MTP_RETENU[@]}")
# W3 avant la grille (sans puis avec la variante), puis la grille du cumul avec la variante
cumul_avec_variante() {
  marche_service 4 cumul "$GRILLE_C" w3_sans w3_avec spec_avant
}
mcp_variante ""
export BANQUE_VARIANTE="$VARIANTE_ALLEGE"
# les deux calmes W3 règlent eux-mêmes le serveur MCP et la variante ; après eux, le serveur reste avec la variante
cumul_avec_variante
unset BANQUE_VARIANTE
if decision=$(py -m charge.marches_outils decider_variante "$SEANCE" "$SERVICE_SANS_VARIANTE"); then D2P=1; else D2P=0; fi
journal "D2 provisoire (conditions a et b) : $decision"

# ------------------------------------------------------------------------------------------- 5. qualité de la configuration retenue
qualite_config() {   # qualite_config <avec la variante : 0 ou 1> <sous-dossier>
  local v="$1" sous="$2" D="$SEANCE/m5-qualite"
  mcp_variante "$( [ "$v" = 1 ] && echo "$VARIANTE_ALLEGE" )" || return 1
  if [ "$v" = 1 ]; then ( export BANQUE_VARIANTE="$VARIANTE_ALLEGE"; calme "$D/$sous" "$N_QUALITE" "$CONCURRENCE_CALME" ) || return 1
  else ( unset BANQUE_VARIANTE; calme "$D/$sous" "$N_QUALITE" "$CONCURRENCE_CALME" ) || return 1; fi
  journal "étape 5 : qualité au calme, $sous ($N_QUALITE, 4 passages) : $(py -m charge.marches_outils calme "$D/$sous")"
}
action_qualite_retenue() {
  qualite_config "$D2P" "$( [ "$D2P" = 1 ] && echo avec-variante || echo sans-variante )" || return 1
  comparer_bras "$SEANCE/m1-moteur/qualite" "$1/$( [ "$D2P" = 1 ] && echo avec-variante || echo sans-variante )" "$SEANCE/qualite-finale.json"
  journal "étape 5 : contre les $N_QUALITE du moteur : $(tr -d '\n' < "$SEANCE/qualite-finale.json" | cut -c1-300)"
}
ARGS_EN_PLUS=("${ARGS_MOTEUR[@]}" "${ARGS_MTP_RETENU[@]}")
marche_service 5 qualite "-" spec_avant qualite_retenue -paliers
D2=0
if [ "$D2P" = 1 ]; then
  if decision=$(py -m charge.marches_outils decider_variante "$SEANCE" "$SERVICE_SANS_VARIANTE" final); then D2=1; fi
  journal "D2 (conditions a, b et c) : $decision"
  if [ "$D2" = 0 ]; then
    journal "D2 tombe sur la condition c : la configuration retenue est sans l'agent allégé ; sa qualité au calme est mesurée à son tour"
    ARGS_EN_PLUS=("${ARGS_MOTEUR[@]}" "${ARGS_MTP_RETENU[@]}")
    action_qualite_sans() { qualite_config 0 sans-variante && comparer_bras "$SEANCE/m1-moteur/qualite" "$1/sans-variante" "$SEANCE/qualite-finale.json"; }
    rm -f "$ETAPES/m5.fait"
    marche_service 5 qualite "-" qualite_sans -paliers
  fi
else
  journal "D2 : non (provisoire déjà non) ; la qualité mesurée est celle du MTP seul$( [ "$D1" = 1 ] && echo ' avec l'"'"'option' )"
fi
mcp_variante ""

# ------------------------------------------------------------------------------------------- 6. bras témoin
fait rejeu-temoin || rejouer_sous_moteur "$SEANCE/m1-moteur/accord-temoin.jsonl" temoin
journal "CONFIGURATION À FIGER : MTP$( [ "$D1" = 1 ] && echo ' avec disable_eagle_block_drop' )$( [ "$D2" = 1 ] && echo ', agent allégé' || echo ', sans agent allégé' ) ; limite $( [ "$D2" = 1 ] && lim m4-cumul || lim "$SERVICE_SANS_VARIANTE" ) clients/h"

# ------------------------------------------------------------------------------------------- 7. fin
py -m charge.marches_outils resume "$SEANCE" "$PREFIXE_ATTENDU" "m1-moteur:moteur (accords et qualité),m2-mtp:MTP seul,m3-sansdrop:MTP + disable_eagle_block_drop,m4-cumul:agent allégé + MTP"
journal "résumé : $(tr '\n' ' ' < "$SEANCE/resume.txt" | cut -c1-800)"
terminer_seance "résumé dans $SEANCE/resume.txt"
