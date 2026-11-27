#!/usr/bin/env bash
# Lanceur de la collecte DAgger LFM2.
set -uo pipefail
PY="${PY_MAC:-python3}"
ICI="$(cd "$(dirname "$0")" && pwd)"; DEPOT="$(cd "$ICI/.." && pwd)"
refus() { echo "$(date +%H:%M:%S) dagger-lfm2 : REFUS : $*" >&2; exit 3; }
A="${ADAPTATEUR_LFM2_E5:-$(cd "$DEPOT" && "$PY" -c "from charge.lfm2_gardee import ARCHIVE_E5; print(ARCHIVE_E5)")}"
case "$A" in "$HOME/Desktop"*) refus "l'adaptateur est sur le Bureau (iCloud) : $A" ;; esac
va_=$(cd "$DEPOT" && "$PY" -m charge.lfm2_gardee adaptateur "$A" 2>&1) || refus "adaptateur de l'époque 5 non conforme ($A) : $(printf '%s' "$va_" | tail -1 | cut -c1-300)"
h=$(shasum -a 256 "$A/adaptateur.safetensors" | cut -c1-64)
REG="${REGLEMENT_DAGGER:-$(cd "$DEPOT" && "$PY" -c "from charge.dagger_lfm2 import REGLEMENT_ETIQUETAGE; print(REGLEMENT_ETIQUETAGE)")}"
rh=$(shasum -a 256 "$REG" 2>/dev/null | cut -c1-64)
attendu=$(cd "$DEPOT" && "$PY" -c "from charge.dagger_lfm2 import REGLEMENT_SHA256; print(REGLEMENT_SHA256)")
[ -n "$attendu" ] && [ "$rh" = "$attendu" ] || refus "règlement absent ou d'une autre empreinte"
# les passages épinglés : le fichier commis, à son empreinte
(cd "$DEPOT" && "$PY" -c "from charge.dagger_lfm2 import passages; assert len(passages()) == 176") 2>/dev/null || refus "banc/passages-dagger-lfm2-24-11.json absent ou d'une autre empreinte"
echo "$(date +%H:%M:%S) dagger-lfm2 : adaptateur de l'époque 5 vérifié ($h) : $A"
LOC=""; A_SEC_=0; VERIFIER=0; prec_=""
for a_ in "$@"; do [ "$prec_" = --location ] && LOC="$a_"; [ "$a_" = --a-sec ] && A_SEC_=1; [ "$a_" = --verifier ] && VERIFIER=1; prec_="$a_"; done
# les réglages en plus (ils viennent après ceux de la page et gagnent) ne sont permis qu'à sec : un reste de répétition
# (ROBOTS_PLAFOND_USD, X30_LIBRE_GO_FORCE, N_QUALITE) lèverait le plafond des robots ou changerait la mesure
[ "$A_SEC_" = 1 ] || [ -z "${VARS_EN_PLUS:-}" ] || refus "VARS_EN_PLUS posé hors de l'à sec (\"${VARS_EN_PLUS:0:60}\") : une vraie séance joue les réglages de la page de dépense"
export ENVOIS_EN_PLUS="$A/adaptateur.safetensors=lfm2-e5/adaptateur.safetensors $A/adaptateur.json=lfm2-e5/adaptateur.json $REG=dagger/reglement.txt${ENVOIS_EN_PLUS:+ $ENVOIS_EN_PLUS}"
# les réglages de la page § 5 : sans le 26B (ni poids, ni MTP, ni fusion), LFM2 brut installé (le candidat de la fusion), ni
# SGLang, ni llm-compressor, ni A/B/B/A ; le plafond des robots de la séance 0,90 $ (l'élève et le professeur, ≈ 0,32 $ au registre ; un rejeu de l'élève tient) ; le
# script de la séance lancé par le pilote automatique 1 min après l'ouverture
export VARS_EN_PLUS="CANDIDATS=lfm2-8b-a1b SFT_SANS_26B=1 HOTE_REQUIS=0 SANS_SGLANG=1 SANS_VENV_LC=1 AUTO_QUALITE=0 X30_ABAB_MAX=0 ROBOTS_PLAFOND_USD=0.90 AUTO_SCRIPT=pod/atelier/dagger-lfm2.sh AUTO_APRES_MIN=1${VARS_EN_PLUS:+ $VARS_EN_PLUS}"
# (27/11, page § 15) hôte de 85 Go : le 31B téléchargé seulement après l'élève, LFM2 effacé d'abord (réglage de la page, posé ici)
case "${DAGGER_31B_APRES_ELEVE:-0}" in 0) ;; 1) export VARS_EN_PLUS="$VARS_EN_PLUS DAGGER_31B_APRES_ELEVE=1" ;; *) refus "DAGGER_31B_APRES_ELEVE : 0 ou 1" ;; esac
# une vraie machine reçoit `git archive HEAD` (pod/essai-h100-mac.sh) : tout ce que la séance exécute doit être COMMIS
if [ "$A_SEC_" = 0 ]; then
  sale=$(git -C "$DEPOT" status --porcelain -- pod charge outils mcp_banque banc/passages-dagger-lfm2-24-11.json 2>&1) || refus "git status illisible ($sale)"
  [ -z "$sale" ] || refus "fichiers non commis dans ce que la machine exécute : $(printf '%s' "$sale" | head -5 | tr '\n' ' ') : commit, puis relancer"
  for f_ in pod/atelier/dagger-lfm2.sh charge/dagger_lfm2.py charge/reprise.py charge/lfm2_gardee.py banc/passages-dagger-lfm2-24-11.json; do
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
[ -f "$DEPOT/pod/atelier/dagger-lfm2.sh" ] && [ -f "$DEPOT/charge/reprise.py" ] || refus "séance DAgger incomplète : script machine ou module reprise absent"
if [ "$VERIFIER" = 1 ]; then
  echo "$(date +%H:%M:%S) dagger-lfm2 : VÉRIFIÉ avant location : adaptateur ($h), passages épinglés, règlement vérifié ; contrôle du dépôt selon le mode choisi (HEAD $(git -C "$DEPOT" rev-parse --short HEAD))"
  exit 0
fi
if [ "$A_SEC_" = 0 ] && [ -n "$LOC" ]; then
  # jamais une machine laissée allumée à vide : les codes de pod/chaleur-avant-lancement.sh (0 saine ; 4 non saine, détruite
  # et vérifiée ; 5 destruction non vérifiée) ; tout autre code est une fin ANORMALE : vérification puis destruction ici
  rc_=0; bash "$ICI/chaleur-avant-lancement.sh" "$LOC" dagger-lfm2 || rc_=$?
  if [ "$rc_" != 0 ]; then
    [ "$rc_" = 4 ] && exit 4
    echo "$(date +%H:%M:%S) dagger-lfm2 : ALERTE : test de chaleur fini en code $rc_ (machine ni prouvée détruite ni saine) : vérification puis destruction" >&2
    if bash "$ICI/detruire-machine-verifiee.sh" "$LOC" dagger-lfm2; then exit 4; fi
    echo "$(date +%H:%M:%S) dagger-lfm2 : ALERTE : MACHINE PEUT-ÊTRE ENCORE LOUÉE : destruction non vérifiée (python3 pod/loueur_outils.py detruire vast <id>)" >&2
    exit 5
  fi
fi
exec bash "$ICI/x30-26b-mac.sh" "$@"
