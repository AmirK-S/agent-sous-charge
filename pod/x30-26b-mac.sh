#!/usr/bin/env bash
# La séance exploratoire ×30, côté Mac (machine : pod/x30-26b.sh ; outils : pod/atelier/ ; à sec : pod/x30-26b-a-sec.sh ;
# page : pod/page-depense-x30-26b.md). Une H100 SXM louée par l'orchestrateur (pod/louer_vast.py --seance x30) après sa page
# de dépense ; ce script la suit par pod/essai-h100-mac.sh (envoi du dépôt, de l'adaptateur distillé, de la fusion de
# référence et de l'enregistrement de développement de la mise au point, lancement détaché, copie continue bornée,
# archive, preuve liée ; la machine se détruit seule sur preuve, sinon s'arrête). Il ne rend la main qu'à la fin de
# l'atelier : l'orchestrateur pilote PENDANT ce temps avec pod/atelier/sur-machine.sh (voir pod/atelier/LISEZMOI.md).
#
#   bash pod/x30-26b-mac.sh --nom x30-26b-<date> --cle ~/.ssh/runpod_ed25519 \
#     --location ~/.cache/agent-sous-charge/seances/<nom>-machine.json
#   FIN_ARRET_CONSERVE=1 bash pod/x30-26b-mac.sh …   # (protocole v10, § 5) après la copie vérifiée et la preuve : ARRÊT avec
#     disque conservé au lieu de la destruction ; le coût du disque arrêté noté au tarif de l'offre (<nom>-disque-conserve.json)
# Le budget : le plafond du fichier de la location (louer_vast.py --plafond-seance, 20 $ au plus), arrêt dur au plafond − 1 $
# de location (--debug-mps : 5 $ et 4 $, la grille debug-mps seule) ; à sec, 20 $ sans --location ; tout vient du fichier de la location (heure d'avant la
# création, prix, réserve, garde du Mac). Refus avant tout lancement (code 3) : adaptateur, fusion de référence ou
# enregistrement absents ; enregistrement qui n'est pas du développement ; vraie machine sans location ; budget épuisé.
set -uo pipefail
ICI="$(cd "$(dirname "$0")" && pwd)"; DEPOT="$(cd "$ICI/.." && pwd)"
LOCATION="" RESERVE="0.20" MACHINE="" CLE="" A_SEC_W="" NOM="x30-26b-$(date +%Y%m%d-%H%M)" PERIODE=90 DEBUT_F="" PRIX=""
PLAFOND=20 DEBUG_MPS=0   # --debug-mps : la séance debug-mps (5 $ tout compris, grille pod/atelier/grilles/debug-mps.yaml)
ADAPT="${ADAPTATEUR:-$HOME/.cache/agent-sous-charge/seances/distillation-26b-20261117-0057/entrainement}"
ENREG_D="${ENREGISTREMENT:-$HOME/.cache/agent-sous-charge/seances/mise-au-point-26b-20261117-0503/rejeu}"
while [ $# -gt 0 ]; do
  case "$1" in
    --machine) MACHINE="$2"; shift ;; --cle) CLE="$2"; shift ;; --a-sec) A_SEC_W="$2"; shift ;;
    --nom) NOM="$2"; shift ;; --periode) PERIODE="$2"; shift ;; --adaptateur) ADAPT="$2"; shift ;;
    --enregistrement) ENREG_D="$2"; shift ;;
    --debut-facturation) DEBUT_F="$2"; shift ;; --prix-h) PRIX="$2"; shift ;; --location) LOCATION="$2"; shift ;;
    --debug-mps) DEBUG_MPS=1; PLAFOND=5 ;;
    *) echo "option inconnue : $1"; exit 2 ;;
  esac
  shift
done
DEST_RACINE="${DEST_RACINE:-$HOME/.cache/agent-sous-charge/seances}"
case "$DEST_RACINE" in "$HOME/Desktop"*) echo "refus : pas de données sur le Bureau (iCloud)"; exit 2 ;; esac
mkdir -p "$DEST_RACINE"
dire() { echo "$(date +%H:%M:%S) x30 : $*" | tee -a "$DEST_RACINE/$NOM.log"; }
refus() { dire "REFUS : $*"; exit 3; }
sha() { shasum -a 256 "$1" | cut -c1-64; }

[ -f "$ADAPT/adaptateur.safetensors" ] && [ -f "$ADAPT/adaptateur.json" ] || refus "--adaptateur $ADAPT : il faut adaptateur.safetensors et adaptateur.json"
FREF="${FUSION_REFERENCE:-$ADAPT/../fusion.json}"
[ -f "$FREF" ] || refus "fusion de référence absente ($FREF) : la machine ne pourrait pas vérifier la refonte"
E="$ENREG_D/conversations.jsonl"; J="$ENREG_D/journal-enregistrement.jsonl"
[ -f "$E" ] && [ -f "$J" ] || refus "enregistrement absent ($ENREG_D : conversations.jsonl et journal-enregistrement.jsonl)"
head -c 4000 "$E" | grep -q '"partie": "dev"' || refus "l'enregistrement $E n'est pas du développement"
# (relecture de Sol de l'atelier SGLang et 4 bits, P0) le plafond et l'arrêt dur viennent du FICHIER DE LA LOCATION
# (louer_vast.py --plafond-seance : son échéance, armée par onstart, en dépend) : 20 $ au plus, 5 $ avec --debug-mps
plafond_de_la_location() {
  if [ "$DEBUG_MPS" = 1 ]; then
    python3 -c "import sys; sys.exit(0 if abs(float(sys.argv[1]) - 5) < 1e-6 else 1)" "${LOC_PLAFOND:-x}" 2>/dev/null \
      || refus "location $LOCATION : plafond ${LOC_PLAFOND:-absent} $ ≠ $PLAFOND $ de ce lanceur (--debug-mps : 5 $)"
  else
    python3 -c "import sys; p = float(sys.argv[1]); sys.exit(0 if 2 <= p <= 20 else 1)" "${LOC_PLAFOND:-x}" 2>/dev/null \
      || refus "location $LOCATION : plafond ${LOC_PLAFOND:-absent} $ hors de 2 à 20 $ (louer_vast.py --seance x30 --plafond-seance P)"
    PLAFOND="$LOC_PLAFOND"
  fi
}
if [ -n "$A_SEC_W" ]; then
  # à sec, avec --location : le MÊME chemin que sur une vraie machine (plafond, heure, prix et réserve du fichier), sans garde
  if [ -n "$LOCATION" ]; then
    eval "$(python3 "$ICI/atelier/lire_location.py" "$LOCATION")"
    [ "${LOC_OK:-0}" = 1 ] || refus "location $LOCATION : sans échéance, ou instance déjà détruite"
    plafond_de_la_location
  fi
  DEBUT_F="${DEBUT_F:-$(date +%s)}"; PRIX="${PRIX:-1.94}"
else
  # une vraie machine : seulement avec le fichier de la location (heure d'avant la création, prix, trafic, garde)
  [ -n "$LOCATION" ] && [ -f "$LOCATION" ] || refus "--location <fichier de louer_vast.py --seance x30> : l'heure de la location, le prix, le trafic et la garde du budget en dépendent"
  # (un fichier à part, jamais un document en ligne dans $( … ) : le bash 3.2 du Mac le casse, 18/11)
  eval "$(python3 "$ICI/atelier/lire_location.py" "$LOCATION")"
  [ "${LOC_OK:-0}" = 1 ] || refus "location $LOCATION : sans échéance, ou instance déjà détruite"
  # le plafond de la location (son échéance armée par onstart en dépend) : celui de la séance (--debug-mps : 5 $)
  plafond_de_la_location
  g=$(python3 -c "import sys; sys.path.insert(0, sys.argv[1]); import louer_vast as l; print(l.lancer_garde(sys.argv[2]))" "$ICI" "$LOCATION") \
    || refus "la garde du budget ne démarre pas : rien n'est lancé (la machine sera détruite à l'échéance par sa minuterie de secours)"
  kill -0 "$g" 2>/dev/null || refus "la garde du budget ($g) ne tourne pas"
  dire "garde du budget active sur le Mac (processus $g) ; réserve (trafic au pire, disque arrêté 48 h) $RESERVE \$ comptée dans les $PLAFOND \$"
fi
case "$DEBUT_F" in ''|*[!0-9]*) refus "--debut-facturation <secondes Unix> : l'heure de la location (le budget en dépend)" ;; esac
python3 -c "import sys; p = float(sys.argv[1]); sys.exit(0 if 0 < p <= 3 else 1)" "${PRIX:-x}" 2>/dev/null || refus "--prix-h <prix de l'offre, 0 à 3 $/h>"
# $PLAFOND $ tout compris (20 : l'atelier ; 5 : debug-mps), arrêt dur au plafond − 1 $ de location (banc/regle-x30-18-11.md)
DUR=$(python3 -c "import sys; print(f'{float(sys.argv[1]) - 1:g}')" "$PLAFOND"); MIN_RESTE=$( [ "$DEBUG_MPS" = 1 ] && echo 45 || echo 90 )
reste=$(python3 -c "import sys, time; d, p, u = map(float, sys.argv[1:]); print(int((u / p * 3600 - (time.time() - d)) / 60))" "$DEBUT_F" "$PRIX" "$DUR")
[ "$reste" -ge "$MIN_RESTE" ] || refus "le budget (arrêt dur à $DUR $ de location sur $PLAFOND $) à $PRIX $/h depuis la location ne laisse que $reste min"
SHA_ADAPT=$(sha "$ADAPT/adaptateur.safetensors"); SHA_E=$(sha "$E"); SHA_J=$(sha "$J")
# le trafic montant borné : la taille des envois est connue avant d'envoyer (3 Gio au plus ; chaque envoi a son délai)
# (location 1 du 22/11, pod/sft-lfm2-mac.sh) des envois en plus : ENVOIS_EN_PLUS="LOCAL=CHEMIN …" (le corpus de LFM2, 1,4 Mo
# compressé), refusés depuis le Bureau, comptés dans le volume ci-dessous
EN_PLUS=(); EN_PLUS_F=()
for e_ in ${ENVOIS_EN_PLUS:-}; do
  f_="${e_%%=*}"; [ -f "$f_" ] && [ "$f_" != "$e_" ] || refus "ENVOIS_EN_PLUS : « $e_ » n'est pas FICHIER=CHEMIN d'un fichier existant"
  case "$f_" in "$HOME/Desktop"*) refus "ENVOIS_EN_PLUS : $f_ est sur le Bureau (iCloud)" ;; esac
  EN_PLUS+=(--envoyer "$e_"); EN_PLUS_F+=("$f_")
done
vol=$(du -ck "$ADAPT/adaptateur.safetensors" "$ADAPT/adaptateur.json" "$FREF" "$E" "$J" ${EN_PLUS_F[@]+"${EN_PLUS_F[@]}"} | tail -1 | cut -f1)
[ "$vol" -le $((3 * 1024 * 1024)) ] || refus "envois de $((vol / 1024)) Mio : au-delà des 3 Gio comptés dans la réserve de trafic"
dire "adaptateur $SHA_ADAPT ; enregistrement $(du -h "$E" | cut -f1) ($SHA_E) ; facturation depuis $DEBUT_F à $PRIX \$/h ($reste min de budget restantes)"
envois=(--envoyer "$ADAPT/adaptateur.safetensors=adaptateur26/adaptateur.safetensors" --envoyer "$ADAPT/adaptateur.json=adaptateur26/adaptateur.json"
        --envoyer "$FREF=adaptateur26/fusion-reference.json" --envoyer "$E=rejeu/conversations.jsonl" --envoyer "$J=rejeu/journal-enregistrement.jsonl"
        ${EN_PLUS[@]+"${EN_PLUS[@]}"})

if [ -n "$A_SEC_W" ]; then ARGS=(--a-sec "$A_SEC_W")
else
  [ -n "$MACHINE" ] || { echo "il faut --machine \"<loueur> <id> <hôte> <port>\" (ou --a-sec)"; exit 2; }
  set -- $MACHINE; ARGS=(--loueur "$1" --id "$2" --hote "$3" --port-ssh "$4" ${CLE:+--cle "$CLE"})
fi
dire "séance $NOM : ${MACHINE:-$A_SEC_W}"
# exigence d'Amir du 17/11 (« careful not to miss logs ») et troisième relecture de Sol : la copie continue (toutes les
# $PERIODE s, la file des artefacts lourds d'abord, les octets montants comptés) ; la fin appartient à la machine : le Mac
# copie son archive, la vérifie, dépose la preuve liée (instance, exécution, empreinte) ; il ne détruit ni ne redémarre rien
export COPIE_RAPIDE=1 COPIE_PRIORITAIRES=a-copier.txt FIN_PAR_MACHINE=1 COPIE_PLAFOND_OCTETS="${COPIE_PLAFOND_OCTETS:-$((10 * 1000 * 1000 * 1000))}"
# (séance debug-mps, défaut vu à la fin de l'atelier : la copie finale refusée par notre propre plafond) la place de
# l'archive RÉSERVÉE dès le début : les copies continues ont le plafond moins cette réserve, l'archive le plafond entier
export ARCHIVE_RESERVE_OCTETS="${ARCHIVE_RESERVE_OCTETS:-$((4 * 1000 * 1000 * 1000))}"
# debug-mps : la grille debug-mps seule, le pilote automatique après 2 min (le budget est court), ni quantification, ni
# venv de llm-compressor, ni robots (plafond des robots à 0 : qualite_calme.sh refuse ; la réserve n'en compte aucun)
DEBUG_ENV=""; [ "$DEBUG_MPS" = 1 ] && DEBUG_ENV="AUTO_GRILLE=pod/atelier/grilles/debug-mps.yaml AUTO_QUALITE=0 SANS_VENV_LC=1 AUTO_APRES_MIN=2 ROBOTS_PLAFOND_USD=0"
# (plafond épinglé, 21/11) une location --sans-robots (sa réserve ne compte aucun robot) : aucun robot ni qualité au calme,
# imposé APRÈS VARS_EN_PLUS (les --env se cumulent, le dernier gagne : VARS_EN_PLUS ne peut pas le défaire)
SANS_ROBOTS_ENV=""; [ "${LOC_SANS_ROBOTS:-0}" = 1 ] && SANS_ROBOTS_ENV="ROBOTS_PLAFOND_USD=0 AUTO_QUALITE=0"
[ -n "$SANS_ROBOTS_ENV" ] && dire "location sans robots (réserve sans eux) : $SANS_ROBOTS_ENV imposé à la séance"
ENCHERE_ENV=""
if [ "${LOC_INTERRUPTIBLE:-0}" = 1 ]; then
  ENCHERE_ENV="REPRISE_ENCHERE=1 REPRISE_BORNE_MIN=$LOC_REPRISE_BORNE_MIN REPRISE_MAX_RELANCES=$LOC_REPRISE_MAX"
  export ENCHERE_ETAT="${LOCATION%-machine.json}-enchere-etat.json" ENCHERE_LOCATION="$LOCATION"
  dire "location interruptible : reprise bornée à $LOC_REPRISE_BORNE_MIN min, $LOC_REPRISE_MAX relance(s)"
fi
DEST="$DEST_RACINE" bash "$ICI/essai-h100-mac.sh" --script pod/x30-26b.sh --nom "$NOM" --periode "$PERIODE" "${ARGS[@]}" "${envois[@]}" \
  --env "FIN_ARRET_CONSERVE=${FIN_ARRET_CONSERVE:-0} ADAPTATEUR_SHA256=$SHA_ADAPT ENREG_SHA256=$SHA_E JOURNAL_ENREG_SHA256=$SHA_J DEBUT_FACTURATION=$DEBUT_F PRIX_H=$PRIX STOCKAGE_USD=$RESERVE HF_HUB_DISABLE_XET=1 PLAFOND_USD=$PLAFOND ARRET_DUR_USD=$DUR ARCHIVE_RESERVE_OCTETS=$ARCHIVE_RESERVE_OCTETS $DEBUG_ENV ${VARS_EN_PLUS:-} $SANS_ROBOTS_ENV" ${ENCHERE_ENV:+--env "$ENCHERE_ENV"} \
  > "$DEST_RACINE/$NOM.suivi.log" 2>&1
r=$?
if [ "${LOC_INTERRUPTIBLE:-0}" = 1 ] && [ -z "$A_SEC_W" ]; then
  timeout 120 python3 "$ICI/depense_reelle_vast.py" --location "$LOCATION" --sortie "${LOCATION%-machine.json}-depense-reelle.json" >> "$DEST_RACINE/$NOM.log" 2>&1 || dire "lecture de la dépense réelle indisponible"
fi
dire "séance terminée (code $r) : $(tail -1 "$DEST_RACINE/$NOM.suivi.log" 2>/dev/null | cut -c1-200)"
S="$DEST_RACINE/$NOM"
# (protocole v10, § 5) la machine arrêtée avec son disque : son coût au tarif de l'offre (storage_cost × Go réservés), à
# compter de l'arrêt ; détruite d'office au-delà d'une réinstallation (≈ 1 $), décision de l'orchestrateur
if [ -f "$S.conservee" ]; then
  if [ -n "$LOCATION" ] && [ -f "$LOCATION" ]; then
    PYTHONPATH="$DEPOT" python3 -m charge.x30 cout_disque "$LOCATION" --depuis "$(cat "$S.conservee")" > "$DEST_RACINE/$NOM-disque-conserve.json" 2>&1
  else
    echo '{"tarif": "inconnu (sans fichier de la location : à sec)", "depuis": '"$(cat "$S.conservee")"'}' > "$DEST_RACINE/$NOM-disque-conserve.json"
  fi
  dire "machine ARRÊTÉE avec son disque conservé : $(cut -c1-300 < "$DEST_RACINE/$NOM-disque-conserve.json") ; à relire chaque jour (python3 -m charge.x30 cout_disque <location> --depuis $(cat "$S.conservee"))"
fi
[ -f "$S/resume.txt" ] && sed 's/^/  /' "$S/resume.txt" | tee -a "$DEST_RACINE/$NOM.log"
[ -f "$S.finale/seance/resume.txt" ] && dire "résumé de l'archive : $S.finale/seance/resume.txt ; essais : $S.finale/seance/atelier/essais/"
[ "$r" = 0 ]
