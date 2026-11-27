#!/usr/bin/env bash
# La campagne officielle v9 (banc/PROTOCOLE.md, bloc v9 en tête), côté Mac : deux H100 SXM sur deux hôtes Vast différents,
# lancées ensemble et **décalées sans chevauchement des grilles** : A (ROLE=a) joue sa grille dès qu'elle est prête ; B
# (ROLE=b) prépare tout (poids, fusion des poids distillés, deux instances, qualité au calme) puis attend FEU_VERT, que ce
# script pose sur B dès que le journal de A écrit « GRILLE FINIE » (ou que A s'arrête). Chaque machine mesure elle-même la
# capacité des robots juste avant sa grille. Chaque machine est suivie par pod/essai-h100-mac.sh (flux continus, copie
# vérifiée, minuterie, destruction vérifiée) ; une fois lancées, elles ne dépendent plus du Mac (sans feu vert, B juge la
# capacité pour deux machines à la fois, au bout de FEU_MAX_MIN).
#
# Avant tout lancement, des refus (code 3) :
# - L_FINALE pas écrit dans le protocole (`L_FINALE = <n>` du bloc v9 : le genou du rejeu × 0,95) ;
# - l'adaptateur distillé : celui du protocole (`ADAPTATEUR_26_SHA256 = aucun` ou son empreinte), et lui seul ;
# - le gabarit : `GABARIT_26 = actuel` ou `corrige` (inscrit par la mise au point, pod/mise-au-point-26b-mac.sh) ;
# - l'identité de la référence v8 (charge.campagne_v9 identite : BANQUE_VARIANTE vide, robot, tâches, service, journaux v8
#   rejugés) : si elle a changé, la référence n'est plus comparable et rien ne part ;
# - la graine officielle v9 : présente, d'empreinte commitée (banc/graine-officielle-v9.txt dans HEAD), tirée au dernier
#   moment (48 h au plus) ; fichiers de séance identiques au commit ; deux machines sur deux hôtes.
# Après : le chiffre de chaque machine (charge.campagne_v9 limite), le plus bas des deux, le rapport sur la référence v8
# (le plus bas : la plus petite finale sur la plus grande référence), la qualité appariée contre les deux calmes v8.
#
#   python -m charge.calendrier tirer --nom officielle-v9          # empreinte à commiter dans banc/graine-officielle-v9.txt
#   bash pod/campagne26-h100-mac.sh --nom campagne26-h100-<date> --cle ~/.ssh/runpod_ed25519 \
#     --a "vast <id> root@<ip> <port>" --b "vast <id> root@<ip> <port>" [--adaptateur <dossier entrainement/ de la distillation>]
# Relancer la même commande reprend. À sec (pod/campagne26-h100-a-sec.sh) : --a-sec DOSSIER_A DOSSIER_B.
set -uo pipefail
ICI="$(cd "$(dirname "$0")" && pwd)"; DEPOT="$(cd "$ICI/.." && pwd)"
A="" B="" CLE="" A_SEC_A="" A_SEC_B="" NOM="campagne26-h100-$(date +%Y%m%d-%H%M)" PERIODE=300 GRAINE_NOM=officielle-v9 ADAPT=""
while [ $# -gt 0 ]; do
  case "$1" in
    --a) A="$2"; shift ;; --b) B="$2"; shift ;; --cle) CLE="$2"; shift ;;
    --a-sec) A_SEC_A="$2"; A_SEC_B="$3"; shift 2 ;; --nom) NOM="$2"; shift ;; --periode) PERIODE="$2"; shift ;;
    --graine) GRAINE_NOM="$2"; shift ;; --adaptateur) ADAPT="$2"; shift ;;
    *) echo "option inconnue : $1"; exit 2 ;;
  esac
  shift
done
DEST_RACINE="${DEST_RACINE:-$HOME/.cache/agent-sous-charge/seances}"
PROTOCOLE="${PROTOCOLE:-$DEPOT/banc/PROTOCOLE.md}"
PY_TAU="${PY_TAU:-$HOME/.cache/agent-sous-charge/venv-tau/bin/python}"
V8="${V8:-$HOME/.cache/agent-sous-charge/seances/campagne-h100-20261116-1350}"
REFERENCES_V8="${REFERENCES_V8:-b2=$V8-b2/m1-reference a4=$V8-a4/m1-reference}"
ATTENDU_V8="${ATTENDU_V8:-$DEPOT/banc/reference-v8.json}"
dire() { echo "$(date +%H:%M:%S) campagne26 : $*" | tee -a "$DEST_RACINE/$NOM.log"; }
refus() { dire "REFUS : $*"; exit 3; }
v9() { PYTHONPATH="$DEPOT" "$PY_TAU" -m charge.campagne_v9 "$@"; }
mkdir -p "$DEST_RACINE"
case "$DEST_RACINE" in "$HOME/Desktop"*) echo "refus : pas de données sur le Bureau (iCloud)"; exit 2 ;; esac

# ---------------------------------------------------------------- la grille (L_FINALE du protocole)
[ -n "$A_SEC_A" ] || [ "$PROTOCOLE" = "$DEPOT/banc/PROTOCOLE.md" ] || refus "PROTOCOLE=$PROTOCOLE : en vrai, seul le protocole du dépôt (gelé) fait foi"
L=$(v9 l_finale "$PROTOCOLE")
case "$L" in ''|*[!0-9.]*) refus "L_FINALE n'est pas fixé dans le protocole (« ${L:-ligne absente} » ; règle : le genou mesuré en rejeu × 0,95)" ;; esac
FINALE=$(v9 grille "$L") || refus "L_FINALE = $L : grille impossible"
dire "grille de la finale (L_FINALE = $L/min, 0,85 à 1,15 L) : $FINALE"

# ---------------------------------------------------------------- les poids : 26B d'origine ou distillé (protocole)
P_ADAPT=$(v9 adaptateur "$PROTOCOLE")
envois=()
case "$P_ADAPT" in
  aucun) [ -z "$ADAPT" ] || refus "le protocole dit « ADAPTATEUR_26_SHA256 = aucun » : pas de --adaptateur"
         SHA_ADAPT=""; dire "poids : le 26B d'origine (protocole)" ;;
  [0-9a-f]*)
    [ ${#P_ADAPT} = 64 ] || refus "ADAPTATEUR_26_SHA256 illisible dans le protocole ($P_ADAPT)"
    [ -n "$ADAPT" ] && [ -f "$ADAPT/adaptateur.safetensors" ] && [ -f "$ADAPT/adaptateur.json" ] \
      || refus "le protocole retient les poids distillés : --adaptateur <dossier entrainement/ de la séance de distillation> (adaptateur.safetensors, adaptateur.json)"
    h=$(shasum -a 256 "$ADAPT/adaptateur.safetensors" | cut -c1-64)
    [ "$h" = "$P_ADAPT" ] || refus "adaptateur d'empreinte $h, le protocole fixe $P_ADAPT"
    SHA_ADAPT="$P_ADAPT"
    envois+=(--envoyer "$ADAPT/adaptateur.safetensors=adaptateur26/adaptateur.safetensors" --envoyer "$ADAPT/adaptateur.json=adaptateur26/adaptateur.json")
    # le fusion.json de la séance de distillation (copié à côté de entrainement/) : la fusion de chaque machine doit le redonner
    FREF="${FUSION_REFERENCE:-$ADAPT/../fusion.json}"
    [ -f "$FREF" ] && envois+=(--envoyer "$FREF=adaptateur26/fusion-reference.json")
    dire "poids : distillés (adaptateur $SHA_ADAPT, $(du -h "$ADAPT/adaptateur.safetensors" | cut -f1)), refondus sur chaque machine" ;;
  *) refus "ADAPTATEUR_26_SHA256 n'est pas fixé dans le protocole (« ${P_ADAPT:-ligne absente} » : « aucun » ou l'empreinte retenue)" ;;
esac

# ---------------------------------------------------------------- le gabarit (GABARIT_26 du protocole, mise au point)
GAB=$(v9 gabarit "$PROTOCOLE")
case "$GAB" in
  actuel|corrige) dire "gabarit : « $GAB » (protocole, mise au point)" ;;
  *) refus "GABARIT_26 n'est pas fixé dans le protocole (« ${GAB:-ligne absente} » : « actuel » ou « corrige », inscrit par la mise au point)" ;;
esac

# ---------------------------------------------------------------- l'identité de la référence v8 (non rejouée)
refs=(); for r in $REFERENCES_V8; do refs+=(--reference "$r"); done
id=$(v9 identite --attendu "$ATTENDU_V8" "${refs[@]}" --sortie "$DEST_RACINE/$NOM-identite.json" 2>&1 | tail -1) \
  || refus "la référence v8 n'est plus celle que rendrait ce code ($id) : elle n'est plus comparable ; la rejouer demande une v9.1 (protocole v9, point 2)"
dire "référence v8 : $id"

# ---------------------------------------------------------------- la graine officielle v9 et son empreinte commitée
GRAINES="${GRAINES_DIR:-$HOME/.cache/agent-sous-charge/graines}"
[ -f "$GRAINES/$GRAINE_NOM.json" ] || refus "pas de graine officielle dans $GRAINES/$GRAINE_NOM.json (python -m charge.calendrier tirer --nom $GRAINE_NOM)"
e=$(cd "$DEPOT" && GRAINES_DIR="$GRAINES" python3 -c "from charge import calendrier as c; print(c.empreinte(c.lire_graine('$GRAINE_NOM')))")
attendue="${EMPREINTE_ATTENDUE:-$(git -C "$DEPOT" show HEAD:banc/graine-officielle-v9.txt 2>/dev/null | tr -d ' \n')}"
[ -n "$attendue" ] || refus "l'empreinte de la graine v9 n'est pas commitée (banc/graine-officielle-v9.txt dans HEAD)"
[ "$e" = "$attendue" ] || refus "la graine ($e) n'est pas celle de l'empreinte commitée ($attendue)"
[ "$e" != "$(python3 -c "import json; print(json.load(open('$DEPOT/banc/graine-officielle.json'))['empreinte'])")" ] \
  || refus "la graine v9 est la graine v8, révélée : il en faut une neuve"
git -C "$DEPOT" diff --quiet HEAD -- pod charge mcp_banque outils banc/PROTOCOLE.md 2>/dev/null \
  || { [ -n "$A_SEC_A" ] || refus "des fichiers de la séance diffèrent du commit (la configuration doit être figée)"; }
age_h=$(python3 -c "import os, time; print(int((time.time() - os.path.getmtime('$GRAINES/$GRAINE_NOM.json')) // 3600))")
[ "$age_h" -le "${GRAINE_AGE_MAX_H:-48}" ] || refus "la graine a été tirée il y a $age_h h (au plus ${GRAINE_AGE_MAX_H:-48} h : tirée au dernier moment)"
dire "graine officielle « $GRAINE_NOM » : empreinte $e, conforme au commit $(git -C "$DEPOT" rev-parse --short HEAD), tirée il y a $age_h h"

# ---------------------------------------------------------------- les deux machines, décalées
envois+=(--envoyer "$GRAINES/$GRAINE_NOM.json=graines/$GRAINE_NOM.json")
args_machine() {   # args_machine <spec « loueur id hôte port »> <dossier à sec> : remplit ARGS
  if [ -n "$2" ]; then ARGS=(--a-sec "$2")
  else set -- $1; ARGS=(--loueur "$1" --id "$2" --hote "$3" --port-ssh "$4" ${CLE:+--cle "$CLE"}); fi
}
lancer() {   # lancer <a|b> <spec> <dossier à sec> <variables pour la machine>
  local x="$1" ARGS
  args_machine "$2" "$3"
  DEST="$DEST_RACINE" bash "$ICI/essai-h100-mac.sh" --script pod/campagne26-h100.sh --nom "$NOM-$x" --periode "$PERIODE" \
    "${ARGS[@]}" "${envois[@]}" --env "$4" > "$DEST_RACINE/$NOM-$x.suivi.log" 2>&1
}
feu_vert() {   # FEU_VERT sur B (sa grille peut partir) ; quelques essais, la machine B tourne déjà
  local k hb pb
  if [ -n "$A_SEC_B" ]; then mkdir -p "$A_SEC_B/seance" && touch "$A_SEC_B/seance/FEU_VERT"; return; fi
  set -- $B; hb="$3"; pb="$4"
  for k in $(seq 10); do
    timeout 60 ssh -p "$pb" -o BatchMode=yes -o ConnectTimeout=20 -o StrictHostKeyChecking=accept-new ${CLE:+-i "$CLE"} "$hb" \
      "mkdir -p /workspace/seance && touch /workspace/seance/FEU_VERT" 2>/dev/null && return 0
    sleep 30
  done
  return 1
}
if [ -z "$A_SEC_A" ]; then
  [ -n "$A" ] && [ -n "$B" ] || { echo "il faut --a et --b (deux machines, décalées), ou --a-sec"; exit 2; }
  ha=$(echo "$A" | awk '{print $3}'); hb=$(echo "$B" | awk '{print $3}')
  [ "${ha#*@}" != "${hb#*@}" ] || refus "les deux machines sont sur le même hôte (${ha#*@})"
fi
COMMUN="L_FINALE=$L DEBITS_FINALE=$FINALE GRAINE=officielle:$GRAINE_NOM ADAPTATEUR_SHA256=$SHA_ADAPT GABARIT_26=$GAB HF_HUB_DISABLE_XET=1"
VARS_A="ROLE=a $COMMUN ${VARS_A_EN_PLUS:-}"
VARS_B="ROLE=b $COMMUN ${PORTS_B:-} ${VARS_B_EN_PLUS:-}"
dire "machine a (grille dès qu'elle est prête) : ${A:-$A_SEC_A}"
lancer a "$A" "$A_SEC_A" "$VARS_A" &
pa=$!
dire "machine b (grille au feu vert) : ${B:-$A_SEC_B}"
lancer b "$B" "$A_SEC_B" "$VARS_B" &
pb=$!
# le feu vert de B : quand A écrit « GRILLE FINIE » (flux continu ou copie), ou quand A s'arrête
raison=""
while [ -z "$raison" ]; do
  for f in "$DEST_RACINE/$NOM-a.flux/seance/seance.log" "$DEST_RACINE/$NOM-a/seance.log"; do
    [ -f "$f" ] && grep -q "GRILLE FINIE" "$f" && { raison="grille de A finie : $(grep "GRILLE FINIE" "$f" | tail -1 | cut -c1-200)"; break; }
  done
  [ -n "$raison" ] && break
  kill -0 "$pa" 2>/dev/null || { raison="A terminée sans grille finie"; break; }
  kill -0 "$pb" 2>/dev/null || { raison="B terminée avant le feu vert"; break; }
  sleep "${ATTENTE_PAS_S:-20}"
done
dire "$raison"
if kill -0 "$pb" 2>/dev/null; then
  feu_vert && dire "feu vert posé sur B" || dire "ATTENTION : feu vert NON posé sur B (SSH) : B jugera la capacité pour deux machines au bout de son attente"
fi
wait "$pa"; ra=$?; dire "machine a terminée (code $ra)"
wait "$pb"; rb=$?; dire "machine b terminée (code $rb)"

# ---------------------------------------------------------------- le chiffre, le gain, la qualité (§ 6, § 8, bloc v9)
fins=(); for x in a b; do [ -f "$DEST_RACINE/$NOM-$x/m2-finale/calme/journal.jsonl" ] && fins+=(--finale "$x=$DEST_RACINE/$NOM-$x/m2-finale/calme"); done
refs_calme=(); for r in $REFERENCES_V8; do refs_calme+=(--reference "${r%%=*}=${r#*=}/calme"); done
q=""; [ ${#fins[@]} -gt 0 ] && q=$(v9 qualite "${fins[@]}" "${refs_calme[@]}" --sortie "$DEST_RACINE/$NOM-qualite.json" 2>&1 | tail -1)
dire "qualité au calme contre la référence v8 (appariée, chaque paire) : ${q:-aucun calme}"
PYTHONPATH="$DEPOT" "$PY_TAU" - "$DEST_RACINE" "$NOM" "$ATTENDU_V8" <<'EOF' | tee -a "$DEST_RACINE/$NOM.log"
import json, os, sys
from charge.campagne_v9 import limite_publiee, plus_bas
racine, nom, attendu = sys.argv[1:]
ref = json.load(open(attendu))["machines"]
lim = {x: (limite_publiee(os.path.join(racine, f"{nom}-{x}", "m2-finale"))
           if os.path.isdir(os.path.join(racine, f"{nom}-{x}", "m2-finale")) else None) for x in ("a", "b")}
chiffre = plus_bas(lim)
n0 = max(m["limite_h"] for m in ref.values())    # la plus grande référence v8 : le rapport le plus bas
gains = {x: round(l["limite_h"] / n0, 3) for x, l in lim.items() if l and l.get("limite_h")}
q = json.load(open(os.path.join(racine, f"{nom}-qualite.json"))) if os.path.exists(os.path.join(racine, f"{nom}-qualite.json")) else None
out = {"machines": lim, "chiffre": chiffre, "reference_v8_h": {k: m["limite_h"] for k, m in ref.items()}, "n0_retenu_h": n0,
       "gain_par_machine": gains, "gain": (round(chiffre["limite_h"] / n0, 3) if chiffre.get("limite_h") else None),
       "qualite": {k: q[k] for k in ("tient", "regle", "paire_la_plus_defavorable", "ecart_le_plus_defavorable_points",
                                     "moitie_independante_sous_le_seuil")} if q else None}
json.dump(out, open(os.path.join(racine, f"{nom}-resultat.json"), "w"), ensure_ascii=False, indent=1)
print("campagne26 :", json.dumps(out, ensure_ascii=False))
EOF
[ "$ra" = 0 ] && [ "$rb" = 0 ]
