#!/usr/bin/env bash
# La mise au point de la v9, côté Mac (machine : pod/mise-au-point-26b.sh ; à sec : pod/mise-au-point-26b-a-sec.sh ;
# page : pod/page-depense-mise-au-point-26b.md). Une H100 SXM louée par l'orchestrateur après sa page de dépense ; ce
# script la suit par pod/essai-h100-mac.sh (envoi du dépôt et de l'adaptateur, lancement détaché, flux continus, copie
# vérifiée, minuterie de 2 h 30, destruction vérifiée), puis, la séance finie et copiée, **inscrit L_FINALE et GABARIT_26
# dans le bloc v9 du protocole** (python -m charge.mise_au_point inscrire), sans rien commiter ni geler.
#
#   bash pod/mise-au-point-26b-mac.sh --nom mise-au-point-26b-<date> --cle ~/.ssh/runpod_ed25519 \
#     --machine "vast <id> root@<ip> <port>" [--adaptateur <dossier entrainement/ de la distillation>]
# (ou ADAPTATEUR=<dossier> dans l'environnement). Relancer la même commande reprend (étapes de la machine).
# Refus avant tout lancement (code 3) : adaptateur sans ses deux fichiers ; adaptateur contraire au protocole (si
# ADAPTATEUR_26_SHA256 y est déjà fixé : « aucun » sans --adaptateur, ou cette empreinte) ; L_FINALE ou GABARIT_26 déjà
# inscrits (sauf --forcer : la mise au point ne réécrit pas en silence une valeur déjà là).
# --sans-inscrire : la séance seule ; l'inscription se fait plus tard (python -m charge.mise_au_point inscrire <séance>).
set -uo pipefail
ICI="$(cd "$(dirname "$0")" && pwd)"; DEPOT="$(cd "$ICI/.." && pwd)"
MACHINE="" CLE="" A_SEC_W="" NOM="mise-au-point-26b-$(date +%Y%m%d-%H%M)" PERIODE=300 ADAPT="${ADAPTATEUR:-}" INSCRIRE=1 FORCER=""
while [ $# -gt 0 ]; do
  case "$1" in
    --machine) MACHINE="$2"; shift ;; --cle) CLE="$2"; shift ;; --a-sec) A_SEC_W="$2"; shift ;;
    --nom) NOM="$2"; shift ;; --periode) PERIODE="$2"; shift ;; --adaptateur) ADAPT="$2"; shift ;;
    --sans-inscrire) INSCRIRE=0 ;; --forcer) FORCER=--forcer ;;
    *) echo "option inconnue : $1"; exit 2 ;;
  esac
  shift
done
DEST_RACINE="${DEST_RACINE:-$HOME/.cache/agent-sous-charge/seances}"
PROTOCOLE="${PROTOCOLE:-$DEPOT/banc/PROTOCOLE.md}"
PY_TAU="${PY_TAU:-$HOME/.cache/agent-sous-charge/venv-tau/bin/python}"
case "$DEST_RACINE" in "$HOME/Desktop"*) echo "refus : pas de données sur le Bureau (iCloud)"; exit 2 ;; esac
mkdir -p "$DEST_RACINE"
dire() { echo "$(date +%H:%M:%S) mise-au-point : $*" | tee -a "$DEST_RACINE/$NOM.log"; }
refus() { dire "REFUS : $*"; exit 3; }
v9() { PYTHONPATH="$DEPOT" "$PY_TAU" -m charge.campagne_v9 "$@"; }
[ -n "$A_SEC_W" ] || [ "$PROTOCOLE" = "$DEPOT/banc/PROTOCOLE.md" ] || refus "PROTOCOLE=$PROTOCOLE : en vrai, seul le protocole du dépôt"

# ---------------------------------------------------------------- ce que le protocole fixe déjà
for cle in L_FINALE GABARIT_26; do
  v=$( [ "$cle" = L_FINALE ] && v9 l_finale "$PROTOCOLE" || v9 gabarit "$PROTOCOLE")
  [ -n "$v" ] || refus "la ligne \`$cle = …\` manque au bloc v9 du protocole"
  [ "$v" = A_REMPLIR ] || [ -n "$FORCER" ] || [ "$INSCRIRE" = 0 ] || refus "$cle vaut déjà « $v » dans le protocole : la mise au point ne l'écrase pas (--forcer, ou --sans-inscrire)"
done
P_ADAPT=$(v9 adaptateur "$PROTOCOLE")
envois=(); SHA_ADAPT=""
if [ -n "$ADAPT" ]; then
  [ -f "$ADAPT/adaptateur.safetensors" ] && [ -f "$ADAPT/adaptateur.json" ] \
    || refus "--adaptateur $ADAPT : il faut adaptateur.safetensors et adaptateur.json (dossier entrainement/ de la distillation)"
  SHA_ADAPT=$(shasum -a 256 "$ADAPT/adaptateur.safetensors" | cut -c1-64)
  case "$P_ADAPT" in
    aucun) refus "le protocole dit « ADAPTATEUR_26_SHA256 = aucun » : pas de --adaptateur" ;;
    A_REMPLIR|"") dire "poids : distillés (adaptateur $SHA_ADAPT ; le protocole ne le fixe pas encore)" ;;
    *) [ "$P_ADAPT" = "$SHA_ADAPT" ] || refus "adaptateur d'empreinte $SHA_ADAPT, le protocole fixe $P_ADAPT" ;;
  esac
  envois+=(--envoyer "$ADAPT/adaptateur.safetensors=adaptateur26/adaptateur.safetensors" --envoyer "$ADAPT/adaptateur.json=adaptateur26/adaptateur.json")
  FREF="${FUSION_REFERENCE:-$ADAPT/../fusion.json}"
  [ -f "$FREF" ] && envois+=(--envoyer "$FREF=adaptateur26/fusion-reference.json")
  dire "poids : distillés (adaptateur $SHA_ADAPT, $(du -h "$ADAPT/adaptateur.safetensors" | cut -f1)), refondus sur la machine (voie A)"
else
  case "$P_ADAPT" in
    [0-9a-f]*) [ ${#P_ADAPT} != 64 ] || refus "le protocole retient les poids distillés ($P_ADAPT) : --adaptateur <dossier entrainement/>" ;;
  esac
  dire "poids : le 26B d'origine"
fi

# ---------------------------------------------------------------- la séance (une machine)
if [ -n "$A_SEC_W" ]; then ARGS=(--a-sec "$A_SEC_W")
else
  [ -n "$MACHINE" ] || { echo "il faut --machine \"<loueur> <id> <hôte> <port>\" (ou --a-sec)"; exit 2; }
  set -- $MACHINE; ARGS=(--loueur "$1" --id "$2" --hote "$3" --port-ssh "$4" ${CLE:+--cle "$CLE"})
fi
dire "séance $NOM : ${MACHINE:-$A_SEC_W}"
DEST="$DEST_RACINE" bash "$ICI/essai-h100-mac.sh" --script pod/mise-au-point-26b.sh --nom "$NOM" --periode "$PERIODE" \
  "${ARGS[@]}" ${envois[@]+"${envois[@]}"} --env "ADAPTATEUR_SHA256=$SHA_ADAPT HF_HUB_DISABLE_XET=1 ${VARS_EN_PLUS:-}" \
  > "$DEST_RACINE/$NOM.suivi.log" 2>&1
r=$?
dire "séance terminée (code $r) : $(tail -1 "$DEST_RACINE/$NOM.suivi.log" 2>/dev/null | cut -c1-200)"
S="$DEST_RACINE/$NOM"
[ -f "$S/resume.txt" ] && sed 's/^/  /' "$S/resume.txt" | tee -a "$DEST_RACINE/$NOM.log"

# ---------------------------------------------------------------- L_FINALE et le gabarit, inscrits sans geler
if [ "$INSCRIRE" = 1 ]; then
  [ -f "$S/mise-au-point.json" ] || { dire "pas de mise-au-point.json copié : rien n'est inscrit"; exit 1; }
  m=$(cd "$DEPOT" && PYTHONPATH="$DEPOT" "$PY_TAU" -m charge.mise_au_point inscrire "$S" --protocole "$PROTOCOLE" \
        ${PROVENANCE:+--provenance "$PROVENANCE"} $FORCER 2>&1) || { dire "inscription REFUSÉE : $m"; exit 1; }
  dire "inscrit dans $PROTOCOLE : $m"
  dire "à faire ensuite (pas ici) : relire, puis geler la v9 par un commit avec son empreinte (shasum -a 256 banc/PROTOCOLE.md)"
fi
[ "$r" = 0 ]
