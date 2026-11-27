#!/usr/bin/env bash
# La séance de clôture de la v9, côté Mac (machine : pod/cloture-26b.sh ; à sec : pod/cloture-26b-a-sec.sh ; page :
# pod/page-depense-cloture-26b.md). Une H100 SXM louée par l'orchestrateur après sa page de dépense ; ce script la suit
# par pod/essai-h100-mac.sh (envoi du dépôt, de l'adaptateur distillé et de l'enregistrement de la mise au point, lancement
# détaché, flux continus, copie vérifiée, minuterie, destruction vérifiée). Aucun robot, aucune API payante, rien à
# inscrire dans le protocole.
#
#   bash pod/cloture-26b-mac.sh --nom cloture-26b-<date> --cle ~/.ssh/runpod_ed25519 \
#     --location ~/.cache/agent-sous-charge/seances/<nom>-machine.json [--etapes D,M,U]
# Le budget est une échéance absolue (relectures de Sol) : `louer_vast.py --seance cloture` note l'heure AVANT la
# création, déduit la réserve (trafic, disque arrêté 48 h), arme la fin de la machine par onstart et lance la garde du
# Mac (qui ne détruit jamais, et n'arrête qu'une instance muette après l'échéance) ; ce script lit tout dans le fichier de
# la location (--location), vérifie que la garde tourne (la relance sinon) et refuse une vraie machine sans elle.
# Relancer la même commande reprend (étapes de la machine). Refus avant tout lancement (code 3) : adaptateur, fusion de
# référence ou enregistrement absents ; enregistrement qui n'est pas du développement.
set -uo pipefail
ICI="$(cd "$(dirname "$0")" && pwd)"; DEPOT="$(cd "$ICI/.." && pwd)"
LOCATION="" RESERVE="0.20" MACHINE="" CLE="" A_SEC_W="" NOM="cloture-26b-$(date +%Y%m%d-%H%M)" PERIODE=90 ETAPES_J="D,M,U" CANDS="" DEBUT_F="" PRIX=""
ADAPT="${ADAPTATEUR:-$HOME/.cache/agent-sous-charge/seances/distillation-26b-20261117-0057/entrainement}"
ENREG_D="${ENREGISTREMENT:-$HOME/.cache/agent-sous-charge/seances/mise-au-point-26b-20261117-0503/rejeu}"
while [ $# -gt 0 ]; do
  case "$1" in
    --machine) MACHINE="$2"; shift ;; --cle) CLE="$2"; shift ;; --a-sec) A_SEC_W="$2"; shift ;;
    --nom) NOM="$2"; shift ;; --periode) PERIODE="$2"; shift ;; --adaptateur) ADAPT="$2"; shift ;;
    --enregistrement) ENREG_D="$2"; shift ;; --etapes) ETAPES_J="$2"; shift ;; --candidats) CANDS="$2"; shift ;;
    --debut-facturation) DEBUT_F="$2"; shift ;; --prix-h) PRIX="$2"; shift ;; --location) LOCATION="$2"; shift ;;
    *) echo "option inconnue : $1"; exit 2 ;;
  esac
  shift
done
DEST_RACINE="${DEST_RACINE:-$HOME/.cache/agent-sous-charge/seances}"
case "$DEST_RACINE" in "$HOME/Desktop"*) echo "refus : pas de données sur le Bureau (iCloud)"; exit 2 ;; esac
mkdir -p "$DEST_RACINE"
dire() { echo "$(date +%H:%M:%S) cloture : $*" | tee -a "$DEST_RACINE/$NOM.log"; }
refus() { dire "REFUS : $*"; exit 3; }
sha() { shasum -a 256 "$1" | cut -c1-64; }

[ -f "$ADAPT/adaptateur.safetensors" ] && [ -f "$ADAPT/adaptateur.json" ] || refus "--adaptateur $ADAPT : il faut adaptateur.safetensors et adaptateur.json"
FREF="${FUSION_REFERENCE:-$ADAPT/../fusion.json}"
[ -f "$FREF" ] || refus "fusion de référence absente ($FREF) : la machine ne pourrait pas vérifier la refonte"
E="$ENREG_D/conversations.jsonl"; J="$ENREG_D/journal-enregistrement.jsonl"
[ -f "$E" ] && [ -f "$J" ] || refus "enregistrement absent ($ENREG_D : conversations.jsonl et journal-enregistrement.jsonl)"
head -c 4000 "$E" | grep -q '"partie": "dev"' || refus "l'enregistrement $E n'est pas du développement"
case ",$ETAPES_J," in *,D,*|*,M,*|*,U,*) ;; *) refus "--etapes $ETAPES_J : D, M et/ou U (C et A sont supprimées)" ;; esac
if [ -n "$A_SEC_W" ]; then DEBUT_F="${DEBUT_F:-$(date +%s)}"; PRIX="${PRIX:-1.94}"
else
  # une vraie machine : seulement avec le fichier de la location (heure d'avant la création, prix, trafic, garde)
  [ -n "$LOCATION" ] && [ -f "$LOCATION" ] || refus "--location <fichier de louer_vast.py --seance cloture> : l'heure de la location, le prix, le trafic et la garde du budget en dépendent"
  # (le Python dans un fichier : le bash 3.2 de macOS lit mal un document en ligne à l'intérieur de $( ), 18/11)
  PYLOC=$(mktemp -t cloture-loc); cat > "$PYLOC" <<'PYEOF'
import json, shlex, sys
m = json.load(open(sys.argv[1]))
if not m.get("fin_absolue") or m.get("detruite") or m.get("detruite_par_garde"):
    print("LOC_OK=0")
else:
    machine = " ".join(["vast", str(m["id"]), m["hote"], str(m["port_ssh"])])
    print("LOC_OK=1 DEBUT_F=%d PRIX=%s RESERVE=%s MACHINE=%s" % (int(m["debut_facturation"]), m["prix_h"],
          m["reserve_trafic_usd"], shlex.quote(machine)))
PYEOF
  eval "$(python3 "$PYLOC" "$LOCATION")"; rm -f "$PYLOC"
  [ "${LOC_OK:-0}" = 1 ] || refus "location $LOCATION : sans échéance, ou instance déjà détruite"
  g=$(python3 -c "import sys; sys.path.insert(0, sys.argv[1]); import louer_vast as l; print(l.lancer_garde(sys.argv[2]))" "$ICI" "$LOCATION") \
    || refus "la garde du budget ne démarre pas : rien n'est lancé (la machine sera détruite à l'échéance par sa minuterie de secours)"
  kill -0 "$g" 2>/dev/null || refus "la garde du budget ($g) ne tourne pas"
  dire "garde du budget active sur le Mac (processus $g) ; trafic au pire $RESERVE \$ compté dans les 6 \$"
fi
case "$DEBUT_F" in ''|*[!0-9]*) refus "--debut-facturation <secondes Unix> : l'heure de la location (le budget en dépend)" ;; esac
python3 -c "import sys; p = float(sys.argv[1]); sys.exit(0 if 0 < p <= 3 else 1)" "${PRIX:-x}" 2>/dev/null || refus "--prix-h <prix de l'offre, 0 à 3 $/h>"
# le budget : un seul réglage (pod/budget-cloture.env), tout compris ; l'arrêt dur de location vaut le budget moins 1 $
source "$ICI/budget-cloture.env"; DUR_USD=$(awk -v b="$BUDGET_CLOTURE_USD" 'BEGIN { print b - 1 }')
reste=$(python3 -c "import sys, time; d, p, u = map(float, sys.argv[1:]); print(int((u / p * 3600 - (time.time() - d)) / 60))" "$DEBUT_F" "$PRIX" "$DUR_USD")
[ "$reste" -ge 30 ] || refus "le budget (arrêt dur à $DUR_USD \$ de location sur $BUDGET_CLOTURE_USD \$) à $PRIX \$/h depuis la location ne laisse que $reste min"
SHA_ADAPT=$(sha "$ADAPT/adaptateur.safetensors"); SHA_E=$(sha "$E"); SHA_J=$(sha "$J")
# le trafic montant borné : la taille des envois est connue avant d'envoyer (3 Gio au plus ; chaque envoi a son délai)
vol=$(du -ck "$ADAPT/adaptateur.safetensors" "$ADAPT/adaptateur.json" "$FREF" "$E" "$J" | tail -1 | cut -f1)
[ "$vol" -le $((3 * 1024 * 1024)) ] || refus "envois de $((vol / 1024)) Mio : au-delà des 3 Gio comptés dans la réserve de trafic"
dire "adaptateur $SHA_ADAPT ; enregistrement $(du -h "$E" | cut -f1) ($SHA_E) ; étapes $ETAPES_J${CANDS:+ ; candidats imposés $CANDS} ; facturation depuis $DEBUT_F à $PRIX \$/h ($reste min de budget restantes)"
envois=(--envoyer "$ADAPT/adaptateur.safetensors=adaptateur26/adaptateur.safetensors" --envoyer "$ADAPT/adaptateur.json=adaptateur26/adaptateur.json"
        --envoyer "$FREF=adaptateur26/fusion-reference.json" --envoyer "$E=rejeu/conversations.jsonl" --envoyer "$J=rejeu/journal-enregistrement.jsonl")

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
DEST="$DEST_RACINE" bash "$ICI/essai-h100-mac.sh" --script pod/cloture-26b.sh --nom "$NOM" --periode "$PERIODE" "${ARGS[@]}" "${envois[@]}" \
  --env "ADAPTATEUR_SHA256=$SHA_ADAPT ENREG_SHA256=$SHA_E JOURNAL_ENREG_SHA256=$SHA_J ETAPES_JOUEES=$ETAPES_J DEBUT_FACTURATION=$DEBUT_F PRIX_H=$PRIX STOCKAGE_USD=$RESERVE HF_HUB_DISABLE_XET=1 ${CANDS:+CANDIDATS=$CANDS} ${VARS_EN_PLUS:-}" \
  > "$DEST_RACINE/$NOM.suivi.log" 2>&1
r=$?
dire "séance terminée (code $r) : $(tail -1 "$DEST_RACINE/$NOM.suivi.log" 2>/dev/null | cut -c1-200)"
S="$DEST_RACINE/$NOM"
[ -f "$S/resume.txt" ] && sed 's/^/  /' "$S/resume.txt" | tee -a "$DEST_RACINE/$NOM.log"
[ -f "$S/diagnostic.txt" ] && dire "diagnostic : $S/diagnostic.txt ; exports par palier : $S/*/*/export.jsonl.gz"
[ "$r" = 0 ]
