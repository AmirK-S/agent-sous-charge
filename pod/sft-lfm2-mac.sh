#!/usr/bin/env bash
# La location 1 du plan du 22/11 côté Mac (page : pod/page-depense-sft-lfm2.md ; machine : pod/x30-26b.sh puis
# pod/atelier/sft-lfm2.sh par le pilote automatique). Un lanceur mince sur pod/x30-26b-mac.sh (la protection de l'atelier
# inchangée : échéance absolue, fin par la machine, copie continue, preuve liée, garde du Mac, récupération automatique) :
#   1. le corpus de LFM2 vérifié AVANT tout lancement : son sha256 = celui de la porte (charge.sft_lfm2.CORPUS_SHA256) et sa
#      porte PASSÉE (porte.json, « ok »), sinon refus (code 3) ; jamais un fichier du Bureau ;
#   2. compressé en xz par le module lzma de Python (charge.sft_lfm2 compresser ; la machine n'a ni zstd ni xz), la
#      décompression revérifiée ici, puis envoyé sous /workspace/corpus-lfm2/corpus.jsonl.xz (ENVOIS_EN_PLUS) ; la machine
#      le décompresse par Python et le revérifie avant d'entraîner ;
#   3. les réglages de la séance (VARS_EN_PLUS ; ceux qu'on passe en plus viennent APRÈS et gagnent : à sec seulement).
#   bash pod/sft-lfm2-mac.sh --nom sft-lfm2-<date> --cle ~/.ssh/runpod_ed25519 --location <fichier de louer_vast.py>
#   SFT_SANS_CONTROLE=1 SFT_SANS_SUFFIX=1 bash pod/sft-lfm2-mac.sh …   # relance du 22/11 : phase 2 sautée, phase 5 sans suffix
set -uo pipefail
ICI="$(cd "$(dirname "$0")" && pwd)"; DEPOT="$(cd "$ICI/.." && pwd)"
refus() { echo "$(date +%H:%M:%S) sft-lfm2 : REFUS : $*" >&2; exit 3; }
# (location 2 du 22/11, pod/page-depense-sft-lfm2-v2.md) les réglages de la location 2, chacun à son défaut de la location 1,
# contrôlés ICI avant tout envoi : SFT_CORPUS (v1 ; v2 : son empreinte épinglée et sa porte de 137 contrôles exigées),
# SFT_EPOQUES (1), SFT_QUALITE_EPOQUES (la dernière), SFT_QUALITE_BRUT (0), SFT_SANS_26B (0) ; (location 3) SFT_CORPUS=v3
# (porte de 24 contrôles) et SFT_SANS_VITESSE (0 ; 1 : phase 5 hors chemin) ; SFT_DUREE_MIN et
# SFT_QUALITE_RESERVE_MIN passés seulement s'ils sont posés (sinon les défauts de pod/atelier/sft-lfm2.sh)
SFT_CORPUS="${SFT_CORPUS:-v1}"
case "$SFT_CORPUS" in v1|v2|v3|v4d) ;; *) refus "SFT_CORPUS vaut v1, v2 ou v3 ou v4d (pas « $SFT_CORPUS »)" ;; esac
C="${CORPUS_LFM2:-$(cd "$DEPOT" && python3 -m charge.sft_lfm2 corpus "$SFT_CORPUS" dossier)/corpus.jsonl}"
SFT_SANS_CONTROLE="${SFT_SANS_CONTROLE:-0}"   # 1 : la phase 2 sautée (relance du 22/11) ; défaut 0, jouée
case "$SFT_SANS_CONTROLE" in 0|1) ;; *) refus "SFT_SANS_CONTROLE vaut 0 ou 1 (pas « $SFT_SANS_CONTROLE »)" ;; esac
SFT_SANS_SUFFIX="${SFT_SANS_SUFFIX:-0}"       # 1 : phase 5 sans spéculation seulement, pas d'arctic-inference ; défaut 0
case "$SFT_SANS_SUFFIX" in 0|1) ;; *) refus "SFT_SANS_SUFFIX vaut 0 ou 1 (pas « $SFT_SANS_SUFFIX »)" ;; esac
SFT_QUALITE_BRUT="${SFT_QUALITE_BRUT:-0}"     # 1 : la qualité de LFM2 brut avant le SFT (origine de la courbe) ; défaut 0
case "$SFT_QUALITE_BRUT" in 0|1) ;; *) refus "SFT_QUALITE_BRUT vaut 0 ou 1 (pas « $SFT_QUALITE_BRUT »)" ;; esac
SFT_SANS_26B="${SFT_SANS_26B:-0}"             # 1 : l'atelier ouvre sans le 26B (ni poids, ni MTP, ni fusion) ; défaut 0
case "$SFT_SANS_26B" in 0|1) ;; *) refus "SFT_SANS_26B vaut 0 ou 1 (pas « $SFT_SANS_26B »)" ;; esac
# (DAgger de LFM2, 24/11, pod/page-depense-dagger-lfm2.md § 4 et § 10) HOTE_REQUIS=0 : la machine accepte moins de 500 Gio (pas
# de cache du 26B sur l'hôte) ; seulement avec SFT_SANS_26B=1 ; défaut 1, rien n'est transmis (comportement inchangé)
HOTE_REQUIS="${HOTE_REQUIS:-1}"
case "$HOTE_REQUIS" in 0|1) ;; *) refus "HOTE_REQUIS vaut 0 ou 1 (pas « $HOTE_REQUIS »)" ;; esac
[ "$HOTE_REQUIS" = 1 ] || [ "$SFT_SANS_26B" = 1 ] || refus "HOTE_REQUIS=0 exige SFT_SANS_26B=1"
SFT_SANS_VITESSE="${SFT_SANS_VITESSE:-0}"     # (location 3) 1 : la phase 5 (vitesse) hors chemin, même si la porte passe ; défaut 0
case "$SFT_SANS_VITESSE" in 0|1) ;; *) refus "SFT_SANS_VITESSE vaut 0 ou 1 (pas « $SFT_SANS_VITESSE »)" ;; esac
SFT_EPOQUES="${SFT_EPOQUES:-1}"
case "$SFT_EPOQUES" in [1-9]) ;; *) refus "SFT_EPOQUES : un entier de 1 à 5 (pas « $SFT_EPOQUES »)" ;; esac
q_=$(cd "$DEPOT" && python3 -m charge.sft_lfm2 epoques "$SFT_EPOQUES" "${SFT_QUALITE_EPOQUES:-}" 2>&1) || refus "SFT_EPOQUES=$SFT_EPOQUES, SFT_QUALITE_EPOQUES=« ${SFT_QUALITE_EPOQUES:-} » : $q_"
SFT_QUALITE_EPOQUES="$q_"
for v_ in SFT_DUREE_MIN SFT_QUALITE_RESERVE_MIN; do
  [ -z "${!v_:-}" ] || case "${!v_}" in *[!0-9]*) refus "$v_ : un nombre entier de minutes (pas « ${!v_} »)" ;; esac
done
case "$C" in "$HOME/Desktop"*) refus "le corpus est sur le Bureau (iCloud) : $C" ;; esac
[ -s "$C" ] || refus "corpus absent : $C"
attendu=$(cd "$DEPOT" && python3 -m charge.sft_lfm2 corpus "$SFT_CORPUS") || refus "charge.sft_lfm2 illisible"
h=$(shasum -a 256 "$C" | cut -c1-64)
[ "$h" = "$attendu" ] || refus "corpus $C : sha256 $h au lieu de $attendu (celui de la porte du corpus $SFT_CORPUS)"
P="$(dirname "$C")/porte.json"
python3 -c "import json, sys; sys.exit(0 if json.load(open(sys.argv[1])).get('ok') is True else 1)" "$P" 2>/dev/null || refus "porte du corpus non passée ou illisible ($P)"
# (location 2 du 22/11, pod/page-depense-sft-lfm2-v2.md ; location 3, v3) le v2 ou le v3 : sa porte entière (137/137 ou 24/24)
# et liée à SON empreinte (construction.json et corpus.jsonl)
if [ "$SFT_CORPUS" = v2 ] || [ "$SFT_CORPUS" = v3 ] || [ "$SFT_CORPUS" = v4d ]; then
  pc_=$(cd "$DEPOT" && python3 -m charge.sft_lfm2 porte_corpus "$SFT_CORPUS" "$(dirname "$C")" 2>&1) || refus "porte du corpus $SFT_CORPUS : $pc_"
  echo "$(date +%H:%M:%S) sft-lfm2 : $pc_"
fi
Z="${CORPUS_LFM2_XZ:-$C.xz}"
case "$Z" in "$HOME/Desktop"*) refus "l'archive du corpus irait sur le Bureau : $Z" ;; esac
# (incident du 22/11, location 1 : « zstd: command not found » sur la machine) xz par le module lzma de Python, des deux
# côtés : l'image n'a ni zstd ni xz (docker/Dockerfile), Python et sa bibliothèque standard y sont
xz_sha() { (cd "$DEPOT" && python3 -m charge.sft_lfm2 sha_xz "$1") 2>/dev/null; }
if [ ! -s "$Z" ] || [ "$(xz_sha "$Z")" != "$attendu" ]; then
  (cd "$DEPOT" && python3 -m charge.sft_lfm2 compresser "$C" "$Z") > /dev/null || refus "compression du corpus en échec"
fi
[ "$(xz_sha "$Z")" = "$attendu" ] || refus "le corpus compressé ne redonne pas le corpus certifié"
echo "$(date +%H:%M:%S) sft-lfm2 : corpus certifié ($attendu), compressé en $(du -h "$Z" | cut -f1) : $Z"
export ENVOIS_EN_PLUS="$Z=corpus-lfm2/corpus.jsonl.xz${ENVOIS_EN_PLUS:+ $ENVOIS_EN_PLUS}"
# les réglages de la page § 6 : LFM2 brut installé en fond, ni SGLang ni llm-compressor, ni A/B/B/A, le script de la location
# lancé par le pilote automatique 1 min après l'ouverture, chauffe d'au moins 300 s pour tous les essais (suffix : retard de
# chauffe par instance, banc/suffix-par-moteur-22-11.md) ; SFT_SANS_CONTROLE=1 (relance du 22/11) saute la phase 2, déjà
# mesurée à la location 1 (défaut 0 : jouée) ; SFT_SANS_SUFFIX=1 joue la phase 5 sans spéculation seulement (suffix k = 4
# coupe l'ordonnancement asynchrone de vLLM 0.32 : mesures/phase2-sft-lfm2-22-11.md) et n'installe pas arctic-inference
# (location 2) le corpus, les époques (la liste en virgules : « export $ENV_DISTANT » coupe aux espaces), la qualité de LFM2
# brut, l'ouverture sans le 26B ; la borne de l'entraînement et la réserve par qualité seulement si posées
EN_PLUS_L2="SFT_CORPUS=$SFT_CORPUS SFT_EPOQUES=$SFT_EPOQUES SFT_QUALITE_EPOQUES=${SFT_QUALITE_EPOQUES// /,} SFT_QUALITE_BRUT=$SFT_QUALITE_BRUT SFT_SANS_26B=$SFT_SANS_26B SFT_SANS_VITESSE=$SFT_SANS_VITESSE"
[ -n "${SFT_DUREE_MIN:-}" ] && EN_PLUS_L2="$EN_PLUS_L2 SFT_DUREE_MIN=$SFT_DUREE_MIN"
[ "$HOTE_REQUIS" = 0 ] && EN_PLUS_L2="$EN_PLUS_L2 HOTE_REQUIS=0"
[ -n "${SFT_QUALITE_RESERVE_MIN:-}" ] && EN_PLUS_L2="$EN_PLUS_L2 SFT_QUALITE_RESERVE_MIN=$SFT_QUALITE_RESERVE_MIN"
echo "$(date +%H:%M:%S) sft-lfm2 : réglages : $EN_PLUS_L2"
export VARS_EN_PLUS="CANDIDATS=lfm2-8b-a1b SANS_SGLANG=1 SANS_VENV_LC=1 AUTO_QUALITE=0 X30_ABAB_MAX=0 AUTO_SCRIPT=pod/atelier/sft-lfm2.sh AUTO_APRES_MIN=1 X30_MOTEUR_CHAUFFE_S=300 SFT_SANS_CONTROLE=$SFT_SANS_CONTROLE SFT_SANS_SUFFIX=$SFT_SANS_SUFFIX $EN_PLUS_L2${VARS_EN_PLUS:+ $VARS_EN_PLUS}"
# (phase 1) le test de chaleur sur une vraie machine, AVANT le lancement (rien d'installé, aucun journal à perdre) :
# non saine, elle est détruite (vérifié par l'API) et la location est à refaire avec --exclure-machines ; test impossible :
# rien n'est lancé ni détruit, l'orchestrateur décide (la machine reste bornée par son échéance armée à la création)
LOC=""; A_SEC_=0; prec_=""
for a_ in "$@"; do [ "$prec_" = --location ] && LOC="$a_"; [ "$a_" = --a-sec ] && A_SEC_=1; prec_="$a_"; done
if [ "$A_SEC_" = 0 ] && [ -n "$LOC" ]; then
  bash "$ICI/sft-lfm2-chaleur.sh" "$LOC"; ch=$?
  if [ "$ch" = 1 ]; then
    id_=$(python3 -c "import json, sys; print(json.load(open(sys.argv[1]))['id'])" "$LOC"); mid_=$(python3 -c "import json, sys; print(json.load(open(sys.argv[1])).get('machine_id', '?'))" "$LOC")
    python3 "$ICI/loueur_outils.py" detruire vast "$id_"
    # (deuxième relecture de Sol) la destruction VÉRIFIÉE par l'état (« absente »), 2 min au plus ; sinon ALERTE
    e_=""; fin_=$(( $(date +%s) + 120 ))
    while r_=$(( fin_ - $(date +%s) )); [ "$r_" -gt 0 ]; do
      e_=$(timeout "$(( r_ < 30 ? r_ : 30 ))" python3 "$ICI/loueur_outils.py" etat vast "$id_" 2>&1); case "$e_" in *'"etat": "absente"'*) break ;; esac
      r_=$(( fin_ - $(date +%s) )); [ "$r_" -gt 0 ] && sleep "$(( r_ < 5 ? r_ : 5 ))"
    done
    case "$e_" in
      *'"etat": "absente"'*) echo "$(date +%H:%M:%S) sft-lfm2 : machine $id_ CHAUDE : détruite (vérifié) ; relouer avec --exclure-machines 154066,$mid_" >&2 ;;
      *) echo "$(date +%H:%M:%S) sft-lfm2 : ALERTE : machine $id_ CHAUDE, destruction NON vérifiée ($(printf '%s' "$e_" | cut -c1-160)) : la détruire à la main (python3 pod/loueur_outils.py detruire vast $id_)" >&2 ;;
    esac
    exit 4
  fi
  [ "$ch" = 0 ] || { echo "$(date +%H:%M:%S) sft-lfm2 : test de chaleur impossible : rien n'est lancé (machine $(python3 -c "import json, sys; print(json.load(open(sys.argv[1]))['id'])" "$LOC") à juger à la main)" >&2; exit 4; }
fi
exec bash "$ICI/x30-26b-mac.sh" "$@"
