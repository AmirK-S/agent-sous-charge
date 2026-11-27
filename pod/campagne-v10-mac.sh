#!/usr/bin/env bash
# La campagne officielle v10 côté Mac (brouillon : banc/protocole-v10-brouillon.md ; machine : pod/atelier/campagne-v10.sh ;
# règles : charge/campagne_v10.py ; à sec : pod/campagne-v10-a-sec.sh). Deux H100 louées par l'orchestrateur après la page
# de dépense (pod/louer_vast.py --seance x30 --sans-robots --plafond-seance P : la réserve chez Vast ne compte pas les robots,
# payés chez OpenRouter et bornés par ROBOTS_PLAFOND_V10_USD, une variable de la campagne écrite dans la page), sur deux
# hôtes différents. Chaque machine est une séance de l'atelier (pod/x30-26b-mac.sh : échéance absolue, fin par la machine,
# copie continue, preuve liée), dont le pilote automatique lance pod/atelier/campagne-v10.sh 1 min après l'ouverture : une
# fois lancées, les machines ne dépendent plus du Mac (sans feu vert, B juge la capacité pour deux machines).
#
# Refus avant tout lancement (code 3) :
# - les valeurs du protocole (charge.campagne_v10 valeurs : gagnant, palier revendiqué, forme, écarts, jeu final,
#   adaptateur, suffix, préfixe, occasions ; A_REMPLIR refusé) ;
# - l'adaptateur du gagnant : celui du protocole, et lui seul (26B : --adaptateur, le dossier entrainement/ de la
#   distillation retenue ; LFM2 : --adaptateur-lfm2, le dossier entrainement/ de la location du SFT, et son fusion.json) ;
# - l'identité de la référence v8 (charge.campagne_v9 identite), comme en v9 ;
# - la graine officielle v10 : présente, empreinte commitée (banc/graine-officielle-v10.txt dans HEAD), tirée au plus 48 h
#   avant, différente de la graine v8 ; fichiers de la séance identiques au commit ; deux machines sur deux hôtes.
# La forme (banc/fiche-decision-forme-v10-22-11.md, option 2 par défaut) : formes 1 et 2, deux machines ; forme 3, la
# machine A seule (--loc-b inutile). Pendant : le feu vert de B quand le journal de A écrit « GRILLE FINIE » (ou quand A
# s'arrête).
# Après : la qualité appariée aux deux calmes v8 (charge.campagne_v9 qualite), le contrôle sémantique (charge.campagne_v10
# semantique : relecture à la main dans <nom>-semantique/relecture.txt), le résultat (charge.campagne_v10 resultat).
#
#   python -m charge.calendrier tirer --nom officielle-v10    # empreinte à commiter dans banc/graine-officielle-v10.txt
#   bash pod/campagne-v10-mac.sh --nom campagne-v10-<date> --cle ~/.ssh/runpod_ed25519 \
#     --loc-a <fichier de location A> --loc-b <fichier de location B> [--adaptateur DIR | --adaptateur-lfm2 DIR]
# À sec : --a-sec DOSSIER_A DOSSIER_B (avec --loc-a et --loc-b : les fichiers de location simulés). Relancer reprend.
set -uo pipefail
ICI="$(cd "$(dirname "$0")" && pwd)"; DEPOT="$(cd "$ICI/.." && pwd)"
NOM="campagne-v10-$(date +%Y%m%d-%H%M)" CLE="" LOC_A="" LOC_B="" A_SEC_A="" A_SEC_B="" PERIODE=300 GRAINE_NOM=officielle-v10
ADAPT_26="" ADAPT_LFM2="" FUSION_LFM2="" VERIFIER=0
# (Sol, relance v10, passe 2) TOUTE sortie avant le lancement des machines (refus, option mal formée, variable absente sous
# set -u, Bureau, erreur imprévue), hors --verifier et hors de l'à sec, détruit les machines louées dont le fichier de
# location a été donné (vérifié), avec une ALERTE pour toute machine dont la destruction n'est pas prouvée. LANCE=1 juste
# avant le lancement : après, la fin des machines est la leur (copie vérifiée, preuve). DETRUITES=1 : déjà fait (chaleur).
# (Sol, relance v10) un refus APRÈS la location (lancement sans --verifier, hors de l'à sec, fichiers de location donnés)
# ne laisse jamais une machine louée allumée à vide : chaque machine donnée est détruite (vérifié), et toute machine dont la
# destruction n'est pas prouvée (fichier absent ou illisible, destruction non vérifiée) finit en ALERTE explicite. Aucun
# refus n'existe après le lancement des machines (le dernier est avant le test de chaleur).
detruire_louees() {
  [ "$VERIFIER" = 1 ] && return 0; [ -n "$A_SEC_A" ] && return 0; [ "${A_SEC_DEMANDEE:-0}" = 1 ] && return 0
  local loc_ x_
  dire() { echo "$(date +%H:%M:%S) campagne-v10 : $*" | tee -a "$DEST_RACINE/$NOM.log"; }
  for x_ in a b; do
    if [ "$x_" = a ]; then loc_="$LOC_A"; else loc_="$LOC_B"; fi
    [ -n "$loc_" ] || continue
    if [ ! -f "$loc_" ]; then
      dire "ALERTE : machine $x_ PEUT-ÊTRE LOUÉE : fichier de location $loc_ absent, destruction impossible ici ; la détruire à la main"
      echo "$(date +%Y-%m-%dT%H:%M:%S) ALERTE : machine $x_ ($loc_ absent) peut-être louée après un refus" >> "$DEST_RACINE/$NOM-ALERTE.txt"; continue
    fi
    if bash "$ICI/detruire-machine-verifiee.sh" "$loc_" "$NOM-$x_" >> "$DEST_RACINE/$NOM.log" 2>&1; then
      dire "machine $x_ détruite (vérifié) après le refus : rien n'y a tourné"
    else
      dire "ALERTE : machine $x_ PEUT-ÊTRE ENCORE LOUÉE (destruction non vérifiée, $loc_) : la détruire à la main"
      echo "$(date +%Y-%m-%dT%H:%M:%S) ALERTE : machine $x_ ($loc_) peut-être encore louée après un refus" >> "$DEST_RACINE/$NOM-ALERTE.txt"
    fi
  done
}
LANCE=0; DETRUITES=0
a_la_sortie() {
  local c_=$?
  [ "$c_" = 0 ] && return 0; [ "$LANCE" = 1 ] && return 0; [ "$DETRUITES" = 1 ] && return 0
  [ "$VERIFIER" = 1 ] && return 0; [ -n "$A_SEC_A" ] && return 0; [ "${A_SEC_DEMANDEE:-0}" = 1 ] && return 0
  [ -n "$LOC_A$LOC_B" ] || return 0
  DEST_RACINE="${DEST_RACINE:-$HOME/.cache/agent-sous-charge/seances}"; mkdir -p "$DEST_RACINE" 2>/dev/null
  case "$DEST_RACINE" in "$HOME/Desktop"*) DEST_RACINE="$HOME/.cache/agent-sous-charge/seances"; mkdir -p "$DEST_RACINE" ;; esac
  echo "$(date +%H:%M:%S) campagne-v10 : sortie (code $c_) avant le lancement : destruction des machines louées" | tee -a "$DEST_RACINE/$NOM.log"
  detruire_louees
}
trap a_la_sortie EXIT
# (Sol, passe 3) relevé AVANT l'analyse des options, pour que le piège connaisse les machines louées même si l'analyse
# échoue avant d'y arriver (option inconnue placée avant --loc-a) : les fichiers de location, --verifier, et la présence
# de --a-sec (une répétition à sec ne détruit jamais rien, même mal formée : ses fichiers de location sont simulés)
A_SEC_DEMANDEE=0; _av=""
for _a in "$@"; do
  case "$_av" in --loc-a) LOC_A="$_a" ;; --loc-b) LOC_B="$_a" ;; esac
  case "$_a" in --verifier) VERIFIER=1 ;; --a-sec) A_SEC_DEMANDEE=1 ;; esac
  _av="$_a"
done
while [ $# -gt 0 ]; do
  case "$1" in
    --verifier) VERIFIER=1 ;;
    --nom) NOM="$2"; shift ;; --cle) CLE="$2"; shift ;; --loc-a) LOC_A="$2"; shift ;; --loc-b) LOC_B="$2"; shift ;;
    --a-sec) A_SEC_A="$2"; A_SEC_B="$3"; shift 2 ;; --periode) PERIODE="$2"; shift ;; --graine) GRAINE_NOM="$2"; shift ;;
    --adaptateur) ADAPT_26="$2"; shift ;; --adaptateur-lfm2) ADAPT_LFM2="$2"; shift ;; --fusion-lfm2) FUSION_LFM2="$2"; shift ;;
    *) echo "option inconnue : $1"; exit 2 ;;
  esac
  shift
done
DEST_RACINE="${DEST_RACINE:-$HOME/.cache/agent-sous-charge/seances}"
case "$DEST_RACINE" in "$HOME/Desktop"*) echo "refus : pas de données sur le Bureau (iCloud)"; exit 2 ;; esac
mkdir -p "$DEST_RACINE"
PROTOCOLE="${PROTOCOLE_V10:-$DEPOT/banc/PROTOCOLE.md}"
PY_TAU="${PY_TAU:-$HOME/.cache/agent-sous-charge/venv-tau/bin/python}"
V8="${V8:-$HOME/.cache/agent-sous-charge/seances/campagne-h100-20261116-1350}"
REFERENCES_V8="${REFERENCES_V8:-b2=$V8-b2/m1-reference a4=$V8-a4/m1-reference}"
ATTENDU_V8="${ATTENDU_V8:-$DEPOT/banc/reference-v8.json}"
dire() { echo "$(date +%H:%M:%S) campagne-v10 : $*" | tee -a "$DEST_RACINE/$NOM.log"; }
refus() { dire "REFUS : $*"; exit 3; }   # la destruction des machines louées : a_la_sortie
v10() { PYTHONPATH="$DEPOT" "$PY_TAU" -m charge.campagne_v10 "$@"; }
sha() { shasum -a 256 "$1" | cut -c1-64; }
champ() { "$PY_TAU" -c "import json, sys; print(json.loads(sys.argv[1])[sys.argv[2]])" "$1" "$2"; }

# ---------------------------------------------------------------- les valeurs du protocole
[ -n "$A_SEC_A" ] || [ "$PROTOCOLE" = "$DEPOT/banc/PROTOCOLE.md" ] || refus "PROTOCOLE_V10=$PROTOCOLE : en vrai, seul le protocole gelé du dépôt fait foi"
VJ=$(v10 valeurs "$PROTOCOLE" 2>&1) || refus "valeurs v10 du protocole : $(printf '%s' "$VJ" | tail -1)"
G=$(champ "$VJ" gagnant); SHA_P=$(champ "$VJ" adaptateur); K=$(champ "$VJ" suffix_k); PREF=$(champ "$VJ" prefixe)
FORME=$(champ "$VJ" forme); NB=$(champ "$VJ" machines); OCC=$(champ "$VJ" occasions)
PALIERS=$("$PY_TAU" -c "import json, sys; print(','.join(map(str, json.loads(sys.argv[1])['paliers'])))" "$VJ")
dire "gagnant $G ; forme $FORME ($NB machine(s)) ; paliers $PALIERS ; suffix k = $K ; préfixe $PREF ; occasions $OCC ; adaptateur $SHA_P"
python3 -c "import sys; sys.exit(0 if float(sys.argv[1]) > 0 else 1)" "${ROBOTS_PLAFOND_V10_USD:-0}" 2>/dev/null \
  || refus "ROBOTS_PLAFOND_V10_USD (par machine) absent : il vient de la page de dépense de la campagne"
if [ -z "$A_SEC_A" ] && [ -n "${VARS_EN_PLUS:-}${VARS_A_EN_PLUS:-}${VARS_B_EN_PLUS:-}${CALME_ATTENDU_A_SEC:-}${CIBLE_ATTENDU_A_SEC:-}${CHALEUR_SCRIPT:-}${LOUEUR_CMD:-}" ]; then
  refus "VARS_EN_PLUS, VARS_A_EN_PLUS, VARS_B_EN_PLUS, les attendus réduits et les faux outils du test de chaleur (CHALEUR_SCRIPT, LOUEUR_CMD) ne sont permis qu'à sec : une vraie campagne joue le protocole"
fi
CALME_ATTENDU=360; CIBLE_ATTENDU=$(champ "$VJ" conversations_ciblees_par_machine)
[ -n "$A_SEC_A" ] && { CALME_ATTENDU="${CALME_ATTENDU_A_SEC:-$CALME_ATTENDU}"; CIBLE_ATTENDU="${CIBLE_ATTENDU_A_SEC:-$CIBLE_ATTENDU}"; }

# ---------------------------------------------------------------- les poids du gagnant
ENV_GAGNANT=""; ENVOIS=""; X30_ADAPT=()
if [ "$G" = 26b ]; then
  [ -n "$ADAPT_26" ] && [ -f "$ADAPT_26/adaptateur.safetensors" ] || refus "26B : --adaptateur <dossier entrainement/ de la distillation retenue>"
  [ "$(sha "$ADAPT_26/adaptateur.safetensors")" = "$SHA_P" ] || refus "26B : adaptateur $ADAPT_26 d'empreinte $(sha "$ADAPT_26/adaptateur.safetensors"), le protocole fixe $SHA_P"
  X30_ADAPT=(--adaptateur "$ADAPT_26")
  # (Sol, relance v10, passe 4) les prérequis que pod/x30-26b-mac.sh exige avant sa garde, contrôlés ICI, avant LANCE=1 : un
  # refus du lanceur ne doit jamais laisser une machine louée sans campagne (ici, refus() la détruit)
  [ -f "$ADAPT_26/adaptateur.json" ] || refus "26B : $ADAPT_26/adaptateur.json absent (le lanceur l'exige)"
  [ -f "${FUSION_REFERENCE:-$ADAPT_26/../fusion.json}" ] || refus "26B : fusion de référence absente (${FUSION_REFERENCE:-$ADAPT_26/../fusion.json})"
  E_=${ENREGISTREMENT:-$HOME/.cache/agent-sous-charge/seances/mise-au-point-26b-20261117-0503/rejeu}
  [ -f "$E_/conversations.jsonl" ] && [ -f "$E_/journal-enregistrement.jsonl" ] || refus "enregistrement absent ($E_) : le lanceur l'exige"
  head -c 4000 "$E_/conversations.jsonl" | grep -q '"partie": "dev"' || refus "l'enregistrement $E_ n'est pas du développement (le lanceur l'exige)"
else
  [ -n "$ADAPT_LFM2" ] && [ -f "$ADAPT_LFM2/adaptateur.safetensors" ] && [ -f "$ADAPT_LFM2/adaptateur.json" ] \
    || refus "LFM2 : --adaptateur-lfm2 <dossier entrainement/ de la location du SFT> (adaptateur.safetensors, adaptateur.json)"
  [ "$(sha "$ADAPT_LFM2/adaptateur.safetensors")" = "$SHA_P" ] || refus "LFM2 : adaptateur d'empreinte $(sha "$ADAPT_LFM2/adaptateur.safetensors"), le protocole fixe $SHA_P"
  FUSION_LFM2="${FUSION_LFM2:-$ADAPT_LFM2/../fusion.json}"
  [ -f "$FUSION_LFM2" ] || refus "LFM2 : fusion.json de la location du SFT absent ($FUSION_LFM2) : la refonte ne pourrait pas être vérifiée"
  case "$ADAPT_LFM2$FUSION_LFM2" in *"$HOME/Desktop"*) refus "LFM2 : adaptateur ou fusion sur le Bureau (iCloud)" ;; esac
  # l'atelier installe toujours le 26B (son tokenizer sert à convertir le rejeu de LFM2) : son adaptateur, celui de la
  # distillation par défaut de pod/x30-26b-mac.sh, ou --adaptateur (à sec : le faux adaptateur et sa fausse fusion)
  [ -n "$ADAPT_26" ] && X30_ADAPT=(--adaptateur "$ADAPT_26")
  ENVOIS="$ADAPT_LFM2/adaptateur.safetensors=adaptateur-lfm2/adaptateur.safetensors $ADAPT_LFM2/adaptateur.json=adaptateur-lfm2/adaptateur.json $FUSION_LFM2=adaptateur-lfm2/fusion-reference.json"
  ENV_GAGNANT="CANDIDATS=lfm2-8b-a1b"
fi

# ---------------------------------------------------------------- la référence v8 (non rejouée)
if [ "${SAUTER_IDENTITE_A_SEC:-0}" = 1 ] && [ -n "$A_SEC_A" ]; then dire "référence v8 : contrôle sauté (à sec seulement)"
else
  refs=(); for r in $REFERENCES_V8; do refs+=(--reference "$r"); done
  id=$(PYTHONPATH="$DEPOT" "$PY_TAU" -m charge.campagne_v9 identite --attendu "$ATTENDU_V8" "${refs[@]}" --sortie "$DEST_RACINE/$NOM-identite.json" 2>&1 | tail -1) \
    || refus "la référence v8 n'est plus celle que rendrait ce code ($id)"
  dire "référence v8 : $id"
fi

# ---------------------------------------------------------------- la graine officielle v10
GRAINES="${GRAINES_DIR:-$HOME/.cache/agent-sous-charge/graines}"
[ -f "$GRAINES/$GRAINE_NOM.json" ] || refus "pas de graine dans $GRAINES/$GRAINE_NOM.json (python -m charge.calendrier tirer --nom $GRAINE_NOM)"
e=$(cd "$DEPOT" && GRAINES_DIR="$GRAINES" python3 -c "from charge import calendrier as c; print(c.empreinte(c.lire_graine('$GRAINE_NOM')))")
attendue="${EMPREINTE_ATTENDUE:-$(git -C "$DEPOT" show HEAD:banc/graine-officielle-v10.txt 2>/dev/null | tr -d ' \n')}"
[ -n "$attendue" ] || refus "l'empreinte de la graine v10 n'est pas commitée (banc/graine-officielle-v10.txt dans HEAD)"
[ "$e" = "$attendue" ] || refus "la graine ($e) n'est pas celle de l'empreinte commitée ($attendue)"
[ "$e" != "$(python3 -c "import json; print(json.load(open('$DEPOT/banc/graine-officielle.json'))['empreinte'])")" ] || refus "la graine v10 est la graine v8, révélée"
age_h=$(python3 -c "import os, time; print(int((time.time() - os.path.getmtime('$GRAINES/$GRAINE_NOM.json')) // 3600))")
[ "$age_h" -le "${GRAINE_AGE_MAX_H:-48}" ] || refus "la graine a été tirée il y a $age_h h (48 h au plus)"
# (relecture du 22/11) `git status --porcelain` et non `git diff --quiet` : la machine reçoit `git archive HEAD`, donc un fichier
# NON SUIVI (un module neuf pas encore commité) manquerait sur la machine sans que diff le voie ; ce que la machine exécute doit être commis
if [ -z "$A_SEC_A" ]; then
  sale=$(git -C "$DEPOT" status --porcelain -- pod charge mcp_banque outils banc/PROTOCOLE.md banc/graine-officielle-v10.txt banc/reference-v8.json 2>&1) \
    || refus "git status illisible ($sale)"
  [ -z "$sale" ] || refus "fichiers de la séance non commis ou non suivis (la configuration doit être figée) : $(printf '%s' "$sale" | head -5 | tr '\n' ' ')"
  for f_ in pod/atelier/campagne-v10.sh pod/x30-26b.sh charge/campagne_v10.py; do
    git -C "$DEPOT" cat-file -e "HEAD:$f_" 2>/dev/null || refus "$f_ absent de HEAD : la machine ne le recevrait pas"
  done
fi
dire "graine « $GRAINE_NOM » : empreinte $e, commit $(git -C "$DEPOT" rev-parse --short HEAD), tirée il y a $age_h h"
ENVOIS="$GRAINES/$GRAINE_NOM.json=graines/$GRAINE_NOM.json${ENVOIS:+ $ENVOIS}"

# ---------------------------------------------------------------- la porte de la machine : références v8 et règlement
# (gel v10) la machine juge son calme AVANT les paliers (charge.campagne_v10 porte) : elle reçoit les deux calmes de la
# référence v8 (ceux dont l'identité vient d'être vérifiée) et le règlement du contrôle sémantique (le message système de
# outils/qualite_semantique.py, le même que la relecture sur le Mac), d'empreinte passée à la machine
REGLEMENT="$DEST_RACINE/$NOM-reglement.txt"
PYTHONPATH="$DEPOT" "$PY_TAU" -c "import sys; from outils import qualite_semantique as q; open(sys.argv[1], 'w', encoding='utf-8').write(q.systeme_depuis(q.SYSTEME_DEFAUT)[0])" "$REGLEMENT" \
  || refus "règlement du contrôle sémantique illisible ($REGLEMENT)"
grep -q "(règlement absent)" "$REGLEMENT" && refus "règlement du contrôle sémantique absent (outils/qualite_semantique.py SYSTEME_DEFAUT)"
SHA_REGLEMENT=$(sha "$REGLEMENT")
for r in $REFERENCES_V8; do
  x_="${r%%=*}"; d_="${r#*=}/calme"
  [ -s "$d_/journal.jsonl" ] || refus "référence v8 $x_ : $d_/journal.jsonl absent"
  ENVOIS="$ENVOIS $d_/journal.jsonl=reference-v8/$x_/calme/journal.jsonl"
done
case " $REFERENCES_V8 " in *" b2="*" a4="*|*" a4="*" b2="*) ;; *) refus "REFERENCES_V8 : b2 et a4 exigées (la porte de la machine les lit)" ;; esac
ENVOIS="$ENVOIS $REGLEMENT=reference-v8/reglement.txt"
dire "porte de la machine : références v8 ($REFERENCES_V8) et règlement ($SHA_REGLEMENT) envoyés"

# ---------------------------------------------------------------- la marge de la clé OpenRouter des robots
# (relance v10, mesures/v10-23-11.md) le 23/11, la clé des robots a atteint sa limite propre en plein palier (HTTP 403 « Key
# limit exceeded ») : sa marge (GET /api/v1/key : limit, usage, limit_remaining) doit payer le plafond des robots de la
# page de dépense plus la marge (charge.cle_openrouter : max(5 $, 20 %)), sinon refus. Lue avant la location (--verifier)
# et juste après (lancement) ; la machine la relit avant le calme, la rampe et chaque palier. La clé n'est jamais écrite
# (seuls limit, usage et limit_remaining vont dans <nom>-marge-cle.json). À sec : seulement avec une fausse réponse
# (ROBOTS_CLE_URL_A_SEC=file://…), refusée hors de l'à sec.
CLE_URL="https://openrouter.ai/api/v1/key"
if [ -n "${ROBOTS_CLE_URL_A_SEC:-}" ]; then
  [ -n "$A_SEC_A" ] || refus "ROBOTS_CLE_URL_A_SEC n'est permise qu'à sec : une vraie campagne lit la vraie clé"
  CLE_URL="$ROBOTS_CLE_URL_A_SEC"
fi
if [ -z "$A_SEC_A" ] || [ -n "${ROBOTS_CLE_URL_A_SEC:-}" ]; then
  mc_=$(PYTHONPATH="$DEPOT" "$PY_TAU" -m charge.cle_openrouter verifier --besoin "$ROBOTS_PLAFOND_V10_USD" --url "$CLE_URL" \
          --sortie "$DEST_RACINE/$NOM-marge-cle.json" 2>&1); rc_=$?
  mc_=$(printf '%s' "$mc_" | tail -1 | cut -c1-400)
  # après la location (lancement sans --verifier), refus() détruit les machines louées (vérifié) avant de sortir
  [ "$rc_" = 0 ] || refus "clé des robots (code $rc_) : $mc_"
  dire "clé des robots : $mc_"
fi

# ---------------------------------------------------------------- les deux machines
# (relecture du 22/11) --verifier : TOUS les refus ci-dessus (valeurs, adaptateur, référence v8, graine, dépôt commis) sont
# joués AVANT de louer les deux H100 ; sans les fichiers de location, les machines ne sont pas contrôlées (elles n'existent pas
# encore), avec eux leurs hôtes le sont ; rien n'est lancé. À lancer avant la location, puis sans --verifier après.
if [ "$VERIFIER" = 1 ] && [ -z "$LOC_A" ]; then
  dire "VÉRIFIÉ avant location : valeurs du protocole, adaptateur, référence v8, graine (empreinte commitée, $age_h h), dépôt commis (HEAD $(git -C "$DEPOT" rev-parse --short HEAD)) ; louer les machines, puis relancer sans --verifier"
  exit 0
fi
[ -f "$LOC_A" ] || refus "--loc-a : le fichier de la location A (pod/louer_vast.py --seance x30 --sans-robots)"
ha=$(python3 -c "import json, sys; print(json.load(open(sys.argv[1]))['hote'])" "$LOC_A") && [ -n "$ha" ] \
  || refus "--loc-a : hôte illisible dans $LOC_A"
hb=""
if [ "$NB" = 2 ]; then
  [ -f "$LOC_B" ] || refus "--loc-b : la forme $FORME joue deux machines"
  hb=$(python3 -c "import json, sys; print(json.load(open(sys.argv[1]))['hote'])" "$LOC_B") && [ -n "$hb" ] \
    || refus "--loc-b : hôte illisible dans $LOC_B"
  [ -n "$A_SEC_A" ] || [ "${ha#*@}" != "${hb#*@}" ] || refus "les deux machines sont sur le même hôte (${ha#*@})"
fi
if [ "$VERIFIER" = 1 ]; then dire "VÉRIFIÉ : refus joués, machines distinctes ($ha${hb:+ ; $hb}) ; rien n'est lancé"; exit 0; fi
# (relecture du 22/11) le test de chaleur EN CHARGE de chaque machine, avant tout lancement (règle du 19/11 ; la page compte
# « test de chaleur compris ») : non saine ou test impossible, la machine est détruite (vérifié), jamais laissée allumée à vide.
# À sec, CHALEUR_A_SEC=1 le joue avec les faux outils (CHALEUR_SCRIPT, LOUEUR_CMD : refusés hors de l'à sec).
if [ -z "$A_SEC_A" ] || [ "${CHALEUR_A_SEC:-0}" = 1 ]; then
  dire "test de chaleur en charge des machines louées (200 s, en parallèle)"
  bash "$ICI/chaleur-avant-lancement.sh" "$LOC_A" "$NOM-a" > "$DEST_RACINE/$NOM-a.chaleur.log" 2>&1 & ch_a=$!
  ch_b=""; [ "$NB" = 2 ] && { bash "$ICI/chaleur-avant-lancement.sh" "$LOC_B" "$NOM-b" > "$DEST_RACINE/$NOM-b.chaleur.log" 2>&1 & ch_b=$!; }
  wait "$ch_a"; rca=$?; rcb=0; [ -n "$ch_b" ] && { wait "$ch_b"; rcb=$?; }
  cat "$DEST_RACINE/$NOM-a.chaleur.log" "$DEST_RACINE/$NOM-b.chaleur.log" 2>/dev/null | tee -a "$DEST_RACINE/$NOM.log" > /dev/null
  if [ "$rca" != 0 ] || [ "$rcb" != 0 ]; then
    # (relecture de Sol, 2e passe) la machine dont le test est passé n'a rien fait tourner : elle est détruite aussi, jamais
    # laissée louée en attente ; la destruction n'est affirmée qu'après vérification (état Vast « absente »).
    # (troisième passe de Sol du 23/11, P1) les codes de pod/chaleur-avant-lancement.sh : 0 saine ; 4 non saine, détruite et
    # vérifiée ; 5 non saine, destruction NON vérifiée. Tout autre code (tué par un signal : 128 + n ; mort en route) est une
    # fin ANORMALE : rien ne dit que la machine a été détruite ni signalée. Toute machine que son test n'a pas prouvée
    # détruite (code 4) est donc vérifiée puis détruite ici, et une absence inconnue finit en ALERTE explicite.
    bilan=""; inconnue=""
    for x in a $( [ "$NB" = 2 ] && echo b ); do
      if [ "$x" = a ]; then rc_="$rca"; loc_="$LOC_A"; else rc_="$rcb"; loc_="$LOC_B"; fi
      case "$rc_" in
        4) bilan="$bilan $x : non saine, détruite (vérifié par son test) ;"; continue ;;
        0) quoi="saine, rien n'y a tourné" ;;
        5) quoi="non saine, destruction non vérifiée par son test" ;;
        *) quoi="fin ANORMALE du test de chaleur (code $rc_$( [ "$rc_" -gt 128 ] 2>/dev/null && echo ", signal $(( rc_ - 128 ))" )), ni détruite ni signalée par son test"
           dire "ALERTE : machine $x, $quoi ; vérification puis destruction" ;;
      esac
      if bash "$ICI/detruire-machine-verifiee.sh" "$loc_" "$NOM-$x" >> "$DEST_RACINE/$NOM.log" 2>&1; then
        bilan="$bilan $x : $quoi ; détruite ici (vérifié) ;"
      else
        bilan="$bilan $x : $quoi ; destruction ici non vérifiée ;"; inconnue="$inconnue $x"
      fi
    done
    dire "REFUS : test de chaleur non passé (A code $rca, B code $rcb) ;$bilan rien n'est lancé (voir $DEST_RACINE/$NOM-?.chaleur.log)"
    if [ -n "$inconnue" ]; then
      t_="ALERTE : MACHINE PEUT-ÊTRE ENCORE LOUÉE ($inconnue ) : absence inconnue après la destruction ; la détruire à la main (python3 pod/loueur_outils.py detruire vast <id>, puis etat vast <id> jusqu'à « absente ») ; voir $DEST_RACINE/$NOM.log"
      dire "$t_"; echo "$(date +%Y-%m-%dT%H:%M:%S) $t_" >> "$DEST_RACINE/$NOM-ALERTE.txt"
    fi
    DETRUITES=1; exit 4
  fi
  dire "test de chaleur : saines"
fi
COMMUN="AUTO_SCRIPT=pod/atelier/campagne-v10.sh AUTO_APRES_MIN=1 AUTO_QUALITE=0 X30_ABAB_MAX=0 SANS_SGLANG=1 SANS_VENV_LC=1 $ENV_GAGNANT"
# les valeurs du protocole, telles qu'écrites (la machine les revérifie : charge.campagne_v10 verifier)
COMMUN="$COMMUN $(PYTHONPATH="$DEPOT" "$PY_TAU" -c "import sys; from charge.campagne_v10 import valeurs; print(' '.join(f'{k}={v}' for k, v in valeurs(sys.argv[1]).items()))" "$PROTOCOLE")"
COMMUN="$COMMUN PALIERS_V10=$PALIERS"
COMMUN="$COMMUN GRAINE_V10=officielle:$GRAINE_NOM ROBOTS_PLAFOND_V10_USD=$ROBOTS_PLAFOND_V10_USD"
# (oui d'Amir du 23/11) le contrôle avant envoi (la machine le force aussi) et l'empreinte du règlement de la porte
COMMUN="$COMMUN AGENT_CONTROLE_ENVOI=1 REGLEMENT_SHA256=$SHA_REGLEMENT"
lancer() {   # lancer <a|b> <location> <dossier à sec>
  local x="$1"; local args=(--nom "$NOM-$1" --location "$2" --periode "$PERIODE" ${X30_ADAPT[@]+"${X30_ADAPT[@]}"})
  if [ -n "$3" ]; then args+=(--a-sec "$3"); else args+=(${CLE:+--cle "$CLE"} --machine "vast $(python3 -c "import json, sys; m = json.load(open(sys.argv[1])); print(m['id'], m['hote'], m['port_ssh'])" "$2")"); fi
  # (relecture de Sol, P1) les valeurs officielles viennent APRÈS les variables libres (la dernière gagne) ; les variables
  # libres ne sont permises qu'à sec (refusées plus haut sinon)
  ENVOIS_EN_PLUS="$ENVOIS" VARS_EN_PLUS="${VARS_EN_PLUS:-} $( [ "$x" = b ] && echo "${VARS_B_EN_PLUS:-}" || echo "${VARS_A_EN_PLUS:-}") $COMMUN ROLE=$x" \
    bash "$ICI/x30-26b-mac.sh" "${args[@]}" > "$DEST_RACINE/$NOM-$x.lanceur.log" 2>&1
}
sur() {   # sur <x> <arguments de pod/atelier/sur-machine.sh>
  local x="$1"; shift
  if [ "$x" = a ] && [ -n "$A_SEC_A" ]; then bash "$ICI/atelier/sur-machine.sh" --a-sec "$A_SEC_A" "$@"
  elif [ "$x" = b ] && [ -n "$A_SEC_B" ]; then bash "$ICI/atelier/sur-machine.sh" --a-sec "$A_SEC_B" "$@"
  else bash "$ICI/atelier/sur-machine.sh" --location "$( [ "$x" = a ] && echo "$LOC_A" || echo "$LOC_B")" "$@"; fi
}
dire "machine a (grille dès qu'elle est prête) : ${A_SEC_A:-$ha}"
LANCE=1
lancer a "$LOC_A" "$A_SEC_A" & pa=$!
[ -n "${PAUSE_B_S:-}" ] && sleep "$PAUSE_B_S"
pb=""
if [ "$NB" = 2 ]; then
  dire "machine b (grille au feu vert) : ${A_SEC_B:-$hb}"
  lancer b "$LOC_B" "$A_SEC_B" & pb=$!
fi

# ---------------------------------------------------------------- le feu vert de B
# (relecture du 22/11, BLOQUANT) la grille de A se lit dans TOUS les endroits où son journal peut vivre. Avec FIN_PAR_MACHINE=1
# (x30-26b-mac.sh) les flux continus sont coupés : <nom>-a.flux/seance/seance.log n'existe jamais, et la copie périodique
# <nom>-a/seance.log sature son compteur de trafic pendant les paliers (les 6 Go sont épuisés en 3 h environ). Restent la copie
# DIRECTE (<nom>-a.direct/seance.log : la fin de 16 Ko, chaque minute, bornée) et, une fois la machine finie, l'archive
# extraite (<nom>-a.finale/seance/seance.log). Sans elles, une grille finie de A passait pour « A terminée sans grille finie ».
grille_finie_de_a() {   # pose $raison et rend 0 si l'un des journaux de A dit « GRILLE FINIE »
  local f
  for f in "$DEST_RACINE/$NOM-a.direct/seance.log" "$DEST_RACINE/$NOM-a.finale/seance/seance.log" \
           "$DEST_RACINE/$NOM-a.flux/seance/seance.log" "$DEST_RACINE/$NOM-a/seance.log" "${A_SEC_A:+$A_SEC_A/seance/seance.log}"; do
    if [ -n "$f" ] && [ -f "$f" ] && grep -q "GRILLE FINIE" "$f"; then
      raison="grille de A finie : $(grep "GRILLE FINIE" "$f" | tail -1 | cut -c1-200)"; return 0
    fi
  done
  return 1
}
# (relecture du 22/11) la fin du LANCEUR n'est pas la fin de la MACHINE : x30-26b-mac.sh refuse (« REFUS : ») avant tout suivi
# quand le budget restant est sous 90 min (relance tardive après un redémarrage du Mac) ; la machine, elle, joue encore. Ce
# lanceur-là ne suit plus la machine : jamais une demande d'arrêt à l'autre machine sur cette seule fin.
refus_du_lanceur() { grep -q "REFUS :" "$DEST_RACINE/$NOM-$1.lanceur.log" 2>/dev/null; }
raison=""; [ -n "$pb" ] || raison="forme à une machine : pas de feu vert"
while [ -z "$raison" ]; do
  grille_finie_de_a && break
  if ! kill -0 "$pa" 2>/dev/null; then
    sleep "${RELIRE_APRES_FIN_S:-2}"; grille_finie_de_a && break      # l'archive finale vient d'être extraite : relue une dernière fois
    if refus_du_lanceur a; then raison="LANCEUR A REFUSÉ (relance tardive ?) : A n'est plus suivie par le Mac"; else raison="A terminée sans grille finie"; fi
    break
  fi
  if [ -n "$pb" ] && ! kill -0 "$pb" 2>/dev/null; then
    if refus_du_lanceur b; then raison="LANCEUR B REFUSÉ (relance tardive ?) : B n'est plus suivie par le Mac"; else raison="B terminée avant le feu vert"; fi
    break
  fi
  sleep "${ATTENTE_PAS_S:-20}"
done
dire "$raison"
# (Sol, passes 5 et 6) après la fin EFFECTIVE de chaque lanceur (après son wait) : s'il a fini sans que la séance soit
# partie (pas de <nom>-<x>.lance, écrit par pod/essai-h100-mac.sh une fois la séance lancée), on distingue :
# - un REFUS de pod/x30-26b-mac.sh lui-même (« x30 : REFUS : » : ses contrôles précèdent tout appel à essai-h100-mac.sh,
#   donc aucun lancement distant n'a été tenté) : la machine louée est détruite (vérifié), ou une ALERTE ;
# - tout autre cas (le lancement distant a pu partir) : jamais de destruction (une mesure peut tourner), une ALERTE écrite ;
#   l'échéance absolue de la location (onstart de pod/louer_vast.py) borne la dépense.
# Avec le fichier .lance, la machine joue ou a joué : sa fin est la sienne.
apres_lanceur() {   # apres_lanceur <a|b> <code du lanceur>
  local x_="$1" c_="$2" l_
  if [ "$x_" = a ]; then l_="$LOC_A"; else l_="$LOC_B"; fi
  [ -z "$A_SEC_A" ] && [ "${A_SEC_DEMANDEE:-0}" != 1 ] || return 0
  [ -f "$DEST_RACINE/$NOM-$x_.lance" ] && return 0
  if grep -q " x30 : REFUS :" "$DEST_RACINE/$NOM-$x_.lanceur.log" 2>/dev/null; then
    if [ -f "$l_" ] && bash "$ICI/detruire-machine-verifiee.sh" "$l_" "$NOM-$x_" >> "$DEST_RACINE/$NOM.log" 2>&1; then
      dire "machine $x_ détruite (vérifié) : son lanceur a refusé avant tout lancement (code $c_)"; return 0
    fi
    t_="machine $x_ ($l_) PEUT-ÊTRE ENCORE LOUÉE : lanceur refusé avant tout lancement, destruction non vérifiée"
  else
    t_="machine $x_ ($l_) PEUT-ÊTRE LOUÉE SANS SÉANCE : lanceur fini (code $c_) sans <nom>-$x_.lance ; la vérifier (python3 pod/loueur_outils.py etat vast <id>), la détruire si rien n'y tourne"
  fi
  dire "ALERTE : $t_"; echo "$(date +%Y-%m-%dT%H:%M:%S) ALERTE : $t_" >> "$DEST_RACINE/$NOM-ALERTE.txt"
}
envoyer_arret() {   # envoyer_arret <a|b> <raison> : jusqu'à 10 envois ; l'échec final est écrit (relecture du 22/11 : jamais sous silence)
  local x="$1" f="$DEST_RACINE/$NOM-arret-$1.txt" k
  echo "arrêt demandé $(date -u +%Y-%m-%dT%H:%M:%SZ) : $2" > "$f"
  for k in 1 2 3 4 5 6 7 8 9 10; do
    sur "$x" --envoyer "$f=seance/atelier/campagne-v10/ARRET_DEMANDE" > /dev/null 2>&1 && { dire "arrêt demandé à $x ($2)"; return 0; }
    sleep "${PAUSE_FEU_S:-30}"
  done
  dire "ATTENTION : demande d'arrêt NON envoyée à la machine $x ($2) après 10 essais : elle jouera ses paliers (B : au bout de son attente du feu vert, pour deux machines) ; poser $f en ARRET_DEMANDE à la main, ou la détruire"
  return 1
}
# (contradicteur du 22/11, P1-7) A arrêtée sans grille finie : le chiffre ne sera pas publiable (deux machines exigées) ;
# B ne reçoit pas le feu vert mais une demande d'arrêt propre, qu'elle lit pendant son attente (aucun palier payé pour rien)
case "$raison" in
  "LANCEUR "*) dire "ATTENTION : $raison ; aucune instruction n'est donnée à l'autre machine ; suivre la machine à la main (pod/atelier/sur-machine.sh)"; pb_arret=1
    # (Sol, passe 4) jamais sous silence : une ALERTE écrite. Pas de destruction ici : ce refus est celui d'une relance
    # tardive, la machine peut jouer encore ; son échéance absolue (onstart de pod/louer_vast.py) borne sa dépense
    echo "$(date +%Y-%m-%dT%H:%M:%S) ALERTE : $raison ; machine peut-être louée sans suivi : la vérifier (python3 pod/loueur_outils.py etat vast <id>) et la détruire si rien n'y tourne" >> "$DEST_RACINE/$NOM-ALERTE.txt" ;;
  "B terminée avant le feu vert"*)
    # (contradicteur, P1-8) sans B, le chiffre des formes à deux machines n'est pas publiable : A s'arrête avant son palier suivant
    kill -0 "$pa" 2>/dev/null && envoyer_arret a "B terminée avant le feu vert" ;;
  "A terminée sans grille finie"*)
    [ -n "$pb" ] && kill -0 "$pb" 2>/dev/null && envoyer_arret b "A sans grille finie"
    pb_arret=1 ;;
esac
if [ -z "${pb_arret:-}" ] && [ -n "$pb" ] && kill -0 "$pb" 2>/dev/null; then
  FV="$DEST_RACINE/$NOM-feu-vert.txt"; echo "feu vert $(date -u +%Y-%m-%dT%H:%M:%SZ)" > "$FV"
  ok=1; for _ in 1 2 3 4 5 6 7 8 9 10; do sur b --envoyer "$FV=seance/atelier/campagne-v10/FEU_VERT" > /dev/null 2>&1 && { ok=0; break; }; sleep "${PAUSE_FEU_S:-30}"; done
  [ "$ok" = 0 ] && dire "feu vert posé sur B" || dire "ATTENTION : feu vert NON posé sur B : B jugera la capacité pour deux machines au bout de son attente"
fi
wait "$pa"; ra=$?; dire "machine a terminée (code $ra)"; apres_lanceur a "$ra"
rb=0; [ -n "$pb" ] && { wait "$pb"; rb=$?; dire "machine b terminée (code $rb)"; apres_lanceur b "$rb"; }

# ---------------------------------------------------------------- qualité, contrôle sémantique, chiffre
camp() {   # le dossier de la campagne d'une machine sur le Mac (archive finale, sinon copie continue)
  local x="$1" d
  for d in "$DEST_RACINE/$NOM-$x.finale/seance/atelier/campagne-v10" "$DEST_RACINE/$NOM-$x/atelier/campagne-v10" \
           "$DEST_RACINE/$NOM-$x.flux/seance/atelier/campagne-v10"; do [ -d "$d" ] && { echo "$d"; return 0; }; done
  return 1
}
fins=(); lims=(); sans_arch=()
for x in $( [ "$NB" = 2 ] && echo "a b" || echo a); do
  d=$(camp "$x") || { dire "machine $x : aucun dossier de campagne rapatrié"; continue; }
  lims+=(--machine "$x=$d")
  # (relecture du 22/11) sans l'archive finale vérifiée (copie périodique : tailles seulement, peut être partielle), le chiffre
  # n'est JAMAIS publiable et le dit (à sec, l'archive n'existe pas toujours : non exigée)
  if [ -z "$A_SEC_A" ] && [ ! -d "$DEST_RACINE/$NOM-$x.finale/seance/atelier/campagne-v10" ]; then
    sans_arch+=(--sans-archive "$x"); dire "ATTENTION : machine $x : pas d'archive finale vérifiée, le résultat vient d'une copie périodique ($d) : non publiable"
  fi
  [ -f "$d/calme/journal.jsonl" ] && fins+=(--finale "$x=$d/calme")
done
refs_calme=(); for r in $REFERENCES_V8; do refs_calme+=(--reference "${r%%=*}=${r#*=}/calme"); done
# (relecture du 22/11) l'ÉCHEC du calcul de la qualité (aucun fichier écrit) n'est pas « qualité non tenue » : un ancien
# résultat d'une relance n'est jamais relu, et sans fichier écrit le résultat dit « qualité non calculée »
rm -f "$DEST_RACINE/$NOM-qualite.json"
q=""; qrc=0
if [ ${#fins[@]} -gt 0 ]; then
  q=$(PYTHONPATH="$DEPOT" "$PY_TAU" -m charge.campagne_v9 qualite "${fins[@]}" "${refs_calme[@]}" --sortie "$DEST_RACINE/$NOM-qualite.json" 2>&1 | tail -1); qrc=$?
  # le code de sortie de `qualite` dit le VERDICT (1 : « NE TIENT PAS », fichier écrit) : le calcul n'est en échec que si
  # AUCUN résultat n'est écrit (référence introuvable, journal absent, erreur Python)
  if [ ! -s "$DEST_RACINE/$NOM-qualite.json" ]; then
    dire "ATTENTION : calcul de la qualité EN ÉCHEC (code $qrc : $q) : rien n'est jugé"
  fi
fi
dire "qualité au calme contre la référence v8 (appariée, chaque paire) : ${q:-aucun calme}"
s=""; [ ${#lims[@]} -gt 0 ] && s=$(v10 semantique "${lims[@]}" --systeme "$REGLEMENT" --sortie "$DEST_RACINE/$NOM-semantique" 2>&1 | tail -1)
dire "contrôle sémantique automatique (calmes, calmes ciblés, paliers du chiffre) : ${s:-aucun texte} (rapport : $DEST_RACINE/$NOM-semantique/rapport.json)"
# (gel v10) la relecture indépendante : le plan (toutes les alertes, l'échantillon fixé des conversations sans alerte) écrit
# AVANT toute lecture ; deux relecteurs indépendants du candidat remplissent relecture.tsv (lecteur Sonnet, puis
# contradicteur Opus) ; la règle v10 (charge.campagne_v10 regle) décide ; le résultat est refait avec --relecture-v10
RV="$DEST_RACINE/$NOM-relecture-v10"
[ ${#lims[@]} -gt 0 ] && dire "relecture indépendante : plan $(v10 a_relire "${lims[@]}" --systeme "$REGLEMENT" --sortie "$RV" 2>&1 | tail -1) ; à remplir : $RV/relecture.tsv (textes : $RV/a-relire.md)"
resultat_v10() {
  v10 resultat ${lims[@]+"${lims[@]}"} ${sans_arch[@]+"${sans_arch[@]}"} --paliers "$PALIERS" --machines "$NB" --occasions "$OCC" --forme "$FORME" \
    --calme-attendu "$CALME_ATTENDU" --cible-attendu "$CIBLE_ATTENDU" --qualite "$DEST_RACINE/$NOM-qualite.json" --semantique "$DEST_RACINE/$NOM-semantique/rapport.json" \
    --relecture-v10 "$RV" --systeme "$REGLEMENT" --sortie "$DEST_RACINE/$NOM-resultat.json" 2>&1 | tee -a "$DEST_RACINE/$NOM.log"
}
resultat_v10
dire "résultat : $DEST_RACINE/$NOM-resultat.json ; après la relecture indépendante, le refaire (même commande, il relit $RV/relecture.tsv)"
[ "$ra" = 0 ] && [ "$rb" = 0 ]
