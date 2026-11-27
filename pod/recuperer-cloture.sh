#!/usr/bin/env bash
# Récupération d'une instance qui s'est arrêtée d'elle-même (archive sur son disque, faute de
# preuve de copie). Lancée à la main, ou par la garde du Mac pour les séances x30 (pod/louer_vast.py, recuperation_auto ; relecture de Sol de l'atelier SGLang et 4 bits : la borne des 15 $) ; avant, jamais automatiquement (troisième relecture de Sol, C : un seul
# suivi, plus de récupération automatique). Démarrer l'instance (son onstart relance charge/pod/fin_machine.sh, qui ouvre
# une fenêtre de récupération), attendre le SSH, copier l'archive publiée ($W/fin/archive.json), vérifier son empreinte,
# l'extraire, puis déposer la preuve liée (instance, exécution, empreinte) : la machine se détruit d'elle-même ; ce script
# le constate par l'API. Échéance : RECUP_MAX_S (45 min) ; quoi qu'il arrive, à la sortie (trap), une instance encore en
# marche est ARRÊTÉE, jamais détruite par ce script.
# Son coût (quatrième relecture de Sol) : prix de l'offre × RECUP_MAX_S, affiché AVANT le redémarrage, comparé à ce qui
# reste sous les 6 $ (la réserve du disque arrêté moins le stockage déjà écoulé depuis l'échéance) : refus au-delà, sauf
# --hors-budget (un oui écrit d'Amir). Les 6 $ ne couvrent pas une récupération au-delà de cette réserve.
# En enchère, toute récupération exige --hors-budget et reste sans borne totale, notamment pour extraction et arrêt.
#   bash pod/recuperer-cloture.sh --location ~/.cache/agent-sous-charge/seances/<nom>-machine.json [--dest DOSSIER] [--hors-budget]
set -uo pipefail
ICI="$(cd "$(dirname "$0")" && pwd)"
LOC="" DESTR="" RECUP_MAX_S="${RECUP_MAX_S:-2700}" HORS_BUDGET=0
while [ $# -gt 0 ]; do
  case "$1" in --location) LOC="$2"; shift ;; --dest) DESTR="$2"; shift ;; --hors-budget) HORS_BUDGET=1 ;; *) echo "option inconnue : $1"; exit 2 ;; esac
  shift
done
[ -f "$LOC" ] || { echo "il faut --location <fichier de la location>"; exit 2; }
read -r ID CLE NOM <<< "$(python3 -c "import json, sys; m = json.load(open(sys.argv[1])); print(m['id'], m.get('cle_ssh') or '-', m.get('label') or sys.argv[1].split('/')[-1].replace('-machine.json', ''))" "$LOC")"
DESTR="${DESTR:-$(dirname "$LOC")/$NOM-recuperation}"
case "$DESTR" in "$HOME/Desktop"*) echo "refus : pas de données sur le Bureau (iCloud)"; exit 2 ;; esac
mkdir -p "$DESTR"
dire() { echo "$(date +%H:%M:%S) récupération : $*" | tee -a "$DESTR/recuperation.log"; }
etat() { python3 "$ICI/loueur_outils.py" etat vast "$ID" 2>/dev/null; }
champ() { python3 -c "import json, sys; print(json.loads(sys.argv[1]).get(sys.argv[2]) or '')" "$1" "$2" 2>/dev/null; }
MODE=$(python3 -c 'import json,sys; print(json.load(open(sys.argv[1])).get("mode", ""))' "$LOC") || exit 1
VERROU=""
if [ "$MODE" = interruptible ]; then
  if [ "$HORS_BUDGET" != 1 ]; then
    dire "REFUS : en enchère, toute récupération est une nouvelle dépense : oui écrit d'Amir, puis --hors-budget"
    exit 3
  fi
  BASE="${LOC%-machine.json}"
  VERROU="${BASE}-recuperation.verrou"
  mkdir "$VERROU" 2>/dev/null || { dire "REFUS : une récupération est déjà en cours ou le verrou est inaccessible"; exit 3; }
  trap 'rmdir "$VERROU" 2>/dev/null || true' EXIT
  dire "HORS BUDGET : RECUP_MAX_S ($RECUP_MAX_S s) borne seulement le redémarrage ; extraction, attente de la preuve et arrêt ne sont pas bornés"
fi
# le coût, avant tout redémarrage
# (19/11) le calcul dans un fichier à part : un document en ligne dans $( … ) casse le bash 3.2 du Mac (« COUT: unbound »)
read -r COUT RESTE <<< "$(python3 "$ICI/cout_recuperation.py" "$LOC" "${RECUP_COUT_S:-$RECUP_MAX_S}")"
if [ "$MODE" = interruptible ]; then
  dire "coût indicatif pour $RECUP_MAX_S s au prix de l'offre : $COUT \$ ; reste sous les 6 \$ : $RESTE \$ (durée totale non bornée)"
else
  dire "coût de la récupération au plus : $COUT \$ ($RECUP_MAX_S s au prix de l'offre) ; reste sous les 6 \$ : $RESTE \$"
fi
if python3 -c "import sys; sys.exit(0 if float(sys.argv[1]) <= float(sys.argv[2]) else 1)" "$COUT" "$RESTE"; then :
elif [ "$HORS_BUDGET" = 1 ]; then dire "HORS BUDGET accepté explicitement (--hors-budget)"
else trap - EXIT; dire "REFUS : la récupération dépasserait les 6 \$ ; relancer avec --hors-budget après le oui écrit d'Amir"; exit 3; fi
python3 - "$LOC" "$COUT" "$HORS_BUDGET" <<'PY' || { dire "registre des récupérations inaccessible : arrêt"; exit 1; }
import json, sys, time
loc, cout, hors = sys.argv[1:]
with open(loc) as f: m = json.load(f)
if m.get('mode') == 'interruptible':
    base = loc[:-len('-machine.json')] if loc.endswith('-machine.json') else loc
    with open(base + '-recuperations.jsonl', 'a') as f:
        f.write(json.dumps({'t': time.time(), 'cout': float(cout), 'hors_budget': hors == '1'}) + '\n')
PY
DEBUT=$(date +%s)
reste() { [ $(( $(date +%s) - DEBUT )) -lt "$RECUP_MAX_S" ]; }
finir() {   # quoi qu'il arrive : une instance encore en marche est arrêtée (jamais détruite ici)
  local e k
  if [ "$MODE" = interruptible ]; then
    etat_prouve() {
      python3 -c 'import json,sys
try:
 d=json.load(sys.stdin)
 print("absente" if d.get("etat")=="absente" else "arretee" if d.get("voulu")=="stopped" and d.get("reel") in ("stopped", "exited") else "illisible_ou_non_arretee")
except (ValueError, TypeError): print("illisible")'
    }
    for k in 1 2 3 4 5 6 7 8 9 10; do
      e=$(etat | etat_prouve)
      case "$e" in
        arretee|absente) dire "sortie : instance $ID $e, état vérifié"; rmdir "$VERROU" 2>/dev/null || true; return ;;
      esac
      dire "ALERTE : arrêt non prouvé (état ${e:-illisible}), essai $k/10 ; aucun plafond garanti"
      python3 "$ICI/loueur_outils.py" arreter vast "$ID" >> "$DESTR/recuperation.log" 2>&1 || true
      e=$(etat | etat_prouve)
      case "$e" in
        arretee|absente) dire "sortie : instance $ID $e, état vérifié"; rmdir "$VERROU" 2>/dev/null || true; return ;;
        *) dire "ALERTE : arrêt non vérifié après essai $k/10 (état ${e:-illisible}) ; aucun plafond garanti" ;;
      esac
      [ "$k" -ge 10 ] || sleep $((k * 15))
    done
    dire "ALERTE : arrêt de l'instance $ID non confirmé après 10 essais ; aucun plafond garanti"
    rmdir "$VERROU" 2>/dev/null || true
    return
  fi
  e=$(champ "$(etat)" etat)
  case "$e" in
    marche|demarrage) dire "sortie : l'instance $ID est encore en marche : ARRÊT"; python3 "$ICI/loueur_outils.py" arreter vast "$ID" >> "$DESTR/recuperation.log" 2>&1 ;;
    absente) dire "l'instance $ID n'existe plus" ;;
    *) dire "sortie : instance $ID $e" ;;
  esac
}
trap finir EXIT
SSH=(ssh -o BatchMode=yes -o ConnectTimeout=20 -o StrictHostKeyChecking=accept-new -o ServerAliveInterval=15 -o ServerAliveCountMax=4)
[ "$CLE" != - ] && SSH+=(-i "$CLE")
dire "démarrage de l'instance $ID (échéance de la récupération : $RECUP_MAX_S s)"
python3 "$ICI/loueur_outils.py" demarrer vast "$ID" >> "$DESTR/recuperation.log" 2>&1
HOTE="" PORT=""
while reste; do
  j=$(etat); e=$(champ "$j" etat)
  [ "$e" = absente ] && { dire "l'instance n'existe plus : rien à récupérer"; exit 1; }
  if [ "$e" = marche ]; then HOTE=$(champ "$j" hote); PORT=$(champ "$j" port); [ -n "$HOTE" ] && "${SSH[@]}" -p "$PORT" "root@$HOTE" true 2>/dev/null && break; fi
  sleep 15
done
[ -n "$HOTE" ] || { dire "l'instance ne redémarre pas (carte reprise ?) : elle reste arrêtée avec ses données ; rien n'est détruit"; exit 1; }
aj=""
while reste; do aj=$("${SSH[@]}" -p "$PORT" "root@$HOTE" "cat /workspace/fin/archive.json 2>/dev/null"); [ -n "$aj" ] && break; sleep 10; done
[ -n "$aj" ] || { dire "aucune archive publiée sur la machine : à examiner à la main"; exit 1; }
read -r INST EXEC SHA <<< "$(printf '%s' "$aj" | python3 -c "import json, sys; a = json.load(sys.stdin); print(a['instance'], a['execution'], a['empreinte'])")"
[ "$INST" = "$ID" ] || { dire "archive d'une autre instance ($INST) : aucune preuve"; exit 1; }
A="$DESTR/seance-finale-$EXEC.tar.zst"
# (sixième relecture de Sol) le même compteur persistant que la séance ; (atelier ×N, 19/11) la copie en plusieurs flux
# (charge/pod/archive_flux.py : par plages d'octets, FLUX_ARCHIVE connexions SSH en parallèle, 6 par défaut et au plus,
# chaque morceau repris à l'octet près ; 8 flux à la main : 325 Mo en 6 min contre 81 Mo en 5 min pour un seul) ; la
# réservation est la taille RÉELLE de ce qui manque (plus B × T : 20 Mo/s supposés réservaient 720 Mo pour 14 Mo),
# chaque reprise réservée à son tour, refusée au-delà du plafond : l'archive reste alors sur l'instance arrêtée, sans preuve
COMPTEUR="${LOC%-machine.json}-trafic.json"
OCT=$(printf '%s' "$aj" | python3 -c "import json, sys; print(json.load(sys.stdin)['octets'])")
SRC=("${SSH[@]}" -p "$PORT" "root@$HOTE" "tail -c +{debut1} /workspace/seance-finale.tar.zst | head -c {longueur}")
while :; do
  reste_s=$(( RECUP_MAX_S - ($(date +%s) - DEBUT) - 120 ))   # 2 min gardées pour la preuve et l'arrêt
  [ "$reste_s" -gt 5 ] || { dire "plus de temps pour copier l'archive : elle reste sur l'instance (arrêtée à la sortie), sans preuve"; exit 1; }
  python3 "$ICI/../charge/pod/archive_flux.py" --dest "$A" --octets "$OCT" --empreinte "$SHA" --flux "${FLUX_ARCHIVE:-6}" \
    --compteur "$COMPTEUR" --plafond-octets "${COPIE_PLAFOND_OCTETS:-10000000000}" --limite-epoch "$(( $(date +%s) + reste_s ))" \
    --progres "$DESTR/progres-copie" -- "${SRC[@]}" >> "$DESTR/recuperation.log" 2>&1
  r=$?
  [ "$r" = 3 ] && { dire "PLAFOND DE TRAFIC : la réservation de la copie ne tient plus ; l'archive reste sur l'instance arrêtée, sans preuve"; exit 1; }
  [ "$r" = 0 ] && [ "$(wc -c < "$A" | tr -d ' ')" = "$OCT" ] && break
  dire "copie incomplète ($(cut -d' ' -f1 "$DESTR/progres-copie" 2>/dev/null) / $OCT octets) : nouvelle passe, les morceaux reçus gardés, la suite réservée à son tour"
  sleep 5
done
[ "$(shasum -a 256 "$A" | cut -c1-64)" = "$SHA" ] || { dire "empreinte différente : aucune preuve"; exit 1; }
mkdir -p "$DESTR/seance" && tar -xf "$A" -C "$DESTR" || { dire "archive illisible : aucune preuve"; exit 1; }
printf '{"instance": "%s", "execution": "%s", "empreinte": "%s"}\n' "$INST" "$EXEC" "$SHA" > "$DESTR/preuve-$EXEC.json"
dire "archive copiée, vérifiée et extraite dans $DESTR : dépôt de la preuve liée"
"${SSH[@]}" -p "$PORT" "root@$HOTE" "printf '%s\n' '$INST $EXEC $SHA' > /workspace/fin/preuve.txt.tmp && mv -f /workspace/fin/preuve.txt.tmp /workspace/fin/preuve.txt" \
  || { dire "dépôt de la preuve impossible"; exit 1; }
for _ in $(seq "${RECUP_AUTODESTRUCTION_TOURS:-60}"); do
  [ "$(champ "$(etat)" etat)" = absente ] && { dire "l'instance s'est détruite d'elle-même après la preuve (vérifié)"; exit 0; }
  sleep "${RECUP_PAUSE_S:-10}"
done
# (relecture 10 de Sol, essai LFM2) l'archive copiée doit être DESTRUCTIBLE (producteurs arrêtés et vérifiés quand elle a été
# faite) : une copie intègre d'une archive prise pendant que des producteurs écrivaient n'autorise jamais la destruction
DESTRUCTIBLE=$(printf '%s' "$aj" | python3 -c "import json, sys; print('oui' if json.load(sys.stdin).get('destructible') is True else 'non')")
[ "$DESTRUCTIBLE" = oui ] || { dire "archive copiée mais non destructible (producteurs non vérifiés à l'archive) : pas de destruction, arrêt à la sortie, disque gardé"; exit 1; }
# (relecture de Sol de l'atelier SGLang et 4 bits, P0) la copie est VÉRIFIÉE (taille et SHA-256) et la preuve déposée : la
# destruction par l'API, puis vérifiée par l'état (« absente »), trois essais ; sinon l'arrêt à la sortie
for k in 1 2 3; do
  dire "l'instance ne s'est pas détruite après la preuve : destruction par l'API (essai $k), la copie étant vérifiée"
  python3 "$ICI/loueur_outils.py" detruire vast "$ID" >> "$DESTR/recuperation.log" 2>&1
  for _ in $(seq 12); do
    [ "$(champ "$(etat)" etat)" = absente ] && { dire "instance $ID détruite (vérifié par l'API)"; exit 0; }
    sleep "${RECUP_PAUSE_S:-10}"
  done
done
dire "la destruction n'est pas confirmée par l'API : arrêt à la sortie"; exit 1
