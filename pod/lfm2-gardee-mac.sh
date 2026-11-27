#!/usr/bin/env bash
# La séance « LFM2 gardé » du 23/11 côté Mac (page : pod/page-depense-lfm2-gardee.md ; machine : pod/x30-26b.sh puis
# pod/atelier/lfm2-gardee.sh par le pilote automatique). Un lanceur mince sur pod/x30-26b-mac.sh (la protection de l'atelier
# inchangée : échéance absolue, fin par la machine, copie continue, preuve liée, garde du Mac, récupération), sur le modèle
# de pod/reparation-26b-mac.sh :
#   1. l'adaptateur de l'époque 5 de la location 3 vérifié AVANT tout lancement (charge.lfm2_gardee adaptateur : sha256
#      épinglé f5bd0a8c…, entraînement fini de 5 époques sur le corpus v3), sinon refus (code 3) ; jamais un fichier du Bureau ;
#   2. envoyé tel quel sous /workspace/lfm2-e5/ (ENVOIS_EN_PLUS, 46 Mo) ; la machine le revérifie avant la fusion ;
#   3. les réglages de la page § 5 (VARS_EN_PLUS posé par l'appelant : à sec seulement) ;
#   4. --verifier : tous les refus joués AVANT de louer, rien n'est lancé ; sinon le test de chaleur (machine non saine
#      détruite et vérifiée), puis pod/x30-26b-mac.sh.
#   bash pod/lfm2-gardee-mac.sh --verifier
#   bash pod/lfm2-gardee-mac.sh --nom lfm2-gardee-<date> --cle ~/.ssh/runpod_ed25519 --location <fichier de louer_vast.py>
#   GARDEE_SECOND_CALME=0 bash pod/lfm2-gardee-mac.sh …   # sans le calme « envoi seul » (descriptif)
set -uo pipefail
ICI="$(cd "$(dirname "$0")" && pwd)"; DEPOT="$(cd "$ICI/.." && pwd)"
refus() { echo "$(date +%H:%M:%S) lfm2-gardee : REFUS : $*" >&2; exit 3; }
A="${ADAPTATEUR_LFM2_E5:-$(cd "$DEPOT" && python3 -c "from charge.lfm2_gardee import ARCHIVE_E5; print(ARCHIVE_E5)")}"
case "$A" in "$HOME/Desktop"*) refus "l'adaptateur est sur le Bureau (iCloud) : $A" ;; esac
va_=$(cd "$DEPOT" && python3 -m charge.lfm2_gardee adaptateur "$A" 2>&1) || refus "adaptateur de l'époque 5 non conforme ($A) : $(printf '%s' "$va_" | tail -1 | cut -c1-300)"
h=$(shasum -a 256 "$A/adaptateur.safetensors" | cut -c1-64)
SECOND="${GARDEE_SECOND_CALME:-1}"
case "$SECOND" in 0|1) ;; *) refus "GARDEE_SECOND_CALME vaut 0 ou 1 (pas « $SECOND »)" ;; esac
# les passages épinglés (la référence du 22/11) : le fichier commis, à son empreinte
(cd "$DEPOT" && python3 -c "from charge.lfm2_gardee import passages; assert len(passages()) == 360") 2>/dev/null || refus "banc/passages-lfm2-gardee-23-11.json absent ou d'une autre empreinte"
echo "$(date +%H:%M:%S) lfm2-gardee : adaptateur de l'époque 5 vérifié ($h) : $A"
LOC=""; A_SEC_=0; VERIFIER=0; prec_=""
for a_ in "$@"; do [ "$prec_" = --location ] && LOC="$a_"; [ "$a_" = --a-sec ] && A_SEC_=1; [ "$a_" = --verifier ] && VERIFIER=1; prec_="$a_"; done
# les réglages en plus (ils viennent après ceux de la page et gagnent) ne sont permis qu'à sec : un reste de répétition
# (ROBOTS_PLAFOND_USD, X30_LIBRE_GO_FORCE, N_QUALITE) lèverait le plafond des robots ou changerait la mesure
[ "$A_SEC_" = 1 ] || [ -z "${VARS_EN_PLUS:-}" ] || refus "VARS_EN_PLUS posé hors de l'à sec (\"${VARS_EN_PLUS:0:60}\") : une vraie séance joue les réglages de la page de dépense"
export ENVOIS_EN_PLUS="$A/adaptateur.safetensors=lfm2-e5/adaptateur.safetensors $A/adaptateur.json=lfm2-e5/adaptateur.json${ENVOIS_EN_PLUS:+ $ENVOIS_EN_PLUS}"
# les réglages de la page § 5 : sans le 26B (ni poids, ni MTP, ni fusion), LFM2 brut installé (le candidat de la fusion), ni
# SGLang, ni llm-compressor, ni A/B/B/A ; le plafond des robots de la séance 0,60 $ (deux calmes à ≈ 0,15 $ mesurés) ; le
# script de la séance lancé par le pilote automatique 1 min après l'ouverture
export VARS_EN_PLUS="HOTE_REQUIS=0 CANDIDATS=lfm2-8b-a1b SFT_SANS_26B=1 SANS_SGLANG=1 SANS_VENV_LC=1 AUTO_QUALITE=0 X30_ABAB_MAX=0 ROBOTS_PLAFOND_USD=0.60 GARDEE_SECOND_CALME=$SECOND AUTO_SCRIPT=pod/atelier/lfm2-gardee.sh AUTO_APRES_MIN=1${VARS_EN_PLUS:+ $VARS_EN_PLUS}"
# une vraie machine reçoit `git archive HEAD` (pod/essai-h100-mac.sh) : tout ce que la séance exécute doit être COMMIS
if [ "$A_SEC_" = 0 ]; then
  sale=$(git -C "$DEPOT" status --porcelain -- pod charge outils mcp_banque banc/passages-lfm2-gardee-23-11.json 2>&1) || refus "git status illisible ($sale)"
  [ -z "$sale" ] || refus "fichiers non commis dans ce que la machine exécute : $(printf '%s' "$sale" | head -5 | tr '\n' ' ') : commit, puis relancer"
  for f_ in pod/atelier/lfm2-gardee.sh charge/lfm2_gardee.py banc/passages-lfm2-gardee-23-11.json; do
    git -C "$DEPOT" cat-file -e "HEAD:$f_" 2>/dev/null || refus "$f_ absent de HEAD"
  done
  # les deux contrôles dans le code commis : l'agent les lit, le moteur les écrit à l'en-tête de chaque journal
  # (répétition à sec du 23/11) jamais « grep -q » derrière un tube sous pipefail : grep sort au premier motif, git reçoit
  # SIGPIPE et le tube échoue ; on compte sur la sortie entière
  n_=$(git -C "$DEPOT" show HEAD:charge/agent.py 2>/dev/null | grep -c "controle_actions: bool\|erreur_interne=interne")
  [ "${n_:-0}" -ge 2 ] || refus "charge/agent.py de HEAD sans le contrôle des actions ou sans la marque d'erreur interne"
  n_=$(git -C "$DEPOT" show HEAD:charge/moteur.py 2>/dev/null | grep -c 'controle_actions=bool(getattr')
  [ "${n_:-0}" -ge 1 ] || refus "charge/moteur.py de HEAD n'écrit pas le contrôle des actions à l'en-tête"
fi
if [ "$VERIFIER" = 1 ]; then
  echo "$(date +%H:%M:%S) lfm2-gardee : VÉRIFIÉ avant location : adaptateur ($h), passages épinglés, second calme $SECOND, dépôt commis (HEAD $(git -C "$DEPOT" rev-parse --short HEAD))"
  exit 0
fi
if [ "$A_SEC_" = 0 ] && [ -n "$LOC" ]; then
  # jamais une machine laissée allumée à vide : les codes de pod/chaleur-avant-lancement.sh (0 saine ; 4 non saine, détruite
  # et vérifiée ; 5 destruction non vérifiée) ; tout autre code est une fin ANORMALE : vérification puis destruction ici
  rc_=0; bash "$ICI/chaleur-avant-lancement.sh" "$LOC" lfm2-gardee || rc_=$?
  if [ "$rc_" != 0 ]; then
    [ "$rc_" = 4 ] && exit 4
    echo "$(date +%H:%M:%S) lfm2-gardee : ALERTE : test de chaleur fini en code $rc_ (machine ni prouvée détruite ni saine) : vérification puis destruction" >&2
    if bash "$ICI/detruire-machine-verifiee.sh" "$LOC" lfm2-gardee; then exit 4; fi
    echo "$(date +%H:%M:%S) lfm2-gardee : ALERTE : MACHINE PEUT-ÊTRE ENCORE LOUÉE : destruction non vérifiée (python3 pod/loueur_outils.py detruire vast <id>)" >&2
    exit 5
  fi
fi
exec bash "$ICI/x30-26b-mac.sh" "$@"
