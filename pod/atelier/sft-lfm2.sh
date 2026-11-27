#!/usr/bin/env bash
# La location 1 du plan du 22/11 (banc/plan-22-11.md, étape 4 ; page : pod/page-depense-sft-lfm2.md), une seule commande de
# l'atelier (pod/atelier/sur-machine.sh, ou le pilote automatique : AUTO_SCRIPT=pod/atelier/sft-lfm2.sh), reprenable (chaque
# phase marquée dans $SEANCE/etapes ; relancer saute ce qui est fait) :
#   0. arctic-inference==0.1.1 (le proposeur « suffix » de vLLM 0.32) dans le venv de vLLM, EN FOND, borné, sans dépendances,
#      son greffon de vLLM neutralisé (entry_points.txt retiré) et vérifié : mêmes greffons et mêmes versions de vllm, torch et
#      transformers qu'avant ; suffix.fait ou suffix.incompatible (la raison), jamais attendu sans fin ;
#   1. (phase 2) la grille du contrôle technique de LFM2 brut (pod/atelier/grilles/sft-lfm2-controle.yaml : témoin sans
#      spéculation, puis suffix k = 4, 963/min, 3 instances sous MPS), le tableau, le bilan (charge.sft_lfm2 bilan) ;
#      diagnostic seulement : rien ne s'arrête sur la vitesse ; SFT_SANS_CONTROLE=1 la saute (relance du 22/11 : déjà
#      mesurée), on attend alors seulement LFM2 brut (borné, SFT_ATTENTE_CANDIDAT_MIN, 30 min) ;
#   2. (phase 3) le SFT : corpus envoyé par le Mac ($W/corpus-lfm2/corpus.jsonl.xz) décompressé par le module lzma de Python
#      (l'image n'a ni zstd ni xz : incident du 22/11), son sha256 contre celui de la
#      porte (charge.sft_lfm2.CORPUS_SHA256), sinon refus ; la carte libérée et vérifiée ; pod/sft_lfm2.py entrainer, borné
#      (SFT_DUREE_MIN, ramené à ce que l'échéance laisse après la qualité), sa règle de durée au premier pas ; la fusion dans des
#      copies ($W/lfm2-8b-a1b-sft, gabarit vérifié) ; candidat-lfm2-8b-a1b-sft.fait, ou .incompatible (la raison) ;
#   3. (phase 4) la qualité au calme du LFM2 entraîné (pod/atelier/qualite_calme.sh pod/atelier/configs/qualite-lfm2-sft.env :
#      360 passages, robots IA, leur coût relevé), puis la porte de poursuite (charge.sft_lfm2 porte : ≥ 310/360) ;
#   4. (phase 5) SEULEMENT si la porte passe : la grille de vitesse du LFM2 entraîné (sft-lfm2-vitesse.yaml : sans puis avec
#      suffix k = 4, 963/min puis un palier au-dessus s'il tient), le tableau, le bilan ; SFT_SANS_SUFFIX=1 (relance du
#      22/11) : sft-lfm2-vitesse-brut.yaml, sans spéculation seulement, et pas d'arctic-inference (étape 0 sautée) ;
#   5. le bilan de la séance ($SEANCE/atelier/sft/bilan.txt), puis la FERMETURE de l'atelier dès que rien ne peut plus avancer
#      (balayage sorti sans erreur, aucun autre en cours) ; sinon l'atelier reste ouvert (relancer ce script reprend).
# Le verdict sémantique (outils/qualite_semantique.py) se calcule sur le Mac après la copie, avec sa relecture à la main
# (page § 6) : il ne décide pas de la phase 5, il bloque la sélection (banc/amendement-qualite-semantique-22-11.md).
# (location 2 du 22/11, pod/page-depense-sft-lfm2-v2.md) des réglages en plus, chacun à son défaut de la location 1 :
#   SFT_CORPUS=v2           le corpus v2 (empreinte charge.sft_lfm2.CORPUS_V2_SHA256) au lieu du v1 (défaut v1) ;
#   SFT_EPOQUES=3           le nombre d'époques (défaut 1, au plus 4) ;
#   SFT_QUALITE_EPOQUES="2 3"   les époques après lesquelles la qualité au calme se mesure (défaut : la dernière seule ; la
#                           dernière toujours comprise : la porte de poursuite et la phase 5 se lisent sur elle). Avec plus
#                           d'une époque ou d'une qualité, l'entraînement sauve l'adaptateur de la fin de chaque époque
#                           (pod/sft_lfm2.py --sauver-par-epoque) ; toutes les fusions vont dans $W/lfm2-8b-a1b-sft (le candidat
#                           de toujours) : la dernière d'abord, puis chaque intermédiaire refusionnée pour sa qualité (10 s),
#                           la dernière remise avant la phase 5 ; aucun candidat de plus (charge/x30.py inchangé) ;
#   SFT_QUALITE_BRUT=1      la qualité au calme de LFM2 BRUT avant le SFT (configs/qualite-lfm2-brut.env), l'origine de
#                           la courbe, sans porte (défaut 0) ;
#   SFT_QUALITE_RESERVE_MIN  les minutes gardées par qualité après l'entraînement (défaut 50 : la location 1).
set -uo pipefail
source "$(cd "$(dirname "$0")" && pwd)/commun.sh"
export HF_HOME="${HF_HOME:-$W/hf}" HF_HUB_DISABLE_XET=1
G_C="${SFT_GRILLE_CONTROLE:-$ATELIER_ICI/grilles/sft-lfm2-controle.yaml}"
# (relance du 22/11) SFT_SANS_SUFFIX=1 : la phase 5 sans spéculation seulement (sft-lfm2-vitesse-brut.yaml) et
# arctic-inference non installé ; suffix k = 4 coupe l'ordonnancement asynchrone de vLLM 0.32 (mesures/phase2-sft-lfm2-22-11.md)
SANS_SUFFIX="${SFT_SANS_SUFFIX:-0}"
if [ "$SANS_SUFFIX" = 1 ]; then G_V="${SFT_GRILLE_VITESSE:-$ATELIER_ICI/grilles/sft-lfm2-vitesse-brut.yaml}"
else G_V="${SFT_GRILLE_VITESSE:-$ATELIER_ICI/grilles/sft-lfm2-vitesse.yaml}"; fi
CQ="${SFT_CONFIG_QUALITE:-$ATELIER_ICI/configs/qualite-lfm2-sft.env}"
BASE_C=lfm2-8b-a1b; SFT_C=lfm2-8b-a1b-sft; NOM_Q=q-lfm2-sft
# (location 2) le corpus, les époques, les qualités : contrôlés AVANT tout (une valeur fausse arrête le script, rien n'est joué)
CORPUS_V="${SFT_CORPUS:-v1}"; EPOQUES="${SFT_EPOQUES:-1}"; QUALITE_BRUT="${SFT_QUALITE_BRUT:-0}"
CORPUS_SHA=$(py -m charge.sft_lfm2 corpus "$CORPUS_V" 2>/dev/null) || { journal "sft-lfm2 : REFUS : SFT_CORPUS=$CORPUS_V inconnu ou non épinglé (v1, v2, v3 ou v4d)"; exit 2; }
EPOQUES_Q=$(py -m charge.sft_lfm2 epoques "$EPOQUES" "${SFT_QUALITE_EPOQUES:-}" 2>&1) || { journal "sft-lfm2 : REFUS : $EPOQUES_Q"; exit 2; }
case "$QUALITE_BRUT" in 0|1) ;; *) journal "sft-lfm2 : REFUS : SFT_QUALITE_BRUT vaut 0 ou 1 (pas « $QUALITE_BRUT »)"; exit 2 ;; esac
SANS_VITESSE="${SFT_SANS_VITESSE:-0}"   # (location 3) 1 : la phase 5 hors chemin
case "$SANS_VITESSE" in 0|1) ;; *) journal "sft-lfm2 : REFUS : SFT_SANS_VITESSE vaut 0 ou 1 (pas « $SANS_VITESSE »)"; exit 2 ;; esac
NQ_=$(echo $EPOQUES_Q | wc -w | tr -d ' ')
EPOQUES_DESC=$(printf '%s\n' $EPOQUES_Q | sort -rn | tr '\n' ' ')   # la dernière d'abord (fusions et qualités)
PAR_EPOQUE=0; { [ "$EPOQUES" != 1 ] || [ "$NQ_" != 1 ]; } && PAR_EPOQUE=1
CQB="${SFT_CONFIG_QUALITE_BRUT:-$ATELIER_ICI/configs/qualite-lfm2-brut.env}"; NOM_QB=q-lfm2-brut
SFT_QUALITE_RESERVE_MIN="${SFT_QUALITE_RESERVE_MIN:-50}"
SFT_DUREE_MIN="${SFT_DUREE_MIN:-120}"              # la borne de l'entraînement (page § 3)
# gardées après l'entraînement : par qualité, la fusion 10 et la qualité (50 par défaut), plus 5 de marge : 65 pour une seule
SFT_APRES_MIN="${SFT_APRES_MIN:-$(( 5 + NQ_ * (10 + SFT_QUALITE_RESERVE_MIN) ))}"
SFT_CHARGEMENT_MIN="${SFT_CHARGEMENT_MIN:-5}"      # chargement du modèle et validation initiale
SFT_BORNE_MIN_MIN="${SFT_BORNE_MIN_MIN:-40}"       # sous 40 min d'entraînement possibles, aucun SFT (pas une demi-époque)
SEUIL_Q="${SFT_SEUIL_QUALITE:-310}"; ATTENDUS_Q="${N_QUALITE:-360}"
SUFFIX_MAX_S="${SUFFIX_MAX_S:-900}"; UV="${UV:-/opt/uv/bin/uv}"
S="$AT/sft"; ENTR="$S/entrainement"; mkdir -p "$S"
CORPUS_D="$W/corpus-lfm2"; CORPUS="$CORPUS_D/corpus.jsonl"
PY_E="$W/venv/bin/python"; SIM=(); [ "$A_SEC" = 1 ] && { PY_E="$VTAU/bin/python"; SIM=(--simuler); }
B() { PYTHONPATH="$DEPOT" "$VTAU/bin/python" "${BALAYER_PY:-$ATELIER_ICI/balayer.py}" "$@"; }
nom_grille() { "$VTAU/bin/python" -c "import sys, yaml; print(yaml.safe_load(open(sys.argv[1]))['nom'])" "$1" 2>/dev/null; }
ajouter_grille() {   # ajouter_grille <yaml> : une seule fois (le nom de la grille)
  local n; n=$(nom_grille "$1") || { journal "sft-lfm2 : grille illisible ($1)"; return 2; }
  grep -qsx "nom: $n" "$AT"/grilles/*.yaml || B ajouter "$1" || { journal "sft-lfm2 : grille $n refusée"; return 2; }
}
dire_bilan() {   # dire_bilan <grille> <fichier> : le bilan d'une grille, au journal et dans un fichier
  py -m charge.sft_lfm2 bilan "$AT" "$1" > "$2" 2>&1
  while IFS= read -r l_; do journal "sft-lfm2 : BILAN $(nom_grille "$1") : $l_"; done < "$2"
}
prendre_verrou sft-lfm2 || exit 3
SNAP=$(py -m charge.x30 candidat "$BASE_C" snapshot --hf-home "$HF_HOME"); FUS=$(py -m charge.x30 candidat "$SFT_C" snapshot --hf-home "$HF_HOME")
journal "sft-lfm2 : début (LFM2 brut $SNAP ; entraîné $FUS ; borne de l'entraînement $SFT_DUREE_MIN min ; porte de poursuite $SEUIL_Q/$ATTENDUS_Q)"
journal "sft-lfm2 : corpus $CORPUS_V (${CORPUS_SHA:0:12}…) ; $EPOQUES époque(s) ; qualité après l'époque $EPOQUES_Q ; qualité de LFM2 brut $( [ "$QUALITE_BRUT" = 1 ] && echo oui || echo non) ; vitesse $( [ "$SANS_VITESSE" = 1 ] && echo "hors chemin" || echo "jouée si la porte passe") ; $SFT_APRES_MIN min gardées après l'entraînement"

# ------------------------------------------------------------------------------- 0. arctic-inference, en fond
etat_venv() {   # les greffons de vLLM et les versions qui comptent, avant et après l'installation
  "$W/venv/bin/python" -c "import json, importlib.metadata as m; print(json.dumps({'greffons': sorted(e.name for e in m.entry_points(group='vllm.general_plugins')), 'versions': {p: m.version(p) for p in ('vllm', 'torch', 'transformers')}}, sort_keys=True))"
}
installer_suffix() {
  ko_s() { echo "$1" > "$ETAPES/suffix.incompatible"; journal "SUFFIX INDISPONIBLE : $1 ; les configurations SUFFIX_K seront refusées, la séance continue"; }
  if [ "$A_SEC" = 1 ]; then
    if [ "${FAUX_SUFFIX_ECHEC:-0}" = 1 ]; then ko_s "installation simulée en échec (FAUX_SUFFIX_ECHEC=1)"; else journal "suffix : arctic-inference simulé (à sec)"; marquer suffix; fi
    return 0
  fi
  local avant apres
  avant=$(etat_venv 2>&1) || { ko_s "état du venv de vLLM illisible avant l'installation ($(printf '%s' "$avant" | tail -1 | cut -c1-160))"; return 0; }
  if ! timeout -k 10 "$SUFFIX_MAX_S" env VIRTUAL_ENV="$W/venv" UV_CACHE_DIR="$W/uv-cache-suffix" "$UV" pip install -q --no-deps "arctic-inference==0.1.1"; then
    rm -rf "$W/uv-cache-suffix"; ko_s "installation en échec ou au-delà de $SUFFIX_MAX_S s"; return 0
  fi
  rm -rf "$W/uv-cache-suffix"
  # le greffon de vLLM d'arctic-inference (s'il en déclare un) neutralisé : vLLM charge les greffons de ses points d'entrée ;
  # seule la bibliothèque arctic_inference.suffix_decoding sert (vllm/v1/spec_decode/suffix_decoding.py l. 25)
  "$W/venv/bin/python" -c "import importlib.metadata as m; d = m.distribution('arctic-inference'); print('\n'.join(str(d.locate_file(f)) for f in (d.files or []) if str(f).endswith('entry_points.txt')))" 2>/dev/null \
    | while IFS= read -r f_; do [ -n "$f_" ] && rm -f "$f_" && echo "point d'entrée retiré : $f_"; done
  apres=$(etat_venv 2>&1) || { ko_s "état du venv de vLLM illisible après l'installation"; return 0; }
  [ "$avant" = "$apres" ] || { ko_s "le venv de vLLM a changé (avant $avant ; après $apres)"; return 0; }
  "$W/venv/bin/python" -c "from arctic_inference.suffix_decoding import SuffixDecodingCache; c = SuffixDecodingCache(max_tree_depth=24, max_cached_requests=16); print('SuffixDecodingCache', type(c).__name__)" \
    || { ko_s "arctic_inference.suffix_decoding illisible (import ou construction)"; return 0; }
  "$W/venv/bin/python" -c "from vllm.utils.import_utils import has_arctic_inference; import sys; sys.exit(0 if has_arctic_inference() else 1)" \
    || { ko_s "vLLM ne voit pas arctic_inference (has_arctic_inference)"; return 0; }
  journal "suffix : arctic-inference 0.1.1 installé, greffon neutralisé, venv inchangé ($apres)"; marquer suffix
}
if [ "$SANS_SUFFIX" = 1 ]; then
  # une configuration SUFFIX_K (phase 2 jouée quand même) est alors refusée proprement, jamais attendue
  fait suffix || [ -f "$ETAPES/suffix.incompatible" ] || echo "non demandé (SFT_SANS_SUFFIX=1, relance du 22/11)" > "$ETAPES/suffix.incompatible"
  journal "sft-lfm2 : 0. arctic-inference NON installé (SFT_SANS_SUFFIX=1 : phase 5 sans spéculation seulement)"
elif ! fait suffix && [ ! -f "$ETAPES/suffix.incompatible" ] && ! { p_=$(cat "$ETAPES/suffix.pid" 2>/dev/null); [ -n "$p_" ] && kill -0 "$p_" 2>/dev/null; }; then
  ( exec 9>&-; unset X30_VERROU_TENU X30_VERROU_FD; installer_suffix; fait suffix || [ -f "$ETAPES/suffix.incompatible" ] || echo "installation interrompue sans marque" > "$ETAPES/suffix.incompatible"; rm -f "$ETAPES/suffix.pid" ) > "$S/suffix.log" 2>&1 < /dev/null &
  echo $! > "$ETAPES/suffix.pid"
  journal "sft-lfm2 : 0. arctic-inference en fond ($!)"
fi

# ------------------------------------------------------------------------------- 1. phase 2 : le contrôle technique
if [ "${SFT_SANS_CONTROLE:-0}" = 1 ]; then
  # (relance du 22/11) la phase 2 déjà mesurée à la location 1 (sft-lfm2-20261122-0356 : témoin tenu à 963, suffix k = 4
  # saturé à 963) : sautée ; on attend seulement LFM2 brut, installé en fond (candidats.sh marque toujours fait ou
  # indisponible), borné
  c=0
  journal "sft-lfm2 : 1. contrôle technique SAUTÉ (SFT_SANS_CONTROLE=1 : déjà mesuré à la location 1 du 22/11)"
  echo "sauté (SFT_SANS_CONTROLE=1) : mesuré à la location 1 du 22/11 (sft-lfm2-20261122-0356)" > "$S/bilan-controle.txt"
  fin_c=$(( $(date +%s) + ${SFT_ATTENTE_CANDIDAT_MIN:-30} * 60 ))
  while ! fait "candidat-$BASE_C" && [ ! -f "$ETAPES/candidat-$BASE_C.incompatible" ] && [ ! -f "$ETAPES/candidats.fini" ] && [ "$(date +%s)" -lt "$fin_c" ] \
        && { p_=$(cat "$ETAPES/candidats.pid" 2>/dev/null); [ -z "$p_" ] || kill -0 "$p_" 2>/dev/null; }; do
    actif; sleep "${SFT_PERIODE_S:-30}"
  done
  journal "sft-lfm2 : LFM2 brut : $(fait "candidat-$BASE_C" && echo prêt || echo "indisponible ($(cat "$ETAPES/candidat-$BASE_C.incompatible" 2>/dev/null || echo "non installé"))")"
else
  journal "sft-lfm2 : 1. contrôle technique de LFM2 brut ($(basename "$G_C") : sans spéculation, puis suffix k = 4)"
  ajouter_grille "$G_C" || exit 2
  B tourner; c=$?
  journal "sft-lfm2 : contrôle technique : balayage fini (code $c)"
  B tableau > /dev/null
  dire_bilan "$G_C" "$S/bilan-controle.txt"
fi

# ------------------------------------------------------------------------------- 1 bis. (location 2) la qualité de LFM2 brut
# l'origine de la courbe, jamais mesurée avant : les mêmes 360 passages que le LFM2 entraîné, AUCUNE porte (la séance
# continue quel que soit le score) ; la porte est écrite pour lecture seulement (porte-qualite-brut.json)
porte_b=""
if [ "$QUALITE_BRUT" = 1 ]; then
  if fait "candidat-$BASE_C"; then
    dqb=$(py -m charge.sft_lfm2 qualite "$AT" "$NOM_QB") || {
      journal "sft-lfm2 : 1 bis. qualité au calme de LFM2 BRUT ($ATTENDUS_Q passages, robots ; origine de la courbe, sans porte)"
      bash "$ATELIER_ICI/qualite_calme.sh" "$CQB"; journal "sft-lfm2 : qualité de LFM2 brut : code $?"
      dqb=$(py -m charge.sft_lfm2 qualite "$AT" "$NOM_QB"); }
    if [ -n "$dqb" ]; then
      porte_b=$(py -m charge.sft_lfm2 porte "$dqb" --seuil "$SEUIL_Q" --attendus "$ATTENDUS_Q")
      printf '%s\n' "$porte_b" > "$S/porte-qualite-brut.json"; echo "atelier/sft/porte-qualite-brut.json" >> "$SEANCE/a-copier.txt"
      journal "sft-lfm2 : QUALITÉ DE LFM2 BRUT (lecture seule, aucune porte) : $(printf '%s' "$porte_b" | cut -c1-400)"
    else journal "sft-lfm2 : qualité de LFM2 brut non mesurée (refusée ou incomplète : voir seance.log) ; le SFT continue"; fi
  else journal "sft-lfm2 : qualité de LFM2 brut sautée (LFM2 brut indisponible)"; fi
fi

# ------------------------------------------------------------------------------- 2. phase 3 : le SFT et la fusion
# fusionner_epoque <adaptateur> <époque> : la fusion dans des copies (les fichiers sans cible en liens durs), sur la carte
# libre, gabarit vérifié, TOUJOURS dans $FUS (le candidat lfm2-8b-a1b-sft, marqué) ; l'époque qu'il contient est écrite
# dans $S/fusion-courante. (location 2) une époque intermédiaire se mesure en refusionnant son adaptateur dans le même
# dossier (10 s), puis la dernière est remise avant la phase 5 : aucun candidat de plus (charge/x30.py inchangé) ; la clé de
# chaque qualité suit les poids servis (charge.x30.identite_complete : empreintes par taille et date des fichiers).
# Code 1 et FUS_RAISON sinon (fusion partielle effacée, « aucune » époque servie).
fusionner_epoque() {
  local ad_="$1" e_f="$2" l_ g_ attendu_ p
  echo aucune > "$S/fusion-courante"
  l_=$(df -Pk "$W" 2>/dev/null | awk 'NR == 2 {printf "%d", $4 / 1048576}'); [ -n "${X30_LIBRE_GO_FORCE:-}" ] && l_=$X30_LIBRE_GO_FORCE
  [ "${l_:-0}" -ge 20 ] || { FUS_RAISON="disque : ${l_:-?} Gio libres pour la fusion, 20 exigés"; return 1; }
  rm -rf "$FUS"; actif
  ( timeout -k 30 1800 env HF_HUB_OFFLINE=1 PYTHONPATH="$DEPOT" "$PY_E" "$ICI/sft_lfm2.py" fusionner --modele "$SNAP" --adaptateur "$ad_" --sortie "$FUS" ${SIM[@]+"${SIM[@]}"} ) > "$S/fusion.log" 2>&1 < /dev/null &
  p=$!; while kill -0 "$p" 2>/dev/null; do actif; sleep 10; done
  wait "$p" || { rm -rf "$FUS"; FUS_RAISON="fusion en échec ($(tail -2 "$S/fusion.log" | tr '\n' ' ' | cut -c1-300) ; fusion partielle effacée)"; return 1; }
  [ "$PAR_EPOQUE" = 1 ] && { cp "$S/fusion.log" "$S/fusion-e$e_f.log"; cp "$FUS/fusion.json" "$S/fusion-e$e_f.json" 2>/dev/null; echo "atelier/sft/fusion-e$e_f.json" >> "$SEANCE/a-copier.txt"; }
  cp "$FUS/fusion.json" "$S/fusion.json" 2>/dev/null; echo "atelier/sft/fusion.json" >> "$SEANCE/a-copier.txt"
  [ -f "$FUS/config.json" ] || { FUS_RAISON="fusion sans config.json"; return 1; }
  g_=$(sha "$FUS/chat_template.jinja"); attendu_=$(py -m charge.x30 candidat "$SFT_C" gabarit_sha256)
  [ "$g_" = "$attendu_" ] || { FUS_RAISON="gabarit de la fusion d'une autre empreinte (${g_:-absent} au lieu de $attendu_)"; return 1; }
  marquer "candidat-$SFT_C"; echo "$e_f" > "$S/fusion-courante"
  journal "SFT : LFM2 entraîné PRÊT$( [ "$PAR_EPOQUE" = 1 ] && echo ", époque $e_f sur $EPOQUES") ($FUS : $(tail -1 "$S/fusion.log" | cut -c1-300))"
}
# servir_epoque <époque> : $FUS contient l'adaptateur de cette époque (refusionné après l'arrêt du service s'il le faut)
servir_epoque() {
  local e_s="$1" ad_
  [ "$(cat "$S/fusion-courante" 2>/dev/null)" = "$e_s" ] && fait "candidat-$SFT_C" && return 0
  ad_=$(cat "$S/adaptateur-e$e_s.txt" 2>/dev/null); [ -n "$ad_" ] || { FUS_RAISON="pas d'adaptateur noté pour l'époque $e_s"; return 1; }
  bash "$ATELIER_ICI/servir.sh" arreter >> "$S/arret-service.log" 2>&1 || { FUS_RAISON="la carte n'est pas libérée (servir.sh arreter)"; return 1; }
  journal "SFT : fusion de l'adaptateur de l'époque $e_s dans $FUS (la carte libérée)"
  FUS_RAISON=""; fusionner_epoque "$ad_" "$e_s"
}
if ! fait "candidat-$SFT_C" && [ ! -f "$ETAPES/candidat-$SFT_C.incompatible" ]; then
  (
  ko() { echo "$1" > "$ETAPES/candidat-$SFT_C.incompatible"; journal "SFT : ARRÊT : $1 ; qualité et vitesse du LFM2 entraîné sautées"; exit 0; }
  journal "sft-lfm2 : 2. SFT LoRA BF16 de LFM2 (corpus $CORPUS_V, $EPOQUES époque(s))"
  fait "candidat-$BASE_C" || ko "LFM2 brut indisponible ($(cat "$ETAPES/candidat-$BASE_C.incompatible" 2>/dev/null || echo "non installé"))"
  mkdir -p "$CORPUS_D"
  # (incident du 22/11, location 1 : « zstd: command not found », l'image n'a ni zstd ni xz) le corpus arrive en xz,
  # décompressé par le module lzma de Python (venv de τ³, sinon le python3 d'apt), sha256 vérifié avant le renommage ;
  # l'ancien .zst seulement si zstd est présent ; (location 2) l'empreinte attendue est celle de SFT_CORPUS (v1 par défaut)
  if [ ! -s "$CORPUS" ] && [ -s "$CORPUS.xz" ]; then
    { py -m charge.sft_lfm2 decompresser "$CORPUS.xz" "$CORPUS" --corpus "$CORPUS_V" || PYTHONPATH="$DEPOT" python3 -m charge.sft_lfm2 decompresser "$CORPUS.xz" "$CORPUS" --corpus "$CORPUS_V"; } \
      > /dev/null 2> "$S/decompression.err" || ko "corpus : décompression xz en échec ($(tail -1 "$S/decompression.err" | cut -c1-200))"
    journal "SFT : corpus décompressé par Python (lzma)"
  elif [ ! -s "$CORPUS" ] && [ -s "$CORPUS.zst" ]; then
    command -v zstd > /dev/null 2>&1 || ko "corpus : archive zstd reçue mais zstd absent de la machine (envoyer le .xz : pod/sft-lfm2-mac.sh)"
    zstd -d -q -f "$CORPUS.zst" -o "$CORPUS" || ko "corpus : décompression zstd en échec"
  fi
  h=$(py -m charge.sft_lfm2 sha "$CORPUS" --corpus "$CORPUS_V") || ko "corpus absent ou d'une autre empreinte ($h ; attendu celui de la porte du $CORPUS_V)"
  journal "SFT : corpus vérifié (sha256 $h, celui de la porte du corpus $CORPUS_V)"
  r_=$(( $(reste_s) / 60 )); borne=$(( r_ - SFT_APRES_MIN - SFT_CHARGEMENT_MIN )); [ "$borne" -gt "$SFT_DUREE_MIN" ] && borne=$SFT_DUREE_MIN
  [ "$borne" -ge "$SFT_BORNE_MIN_MIN" ] || ko "temps : $r_ min avant la fin de l'atelier, $borne min d'entraînement possibles (< $SFT_BORNE_MIN_MIN)"
  bash "$ATELIER_ICI/servir.sh" arreter > "$S/arret-service.log" 2>&1 || ko "la carte n'est pas libérée (servir.sh arreter)"
  m_=$(memoire_carte_mio); case "$m_" in ''|*[!0-9]*) m_=99999 ;; esac
  [ "$m_" -lt 2048 ] || ko "la carte n'est pas libre ($m_ Mio utilisés)"
  l_=$(df -Pk "$W" 2>/dev/null | awk 'NR == 2 {printf "%d", $4 / 1048576}'); [ -n "${X30_LIBRE_GO_FORCE:-}" ] && l_=$X30_LIBRE_GO_FORCE
  [ "${l_:-0}" -ge 24 ] || ko "disque : ${l_:-?} Gio libres, 24 exigés (fusion 16 Gio et l'adaptateur)"
  rm -rf "$ENTR"; mkdir -p "$ENTR"; actif
  # les options de la location 2 seulement si demandées : par défaut, la commande de la location 1 à l'identique
  EN_PLUS_E=(); [ "$CORPUS_V" != v1 ] && EN_PLUS_E+=(--sha "$CORPUS_SHA"); [ "$EPOQUES" != 1 ] && EN_PLUS_E+=(--epoques "$EPOQUES")
  [ "$PAR_EPOQUE" = 1 ] && EN_PLUS_E+=(--sauver-par-epoque)
  journal "SFT : entraînement, $borne min au plus (règle de durée au 4e pas : pod/sft_lfm2.py plan_pas)${EN_PLUS_E[*]:+ ; options ${EN_PLUS_E[*]}}"
  ( timeout -k 30 $(( (borne + SFT_CHARGEMENT_MIN + 15) * 60 )) env PYTORCH_CUDA_ALLOC_CONF=expandable_segments:True HF_HUB_OFFLINE=1 PYTHONPATH="$DEPOT" \
      "$PY_E" "$ICI/sft_lfm2.py" entrainer --donnees "$CORPUS" --modele "$SNAP" --sortie "$ENTR" --duree-max-min "$borne" ${EN_PLUS_E[@]+"${EN_PLUS_E[@]}"} ${SIM[@]+"${SIM[@]}"} ) > "$S/entrainement.log" 2>&1 < /dev/null &
  p=$!; while kill -0 "$p" 2>/dev/null; do actif; sleep "${SFT_PERIODE_S:-30}"; done; wait "$p"; re=$?
  for f_ in adaptateur.safetensors adaptateur.json entrainement.jsonl; do [ -f "$ENTR/$f_" ] && echo "atelier/sft/entrainement/$f_" >> "$SEANCE/a-copier.txt"; done
  for d_ in "$ENTR"/epoque-*; do [ -d "$d_" ] || continue
    for f_ in adaptateur.json adaptateur.safetensors; do [ -f "$d_/$f_" ] && echo "atelier/sft/entrainement/${d_##*/}/$f_" >> "$SEANCE/a-copier.txt"; done; done
  echo "atelier/sft/entrainement.log" >> "$SEANCE/a-copier.txt"
  resume_e=$(py -c "
import json, sys
L = [json.loads(x) for x in open(sys.argv[1]) if x.strip()]
g = lambda e: [x for x in L if x.get('evenement') == e]
pr = (g('projection') or [{}])[-1]; v = [x.get('perte') for x in g('validation')]; p = g('pas'); f = (g('fin') or [{}])[-1]
print(f\"projection {pr.get('decision')} ({pr.get('pas')} pas, {pr.get('projete_min')} min projetées, {pr.get('s_par_pas')} s par pas) ; \"
      f\"{f.get('pas')} pas en {f.get('minutes')} min ; perte de validation {v} ; {(p[-1] if p else {}).get('tokens_par_s')} jetons/s ; \"
      f\"mémoire max {(p[-1] if p else {}).get('memoire_max_gio')} Gio\" + (f\" ; arrêt : {g('arret')[-1]['raison']}\" if g('arret') else ''))" "$ENTR/entrainement.jsonl" 2>&1 | cut -c1-600)
  journal "SFT : entraînement fini (code $re) : $resume_e"
  [ "$re" = 3 ] && ko "règle de durée : $(grep -o '"raison": "[^"]*"' "$ENTR/entrainement.jsonl" | tail -1)"
  [ "$re" = 0 ] && [ -s "$ENTR/adaptateur.safetensors" ] || ko "entraînement en échec (code $re ; $(tail -2 "$S/entrainement.log" | tr '\n' ' ' | cut -c1-300))"
  # l'adaptateur de chaque époque choisie (charge.sft_lfm2.adaptateur_pour_epoque, testé : sans sauvegarde par époque,
  # l'adaptateur final, comme à la location 1 ; la dernière prend l'adaptateur final si le plan a été réduit, dit ; une
  # intermédiaire non atteinte, ou identique au final, voit sa qualité sautée), noté dans $S/adaptateur-e<n>.txt ; puis la
  # fusion de la DERNIÈRE, la carte libre
  for e_ in $EPOQUES_DESC; do
    ae_=$(py -m charge.sft_lfm2 adaptateur_epoque "$ENTR" "$e_" "$EPOQUES" "$PAR_EPOQUE"); ad_=$(printf '%s\n' "$ae_" | sed -n 1p); no_=$(printf '%s\n' "$ae_" | sed -n 2p)
    [ -n "$no_" ] && journal "SFT : $no_"
    if [ -n "$ad_" ]; then printf '%s\n' "$ad_" > "$S/adaptateur-e$e_.txt"; rm -f "$S/epoque-$e_.incompatible"
    else
      [ "$e_" = "$EPOQUES" ] && ko "adaptateur de la dernière époque introuvable (${no_:-charge.sft_lfm2 adaptateur_epoque en erreur})"
      echo "${no_:-aucun adaptateur}" > "$S/epoque-$e_.incompatible"
    fi
  done
  FUS_RAISON=""
  fusionner_epoque "$(cat "$S/adaptateur-e$EPOQUES.txt")" "$EPOQUES" || ko "${FUS_RAISON:-fusion en échec}"
  ) < /dev/null
fi

# ------------------------------------------------------------------------------- 3. phase 4 : la qualité au calme
# une qualité par époque choisie, la DERNIÈRE D'ABORD (elle porte la porte de poursuite et décide de la phase 5 : jamais
# refusée faute de temps derrière une intermédiaire, relecture du 22/11) ; une intermédiaire est refusionnée dans $FUS et a
# sa configuration (celle de la location 1, NOM changé : q-lfm2-sft-e<n>) et sa porte, en lecture seule
porte=""; pc=9; LIGNES_Q=""
for e_ in $EPOQUES_DESC; do
  if [ "$e_" = "$EPOQUES" ]; then cf_="$CQ"; nq_="$NOM_Q"; pf_="$S/porte-qualite.json"; quoi_="LFM2 entraîné"
  else
    nq_="q-lfm2-sft-e$e_"; cf_="$S/qualite-lfm2-sft-e$e_.env"; pf_="$S/porte-qualite-e$e_.json"; quoi_="LFM2 de l'époque $e_"
    sed -e "s/^NOM=.*/NOM=$nq_/" "$CQ" > "$cf_"; echo "atelier/sft/qualite-lfm2-sft-e$e_.env" >> "$SEANCE/a-copier.txt"
  fi
  if ! fait "candidat-$SFT_C" || [ -f "$S/epoque-$e_.incompatible" ]; then
    r_=$(cat "$S/epoque-$e_.incompatible" "$ETAPES/candidat-$SFT_C.incompatible" 2>/dev/null | head -1)
    journal "sft-lfm2 : $quoi_ indisponible (${r_:-?}) : $( [ "$e_" = "$EPOQUES" ] && echo "qualité et vitesse sautées" || echo "sa qualité sautée")"
    LIGNES_Q="$LIGNES_Q
époque $e_ : indisponible (${r_:-?})"
    continue
  fi
  dq=$(py -m charge.sft_lfm2 qualite "$AT" "$nq_") || {
    if servir_epoque "$e_"; then
      journal "sft-lfm2 : 3. qualité au calme du $quoi_$( [ "$PAR_EPOQUE" = 1 ] && echo " (époque $e_ sur $EPOQUES)") ($ATTENDUS_Q passages, robots)"
      bash "$ATELIER_ICI/qualite_calme.sh" "$cf_"; journal "sft-lfm2 : qualité au calme : code $?"
      dq=$(py -m charge.sft_lfm2 qualite "$AT" "$nq_")
    else journal "sft-lfm2 : époque $e_ non servie (${FUS_RAISON:-?}) : sa qualité sautée"; dq=""; fi; }
  if [ -n "$dq" ]; then
    pe_=$(py -m charge.sft_lfm2 porte "$dq" --seuil "$SEUIL_Q" --attendus "$ATTENDUS_Q"); pce_=$?
    printf '%s\n' "$pe_" > "$pf_"; echo "atelier/sft/${pf_##*/}" >> "$SEANCE/a-copier.txt"
    LIGNES_Q="$LIGNES_Q
époque $e_ ($nq_) : $pe_"
    if [ "$e_" = "$EPOQUES" ]; then
      porte="$pe_"; pc=$pce_
      journal "sft-lfm2 : PORTE DE POURSUITE (≥ $SEUIL_Q/$ATTENDUS_Q) : $(printf '%s' "$porte" | cut -c1-400)"
    else journal "sft-lfm2 : QUALITÉ DE L'ÉPOQUE $e_ (lecture seule, la porte se lit sur l'époque $EPOQUES) : $(printf '%s' "$pe_" | cut -c1-400)"; fi
  else
    LIGNES_Q="$LIGNES_Q
époque $e_ ($nq_) : non mesurée"
    journal "sft-lfm2 : qualité au calme non mesurée, époque $e_ (refusée ou incomplète : voir seance.log)$( [ "$e_" = "$EPOQUES" ] && echo " : phase 5 sautée")"
  fi
done
# (location 3) SFT_SANS_VITESSE=1 : la phase 5 hors chemin, même si la porte passe (la vitesse du LFM2 entraîné est déjà
# mesurée : 963 tenu, 1 107 saturé, location 2) ; la dernière époque n'est alors pas remise dans $FUS (10 s et un risque en moins)
[ "$SANS_VITESSE" = 1 ] && [ "$pc" = 0 ] && { journal "sft-lfm2 : phase 5 hors chemin (SFT_SANS_VITESSE=1)"; pc=7; }
# la phase 5 se joue sur la DERNIÈRE époque : remise dans $FUS si une intermédiaire l'a remplacée
if [ "$pc" = 0 ] && ! servir_epoque "$EPOQUES"; then
  journal "sft-lfm2 : la dernière époque n'a pas pu être remise dans $FUS (${FUS_RAISON:-?}) : phase 5 sautée"; pc=8
fi

# ------------------------------------------------------------------------------- 4. phase 5 : la vitesse du LFM2 entraîné
if [ "$pc" = 0 ]; then
  journal "sft-lfm2 : 4. vitesse du LFM2 entraîné ($(basename "$G_V") : $( [ "$SANS_SUFFIX" = 1 ] && echo "sans spéculation seulement" || echo "sans puis avec suffix k = 4"), 963/min puis un palier au-dessus)"
  ajouter_grille "$G_V" || exit 2
  B tourner; c=$?
  journal "sft-lfm2 : vitesse : balayage fini (code $c)"
  B tableau > /dev/null
  dire_bilan "$G_V" "$S/bilan-vitesse.txt"
elif [ "$pc" = 7 ]; then :   # hors chemin par réglage, déjà dit au journal
elif [ "$pc" != 9 ]; then journal "sft-lfm2 : porte de poursuite non passée (code $pc) : phase 5 sautée"; fi

# ------------------------------------------------------------------------------- 5. le bilan et la fermeture
{ echo "== contrôle technique (LFM2 brut)"; cat "$S/bilan-controle.txt" 2>/dev/null
  echo "== SFT"; grep -h "SFT :" "$AT/atelier.log" 2>/dev/null | tail -6; cat "$ETAPES/candidat-$SFT_C.incompatible" 2>/dev/null
  [ "$QUALITE_BRUT" = 1 ] && { echo "== qualité de LFM2 brut (lecture seule)"; echo "${porte_b:-non mesurée}"; }
  [ "$NQ_" != 1 ] && { echo "== qualité par époque (corpus $CORPUS_V, $EPOQUES époques)"; printf '%s\n' "${LIGNES_Q#?}"; }
  echo "== porte de poursuite"; echo "${porte:-non mesurée}"
  echo "== vitesse (LFM2 entraîné)"; cat "$S/bilan-vitesse.txt" 2>/dev/null || echo "non jouée"
  echo "== suffix"; { fait suffix && echo "installé"; } || cat "$ETAPES/suffix.incompatible" 2>/dev/null || echo "en cours ou absent"; } > "$S/bilan.txt"
echo "atelier/sft/bilan.txt" >> "$SEANCE/a-copier.txt"
if [ "$c" = 0 ] && [ ! -f "$AT/balayer.pid" ]; then
  journal "sft-lfm2 : 5. fini : fermeture de l'atelier (bilan : atelier/sft/bilan.txt)"
  printf '%s\n' "sft-lfm2 fini (pod/atelier/sft-lfm2.sh)" > "$AT/FERMER"
  exit 0
fi
journal "sft-lfm2 : NON FINI (balayage code $c$( [ -f "$AT/balayer.pid" ] && echo " ; un autre balayage tourne")) : l'atelier reste ouvert, relancer ce script pour reprendre"
exit 3
