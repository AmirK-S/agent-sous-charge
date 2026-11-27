#!/usr/bin/env bash
# La séance EXPLORATOIRE ×30, côté machine louée : un ATELIER piloté en direct par l'orchestrateur (pod/atelier/LISEZMOI.md),
# sur la même protection que la clôture (pod/cloture-26b.sh) : UNE H100, 20 $ tout compris (oui d'Amir, banc/regle-x30-18-11.md),
# rejeu sans robots du trafic de développement de la mise au point (les robots seulement pour la qualité au calme).
# Lancée par le Mac (pod/x30-26b-mac.sh → pod/essai-h100-mac.sh) ; à sec : pod/x30-26b-a-sec.sh ; page :
# pod/page-depense-x30-26b.md ; règles : charge/x30.py (tests : charge/tests/test_x30.py).
#
# Ce qui protège, repris tel quel de la clôture :
# - l'échéance ABSOLUE depuis le début de la facturation (DEBUT_FACTURATION, PRIX_H, la réserve STOCKAGE_USD : trafic au
#   pire et disque arrêté 48 h, calculés par pod/louer_vast.py --seance x30) : la machine détruite avant
#   DEBUT + (20 $ − réserve) / PRIX_H ; la fin de l'atelier demandée assez tôt pour la copie finale (600 s), la
#   destruction (120 s) et un incident (300 s), et jamais après l'ARRÊT DUR à 19 $ de location (budget − 1 $) ; écrite une
#   fois dans echeance.json, relue à chaque reprise ;
# - la fin appartient à la MACHINE seule (charge/pod/fin_machine.sh, armée par onstart dès la création) : producteurs
#   arrêtés et vérifiés, archive unique publiée, destruction seulement sur preuve de copie liée déposée par le Mac, sinon
#   ARRÊT, jamais la destruction ; copie continue bornée (10 Go de trafic montant, réservés avant chaque envoi) ;
# - le contrôle thermique avant tout lancement ; HF_HUB_DISABLE_XET=1 ; l'installation surveillée (téléchargement figé,
#   INSTALLATION_MAX_MIN depuis la location : arrêt immédiat) ; kill par pid seulement.
#
# Le déroulé : les étapes communes (image, manifeste, serveur MCP, poids du 26B), puis pod/atelier/installer.sh
# --sans-quantification (tête MTP, fusion de l'adaptateur distillé, outils, la carte avant tout : l'atelier ouvre vite, le
# FP8 se mesure d'abord), la quantification 4 bits étant une commande de l'orchestrateur (installer.sh), puis l'ATELIER OUVERT : la séance
# exécute les commandes que l'orchestrateur dépose dans $SEANCE/atelier/file/ (pod/atelier/sur-machine.sh), chacune comme
# son enfant (la fin de la machine les arrête avec elle), jusqu'à la fermeture ($SEANCE/atelier/FERMER), l'échéance, ou
# l'inactivité. Le Mac peut perdre le réseau des heures : sans commande AUTO_APRES_MIN après l'ouverture, l'atelier joue
# seul la grille initiale puis la qualité au calme (pilote automatique) ; sans commande en cours depuis INACTIF_MIN, il se
# ferme (le budget ne brûle pas à vide).
set -uo pipefail

ICI="$(cd "$(dirname "$0")" && pwd)"
DEPOT="$(cd "$ICI/.." && pwd)"
W="${W:-/workspace}"
if [ -n "${REPRISE_RELANCE:-}" ]; then
  refus=0
  for f_ in "$W/seance/FIN" "$W/fin/demande-fin" "$W/fin/archive.json" "$W/fin/arretee" "$W/fin/conservee"; do
    [ -e "$f_" ] && refus=1
  done
  derniere_fin=$(grep -E 'armée|fin : fin :' "$W/fin/fin.log" 2>/dev/null | tail -1 || true)
  case "$derniere_fin" in *"fin : fin :"*) refus=1 ;; *armée*) ;; *"fin :"*) refus=1 ;; esac
  # Les pid périmés ont été écartés : hors demande de fin, fin_machine attend son échéance.
  # La marge interdit la relance assez près de cette échéance pour éviter les deux fins simultanées.
  python3 -c 'import json,math,sys,time; f=float(json.load(open(sys.argv[1]))["fin_seance"]); sys.exit(0 if math.isfinite(f) and time.time() < f - 600 else 1)' "$W/seance/echeance.json" 2>/dev/null || refus=1
  if [ "$refus" = 1 ]; then
    printf '%s séance : RELANCE REFUSÉE : clôture commencée ou terminée\n' "$(date -u +%Y-%m-%dT%H:%M:%SZ)" >> "$W/seance/seance.log"
    exit 0
  fi
fi
if [ "${REPRISE_ENCHERE:-0}" = 1 ]; then
  mkdir -p "$W/reprise"
  ( while kill -0 $$ 2>/dev/null; do printf '%s %s\n' "$(date +%s)" "$(python3 "$ICI/temps_marche.py")" > "$W/reprise/battement.tmp" && mv -f "$W/reprise/battement.tmp" "$W/reprise/battement"; sleep 5; done ) &
  echo $! > "$W/reprise/battement.pid"
fi
SEANCE="${SEANCE:-$W/seance}"
ETAPES="$SEANCE/etapes"
VTAU="${VTAU:-$W/venv-tau}"
MODELES=gemma26
NOM_SEANCE="${NOM_SEANCE:-x30-26b}"
PLAFOND_USD="${PLAFOND_USD:-20}"; STOCKAGE_USD="${STOCKAGE_USD:-0.20}"
ARRET_DUR_USD="${ARRET_DUR_USD:-19}"                                     # budget − 1 $
INSTALLATION_MAX_MIN="${INSTALLATION_MAX_MIN:-50}"                       # du début de la location aux poids téléchargés
TEMP_MAX_REPOS_C="${TEMP_MAX_REPOS_C:-55}"
DEBUT_FACTURATION="${DEBUT_FACTURATION:-}"; PRIX_H="${PRIX_H:-}"
COPIE_FINALE_S="${COPIE_FINALE_S:-600}"; DESTRUCTION_S="${DESTRUCTION_S:-120}"; MARGE_INCIDENT_S="${MARGE_INCIDENT_S:-300}"
FERMETURE_S="${FERMETURE_S:-300}"                                        # l'arrêt des instances et le résumé, avant la fin de séance
AUTO_APRES_MIN="${AUTO_APRES_MIN:-15}"; INACTIF_MIN="${INACTIF_MIN:-30}"; PERIODE_FILE_S="${PERIODE_FILE_S:-5}"
A_SEC="${A_SEC:-0}"; MODELE_TEST="${MODELE_TEST:-}"; MANIFESTE_BLOQUANT="${MANIFESTE_BLOQUANT:-1}"; ATTENTE_COPIE_MIN="${ATTENTE_COPIE_MIN:-20}"
PORT_VLLM="${PORT_VLLM:-8000}"; PORT_MCP="${PORT_MCP:-8765}"; CARTE="${CARTE:-nvidia-smi}"
export HF_HUB_DISABLE_XET="${HF_HUB_DISABLE_XET:-1}"
HOTE_REQUIS="${HOTE_REQUIS:-1}"; MEMOIRE_MIN_SANS_HOTE_GIO="${MEMOIRE_MIN_SANS_HOTE_GIO:-64}"
HOTE_GIO="${HOTE_GIO:-400}"; HOTE_CONNECTEUR=simple; SHM_MIN_GIO="${SHM_MIN_GIO:-420}"; MEMOIRE_MIN_GIO="${MEMOIRE_MIN_GIO:-500}"
ADAPTATEUR_SHA256="${ADAPTATEUR_SHA256:-}"; ENREG_SHA256="${ENREG_SHA256:-}"; JOURNAL_ENREG_SHA256="${JOURNAL_ENREG_SHA256:-}"
ROBOT=scripte; ROBOTS_IA=0; ROBOT_IA_JSON=""     # marches-commun.sh les veut définis ; la qualité choisit les siens
REGLAGES_NOMS="HOTE_REQUIS MEMOIRE_MIN_SANS_HOTE_GIO SFT_SANS_26B SFT_SANS_VITESSE SFT_CORPUS SFT_EPOQUES SFT_QUALITE_EPOQUES SFT_QUALITE_BRUT CANDIDATS AUTO_SCRIPT FIN_ARRET_CONSERVE PLAFOND_USD STOCKAGE_USD ARRET_DUR_USD AUTO_GRILLE AUTO_QUALITE INSTALLATION_MAX_MIN TEMP_MAX_REPOS_C DEBUT_FACTURATION PRIX_H COPIE_FINALE_S DESTRUCTION_S MARGE_INCIDENT_S FERMETURE_S AUTO_APRES_MIN INACTIF_MIN HOTE_GIO ADAPTATEUR_SHA256 ENREG_SHA256 JOURNAL_ENREG_SHA256 CARTE"
[ "${REPRISE_ENCHERE:-0}" = 1 ] && REGLAGES_NOMS="$REGLAGES_NOMS REPRISE_ENCHERE"
# shellcheck source=reglages-seance.sh
source "$ICI/reglages-seance.sh"
# (location 2 du 22/11, pod/page-depense-sft-lfm2-v2.md) SFT_SANS_26B=1 : l'atelier d'un SFT de LFM2 ouvre SANS le 26B (ni ses
# poids, ≈ 19 min de téléchargement à la location 1, ni sa tête MTP, ni sa fusion) ; seuls les fichiers de Gemma sans les
# poids viennent (installer.sh : le tokenizer qui convertit le rejeu pour LFM2, la mesure de vitesse en dépend). Défaut 0 : le 26B
[ "${SFT_SANS_26B:-0}" = 1 ] && MODELES=""
export FICHIER_ACTIVITE="${FICHIER_ACTIVITE:-$W/activite}"
AT="$SEANCE/atelier"; mkdir -p "$ETAPES" "$AT/file" "$AT/commandes"
rm -f "$SEANCE/FIN" "$SEANCE/COPIE_OK" "$AT/PRET"
mkdir -p "$W/fin"
echo "$(date +%s)-$$-$RANDOM" > "$SEANCE/execution"
rm -f "$W/fin/preuve.txt" "$W/fin/archive.json" "$W/fin/demande-fin" "$W/seance-finale.tar.zst" "$W/seance-finale.tar.zst.sha256"
# (protocole v10, § 5) la fin voulue, lue par charge/pod/fin_machine.sh (armé par onstart, avant cette séance) : 1 = après
# la copie vérifiée et la preuve, ARRÊT avec disque conservé ; 0 (défaut) = la destruction de toujours
echo "${FIN_ARRET_CONSERVE:-0}" > "$W/fin/arret-conserve"
# ------------------------------------------------------------------------------------------- l'échéance absolue (charge.x30.echeance)
PY_PRE="$VTAU/bin/python"; [ -x "$PY_PRE" ] || PY_PRE=/opt/venv-tau/bin/python; [ -x "$PY_PRE" ] || PY_PRE=python3
ECHEANCE="$SEANCE/echeance.json"
if [ ! -s "$ECHEANCE" ]; then
  if [ -z "$DEBUT_FACTURATION" ] || [ -z "$PRIX_H" ]; then
    echo "$(date -u +%Y-%m-%dT%H:%M:%SZ) séance : ARRÊT : DEBUT_FACTURATION et PRIX_H sont nécessaires (l'échéance absolue du budget)" | tee -a "$SEANCE/seance.log"
    touch "$SEANCE/FIN" "$W/fin/demande-fin"; exit 1
  fi
  PYTHONPATH="$DEPOT" "$PY_PRE" - "$DEBUT_FACTURATION" "$PRIX_H" "$STOCKAGE_USD" "$PLAFOND_USD" "$ARRET_DUR_USD" "$COPIE_FINALE_S" \
     "$DESTRUCTION_S" "$MARGE_INCIDENT_S" > "$ECHEANCE.tmp" <<'EOF' || { echo "échéance refusée" | tee -a "$SEANCE/seance.log"; touch "$SEANCE/FIN" "$W/fin/demande-fin"; exit 1; }
import json, sys, time
from charge.x30 import echeance
d, p, r, pl, dur, c, de, i = map(float, sys.argv[1:])
e = echeance(d, p, r, plafond=pl, arret_dur=dur, copie_s=c, destruction_s=de, incident_s=i)
e["calcule_a"] = int(time.time())
print(json.dumps(e))
EOF
  mv -f "$ECHEANCE.tmp" "$ECHEANCE"
fi
lire_echeance() { "$PY_PRE" -c "import json, sys; print(json.load(open(sys.argv[1]))[sys.argv[2]])" "$ECHEANCE" "$1"; }
FIN_ABSOLUE_EPOCH=$(lire_echeance fin_absolue); FIN_SEANCE_EPOCH=$(lire_echeance fin_seance)
DUREE_MAX_MIN=$(( (FIN_SEANCE_EPOCH - $(date +%s)) / 60 ))
if [ "$DUREE_MAX_MIN" -lt 5 ]; then
  echo "$(date -u +%Y-%m-%dT%H:%M:%SZ) séance : ARRÊT : le budget est épuisé" | tee -a "$SEANCE/seance.log"
  touch "$SEANCE/FIN" "$W/fin/demande-fin"; exit 1
fi
export FIN_ABSOLUE_EPOCH FIN_PAR_MACHINE=1
if ! { p_fin=$(cat "$W/fin/pid" 2>/dev/null); [ -n "$p_fin" ] && kill -0 "$p_fin" 2>/dev/null; }; then
  FIN_ENV=(FIN_ABSOLUE_EPOCH="$FIN_ABSOLUE_EPOCH" W="$W")
  [ "$A_SEC" = 1 ] && FIN_ENV+=(SIMULATION=1 ID_INSTANCE=a-sec ATTENTE_PREUVE_S="${ATTENTE_PREUVE_S:-300}" PERIODE_S=2 GRACE_S="${GRACE_S:-120}")
  ( env "${FIN_ENV[@]}" $(command -v setsid || true) nohup bash "$DEPOT/charge/pod/fin_machine.sh" > "$W/fin/lancement.log" 2>&1 < /dev/null & )
  sleep 2
  echo "$(date -u +%Y-%m-%dT%H:%M:%SZ) séance : fin de la machine lancée par la séance (onstart absent ou à sec)" >> "$SEANCE/seance.log"
fi
if [ "$A_SEC" != 1 ] && ! tr '\0' '\n' < /proc/1/environ 2>/dev/null | grep -q '^CONTAINER_API_KEY='; then
  echo "$(date -u +%Y-%m-%dT%H:%M:%SZ) séance : ARRÊT : pas de CONTAINER_API_KEY : la machine ne saurait pas s'arrêter seule" | tee -a "$SEANCE/seance.log"
  touch "$SEANCE/FIN" "$W/fin/demande-fin"; exit 1
fi
A_COPIER="$SEANCE/a-copier.txt"; touch "$A_COPIER"
export INSTALLATION_FIN_EPOCH=$(( $(lire_echeance debut_facturation) + INSTALLATION_MAX_MIN * 60 )) TELECHARGEMENT_FIGE_S="${TELECHARGEMENT_FIGE_S:-300}"
# (debug-mps) les captures lourdes de la machine sous le plafond MOINS la réserve de l'archive (ARCHIVE_RESERVE_OCTETS)
PLAFOND_MONTANT_OCTETS="${PLAFOND_MONTANT_OCTETS:-$((10 * 1000 * 1000 * 1000 - ${ARCHIVE_RESERVE_OCTETS:-0}))}"
ENREG="$W/rejeu/conversations.jsonl"; ENREG_JOURNAL="$W/rejeu/journal-enregistrement.jsonl"
# ------------------------------------------------------------------------------------------- refus avant toute dépense
arret_tot() { echo "$(date -u +%Y-%m-%dT%H:%M:%SZ) séance : ARRÊT : $*" | tee -a "$SEANCE/seance.log"; touch "$SEANCE/FIN" "$W/fin/demande-fin"; exit 1; }
sha() { (sha256sum "$1" 2>/dev/null || shasum -a 256 "$1" 2>/dev/null) | cut -c1-64; }
# (DAgger de LFM2, 24/11, pod/page-depense-dagger-lfm2.md § 4) HOTE_REQUIS=0 : la séance ne sert ni le 26B ni d'hôte (le cache KV
# sur l'hôte n'existe que pour le 26B) ; l'exigence de 500 Gio devient « mémoire du conteneur ≥ MEMOIRE_MIN_SANS_HOTE_GIO »
# (lue plus bas, après marches-commun.sh). Permis seulement avec SFT_SANS_26B=1 ; défaut 1 : comportement inchangé
case "$HOTE_REQUIS" in 0|1) ;; *) arret_tot "HOTE_REQUIS vaut 0 ou 1 (pas « $HOTE_REQUIS »)" ;; esac
[ "$HOTE_REQUIS" = 0 ] && [ "${SFT_SANS_26B:-0}" != 1 ] && arret_tot "HOTE_REQUIS=0 exige SFT_SANS_26B=1 (le 26B sert un cache sur l'hôte)"
case "$MEMOIRE_MIN_SANS_HOTE_GIO" in ''|*[!0-9]*) arret_tot "MEMOIRE_MIN_SANS_HOTE_GIO : un entier de Gio (pas « $MEMOIRE_MIN_SANS_HOTE_GIO »)" ;; esac
[ -n "$ADAPTATEUR_SHA256" ] || arret_tot "ADAPTATEUR_SHA256 vide : l'atelier sert les poids distillés"
h=$(sha "$W/adaptateur26/adaptateur.safetensors"); [ "$h" = "$ADAPTATEUR_SHA256" ] || arret_tot "adaptateur absent ou d'une autre empreinte (${h:-absent})"
h=$(sha "$ENREG"); [ -n "$ENREG_SHA256" ] && [ "$h" = "$ENREG_SHA256" ] || arret_tot "enregistrement absent ou d'une autre empreinte (${h:-absent}, attendu ${ENREG_SHA256:-?})"
h=$(sha "$ENREG_JOURNAL"); [ -n "$JOURNAL_ENREG_SHA256" ] && [ "$h" = "$JOURNAL_ENREG_SHA256" ] || arret_tot "journal de l'enregistrement absent ou d'une autre empreinte"
grep -q '"partie": "dev"' <(head -c 4000 "$ENREG") || arret_tot "l'enregistrement n'est pas du développement"

# shellcheck source=marches-commun.sh
source "$ICI/marches-commun.sh"
journal "budget : $PLAFOND_USD \$ tout compris (réserve $STOCKAGE_USD \$) à $PRIX_H \$/h, arrêt dur à $ARRET_DUR_USD \$ ; fin de l'atelier au plus tard $FIN_SEANCE_EPOCH, destruction avant $FIN_ABSOLUE_EPOCH ($DUREE_MAX_MIN min)"
if [ "$HOTE_REQUIS" = 1 ]; then
  if [ "$HOTE_MODE" != simple ] || [ "$HOTE_GIO" != 400 ]; then journal "ARRÊT : machine non conforme ($HOTE_RAISON)"; terminer_seance "machine non conforme"; exit 1; fi
else
  journal "sans hôte (HOTE_REQUIS=0) : mémoire du conteneur $((mem / GIO)) Gio, $MEMOIRE_MIN_SANS_HOTE_GIO Gio exigés ; /dev/shm $((shm / GIO)) Gio libres"
  if [ "$mem" -lt "$((MEMOIRE_MIN_SANS_HOTE_GIO * GIO))" ]; then journal "ARRÊT : machine non conforme (mémoire du conteneur $((mem / GIO)) Gio < $MEMOIRE_MIN_SANS_HOTE_GIO Gio)"; terminer_seance "machine non conforme"; exit 1; fi
  # (Sol, passe 1 du DAgger, P1) pod/louer_vast.py peut retenter la création SANS --shm-size : /dev/shm resterait alors à la
  # taille par défaut de Docker (64 Mio) ; vLLM sur une carte s'en sert peu, mais on refuse avant toute phase sous 2 Gio libres
  if [ "$shm" -lt "$((2 * GIO))" ]; then journal "ARRÊT : machine non conforme (/dev/shm $((shm / GIO)) Gio libres < 2 Gio)"; terminer_seance "machine non conforme"; exit 1; fi
fi
if [ "$CARTE" = nvidia-smi ]; then
  journal "carte au repos : $(timeout -k 5 "${SMI_TIMEOUT_S:-20}" nvidia-smi --query-gpu=name,temperature.gpu,clocks_event_reasons.hw_slowdown,clocks_event_reasons.sw_thermal_slowdown,pci.bus_id --format=csv,noheader 2>&1 | head -1)"
  read -r temp_repos ralenti < <(timeout -k 5 "${SMI_TIMEOUT_S:-20}" nvidia-smi --query-gpu=temperature.gpu,clocks_event_reasons.hw_slowdown --format=csv,noheader,nounits 2>/dev/null | head -1 | tr ',' ' ')
  if [ "${temp_repos:-0}" -gt "$TEMP_MAX_REPOS_C" ] 2>/dev/null || [ "${ralenti:-}" = Active ]; then
    journal "ARRÊT : carte non saine au repos (${temp_repos:-?} °C, ralentissement matériel ${ralenti:-?})"; terminer_seance "carte non saine"; exit 1
  fi
fi
# l'environnement des outils de l'atelier (relu par pod/atelier/commun.sh)
{ for v in W SEANCE ETAPES VTAU DEPOT ICI CARTE PORT_VLLM PORT_MCP A_SEC ADAPTATEUR_SHA256 HF_HOME FICHIER_ACTIVITE PLAFOND_MONTANT_OCTETS \
           SMI_MPS SMI_Q MPS_DIR CONTROLE_TEXTE_BLOQUANT SMI_MS PYSPY_PERIODE_S PYSPY_DUREE_S EST_SERVICE_MIN EST_ESSAI_MIN EST_QUALITE_MIN \
           X30_MOTEUR_CHAUFFE_S X30_MOTEUR_FENETRE_S X30_MOTEUR_VIDAGE_S X30_AGENT_CHAUFFE_S X30_AGENT_FENETRE_S X30_AGENT_VIDAGE_S \
           N_QUALITE CONCURRENCE_QUALITE ROBOT_QUALITE FACTEUR_REFLEXION TRAVAILLEURS QUANTIF_MAX_MIN N_CALIB LONGUEUR_CALIB LC_VERSION \
           ATTENTE_GRILLE_S NSYS_S GUET_S UV X30_DEPART_DEFAUT EST_ESSAI_AGENT_MIN PYSPY_ARRET_S PYSPY_PARENT_HZ \
           X30_MOTEUR_CHAUFFE_MAX_S X30_AGENT_CHAUFFE_MAX_S X30_VIDAGE_MIN_S X30_MARGE_PROMETTEUR X30_ABAB_MAX ROBOTS_PLAFOND_USD \
           X30_ENDURANCE_CHAUFFE_S X30_ENDURANCE_CHAUFFE_MAX_S X30_ENDURANCE_STABILITE_S X30_ENDURANCE_FENETRE_S X30_ENDURANCE_VIDAGE_S EST_ESSAI_ENDURANCE_MIN \
           ARCHIVE_RESERVE_OCTETS AUTO_GRILLE AUTO_QUALITE SANS_VENV_LC \
           REPRISE_ENCHERE CANDIDATS CANDIDAT_MAX_MIN SEUIL_CANDIDAT_GO N_RECOUPEMENT GEMMA_TOKENIZER SANS_SGLANG SFT_SANS_CONTROLE SFT_SANS_SUFFIX \
           SFT_SANS_26B SFT_SANS_VITESSE SFT_CORPUS SFT_EPOQUES SFT_QUALITE_EPOQUES SFT_QUALITE_BRUT SFT_QUALITE_RESERVE_MIN SFT_DUREE_MIN SFT_APRES_MIN; do
    [ -n "${!v+x}" ] && printf 'export %s=%q\n' "$v" "${!v}"
  done; } > "$W/atelier-env.sh"
set -a; source "$W/atelier-env.sh"; set +a
export ADAPTATEUR_SHA256 HF_HOME

# ------------------------------------------------------------------------------------------- l'installation de l'atelier
if ! fait installation-atelier; then
  bash "$ICI/atelier/installer.sh" --sans-quantification > "$AT/installer.log" 2>&1 || { journal "ARRÊT : installation de l'atelier en échec ($(tail -1 "$AT/installer.log" | cut -c1-200))"; terminer_seance "installation en échec"; exit 1; }
fi
if [ "${REPRISE_ENCHERE:-0}" = 1 ] && [ -n "${CANDIDATS:-}" ] && [ ! -f "$ETAPES/candidats.fini" ] && ! { p=$(cat "$ETAPES/candidats.pid" 2>/dev/null); [ -n "$p" ] && kill -0 "$p" 2>/dev/null; }; then
  a_faire=""; for n in ${CANDIDATS//,/ }; do fait "candidat-$n" || [ -f "$ETAPES/candidat-$n.incompatible" ] || a_faire="$a_faire $n"; done
  if [ -n "$a_faire" ]; then
    sans_verrou_reprise() { ( exec 9>&-; [ -n "${X30_VERROU_FD:-}" ] && [ "$X30_VERROU_FD" != 9 ] && eval "exec ${X30_VERROU_FD}>&-"; unset X30_VERROU_TENU X30_VERROU_FD; exec "$@" ); }
    journal_candidats="$AT/installation/candidats.log"
    [ -n "${REPRISE_RELANCE:-}" ] && journal_candidats="$AT/installation/candidats-reprise-$(date +%s).log"
    sans_verrou_reprise nohup env CANDIDATS="${a_faire# }" bash "$ICI/atelier/candidats.sh" > "$journal_candidats" 2>&1 < /dev/null &
    echo $! > "$ETAPES/candidats.pid"
    journal "reprise : candidats relancés"
  fi
fi
for f in "$AT/installation.json" "$AT/carte.json" "$AT/machine.txt"; do [ -f "$f" ] && echo "${f#$SEANCE/}" >> "$A_COPIER"; done

# ------------------------------------------------------------------------------------------- l'atelier ouvert
FERMER="$AT/FERMER"
touch "$AT/PRET"; date +%s > "$AT/ouvert"
journal "ATELIER OUVERT : commandes dans $AT/file/ (pod/atelier/sur-machine.sh) ; pilote automatique après $AUTO_APRES_MIN min sans commande ; fermeture après $INACTIF_MIN min sans commande en cours, ou à $(( FIN_SEANCE_EPOCH - FERMETURE_S ))"
EN_COURS=""   # « id:pid » des commandes en cours
derniere=$(date +%s); recue=0
lancer_commande() {   # lancer_commande <id> <texte> : un enfant de la séance, sa sortie et son code dans commandes/
  local id="$1" c="$2"
  printf '%s\n' "$c" > "$AT/commandes/$id.cmd"
  ( cd "$DEPOT" && bash -c "$c" > "$AT/commandes/$id.log" 2>&1 < /dev/null; echo $? > "$AT/commandes/$id.code" ) &
  EN_COURS="$EN_COURS $id:$!"; echo "$!" > "$AT/commandes/$id.pid"
  journal "commande $id lancée : $(printf '%s' "$c" | cut -c1-200)"
}
pourquoi=""
while :; do
  actif
  now=$(date +%s)
  [ -f "$FERMER" ] && { pourquoi="fermeture demandée ($(head -c 200 "$FERMER"))"; break; }
  [ "$now" -ge $(( FIN_SEANCE_EPOCH - FERMETURE_S )) ] && { pourquoi="échéance du budget"; break; }
  for f in "$AT"/file/*.cmd; do
    [ -f "$f" ] || continue
    id=$(basename "$f" .cmd); c=$(cat "$f"); rm -f "$f"
    lancer_commande "$id" "$c"; recue=1; derniere=$now
  done
  restants=""
  for e in $EN_COURS; do
    p="${e#*:}"
    if kill -0 "$p" 2>/dev/null; then restants="$restants $e"; derniere=$now
    else wait "$p" 2>/dev/null; journal "commande ${e%%:*} finie (code $(cat "$AT/commandes/${e%%:*}.code" 2>/dev/null || echo ?))"; fi
  done
  EN_COURS="$restants"
  # le pilote automatique : le Mac muet depuis l'ouverture (avion, réseau) : la grille initiale, puis la qualité au calme
  if [ "$recue" = 0 ] && [ "$now" -ge $(( $(cat "$AT/ouvert") + AUTO_APRES_MIN * 60 )) ]; then
    recue=1
    [ "${AUTO_QUALITE:-1}" = 0 ] && journal "PILOTE AUTOMATIQUE : aucune commande depuis $AUTO_APRES_MIN min : la grille ${AUTO_GRILLE:-x30-initiale} seule (ni qualité ni quantification), tableau"
    [ "${AUTO_QUALITE:-1}" = 0 ] || journal "PILOTE AUTOMATIQUE : aucune commande depuis $AUTO_APRES_MIN min : grille initiale (FP8), qualité du FP8, quantification, grille (4 bits et le reste), qualité du 4 bits, tableau"
    B="PYTHONPATH=$DEPOT $VTAU/bin/python pod/atelier/balayer.py"
    if [ -n "${AUTO_SCRIPT:-}" ]; then   # (location commune du 20/11) un script de l'atelier joue toute la suite
      journal "PILOTE AUTOMATIQUE : aucune commande depuis $AUTO_APRES_MIN min : $AUTO_SCRIPT"
      lancer_commande "auto-$(date +%s)" "bash $AUTO_SCRIPT"
    elif [ "${AUTO_QUALITE:-1}" = 0 ]; then   # (debug-mps) la grille seule, ni quantification ni qualité
      lancer_commande "auto-$(date +%s)" "$B ajouter ${AUTO_GRILLE:-pod/atelier/grilles/x30-initiale.yaml}; $B tourner --cloture; $B tableau"
    else
    lancer_commande "auto-$(date +%s)" "$B ajouter ${AUTO_GRILLE:-pod/atelier/grilles/x30-initiale.yaml}; $B tourner; bash pod/atelier/qualite_calme.sh pod/atelier/configs/qualite-fp8.env; bash pod/atelier/servir.sh arreter; bash pod/atelier/installer.sh; $B tourner; bash pod/atelier/qualite_calme.sh pod/atelier/configs/qualite-w4a16.env; M=\$($B meilleure) && bash pod/atelier/qualite_calme.sh \"\$M\"; $B temoin cloture; $B tableau"
    fi
  fi
  if [ -z "${EN_COURS// /}" ] && [ "$recue" = 1 ] && [ "$now" -ge $(( derniere + INACTIF_MIN * 60 )) ]; then
    pourquoi="aucune commande depuis $INACTIF_MIN min"; break
  fi
  sleep "$PERIODE_FILE_S"
done
journal "FERMETURE DE L'ATELIER : $pourquoi"
for e in $EN_COURS; do journal "commande ${e%%:*} arrêtée (fermeture)"; tuer_arbre "${e#*:}"; done
sleep 2
# (essai LFM2, huitième relecture de Sol, B3) l'arrêt du service borné : bloqué, la fin de la machine prend le relais
timeout -k 10 "${ARRET_SERVICE_MAX_S:-300}" bash "$ICI/atelier/servir.sh" arreter >> "$AT/fermeture.log" 2>&1 || journal "ATTENTION : arrêt du service en échec ou au-delà de ${ARRET_SERVICE_MAX_S:-300} s (la fin de la machine arrêtera les producteurs)"
C_DIR="$SEANCE/collecte"; p_c=$(cat "$W/collecte.pid" 2>/dev/null)
if [ -n "$p_c" ] && kill -0 "$p_c" 2>/dev/null; then touch "$C_DIR/ARRET"; for _ in $(seq 30); do kill -0 "$p_c" 2>/dev/null || break; sleep 1; done; kill -0 "$p_c" 2>/dev/null && tuer_arbre "$p_c"; fi
[ -s "$W/nv-hostengine.pid" ] && { tuer_arbre "$(cat "$W/nv-hostengine.pid")"; rm -f "$W/nv-hostengine.pid"; }
p_lc=$(cat "$W/venv-lc.pid" 2>/dev/null); [ -n "$p_lc" ] && kill -0 "$p_lc" 2>/dev/null && { journal "installation de llm-compressor encore en cours : arrêtée (fermeture)"; tuer_arbre "$p_lc"; }
# (porte 0) les candidats encore en cours d'installation (téléchargement, conversion) : arrêtés par leur pid
p_cd=$(cat "$ETAPES/candidats.pid" 2>/dev/null); [ -n "$p_cd" ] && kill -0 "$p_cd" 2>/dev/null && { journal "installation des candidats encore en cours : arrêtée (fermeture)"; tuer_arbre "$p_cd"; }
# la sortie : par configuration, le plus haut débit tenu, ×N, le coût par 1 000 conversations, la qualité, la conclusion
py -m charge.x30 resume "$AT" --prix-h "$PRIX_H" --sortie "$SEANCE/resume" > /dev/null 2> "$AT/resume.err" || journal "résumé en erreur : $(tail -1 "$AT/resume.err")"
py -c "import json, sys, time; from charge.x30 import depense; print(json.dumps(depense(json.load(open(sys.argv[1])), time.time())))" "$ECHEANCE" > "$SEANCE/depense.json" 2>/dev/null
journal "RÉSUMÉ : $(tr '\n' ' ' < "$SEANCE/resume.txt" 2>/dev/null | cut -c1-1500) ; dépense de location à la fermeture : $(cat "$SEANCE/depense.json" 2>/dev/null)"
terminer_seance "atelier fermé ($pourquoi) ; résumé dans $SEANCE/resume.txt"
