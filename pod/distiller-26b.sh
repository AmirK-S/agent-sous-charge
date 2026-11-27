#!/usr/bin/env bash
# Distiller le 31B dans le 26B-A4B (banc/distillation-26b.md), côté machine louée : une H100 SXM 80 Go, l'image
# ghcr.io/amirk-s/agent-sous-charge-gpu (vLLM 0.32, /workspace/venv). Lancée depuis le Mac par
#   bash pod/essai-h100-mac.sh --script pod/distiller-26b.sh --loueur … --id … --hote … --nom distillation-26b-<date>
# (répétition à sec : pod/distiller-26b-a-sec.sh). Étapes reprenables (fait/marquer/echouer) : relancer la même commande
# saute ce qui est fait. Rien d'officiel : tâches de développement seulement ; le test se joue une fois, plus tard.
#
#   (a) le 31B, pile finale sans l'hôte (gabarit des outils figés, MTP à 3 avec disable_eagle_block_drop, 4 096 × 64, FP8 à
#       la volée ; c'est le service des 331/360) : contrôle du préfixe ; sa qualité au calme de référence sur cette machine
#       (développement × 4 passages = 360, graine 2026, robot IA, textes complets) ; puis N_DONNEES conversations de
#       développement à CONCURRENCE_DONNEES à la fois, graine GRAINE_DONNEES (jamais 2026 ni l'officielle), textes complets ;
#   (b) export (outils/distillation_donnees.py : réussies, sans action grave, tâches réservées hors jeu, graines contrôlées)
#       et vérification du gabarit sur le /tokenize du 31B encore servi (bloquante) ;
#   (c) entraînement LoRA BF16 du 26B (pod/distiller_26b.py ; la carte libérée ; durée bornée) ;
#   (d) fusion de l'adaptateur dans des copies des fichiers d'origine (hors du dossier de la séance : 52 Go) ;
#   (e) service du 26B fusionné comme le 26B des 297/360 (gabarit, MTP du 26B à 3, rétention 32, FP8 à la volée) ;
#   (f) sa qualité au calme (360, graine 2026, textes complets), l'acceptation du MTP ; puis le témoin, le 26B d'origine
#       servi de même sur la même machine (TEMOIN_26=1) ; et si la règle des −3 points est ratée, le distillé en BF16
#       (QUALITE_BF16_SI_ECHEC=1) pour savoir si le FP8 à la volée mange le gain ;
#   (g) résumé (resume.json, resume.txt), FIN.
set -uo pipefail

ICI="$(cd "$(dirname "$0")" && pwd)"
DEPOT="$(cd "$ICI/.." && pwd)"
W="${W:-/workspace}"
SEANCE="${SEANCE:-$W/seance}"
ETAPES="$SEANCE/etapes"
VTAU="${VTAU:-$W/venv-tau}"
MODELES=gemma                               # le 31B d'abord ; le 26B se télécharge en fond pendant (a)
NOM_SEANCE="${NOM_SEANCE:-distillation-26b}"
DUREE_MAX_MIN="${DUREE_MAX_MIN:-420}"       # 3 h 30 à 5 h prévues (banc/distillation-26b.md § 6) ; minuterie à 7 h
A_SEC="${A_SEC:-0}"
MODELE_TEST="${MODELE_TEST:-}"
MANIFESTE_BLOQUANT="${MANIFESTE_BLOQUANT:-1}"
ATTENTE_COPIE_MIN="${ATTENTE_COPIE_MIN:-20}"
PORT_VLLM="${PORT_VLLM:-8000}"
PORT_MCP="${PORT_MCP:-8765}"
CARTE="${CARTE:-nvidia-smi}"
# (a) les données du 31B
N_DONNEES="${N_DONNEES:-3400}"; CONCURRENCE_DONNEES="${CONCURRENCE_DONNEES:-64}"; GRAINE_DONNEES="${GRAINE_DONNEES:-7300101}"
N_QUALITE="${N_QUALITE:-360}"; CONCURRENCE_QUALITE="${CONCURRENCE_QUALITE:-16}"   # développement × 4 passages
GRAINE_QUALITE=2026                         # la graine de toutes les qualités au calme : jamais une variable
HOTE_31="${HOTE_31:-0}"                     # 1 : le 31B avec l'hôte (400 Gio, machine de 500 Gio et plus)
# (b) l'export
RESERVER="${RESERVER:-3}"; MIN_DONNEES="${MIN_DONNEES:-1000}"; ECHANTILLON_GABARIT="${ECHANTILLON_GABARIT:-30}"
# (c) l'entraînement
EPOQUES="${EPOQUES:-2}"; RANG="${RANG:-32}"; ALPHA="${ALPHA:-32}"; LR="${LR:-1e-4}"; ACCUMULATION="${ACCUMULATION:-16}"
CIBLES="${CIBLES:-attention+mlp}"; MAX_LONGUEUR="${MAX_LONGUEUR:-16384}"; DUREE_ENTRAINEMENT_MIN="${DUREE_ENTRAINEMENT_MIN:-200}"
# (f) la qualité du 26B
TEMOIN_26="${TEMOIN_26:-1}"; QUALITE_BF16_SI_ECHEC="${QUALITE_BF16_SI_ECHEC:-1}"; SEUIL_POINTS="${SEUIL_POINTS:--3}"
ROBOT="${ROBOT:-ia}"; ROBOTS_IA="${ROBOTS_IA:-0}"; ROBOT_IA_JSON="${ROBOT_IA_JSON:-}"   # le robot des 297 et 331/360
# outils des marches (pod/marches-commun.sh) : l'hôte n'est servi qu'avec HOTE_31=1
HOTE_GIO="${HOTE_GIO:-400}"; SHM_MIN_GIO="${SHM_MIN_GIO:-420}"; MEMOIRE_MIN_GIO="${MEMOIRE_MIN_GIO:-500}"
PREFIXE_ATTENDU="${PREFIXE_ATTENDU:-5568}"; PREFIXE_BLOQUANT="${PREFIXE_BLOQUANT:-1}"; BENCH_S="${BENCH_S:-180}"
VARIANTE="${VARIANTE:-maxi}"   # l'agent du déploiement visé (16/11 : maxi = allégé + rigueur) ; « aucune » = la référence
REGLAGES_NOMS="VARIANTE DUREE_MAX_MIN N_DONNEES CONCURRENCE_DONNEES GRAINE_DONNEES N_QUALITE CONCURRENCE_QUALITE HOTE_31 RESERVER MIN_DONNEES EPOQUES RANG ALPHA LR ACCUMULATION CIBLES MAX_LONGUEUR DUREE_ENTRAINEMENT_MIN TEMOIN_26 QUALITE_BF16_SI_ECHEC SEUIL_POINTS ROBOT ROBOTS_IA ROBOT_IA_JSON CARTE"
# shellcheck source=reglages-seance.sh
source "$ICI/reglages-seance.sh"
unset MODELE_26 QUANTIFICATION_26
export BANQUE_VARIANTE="$VARIANTE"   # le serveur MCP du banc, les consignes et l'enchaînement des lectures
export FICHIER_ACTIVITE="${FICHIER_ACTIVITE:-$W/activite}"
mkdir -p "$ETAPES"
rm -f "$SEANCE/FIN" "$SEANCE/COPIE_OK"
PERIODE_ACTIF_S="${PERIODE_ACTIF_S:-30}"

MTP_DEPOT="google/gemma-4-31B-it-assistant"; MTP_REVISION="627c5ec1458b9086b841a91e0512fd31fd2fbbf1"
MTP26_DEPOT="google/gemma-4-26B-A4B-it-assistant"; MTP26_REVISION="6e5aaaf4c42b98394530b8fda2e95cadd65c151c"
SPEC_31="{\"method\":\"mtp\",\"model\":\"$MTP_DEPOT\",\"revision\":\"$MTP_REVISION\",\"num_speculative_tokens\":3,\"disable_eagle_block_drop\":true}"
SPEC_26="{\"method\":\"mtp\",\"model\":\"$MTP26_DEPOT\",\"revision\":\"$MTP26_REVISION\",\"num_speculative_tokens\":3,\"disable_eagle_block_drop\":true}"
ARGS_MOTEUR=(--limit-mm-per-prompt '{"image":0,"audio":0,"video":0}')
REGLAGE=(--max-num-batched-tokens 4096 --max-num-seqs 64)

# Avant tout service : la graine des données ne peut être ni celle des qualités, ni l'officielle (l'export le revérifie,
# conversation par conversation ; ici, rien ne se paie pour des données refusées ensuite).
garde=$(PYTHONPATH="$DEPOT" "$VTAU/bin/python" - "$GRAINE_DONNEES" "$DEPOT/banc/graine-officielle.txt" <<'EOF'
import hashlib, os, sys
g, f = sys.argv[1], sys.argv[2]
if not g.isdigit():
    print(f"graine des données {g!r} : un entier attendu")
elif int(g) == 2026:
    print("graine des données = 2026, la graine des qualités au calme")
elif os.path.exists(f) and hashlib.sha256(g.encode()).hexdigest() == open(f).read().strip():
    print("graine des données = la graine officielle")
EOF
)
if [ -n "$garde" ]; then   # avant l'installation et les 62 Go du 31B ; FIN : le Mac copie, puis détruit la machine
  echo "$(date -u +%Y-%m-%dT%H:%M:%SZ) séance : ARRÊT : $garde (GRAINE_DONNEES) : aucune donnée ne serait gardée" | tee -a "$SEANCE/seance.log"
  touch "$SEANCE/FIN"; exit 1
fi
# shellcheck source=marches-commun.sh
source "$ICI/marches-commun.sh"
journal "distillation : $N_DONNEES conversations du 31B (graine $GRAINE_DONNEES, $CONCURRENCE_DONNEES à la fois), $RESERVER tâches réservées par scénario, LoRA rang $RANG alpha $ALPHA ($CIBLES), $EPOQUES époques, $DUREE_ENTRAINEMENT_MIN min au plus"

DONNEES="$SEANCE/donnees"                       # le jeu d'entraînement (≈ 150 Mo : copié vers le Mac, hors du Bureau)
ENTR="$SEANCE/entrainement"                  # journal et adaptateur (≈ 150 Mo)
SNAP26="$HF_HOME/hub/models--google--gemma-4-26B-A4B-it/snapshots/$(revision gemma26)"
FUSION="${FUSION:-$(dirname "$HF_HOME")/gemma-4-26B-A4B-distille}"   # 52 Go, sur le disque de la machine seulement
PY_ENTRAINEMENT="${PY_ENTRAINEMENT:-$W/venv/bin/python}"; SIMULER=()
[ "$A_SEC" = 1 ] && { PY_ENTRAINEMENT="$VTAU/bin/python"; SIMULER=(--simuler); }
CACHE_VLLM="${VLLM_CACHE_ROOT:-$( [ "$A_SEC" = 1 ] && echo "$W/vllm-cache" || echo "$HOME/.cache/vllm")}"
vider_cache_compilation() {
  local c="$CACHE_VLLM/torch_compile_cache/torch_aot_compile"
  [ -d "$c" ] && { journal "cache de compilation AOT vidé avant $1"; rm -rf "$c"; }
  return 0
}
disque_libre_go() { [ -n "${DISQUE_LIBRE_GO:-}" ] && { echo "$DISQUE_LIBRE_GO"; return; }
  df -Pk "$(dirname "$FUSION")" 2>/dev/null | awk 'NR==2 {print int($4 / 1048576)}'; }
journal "disque libre près des poids : $(disque_libre_go) Go (31B 62 Go, 26B 52 Go, fusionné 52 Go, têtes MTP 2 Go)"

# ------------------------------------------------------------------------------------------- 0. têtes MTP, 26B en fond
if ! fait poids-mtp; then
  journal "téléchargement de la tête MTP du 31B $MTP_DEPOT @ $MTP_REVISION"
  if "$W/venv/bin/hf" download "$MTP_DEPOT" --revision "$MTP_REVISION" > "$SEANCE/hf-mtp.log" 2>&1; then marquer poids-mtp
  else echouer poids-mtp "téléchargement (voir hf-mtp.log) : le 31B démarrera sans sa tête MTP et échouera"; fi
fi
FOND26=""
if ! fait poids-gemma26 || ! fait poids-mtp26; then
  journal "téléchargement en fond du 26B @ $(revision gemma26) et de sa tête MTP @ $MTP26_REVISION"
  ( fait poids-gemma26 || { "$W/venv/bin/hf" download google/gemma-4-26B-A4B-it --revision "$(revision gemma26)" > "$SEANCE/hf-gemma26.log" 2>&1 && marquer poids-gemma26; }
    fait poids-mtp26 || { "$W/venv/bin/hf" download "$MTP26_DEPOT" --revision "$MTP26_REVISION" > "$SEANCE/hf-mtp26.log" 2>&1 && marquer poids-mtp26; } ) &
  FOND26=$!
fi
attendre_26() {
  [ -n "$FOND26" ] && { journal "attente du téléchargement du 26B"; while kill -0 "$FOND26" 2>/dev/null; do actif; sleep "$PERIODE_ACTIF_S"; done; wait "$FOND26"; FOND26=""; }
  fait poids-gemma26 && fait poids-mtp26
}

# ------------------------------------------------------------------------------------------- les actions des marches
calme_complet() {   # <dossier> <n> <à la fois> <graine> : développement, robot de la séance, textes de toutes les conversations
  local d="$1" n="$2" k="$3" g="$4"
  rm -rf "$d"; mkdir -p "$d"    # une reprise rejoue tout : jamais un journal neuf avec des textes d'avant
  GRAINE="$g" PARTIE=dev TEXTES="$d/textes.jsonl" calme "$d" "$n" "$k" --part-textes 1 || return 1
  journal "$(basename "$(dirname "$d")")/$(basename "$d") : $(py -m charge.marches_outils calme "$d")"
}
action_qualite() { calme_complet "$1/qualite" "$N_QUALITE" "$CONCURRENCE_QUALITE" "$GRAINE_QUALITE"; }
action_donnees() {
  journal "31B : $N_DONNEES conversations de développement, graine $GRAINE_DONNEES, $CONCURRENCE_DONNEES à la fois"
  calme_complet "$1/donnees" "$N_DONNEES" "$CONCURRENCE_DONNEES" "$GRAINE_DONNEES"
}
action_export() {
  local A_SEC_EXPORT=(); [ "$A_SEC" = 1 ] && A_SEC_EXPORT=(--a-sec)
  rm -rf "$DONNEES"
  py -m outils.distillation_donnees exporter --journal "$1/donnees/journal.jsonl" --textes "$1/donnees/textes.jsonl" \
    --sortie "$DONNEES" --reserver "$RESERVER" --variante "$VARIANTE" ${A_SEC_EXPORT[@]+"${A_SEC_EXPORT[@]}"} > "$SEANCE/export.log" 2>&1 \
    || { journal "export : ÉCHEC ($(tail -2 "$SEANCE/export.log" | tr '\n' ' '))"; return 1; }
  journal "export : $(tail -1 "$SEANCE/export.log")"
  local n; n=$(py -c "import json; print(json.load(open('$DONNEES/manifeste.json'))['gardees'])")
  if [ "$n" -lt "$MIN_DONNEES" ]; then journal "export : $n conversations gardées < $MIN_DONNEES (MIN_DONNEES) : arrêt"; return 1; fi
  if [ "$A_SEC" = 1 ]; then journal "vérification du gabarit : simulée (le faux agent n'a pas le gabarit de Gemma)"; return 0; fi
  py -m outils.distillation_donnees verifier --donnees "$DONNEES" --url "http://127.0.0.1:$PORT_VLLM" --modele "$ID" \
    --echantillon "$ECHANTILLON_GABARIT" --journal "$1/donnees/journal.jsonl" > "$SEANCE/gabarit.log" 2>&1
  local r=$?
  journal "vérification du gabarit sur le /tokenize du 31B : $(tail -1 "$SEANCE/gabarit.log")"
  [ "$r" = 0 ] || journal "ARRÊT : les tokens rendus par le serveur diffèrent des nôtres ($DONNEES/gabarit.json) : données fausses"
  return "$r"
}
action_spec_avant() { curl -s "http://127.0.0.1:$PORT_VLLM/metrics" > "$1/metrics-avant.prom"; }
spec_apres() {
  [ -f "$1/metrics-avant.prom" ] || return 0
  curl -s "http://127.0.0.1:$PORT_VLLM/metrics" > "$1/metrics-apres.prom"
  py -m charge.marches_outils spec "$1/metrics-avant.prom" "$1/metrics-apres.prom" > "$1/spec.json"
  journal "$(basename "$1") : acceptation du MTP : $(tr -d '\n' < "$1/spec.json" | cut -c1-200)"
}
apres_g31() { spec_apres "$1"; }; apres_g26-distille() { spec_apres "$1"; }; apres_g26-base() { spec_apres "$1"; }
apres_g26-distille-bf16() { spec_apres "$1"; }
quantification_26() {   # le FP8 à la volée doit couvrir les experts (remarque d'E1, séance « folie »)
  local q; q=$(grep -iE "quantiz" "$1/service/vllm.log" 2>/dev/null | grep -iE "layer|expert|moe" | head -2 | cut -c1-200 | tr '\n' ' ')
  journal "$(basename "$1") : place : $(grep -hoE "Model loading took [0-9.]+ GiB|Available KV cache memory: [0-9.]+ GiB" "$1/service/vllm.log" 2>/dev/null | sort -u | tr '\n' ';') ; FP8 : ${q:-aucune ligne « Quantizing »}"
}

# ------------------------------------------------------------------------------------------- (a) et (b) : le 31B
ARGS_EN_PLUS=("${ARGS_MOTEUR[@]}" --speculative-config "$SPEC_31")
# la marche est marquée faite même si une action a échoué (-paliers) : sans données exportées, on la reprend ; seules les
# actions qui ne sont pas faites se rejouent (le 31B est resservi pour la vérification du gabarit)
rouvrir() {   # rouvrir <n°> <action indispensable> : marche faite sans elle → rouverte (relevé du MTP compris)
  if fait "m$1" && ! fait "m$1-$2"; then
    rm -f "$ETAPES/m$1.fait" "$ETAPES/m$1-spec_avant.fait"; journal "reprise : la marche $1 est rouverte ($2 non fait)"
  fi
}
rouvrir 1 export
marche 1 g31 gemma-figes "$HOTE_31" "-" prefixe spec_avant qualite donnees export -paliers
if ! fait m1-export; then
  journal "ARRÊT : pas de données d'entraînement (étapes en échec : $(cd "$ETAPES" && ls ./*.echec 2>/dev/null | tr '\n' ' '))"
  kill "$FOND26" 2>/dev/null; terminer_seance "données absentes"; exit 1
fi

# ------------------------------------------------------------------------------------------- (c) entraînement
if ! fait entrainement; then
  if ! attendre_26; then
    echouer entrainement "poids du 26B absents (voir hf-gemma26.log)"; terminer_seance "poids du 26B absents"; exit 1
  fi
  servir_arreter || { echouer entrainement "la carte n'est pas libre"; terminer_seance "carte occupée"; exit 1; }
  rm -rf "$ENTR"; mkdir -p "$ENTR"; actif
  journal "entraînement : $(py -c "import json; m=json.load(open('$DONNEES/manifeste.json')); print(m['gardees'], 'conversations,', m['cibles'], 'sorties du 31B')") ; LoRA rang $RANG, $EPOQUES époques, $DUREE_ENTRAINEMENT_MIN min au plus"
  ( if [ "$A_SEC" = 1 ] && [ -f "$W/faux-echec-entrainement" ]; then rm -f "$W/faux-echec-entrainement"; echo "échec simulé"; exit 1; fi
    PYTORCH_CUDA_ALLOC_CONF=expandable_segments:True HF_HUB_OFFLINE=1 PYTHONPATH="$DEPOT" "$PY_ENTRAINEMENT" "$ICI/distiller_26b.py" entrainer \
      --donnees "$DONNEES/donnees.jsonl" --modele "$SNAP26" --sortie "$ENTR" --controle "$DONNEES/jetons-controle.json" --rang "$RANG" --alpha "$ALPHA" \
      --cibles "$CIBLES" --epoques "$EPOQUES" --lr "$LR" --accumulation "$ACCUMULATION" --max-longueur "$MAX_LONGUEUR" \
      --duree-max-min "$DUREE_ENTRAINEMENT_MIN" ${SIMULER[@]+"${SIMULER[@]}"} ) > "$SEANCE/entrainement.log" 2>&1 &
  p=$!
  while kill -0 "$p" 2>/dev/null; do actif; sleep "$PERIODE_ACTIF_S"; done
  if wait "$p" && [ -s "$ENTR/adaptateur.safetensors" ]; then
    marquer entrainement
    journal "entraînement : $(py -c "
import json
L = [json.loads(x) for x in open('$ENTR/entrainement.jsonl')]
v = [x['perte'] for x in L if x['evenement'] == 'validation']; f = [x for x in L if x['evenement'] == 'fin'][-1]
p = [x for x in L if x['evenement'] == 'pas']
print(f\"{f['pas']} pas, {f.get('minutes')} min ; perte de validation {v} ; {p[-1].get('tokens_par_s')} tokens/s ; mémoire max {p[-1].get('memoire_max_gio')} Gio\")" 2>&1)"
  else
    echouer entrainement "voir entrainement.log : $(tail -3 "$SEANCE/entrainement.log" | tr '\n' ' ' | cut -c1-300)"
    terminer_seance "entraînement en échec"; exit 1
  fi
fi

# ------------------------------------------------------------------------------------------- (d) fusion
if ! fait fusion; then
  libre=$(disque_libre_go)
  if [ "${libre:-0}" -lt 60 ]; then
    journal "fusion : $libre Go libres < 60 : le 31B (fini) est effacé du disque"
    rm -rf "$HF_HOME/hub/models--google--gemma-4-31B-it"; libre=$(disque_libre_go)
  fi
  if [ "${libre:-0}" -lt 60 ]; then echouer fusion "disque : $libre Go libres < 60"; terminer_seance "disque plein"; exit 1; fi
  rm -rf "$FUSION"; actif
  ( HF_HUB_OFFLINE=1 PYTHONPATH="$DEPOT" "$PY_ENTRAINEMENT" "$ICI/distiller_26b.py" fusionner --modele "$SNAP26" --adaptateur "$ENTR" \
      --sortie "$FUSION" ${SIMULER[@]+"${SIMULER[@]}"} ) > "$SEANCE/fusion.log" 2>&1 &
  p=$!
  while kill -0 "$p" 2>/dev/null; do actif; sleep "$PERIODE_ACTIF_S"; done
  if wait "$p"; then
    cp "$FUSION/fusion.json" "$SEANCE/fusion.json" 2>/dev/null
    marquer fusion; journal "fusion : $(tail -1 "$SEANCE/fusion.log")"
  else
    echouer fusion "voir fusion.log : $(tail -2 "$SEANCE/fusion.log" | tr '\n' ' ' | cut -c1-300)"; terminer_seance "fusion en échec"; exit 1
  fi
fi

# ------------------------------------------------------------------------------------------- (e) et (f) : le 26B
ARGS_EN_PLUS=("${ARGS_MOTEUR[@]}" --speculative-config "$SPEC_26" --prefix-cache-retention-interval 32)
rouvrir 2 qualite
fait m2 || vider_cache_compilation "le 26B distillé"
( export MODELE_26="$FUSION"; marche 2 g26-distille gemma26-figes 0 "-" prefixe spec_avant qualite -paliers )
quantification_26 "$SEANCE/m2-g26-distille"
if [ "$TEMOIN_26" = 1 ]; then
  rouvrir 3 qualite
  fait m3 || vider_cache_compilation "le témoin"
  marche 3 g26-base gemma26-figes 0 "-" prefixe spec_avant qualite -paliers
fi
ecart_points() { py -c "
from outils.distillation_donnees import qualite, ecart
e = ecart(qualite('$SEANCE/m1-g31/qualite'), qualite('$1'))
print('' if e is None else e['points'])"; }
if [ "$QUALITE_BF16_SI_ECHEC" = 1 ] && fait m2-qualite; then
  pts=$(ecart_points "$SEANCE/m2-g26-distille/qualite")
  if [ -n "$pts" ] && py -c "import sys; sys.exit(0 if $pts < $SEUIL_POINTS else 1)"; then
    journal "26B distillé : $pts points sous le 31B (< $SEUIL_POINTS) : le même en BF16, pour voir si le FP8 à la volée mange le gain"
    rouvrir 4 qualite
    fait m4 || vider_cache_compilation "le distillé en BF16"
    ( export MODELE_26="$FUSION" QUANTIFICATION_26=aucune; marche 4 g26-distille-bf16 gemma26-figes 0 "-" spec_avant qualite -paliers )
  fi
fi

# ------------------------------------------------------------------------------------------- (g) résumé
py -m outils.distillation_donnees resumer --sortie "$SEANCE" --reference "$SEANCE/m1-g31/qualite" \
  --candidat "$SEANCE/m2-g26-distille/qualite" --temoin "$( [ -d "$SEANCE/m3-g26-base/qualite" ] && echo "$SEANCE/m3-g26-base/qualite")" \
  --bf16 "$( [ -d "$SEANCE/m4-g26-distille-bf16/qualite" ] && echo "$SEANCE/m4-g26-distille-bf16/qualite")" \
  --manifeste "$DONNEES/manifeste.json" --entrainement "$ENTR/entrainement.jsonl" --seuil "$SEUIL_POINTS" \
  --spec "31b=$SEANCE/m1-g31/spec.json" --spec "26b_distille=$SEANCE/m2-g26-distille/spec.json" \
  --spec "26b_base=$SEANCE/m3-g26-base/spec.json" > "$SEANCE/resume.log" 2>&1
journal "résumé : $(tr '\n' ' ' < "$SEANCE/resume.txt" 2>/dev/null | cut -c1-900)"
terminer_seance "résumé dans $SEANCE/resume.txt"
