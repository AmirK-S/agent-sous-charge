#!/usr/bin/env bash
# La séance des marches suivantes de Gemma sur H100 (E3 v11, banc/kernel-plan.md §2.10), côté machine louée.
# Lancé et suivi depuis le Mac par pod/marches2-h100-mac.sh. Répétition à sec : pod/marches2-h100-a-sec.sh.
# Outils communs : pod/marches-commun.sh (place de l'hôte, servir, paliers, calme, marche, rejeu d'un palier).
#
# Partout : servir-gemma-outils-figes.sh + --enable-prompt-tokens-details + --max-num-batched-tokens 4096
# --max-num-seqs 64 + l'hôte (400 Gio si le conteneur dépasse 500 Gio, sinon 200), robot IA, patience 30 s ; une
# marche s'arrête au premier palier qui dépasse 30 s au p95, qui dérive, ou dont la file dépasse le lot.
# 0. Étapes communes, tête MTP, place de l'hôte ; capacité des robots pendant le démarrage de la base.
#    L'enregistrement des 200 conversations du 09/11 est réutilisé s'il a été envoyé (rejeu/conversations.jsonl,
#    pod/marches2-h100-mac.sh --envoyer) ; sinon il est refait à la base.
# 1. Base (64 séquences) : contrôle du préfixe, santé ; paliers 92, 100, 110/min.
# 2. Moteur : + --limit-mm-per-prompt '{"image":0,"audio":0,"video":0}', cache de compilation AOT de vLLM vidé avant
#    (le 09/11, un graphe AOT périmé, rechargé du cache, a fait planter ce service : E3 v11 §2.10 (4)) ; si le service
#    ne démarre pas : relance avec VLLM_DISABLE_COMPILE_CACHE=1, puis la variante --attention-backend FLASH_ATTN ;
#    santé ; paliers 95, 104, 114/min.
# 3. FP8 (seulement si JOUER_FP8=1 : le 10/11, il ralentissait ; sinon le MTP se joue sur le moteur, qui prend alors
#    l'accord glouton, le témoin et la référence de la preuve du MTP) : + --kv-cache-dtype fp8 ; accord glouton deux fois (le second dans un autre ordre : le témoin) ; 90
#    conversations au calme ; paliers 93, 101, 115/min. Service arrêté : rejeu forcé d'E3 (base deux fois, lot de 1,
#    découpage, FP8 ; juger).
# Rejeu : ninja (kernels JIT du moteur hors ligne) installé par pod/seance-commune.sh et vérifié avant, PATH du venv.
# 4. MTP : + --speculative-config (tête épinglée, 3 tokens) ; accord glouton contre FP8 ; paliers 185, 200, 222/min ;
#    acceptation lue dans /metrics. Service arrêté : la preuve d'E3 (vers-rejeu, rejouer --config fp8 sur les tokens
#    du MTP, marges).
# 5. resume.json, resume.txt, FIN ; la machine attend la copie finale du Mac (COPIE_OK).
set -uo pipefail

ICI="$(cd "$(dirname "$0")" && pwd)"
DEPOT="$(cd "$ICI/.." && pwd)"
W="${W:-/workspace}"
SEANCE="${SEANCE:-$W/seance}"
ETAPES="$SEANCE/etapes"
VTAU="${VTAU:-$W/venv-tau}"
MODELES=gemma
NOM_SEANCE="${NOM_SEANCE:-marches2}"
DUREE_MAX_MIN="${DUREE_MAX_MIN:-340}"   # E3 v11 : ~5 h 10 ; minuterie à 5 h 40
A_SEC="${A_SEC:-0}"
MODELE_TEST="${MODELE_TEST:-}"
MANIFESTE_BLOQUANT="${MANIFESTE_BLOQUANT:-1}"
ATTENTE_COPIE_MIN="${ATTENTE_COPIE_MIN:-20}"
PORT_VLLM=8000
PORT_MCP=8765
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
# Débits d'E3 v11 (§2.10 (2)) : le premier sous le coin bas de la fourchette, le deuxième sous le centre, le troisième au centre
DEBITS_BASE="${DEBITS_BASE:-92,100,110}"
DEBITS_MOTEUR="${DEBITS_MOTEUR:-95,104,114}"
DEBITS_FP8="${DEBITS_FP8:-93,101,115}"
# Le 10/11 (séance « plafond 64 ») : le FP8 ralentit (5 615 clients/h contre 6 455 pour le moteur). Le MTP se joue donc
# sans lui, sur gabarit + hôte + 64 séquences + moteur ; le FP8 ne revient qu'avec une raison (JOUER_FP8=1).
JOUER_FP8="${JOUER_FP8:-0}"
DEBITS_MTP="${DEBITS_MTP:-185,200,222}"
ARRET_P95_S="${ARRET_P95_S:-30}"
CHAUFFE_MIN_S="${CHAUFFE_MIN_S:-240}"; CHAUFFE_MAX_S="${CHAUFFE_MAX_S:-600}"; STABILITE_S="${STABILITE_S:-120}"
FENETRE_S="${FENETRE_S:-600}"; VIDAGE_MAX_S="${VIDAGE_MAX_S:-900}"; FACTEUR_REFLEXION="${FACTEUR_REFLEXION:-1}"
ROBOT="${ROBOT:-ia}"; ROBOTS_IA="${ROBOTS_IA:-0}"
BENCH_S="${BENCH_S:-180}"; N_CALME="${N_CALME:-20}"; CONCURRENCE="${CONCURRENCE:-2}"
N_ENREGISTRE="${N_ENREGISTRE:-200}"; N_CALME_FP8="${N_CALME_FP8:-90}"; CONCURRENCE_CALME="${CONCURRENCE_CALME:-16}"
N_ACCORD="${N_ACCORD:-400}"
CAPACITE_PALIERS="${CAPACITE_PALIERS:-9:30,18:45,25:30}"; CAPACITE_URL="${CAPACITE_URL:-}"
FOURNISSEURS_REPLI="${FOURNISSEURS_REPLI:-openai,azure,amazon-bedrock}"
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
ARGS_FP8=(--kv-cache-dtype fp8)
ARGS_MTP=(--speculative-config "{\"method\":\"mtp\",\"model\":\"$MTP_DEPOT\",\"revision\":\"$MTP_REVISION\",\"num_speculative_tokens\":3}")
# texte de 2 % des conversations (tirées par graine) et de toutes celles qui ont une action grave, avec leur verdict
TEXTES="${TEXTES:-$SEANCE/conversations-texte.jsonl}"
# Réglages persistants : écrits dans la séance au premier lancement, relus à la reprise (pod/reglages-seance.sh)
REGLAGES_NOMS="JOUER_FP8 DUREE_MAX_MIN MBT MNS HOTE_GIO SHM_MIN_GIO MEMOIRE_MIN_GIO PREFIXE_ATTENDU PREFIXE_BLOQUANT ARRET_P95_S CHAUFFE_MIN_S CHAUFFE_MAX_S STABILITE_S FENETRE_S VIDAGE_MAX_S FACTEUR_REFLEXION ROBOT ROBOTS_IA BENCH_S N_CALME CONCURRENCE CARTE DEBITS_BASE DEBITS_MOTEUR DEBITS_FP8 DEBITS_MTP N_ENREGISTRE N_CALME_FP8 CONCURRENCE_CALME N_ACCORD CAPACITE_PALIERS FOURNISSEURS_REPLI REJEU_MAX_S"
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
    journal "capacité des robots (en fond, pendant le démarrage de la base) : paliers $CAPACITE_PALIERS appels/s, d'abord openai seul"
    ( r=0
      py -m charge.capacite_robots --paliers "$CAPACITE_PALIERS" --plafond-usd 0.20 ${CAPACITE_URL:+--url "$CAPACITE_URL"} \
        --sortie "$SEANCE/capacite-openai.json" > "$SEANCE/capacite-robots.log" 2>&1 || r=1
      # si openai seul ne tient pas le plus haut palier à 99 %, la liste de fournisseurs (même modèle, même prix)
      if ! py -c "import json,sys; p=json.load(open('$SEANCE/capacite-openai.json'))['paliers'][-1]; sys.exit(0 if p['envoyes'] and p['reussis']/p['envoyes']>=0.99 else 1)" 2>/dev/null; then
        py -m charge.capacite_robots --paliers "$CAPACITE_PALIERS" --plafond-usd 0.10 --fournisseur "$FOURNISSEURS_REPLI" \
          ${CAPACITE_URL:+--url "$CAPACITE_URL"} --sortie "$SEANCE/capacite-repli.json" >> "$SEANCE/capacite-robots.log" 2>&1 || r=1
      fi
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
  choix=$(py -m charge.marches_outils robots "$SEANCE/capacite-robots.json" "$haut")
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
action_calme90() {       # le rejeu au calme de 90 tâches (descriptif)
  local d="$1"
  calme "$d/calme" "$N_CALME_FP8" "$CONCURRENCE_CALME" || return 1
  journal "fp8 : calme de $N_CALME_FP8 : $(py -m charge.marches_outils calme "$d/calme")"
}
action_spec_avant() { curl -s "http://127.0.0.1:$PORT_VLLM/metrics" > "$1/metrics-avant.prom"; }
apres_mtp() {
  local d="$1"
  curl -s "http://127.0.0.1:$PORT_VLLM/metrics" > "$d/metrics-apres.prom"
  py -m charge.marches_outils spec "$d/metrics-avant.prom" "$d/metrics-apres.prom" > "$d/spec.json"
  journal "mtp : acceptation pendant les paliers : $(cat "$d/spec.json")"
}

# ------------------------------------------------------------------------------------------- 1 à 3
PALIERS_EN_PLUS=()
ARGS_EN_PLUS=()
# la capacité des robots se mesure pendant le démarrage de la base ; on l'attend avant le premier palier
action_capacite() { attendre_capacite; robots_pour "$DEBITS_BASE"; }
# Le gabarit doit agir dès la base (09/11 : il n'agissait pas, préfixe de 3 545 tokens) : le contrôle commun arrête la
# marche ; ici, toute la séance s'arrête, puisque chaque marche se compare à la base (PREFIXE_BLOQUANT=0 : on continue).
marche 1 base gemma-figes 1 "$DEBITS_BASE" prefixe capacite sante enregistrer
if [ -f "$ETAPES/m1-prefixe.echec" ]; then
  journal "ARRÊT DE LA SÉANCE : le gabarit n'agit pas à la base ; rien d'autre n'est joué (voir m1-base/prefixe.json)"
  attendre_capacite
  py -m charge.marches_outils resume "$SEANCE" "$PREFIXE_ATTENDU" "m1-base:base"
  terminer_seance "arrêt : gabarit inactif"; exit 1
fi
robots_pour "$DEBITS_MOTEUR"
ARGS_EN_PLUS=("${ARGS_MOTEUR[@]}")
# La référence du MTP (accord glouton, témoin, preuve par le rejeu) : la marche juste avant lui.
if [ "$JOUER_FP8" = 1 ]; then REF_ACCORD="$SEANCE/m3-fp8"; REF_CONFIG=fp8; ACTIONS_M2=(sante)
else REF_ACCORD="$SEANCE/m2-moteur"; REF_CONFIG=moteur; ACTIONS_M2=(sante accord temoin); fi
fait m2 || vider_cache_compilation 2
marche 2 moteur gemma-figes 1 "$DEBITS_MOTEUR" "${ACTIONS_M2[@]}"
if [ -f "$ETAPES/m2.echec" ] && grep -q "ne démarre pas" "$ETAPES/m2.echec"; then
  journal "moteur : le service « video » 0 ne démarre pas ; relance sans cache de compilation (VLLM_DISABLE_COMPILE_CACHE=1)"
  rm -f "$ETAPES/m2.echec"; mv "$SEANCE/m2-moteur/service" "$SEANCE/m2-moteur/service-echec-1" 2>/dev/null
  export VLLM_DISABLE_COMPILE_CACHE=1
  marche 2 moteur gemma-figes 1 "$DEBITS_MOTEUR" "${ACTIONS_M2[@]}"
  if [ -f "$ETAPES/m2.echec" ] && grep -q "ne démarre pas" "$ETAPES/m2.echec"; then
    journal "moteur : toujours pas ; repli sur la variante --attention-backend FLASH_ATTN, sans « video » 0, pour les marches 2 à 4"
    rm -f "$ETAPES/m2.echec"; mv "$SEANCE/m2-moteur/service" "$SEANCE/m2-moteur/service-echec-2" 2>/dev/null
    ARGS_MOTEUR=("${ARGS_MOTEUR_REPLI[@]}"); ARGS_EN_PLUS=("${ARGS_MOTEUR[@]}")
    marche 2 moteur gemma-figes 1 "$DEBITS_MOTEUR" "${ACTIONS_M2[@]}"
  fi
fi
if [ "$JOUER_FP8" = 1 ]; then
  robots_pour "$DEBITS_FP8"
  ARGS_EN_PLUS=("${ARGS_MOTEUR[@]}" "${ARGS_FP8[@]}")
  fait m3 || vider_cache_compilation 3
  marche 3 fp8 gemma-figes 1 "$DEBITS_FP8" accord temoin calme90
else
  journal "marche 3 (FP8) non jouée (JOUER_FP8=0 : le 10/11, le FP8 ralentissait) ; le MTP se joue sur le moteur"
  ARGS_FP8=()
fi

# ------------------------------------------------------------------------------------------- rejeu forcé d'E3
if [ "$JOUER_FP8" != 1 ]; then
  : # sans FP8, pas de rejeu du FP8 contre la base ; la preuve du MTP, plus bas, rejoue sous le moteur
elif ! fait rejeu; then
  R="$SEANCE/rejeu"
  if [ ! -f "$REJEU_OUTIL" ]; then
    journal "rejeu forcé : outil absent ($REJEU_OUTIL) : sauté, l'enregistrement reste pour le rejouer plus tard"
    echo "outil absent" > "$ETAPES/rejeu.saute"
  elif [ ! -s "$R/conversations.jsonl" ]; then
    echouer rejeu "pas d'enregistrement de la base"
  elif ! ninja_pour_le_rejeu; then
    echouer rejeu "ninja introuvable dans l'environnement du rejeu"
  else
    journal "rejeu forcé (service arrêté, carte entière) : base ×2, lot de 1, découpage 8192, FP8"
    ok=1
    # L'outil exige des appels consécutifs par conversation ; la séance n'écrit pas un appel en échec : chaque
    # conversation est gardée jusqu'à son premier trou (conversations-rejeu.jsonl).
    py - "$R/conversations.jsonl" "$R/conversations-rejeu.jsonl" <<'EOF2' | while read -r l; do journal "rejeu : $l"; done
import json, sys
src, dst = sys.argv[1:]
L = [json.loads(l) for l in open(src) if l.strip()]
tete, appels = L[0], [x for x in L[1:] if x.get("type") == "appel"]
par = {}
for x in sorted(appels, key=lambda x: (x["conv"], x["appel"])):
    par.setdefault(x["conv"], []).append(x)
garde, coupes = [], 0
for c, xs in par.items():
    for k, x in enumerate(xs):
        if x["appel"] != k:
            coupes += len(xs) - k
            break
        garde.append(x)
with open(dst, "w") as f:
    f.write(json.dumps(tete, ensure_ascii=False) + "\n")
    for x in garde:
        f.write(json.dumps(x) + "\n")
print(f"{len(garde)} appels de {len(par)} conversations gardés, {coupes} écartés après un appel manquant")
EOF2
    for p in "base 32 base-a.jsonl" "base 32 base-b.jsonl" "base 1 base-lot1.jsonl --n 50" \
             "base-decoupe 32 base-decoupe.jsonl" "fp8 32 fp8.jsonl"; do
      set -- $p; c=$1 l=$2 s=$3; shift 3
      actif
      ( while true; do actif; sleep 60; done ) & veille=$!
      rm -f "$R/$s"
      timeout "$REJEU_MAX_S" "${REJEU_CMD[@]}" rejouer --entree "$R/conversations-rejeu.jsonl" \
        --config "$c" --lot "$l" "$@" --sortie "$R/$s" >> "$R/rejeu.log" 2>&1
      # code 1 avec une sortie : des appels n'ont pas rendu la trace exacte (l'outil le compte) ; ce n'est pas un échec
      if [ -s "$R/$s" ]; then journal "rejeu : $s fait ($(tail -1 "$R/rejeu.log" | cut -c1-120))"
      else ok=0; journal "rejeu : $s en échec ($(tail -1 "$R/rejeu.log" | cut -c1-200))"; fi
      kill "$veille" 2>/dev/null
    done
    "${REJEU_CMD[@]}" juger --base "$R/base-a.jsonl" --candidat "$R/fp8.jsonl" \
      --bruit "$R/base-b.jsonl" "$R/base-lot1.jsonl" "$R/base-decoupe.jsonl" --sortie "$R/verdict-fp8.json" >> "$R/rejeu.log" 2>&1 \
      && cp "$R/verdict-fp8.json" "$R/comparaison.json" && journal "rejeu : verdict FP8 : $(head -c 400 "$R/verdict-fp8.json" | tr -d '\n')"
    if [ "$ok" = 1 ] && [ -f "$R/verdict-fp8.json" ]; then marquer rejeu; else echouer rejeu "voir rejeu/rejeu.log"; fi
  fi
fi

# ------------------------------------------------------------------------------------------- 4. MTP
robots_pour "$DEBITS_MTP"
ARGS_EN_PLUS=("${ARGS_MOTEUR[@]}" ${ARGS_FP8[@]+"${ARGS_FP8[@]}"} "${ARGS_MTP[@]}")
fait m4 || vider_cache_compilation 4
marche 4 mtp gemma-figes 1 "$DEBITS_MTP" spec_avant accord
if [ -f "$ETAPES/m4.echec" ] && grep -q "ne démarre pas" "$ETAPES/m4.echec"; then
  journal "mtp : le service ne démarre pas ; relance avec --attention-backend FLASH_ATTN (même moteur pour la cible et le brouillon)"
  rm -f "$ETAPES/m4.echec"
  mv "$SEANCE/m4-mtp/service" "$SEANCE/m4-mtp/service-echec" 2>/dev/null
  ARGS_EN_PLUS+=(--attention-backend FLASH_ATTN)
  marche 4 mtp gemma-figes 1 "$DEBITS_MTP" spec_avant accord
fi

# ------------------------------------------------------------------------------------------- la preuve du MTP (E3 v11)
# Le rejeu refuse le décodage spéculatif : on rejoue, sous la configuration de référence (le moteur, ou le FP8 s'il est
# joué), les tokens choisis par le MTP, puis on lit, à chaque premier désaccord glouton, l'écart de la référence entre
# son premier choix et le token du MTP (arrondis, ou défaut franc).
if ! fait rejeu-mtp && [ -f "$REJEU_OUTIL" ] && [ -s "$SEANCE/m4-mtp/accord.jsonl" ] && [ -s "$REF_ACCORD/accord.jsonl" ] \
   && { ninja_pour_le_rejeu || { echouer rejeu-mtp "ninja introuvable dans l'environnement du rejeu"; false; }; }; then
  R="$SEANCE/rejeu"; actif
  ( while true; do actif; sleep 60; done ) & veille=$!
  journal "preuve du MTP (service arrêté) : vers-rejeu, rejouer --config $REF_CONFIG sur les tokens du MTP, marges"
  if "${REJEU_CMD[@]}" vers-rejeu --enregistrement "$R/conversations.jsonl" --accord "$SEANCE/m4-mtp/accord.jsonl" \
       --sortie "$R/mtp-tokens.jsonl" >> "$R/rejeu.log" 2>&1 \
     && { rm -f "$R/ref-sur-mtp.jsonl"; timeout "$REJEU_MAX_S" "${REJEU_CMD[@]}" rejouer --entree "$R/mtp-tokens.jsonl" \
            --config "$REF_CONFIG" --lot 32 --sortie "$R/ref-sur-mtp.jsonl" >> "$R/rejeu.log" 2>&1; [ -s "$R/ref-sur-mtp.jsonl" ]; } \
     && "${REJEU_CMD[@]}" marges --rejeu "$R/ref-sur-mtp.jsonl" --reference "$REF_ACCORD/accord.jsonl" \
            --candidat "$SEANCE/m4-mtp/accord.jsonl" --sortie "$R/marges-mtp.json" >> "$R/rejeu.log" 2>&1; then
    marquer rejeu-mtp; journal "preuve du MTP : $(head -c 400 "$R/marges-mtp.json" | tr -d '\n')"
  else
    echouer rejeu-mtp "voir rejeu/rejeu.log ($(tail -1 "$R/rejeu.log" | cut -c1-160))"
  fi
  kill "$veille" 2>/dev/null
fi

# ------------------------------------------------------------------------------------------- 5. fin
py -m charge.marches_outils resume "$SEANCE" "$PREFIXE_ATTENDU" "m1-base:base,m2-moteur:moteur video 0,$( [ "$JOUER_FP8" = 1 ] && echo "m3-fp8:cache FP8," )m4-mtp:MTP$( [ "$JOUER_FP8" = 1 ] || echo " (sans FP8)" )"
journal "résumé : $(tr '\n' ' ' < "$SEANCE/resume.txt" | cut -c1-800)"
terminer_seance "résumé dans $SEANCE/resume.txt"
