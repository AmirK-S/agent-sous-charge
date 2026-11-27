#!/usr/bin/env bash
# La séance de clôture de la v9, côté machine louée : UNE H100, **rejeu sans robots** du trafic naturel enregistré par
# la mise au point du 17/11 (envoyé par le Mac dans $W/rejeu/, empreintes vérifiées), la finale v9 servie à l'identique
# (26B distillé ×2, poids refondus depuis l'adaptateur, routeur, agent maxi, gabarit actuel), vidage 900 s. Repérage :
# rien d'officiel, le protocole gelé n'est pas touché. Règles écrites d'avance : charge/cloture.py (tests :
# charge/tests/test_cloture.py). Lancée par le Mac (pod/cloture-26b-mac.sh → pod/essai-h100-mac.sh) ; à sec :
# pod/cloture-26b-a-sec.sh ; page : pod/page-depense-cloture-26b.md.
#
# La clôture RÉDUITE (17/11 soir, oui d'Amir : 6 $ tout compris ; banc/plan-ligne-droite-17-11.md § 2 et § 3) : le
# diagnostic, puis un seul bras MPS ; le criblage et la comparaison sont supprimés (leur code reste, ils ne partent jamais).
# Le budget : une échéance ABSOLUE, comptée depuis le début de la facturation (DEBUT_FACTURATION, donné par le Mac) au prix
# de l'offre (PRIX_H) : la machine est détruite avant DEBUT + (6 $ − stockage) / PRIX_H ; la fin de séance est demandée
# assez tôt pour la copie finale (600 s), la destruction (120 s) et une marge d'incident, et jamais après l'**arrêt dur à
# 5 $** (prix × durée de location) ; écrite une fois dans echeance.json, relue à chaque reprise (une minuterie relancée
# garde cette heure). La fin appartient à la MACHINE seule (troisième relecture de Sol ; exigence d'Amir du 17/11 : ne
# jamais perdre les journaux) : charge/pod/fin_machine.sh, armée par onstart dès le démarrage (relancée ici si elle
# manque), arrête les producteurs, publie une archive unique et son empreinte, puis se détruit sur preuve de copie liée
# (instance, exécution, empreinte) déposée par le Mac, sinon s'arrête, jamais détruite. Copie continue : le Mac tire
# tout toutes les 90 s et d'abord la file a-copier.txt ; un résumé compact par palier ; les artefacts lourds cessent
# avant le plafond de trafic montant (10 Go), rien n'est élagué.
# Arrêt immédiat dans quatre cas : générateur au-delà de 50 ms au premier palier, installation trop longue
# (INSTALLATION_MAX_MIN depuis la location), profils inexploitables (ni nsys ni py-spy), 5 $ atteints. Contrôle thermique
# avant lancement. Une unité (étape, montée, bras) est « complète », « incomplète » (une reprise la continue) ou
# « incompatible ».
# D. Diagnostic : le témoin servi ; à G_REF (328/min, le haut de la grille officielle) **sans profilage** ; puis la
#    collecte continue (charge/collecte.py : tous les processus de vLLM et le CPU PAR FIL, /metrics brut de chaque instance
#    toutes les 5 s, nvidia-smi à 100 ms, DCGM s'il est là, py-spy léger périodique et 60 s au cœur de chaque fenêtre,
#    --native sur les cœurs moteurs : Python ou code natif ?) ; 328/min profilé (coût de la collecte : > 2 % ⇒ alléger, puis
#    le témoin refait ainsi) ; la montée en rejeu 378 → 438 → 500, puis +10 % tant que ça tient, jusqu'au premier échec ;
#    puis les DEUX instances sous nsys (trace CUDA seule), deux captures de 25 s (328/min et le dernier débit tenu),
#    exportées en SQLite : vraies bornes de capture et horloge UTC commune, recouvrement ou alternance des deux moteurs.
# M. Le bras MPS (si l'échéance le permet) : les instances arrêtées, le démon MPS démarré, les instances relancées à
#    l'identique et vérifiées clientes MPS, le même 328/min et la même montée, une capture nsys ; sans droits : « MPS
#    indisponible », fin sans échec.
# Instrument d'abord : si le retard d'injection p99 dépasse 50 ms ou si le débit offert manque de plus de 1 % au palier
# sans profilage, ni criblage ni comparaison (« réparer avant de conclure »). Le générateur gèle son tas après le
# chargement (--gel-gc : 148 des 149 retards de la mise au point tombaient sur le ramasse-miettes) et joue en
# TRAVAILLEURS processus (charge/moteur_multi.py : même calendrier, mêmes conversations, un seul journal).
set -uo pipefail

ICI="$(cd "$(dirname "$0")" && pwd)"
DEPOT="$(cd "$ICI/.." && pwd)"
W="${W:-/workspace}"
SEANCE="${SEANCE:-$W/seance}"
ETAPES="$SEANCE/etapes"
VTAU="${VTAU:-$W/venv-tau}"
MODELES=gemma26
NOM_SEANCE="${NOM_SEANCE:-cloture-26b}"
# le budget : un seul réglage (pod/budget-cloture.env) ; l'arrêt dur (prix × durée de location) vaut le budget moins 1 $
source "$ICI/budget-cloture.env"
PLAFOND_USD="${PLAFOND_USD:-$BUDGET_CLOTURE_USD}"; STOCKAGE_USD="${STOCKAGE_USD:-0.20}"   # tout compris ; la réserve (trafic, disque arrêté)
ARRET_DUR_USD="${ARRET_DUR_USD:-$(awk -v b="$PLAFOND_USD" 'BEGIN { print b - 1 }')}"
INSTALLATION_MAX_MIN="${INSTALLATION_MAX_MIN:-50}"                        # au-delà (depuis la location), arrêt : installation trop longue
TEMP_MAX_REPOS_C="${TEMP_MAX_REPOS_C:-55}"                                # contrôle thermique avant lancement
SMI_MPS="${SMI_MPS:-nvidia-smi}"; MPS_DIR="${MPS_DIR:-/tmp}"              # le contrôle des clients MPS ; les répertoires du démon
SMI_Q="${SMI_Q:-nvidia-smi}"                                              # « nvidia-smi -q » : l'état de la carte avant tout
DEBUT_FACTURATION="${DEBUT_FACTURATION:-}"; PRIX_H="${PRIX_H:-}"          # donnés par le Mac (secondes Unix ; $/h de l'offre)
COPIE_FINALE_S="${COPIE_FINALE_S:-600}"; DESTRUCTION_S="${DESTRUCTION_S:-120}"; MARGE_INCIDENT_S="${MARGE_INCIDENT_S:-300}"
ETAPES_JOUEES="${ETAPES_JOUEES:-D,M,U}"   # D (diagnostic), M (bras MPS), U (une instance seule, en dernier) ; C et A supprimées
A_SEC="${A_SEC:-0}"
MODELE_TEST="${MODELE_TEST:-}"
MANIFESTE_BLOQUANT="${MANIFESTE_BLOQUANT:-1}"
ATTENTE_COPIE_MIN="${ATTENTE_COPIE_MIN:-20}"
PORT_VLLM="${PORT_VLLM:-8000}"
PORT_MCP="${PORT_MCP:-8765}"
CARTE="${CARTE:-nvidia-smi}"
export HF_HUB_DISABLE_XET="${HF_HUB_DISABLE_XET:-1}"
# la finale v9, exactement comme pod/campagne26-h100.sh et pod/mise-au-point-26b.sh
HOTE_GIO="${HOTE_GIO:-400}"; HOTE_CONNECTEUR=simple
HOTE_GIO_RAISON="hôte figé à $HOTE_GIO Gio au total (200 par instance), connecteur simple (protocole v9)"
SHM_MIN_GIO="${SHM_MIN_GIO:-$((HOTE_GIO + 20))}"; MEMOIRE_MIN_GIO="${MEMOIRE_MIN_GIO:-500}"
PREFIXE_ATTENDU="${PREFIXE_ATTENDU:-5568}"; PREFIXE_BLOQUANT="${PREFIXE_BLOQUANT:-1}"
N_INSTANCES="${N_INSTANCES:-2}"; U_INSTANCE="${U_INSTANCE:-0.47}"; MBT_26="${MBT_26:-4096}"; MNS_26="${MNS_26:-64}"
RETENTION_26="${RETENTION_26:-32}"; STREAM_INTERVAL="${STREAM_INTERVAL:-4}"; VARIANTE_FINALE="${VARIANTE_FINALE:-maxi}"
ADAPTATEUR_SHA256="${ADAPTATEUR_SHA256:-}"
ENREG_SHA256="${ENREG_SHA256:-}"; JOURNAL_ENREG_SHA256="${JOURNAL_ENREG_SHA256:-}"
GRAINE_REJEU="${GRAINE_REJEU:-7301117}"          # le calendrier de la mise au point : le même pour tous les bras
G_REF="${G_REF:-328}"; BAS="${BAS:-285}"; export G_REF   # le haut et le bas de la grille officielle v9 ; charge.cloture le lit
# les paliers : capacité (vidage complet), diagnostic profilé (vidage court : on ne le juge pas), nsys
CHAUFFE_MIN_S="${CHAUFFE_MIN_S:-120}"; CHAUFFE_MAX_S="${CHAUFFE_MAX_S:-120}"; STABILITE_S="${STABILITE_S:-120}"
FENETRE_S="${FENETRE_S:-300}"; VIDAGE_MAX_S="${VIDAGE_MAX_S:-900}"; FACTEUR_REFLEXION="${FACTEUR_REFLEXION:-1}"
ARRET_P95_S="${ARRET_P95_S:-30}"; VIDAGE_COURT_S="${VIDAGE_COURT_S:-60}"
NSYS_CHAUFFE_S="${NSYS_CHAUFFE_S:-90}"; NSYS_FENETRE_S="${NSYS_FENETRE_S:-45}"; NSYS_DUREE_S="${NSYS_DUREE_S:-25}"
FENETRE_A_S="${FENETRE_A_S:-600}"; N_PAIRES="${N_PAIRES:-6}"
PYSPY_PERIODE_S="${PYSPY_PERIODE_S:-300}"; PYSPY_DUREE_S="${PYSPY_DUREE_S:-20}"; PYSPY_FENETRE_S="${PYSPY_FENETRE_S:-60}"
SMI_MS="${SMI_MS:-100}"; CANDIDATS="${CANDIDATS:-}"
TRAVAILLEURS="${TRAVAILLEURS:-4}"; UVLOOP="${UVLOOP:-1}"   # le générateur : charge/moteur_multi.py, N processus, uvloop s'il s'installe
# le temps (minutes) : un palier de capacité, un palier court, un palier sous nsys, une mise en service, un palier de A
EST_PALIER_MIN="${EST_PALIER_MIN:-13}"; EST_COURT_MIN="${EST_COURT_MIN:-8}"; EST_NSYS_MIN="${EST_NSYS_MIN:-4}"
EST_SERVICE_MIN="${EST_SERVICE_MIN:-8}"; EST_PALIER_A_MIN="${EST_PALIER_A_MIN:-19}"; MARGE_FIN_MIN="${MARGE_FIN_MIN:-8}"
ROBOT=scripte; ROBOTS_IA=0; ROBOT_IA_JSON=""     # aucun robot (rejeu) ; marches-commun.sh les veut définis
REGLAGES_NOMS="PLAFOND_USD STOCKAGE_USD ARRET_DUR_USD INSTALLATION_MAX_MIN TEMP_MAX_REPOS_C DEBUT_FACTURATION PRIX_H COPIE_FINALE_S DESTRUCTION_S MARGE_INCIDENT_S ETAPES_JOUEES HOTE_GIO SHM_MIN_GIO MEMOIRE_MIN_GIO PREFIXE_ATTENDU PREFIXE_BLOQUANT N_INSTANCES U_INSTANCE MBT_26 MNS_26 RETENTION_26 STREAM_INTERVAL VARIANTE_FINALE ADAPTATEUR_SHA256 ENREG_SHA256 JOURNAL_ENREG_SHA256 GRAINE_REJEU G_REF BAS CHAUFFE_MIN_S CHAUFFE_MAX_S STABILITE_S FENETRE_S VIDAGE_MAX_S FACTEUR_REFLEXION ARRET_P95_S VIDAGE_COURT_S NSYS_CHAUFFE_S NSYS_FENETRE_S NSYS_DUREE_S FENETRE_A_S N_PAIRES PYSPY_PERIODE_S PYSPY_DUREE_S PYSPY_FENETRE_S SMI_MS CANDIDATS TRAVAILLEURS UVLOOP EST_PALIER_MIN EST_COURT_MIN EST_NSYS_MIN EST_SERVICE_MIN EST_PALIER_A_MIN MARGE_FIN_MIN CARTE"
# shellcheck source=reglages-seance.sh
source "$ICI/reglages-seance.sh"
export CANDIDATS G_REF   # lus par charge.cloture (une reprise les relit dans reglages.env)
export CHARGE_DETAIL_PROCESSUS=1   # le générateur relève chaque processus de vLLM (charge/sondes.py), sauf au palier sans profilage
export FICHIER_ACTIVITE="${FICHIER_ACTIVITE:-$W/activite}"
mkdir -p "$ETAPES"
rm -f "$SEANCE/FIN" "$SEANCE/COPIE_OK"
# l'identifiant de CETTE exécution : une reprise invalide les preuves et l'archive précédentes
mkdir -p "$W/fin"
echo "$(date +%s)-$$-$RANDOM" > "$SEANCE/execution"
rm -f "$W/fin/preuve.txt" "$W/fin/archive.json" "$W/fin/demande-fin" "$W/seance-finale.tar.zst" "$W/seance-finale.tar.zst.sha256"
# ------------------------------------------------------------------------------------------- l'échéance absolue
PY_PRE="$VTAU/bin/python"; [ -x "$PY_PRE" ] || PY_PRE=/opt/venv-tau/bin/python; [ -x "$PY_PRE" ] || PY_PRE=python3
ECHEANCE="$SEANCE/echeance.json"
if [ ! -s "$ECHEANCE" ]; then
  if [ -z "$DEBUT_FACTURATION" ] || [ -z "$PRIX_H" ]; then
    echo "$(date -u +%Y-%m-%dT%H:%M:%SZ) séance : ARRÊT : DEBUT_FACTURATION et PRIX_H sont nécessaires (l'échéance absolue du budget)" | tee -a "$SEANCE/seance.log"
    touch "$SEANCE/FIN" "$W/fin/demande-fin"; exit 1
  fi
  "$PY_PRE" - "$DEBUT_FACTURATION" "$PRIX_H" "$PLAFOND_USD" "$STOCKAGE_USD" "$ARRET_DUR_USD" "$COPIE_FINALE_S" \
     "$DESTRUCTION_S" "$MARGE_INCIDENT_S" > "$ECHEANCE" <<'EOF'
import json, sys, time
debut, prix, plafond, stockage, dur, copie, destruction, incident = map(float, sys.argv[1:])
s = lambda usd: int(debut + usd / prix * 3600)   # noqa: E731
fin_absolue = s(plafond - stockage)                      # la fin de la machine au plus tard (budget − réserve)
# la fin de séance : les marges déduites, et jamais après l'arrêt dur (prix × durée de location = budget − 1 $)
fin_seance = min(int(fin_absolue - copie - destruction - incident), s(dur))
print(json.dumps({"debut_facturation": int(debut), "prix_h": prix, "plafond_usd": plafond, "stockage_usd": stockage, "arret_dur_usd": dur,
                  "fin_absolue": fin_absolue, "fin_seance": fin_seance, "fin_d": fin_seance, "fin_c": fin_seance,
                  "marges_s": {"copie_finale": copie, "destruction": destruction, "incident": incident},
                  "calcule_a": int(time.time())}))
EOF
fi
lire_echeance() { "$PY_PRE" -c "import json, sys; print(json.load(open(sys.argv[1]))[sys.argv[2]])" "$ECHEANCE" "$1"; }
FIN_ABSOLUE_EPOCH=$(lire_echeance fin_absolue); FIN_SEANCE_EPOCH=$(lire_echeance fin_seance)
FIN_D_EPOCH=$(lire_echeance fin_d); FIN_C_EPOCH=$(lire_echeance fin_c)
DUREE_MAX_MIN=$(( (FIN_SEANCE_EPOCH - $(date +%s)) / 60 ))   # la minuterie (relancée à la reprise : le reste seulement)
if [ "$DUREE_MAX_MIN" -lt 5 ]; then
  echo "$(date -u +%Y-%m-%dT%H:%M:%SZ) séance : ARRÊT : le budget est épuisé (fin de séance $(date -u -r "$FIN_SEANCE_EPOCH" +%H:%MZ 2>/dev/null || date -u -d "@$FIN_SEANCE_EPOCH" +%H:%MZ))" | tee -a "$SEANCE/seance.log"
  touch "$SEANCE/FIN" "$W/fin/demande-fin"; exit 1
fi
export FIN_ABSOLUE_EPOCH FIN_PAR_MACHINE=1
# la fin de la machine : armée par onstart ; relancée ici si elle manque (à sec, ou un onstart en échec)
if ! { p_fin=$(cat "$W/fin/pid" 2>/dev/null); [ -n "$p_fin" ] && kill -0 "$p_fin" 2>/dev/null; }; then
  FIN_ENV=(FIN_ABSOLUE_EPOCH="$FIN_ABSOLUE_EPOCH" W="$W")
  [ "$A_SEC" = 1 ] && FIN_ENV+=(SIMULATION=1 ID_INSTANCE=a-sec ATTENTE_PREUVE_S="${ATTENTE_PREUVE_S:-300}" PERIODE_S=2 GRACE_S="${GRACE_S:-120}")
  ( env "${FIN_ENV[@]}" $(command -v setsid || true) nohup bash "$ICI/../charge/pod/fin_machine.sh" > "$W/fin/lancement.log" 2>&1 < /dev/null & )
  sleep 2
  echo "$(date -u +%Y-%m-%dT%H:%M:%SZ) séance : fin de la machine lancée par la séance (onstart absent ou à sec) : $(tail -1 "$W/fin/fin.log" 2>/dev/null)" >> "$SEANCE/seance.log"
fi
if [ "$A_SEC" != 1 ] && ! tr '\0' '\n' < /proc/1/environ 2>/dev/null | grep -q '^CONTAINER_API_KEY='; then
  echo "$(date -u +%Y-%m-%dT%H:%M:%SZ) séance : ARRÊT : pas de CONTAINER_API_KEY : la machine ne saurait pas s'arrêter seule" | tee -a "$SEANCE/seance.log"
  touch "$SEANCE/FIN" "$W/fin/demande-fin"; exit 1
fi
# la file de copie : chaque artefact lourd, dès qu'il est produit (le Mac la tire avant le reste de chaque copie)
A_COPIER="$SEANCE/a-copier.txt"; touch "$A_COPIER"
# (cinquième relecture de Sol) l'instantané FIGÉ : chaque artefact lourd, une fois produit, est copié dans
# $SEANCE/envoi/ (le Mac n'envoie que ce dossier figé pour les lourds : leurs tailles sont exactes) ; l'archive l'exclut
a_copier() {
  local f r
  for f in "$@"; do
    [ -f "$f" ] || continue
    r="${f#$SEANCE/}"; case "$r" in envoi/*) continue ;; esac
    mkdir -p "$SEANCE/envoi/$(dirname "$r")" && cp -p "$f" "$SEANCE/envoi/$r.tmp" && mv -f "$SEANCE/envoi/$r.tmp" "$SEANCE/envoi/$r" \
      && echo "envoi/$r" >> "$A_COPIER"
  done
  return 0
}
# l'installation surveillée pendant qu'elle tourne (relecture de Sol) : le téléchargement des poids s'arrête au-delà de
# INSTALLATION_MAX_MIN depuis la location, ou s'il n'avance plus depuis 5 min (pod/seance-commune.sh)
export INSTALLATION_FIN_EPOCH=$(( $(lire_echeance debut_facturation) + INSTALLATION_MAX_MIN * 60 )) TELECHARGEMENT_FIGE_S="${TELECHARGEMENT_FIGE_S:-300}"
# le trafic montant (quatrième relecture de Sol, P0-2) : le Mac tient un compte PESSIMISTE des octets copiés (chaque
# fichier compté en entier avant son envoi, l'archive finale réservée d'emblée) et l'écrit ici ($W/fin/trafic-montant).
# Avant chaque capture lourde, sa taille maximale estimée est réservée deux fois (sa copie continue et l'archive) :
# compté + séance + 2 × capture ≤ plafond, sinon la capture est refusée ; les données restent sur la machine.
PLAFOND_MONTANT_OCTETS="${PLAFOND_MONTANT_OCTETS:-$((10 * 1000 * 1000 * 1000))}"
NSYS_OCTETS_ESTIMES="${NSYS_OCTETS_ESTIMES:-$((500 * 1000 * 1000))}"   # une capture nsys de 25 s, par instance, au plus
PYSPY_OCTETS_ESTIMES="${PYSPY_OCTETS_ESTIMES:-$((50 * 1000 * 1000))}"  # py-spy au cœur d'une fenêtre (raw, svg, dumps)
lourd_permis() {   # lourd_permis <octets au plus> <quoi>
  local t s n="${1:-0}"; t=$(cat "$W/fin/trafic-montant" 2>/dev/null | tr -cd '0-9'); s=$(( $(du -sk "$SEANCE" 2>/dev/null | cut -f1) * 1024 ))
  [ $(( ${t:-0} + s + 2 * n )) -le "$PLAFOND_MONTANT_OCTETS" ] && return 0
  journal "TRAFIC : ${2:-capture} refusée : $(( ${t:-0} / 1000000 )) Mo comptés, $(( s / 1000000 )) Mo de séance réservés pour l'archive, $(( 2 * n / 1000000 )) Mo demandés, plafond $(( PLAFOND_MONTANT_OCTETS / 1000000 )) Mo"
  return 1
}
GABARIT_ACTUEL="$ICI/tool_chat_template_gemma4_outils_figes.jinja"; SHA_ACTUEL=c86277cb70c34ab61aa7d17619cd227961e130a310dc70d57fff97055ff0a20b
ENREG="$W/rejeu/conversations.jsonl"; ENREG_JOURNAL="$W/rejeu/journal-enregistrement.jsonl"

# ------------------------------------------------------------------------------------------- refus avant toute dépense
arret_tot() { echo "$(date -u +%Y-%m-%dT%H:%M:%SZ) séance : ARRÊT : $*" | tee -a "$SEANCE/seance.log"; touch "$SEANCE/FIN" "$W/fin/demande-fin"; exit 1; }
sha() { (sha256sum "$1" 2>/dev/null || shasum -a 256 "$1" 2>/dev/null) | cut -c1-64; }
[ "$(sha "$GABARIT_ACTUEL")" = "$SHA_ACTUEL" ] || arret_tot "gabarit actuel d'une autre empreinte que $SHA_ACTUEL"
[ -n "$ADAPTATEUR_SHA256" ] || arret_tot "ADAPTATEUR_SHA256 vide : la finale v9 sert les poids distillés"
h=$(sha "$W/adaptateur26/adaptateur.safetensors"); [ "$h" = "$ADAPTATEUR_SHA256" ] || arret_tot "adaptateur absent ou d'une autre empreinte (${h:-absent}, attendu $ADAPTATEUR_SHA256)"
h=$(sha "$ENREG"); [ -n "$ENREG_SHA256" ] && [ "$h" = "$ENREG_SHA256" ] || arret_tot "enregistrement absent ou d'une autre empreinte (${h:-absent}, attendu ${ENREG_SHA256:-?})"
h=$(sha "$ENREG_JOURNAL"); [ -n "$JOURNAL_ENREG_SHA256" ] && [ "$h" = "$JOURNAL_ENREG_SHA256" ] || arret_tot "journal de l'enregistrement absent ou d'une autre empreinte"
grep -q '"partie": "dev"' <(head -c 4000 "$ENREG") || arret_tot "l'enregistrement n'est pas du développement"

# shellcheck source=marches-commun.sh
source "$ICI/marches-commun.sh"
[ -s "$SEANCE/debut-minuterie.txt" ] || date +%s > "$SEANCE/debut-minuterie.txt"
# l'échéance réconciliée avec la minuterie : l'installation (avant la minuterie) est comptée depuis le début de la facturation
"$PY_PRE" - "$ECHEANCE" "$(cat "$SEANCE/debut-minuterie.txt")" <<'EOF'
import json, sys
e = json.load(open(sys.argv[1]))
e["debut_minuterie"] = int(sys.argv[2])
e["avant_la_minuterie_s"] = int(sys.argv[2]) - e["debut_facturation"]
json.dump(e, open(sys.argv[1], "w"))
EOF
journal "budget : début de facturation $(lire_echeance debut_facturation), minuterie depuis $(cat "$SEANCE/debut-minuterie.txt") ($(( ($(cat "$SEANCE/debut-minuterie.txt") - $(lire_echeance debut_facturation)) / 60 )) min avant), fin de séance au plus tard $FIN_SEANCE_EPOCH, destruction avant $FIN_ABSOLUE_EPOCH ($PLAFOND_USD $ à $PRIX_H $/h, stockage $STOCKAGE_USD $) ; minuterie de $DUREE_MAX_MIN min"
# tient <minutes> <quoi> [échéance de l'étape, secondes Unix] : assez de temps avant la fin de séance et l'échéance ?
tient() {
  local now r e; now=$(date +%s)
  r=$(( FIN_SEANCE_EPOCH - now - MARGE_FIN_MIN * 60 ))
  if [ -n "${3:-}" ]; then e=$(( $3 - now )); [ "$e" -lt "$r" ] && r="$e"; fi
  [ "$r" -ge $(($1 * 60)) ] && return 0
  journal "$2 : NON JOUÉ faute de temps ($((r / 60)) min restantes, $1 prévues)"; echo "$2" >> "$SEANCE/sautees.txt"; return 1
}
# etat_unite <nom> <complet|incomplet|incompatible> : complète ou incompatible, l'unité est faite ; incomplète, une
# reprise la continue (rien n'est marqué)
etat_unite() {
  echo "$2" > "$ETAPES/$1.etat"
  case "$2" in complet|incompatible) marquer "$1" ;; *) rm -f "$ETAPES/$1.fait" ;; esac
}
# les étapes C (criblage) et A (comparaison) sont supprimées : leur code reste, elles ne partent jamais
etape() { case "$1" in C|A) return 1 ;; esac; case ",$ETAPES_JOUEES," in *",$1,"*) return 0 ;; *) return 1 ;; esac; }
journal "$HOTE_GIO_RAISON ; clôture v9 : rejeu sans robots de $(basename "$ENREG") ($(du -h "$ENREG" | cut -f1)), étapes $ETAPES_JOUEES (D jusqu'à $FIN_D_EPOCH, C jusqu'à $FIN_C_EPOCH, A jusqu'à la fin de séance $FIN_SEANCE_EPOCH) ; robots : aucun (rejeu), donc pas de coût de robot, même sans réponse"
if [ "$HOTE_MODE" != simple ] || [ "$HOTE_GIO" != 400 ]; then
  journal "ARRÊT : machine non conforme ($HOTE_RAISON ; hôte $HOTE_GIO Gio)"; terminer_seance "machine non conforme"; exit 1
fi
[ "$CARTE" = nvidia-smi ] && journal "carte au repos : $(nvidia-smi --query-gpu=name,temperature.gpu,clocks_event_reasons.hw_slowdown,clocks_event_reasons.sw_thermal_slowdown,pci.bus_id --format=csv,noheader 2>&1 | head -1)"
# le contrôle thermique avant lancement (leçon des séances précédentes) : une carte chaude ou bridée au repos, arrêt
if [ "$CARTE" = nvidia-smi ]; then
  read -r temp_repos ralenti < <(nvidia-smi --query-gpu=temperature.gpu,clocks_event_reasons.hw_slowdown --format=csv,noheader,nounits 2>/dev/null | head -1 | tr ',' ' ')
  if [ "${temp_repos:-0}" -gt "$TEMP_MAX_REPOS_C" ] 2>/dev/null || [ "${ralenti:-}" = Active ]; then
    journal "ARRÊT : carte non saine au repos (${temp_repos:-?} °C, ralentissement matériel ${ralenti:-?})"; terminer_seance "carte non saine"; exit 1
  fi
fi

# ------------------------------------------------------------------------------------------- 0. tête MTP, poids distillés, outils
MTP26_DEPOT="google/gemma-4-26B-A4B-it-assistant"; MTP26_REVISION="6e5aaaf4c42b98394530b8fda2e95cadd65c151c"
if ! fait poids-mtp26; then
  journal "téléchargement de la tête MTP du 26B $MTP26_DEPOT @ $MTP26_REVISION"
  if "$W/venv/bin/hf" download "$MTP26_DEPOT" --revision "$MTP26_REVISION" > "$SEANCE/hf-mtp26.log" 2>&1; then marquer poids-mtp26
  else echouer poids-mtp26 "téléchargement (voir hf-mtp26.log)"; terminer_seance "tête MTP absente"; exit 1; fi
fi
spec26() { [ "$1" = 0 ] && return 0; echo "{\"method\":\"mtp\",\"model\":\"$MTP26_DEPOT\",\"revision\":\"$MTP26_REVISION\",\"num_speculative_tokens\":$1,\"disable_eagle_block_drop\":true}"; }
FUSION="${FUSION:-$(dirname "$HF_HOME")/gemma-4-26B-A4B-distille}"
if ! fait fusion || [ ! -f "$FUSION/fusion.json" ]; then
  SNAP26="$HF_HOME/hub/models--google--gemma-4-26B-A4B-it/snapshots/$(revision gemma26)"
  PY_FUSION="$W/venv/bin/python"; SIMULER=(); [ "$A_SEC" = 1 ] && { PY_FUSION="$VTAU/bin/python"; SIMULER=(--simuler); }
  rm -rf "$FUSION"; actif
  journal "fusion de l'adaptateur distillé (empreinte $ADAPTATEUR_SHA256) dans $SNAP26 → $FUSION"
  ( HF_HUB_OFFLINE=1 PYTHONPATH="$DEPOT" "$PY_FUSION" "$ICI/distiller_26b.py" fusionner --modele "$SNAP26" --adaptateur "$W/adaptateur26" \
      --sortie "$FUSION" ${SIMULER[@]+"${SIMULER[@]}"} ) > "$SEANCE/fusion.log" 2>&1 &
  p=$!; while kill -0 "$p" 2>/dev/null; do actif; sleep 10; done
  wait "$p" || { echouer fusion "voir fusion.log"; terminer_seance "fusion en échec"; exit 1; }
  cp "$FUSION/fusion.json" "$SEANCE/fusion.json"
  if [ -f "$W/adaptateur26/fusion-reference.json" ]; then
    v=$(py - "$SEANCE/fusion.json" "$W/adaptateur26/fusion-reference.json" <<'EOF'
import json, sys
a, b = (json.load(open(x)) for x in sys.argv[1:])
cles = [k for k in ("modules", "poids_modifies", "delta_relatif", "adaptateur") if k in b]
diff = [k for k in cles if a.get(k) != b.get(k)]
print(("DIFFÉRENTE : " + ", ".join(diff)) if diff else "identique à la séance de distillation (" + ", ".join(cles) + ")")
sys.exit(1 if diff else 0)
EOF
) || { journal "ARRÊT : fusion $v"; echouer fusion "fusion différente"; terminer_seance "fusion différente"; exit 1; }
    journal "fusion : $v"
  fi
  marquer fusion
fi
export MODELE_26="$FUSION" NOM_SERVI_26="gemma-4-26B-A4B-distille"
POIDS="distillés (adaptateur $ADAPTATEUR_SHA256, refondu ici)"
journal "finale servie avec les poids : $POIDS"
CACHE_VLLM="${VLLM_CACHE_ROOT:-$( [ "$A_SEC" = 1 ] && echo "$W/vllm-cache" || echo "$HOME/.cache/vllm")}"
if ! fait correctif-hote; then
  if [ "$A_SEC" = 1 ]; then journal "correctif de l'hôte : simulé (à sec)"; marquer correctif-hote
  else
    paquet=$("$W/venv/bin/python" -c 'import importlib.util; print(next(iter(importlib.util.find_spec("vllm").submodule_search_locations)))') \
      && "$W/venv/bin/python" "$DEPOT/kernel/offload_hote/patcher.py" appliquer --vllm "$paquet" > "$SEANCE/patch-hote.log" 2>&1 \
      && { journal "correctif de l'hôte appliqué : $(tr '\n' ';' < "$SEANCE/patch-hote.log" | cut -c1-300)"; marquer correctif-hote; } \
      || { echouer service "correctif de l'hôte"; terminer_seance "correctif de l'hôte"; exit 1; }
  fi
fi
if [ "$A_SEC" != 1 ] && ! "$W/venv/bin/python" -c "import xxhash" 2>/dev/null; then
  VIRTUAL_ENV="$W/venv" "${UV:-/opt/uv/bin/uv}" pip install -q xxhash > "$SEANCE/xxhash.log" 2>&1 || "$W/venv/bin/python" -m pip install -q xxhash >> "$SEANCE/xxhash.log" 2>&1
  "$W/venv/bin/python" -c "import xxhash" 2>/dev/null || { echouer service "xxhash absent"; terminer_seance "xxhash absent"; exit 1; }
fi
# py-spy (dans le venv de vLLM) ; ptrace vérifié plus loin, sur un vrai cœur moteur
PYSPY="$W/venv/bin/py-spy"
if ! fait pyspy; then
  if [ ! -x "$PYSPY" ] && [ "$A_SEC" != 1 ]; then
    VIRTUAL_ENV="$W/venv" "${UV:-/opt/uv/bin/uv}" pip install -q py-spy > "$SEANCE/pyspy-installation.log" 2>&1 \
      || "$W/venv/bin/python" -m pip install -q py-spy >> "$SEANCE/pyspy-installation.log" 2>&1
  fi
  if [ -x "$PYSPY" ]; then journal "py-spy : $("$PYSPY" --version 2>&1 | head -1)"; else journal "py-spy absent (voir pyspy-installation.log) : pas d'échantillons Python"; PYSPY=""; fi
  marquer pyspy
fi
[ -x "$PYSPY" ] || PYSPY=""
# uvloop pour le générateur (dans le venv du banc) ; sans lui, la boucle asyncio
if [ "$UVLOOP" = 1 ] && ! fait uvloop; then
  "$VTAU/bin/python" -c "import uvloop" 2>/dev/null || VIRTUAL_ENV="$VTAU" "${UV:-/opt/uv/bin/uv}" pip install -q uvloop > "$SEANCE/uvloop.log" 2>&1 \
    || "$VTAU/bin/python" -m pip install -q uvloop >> "$SEANCE/uvloop.log" 2>&1
  journal "générateur : $TRAVAILLEURS travailleurs (charge/moteur_multi.py), $("$VTAU/bin/python" -c "import uvloop; print('uvloop', uvloop.__version__)" 2>/dev/null || echo "uvloop absent : boucle asyncio")"
  marquer uvloop
fi
GEN_UVLOOP=(); [ "$UVLOOP" = 1 ] && "$VTAU/bin/python" -c "import uvloop" 2>/dev/null && GEN_UVLOOP=(--uvloop)
# la machine : topologie, NUMA, quota CPU (une fois)
if ! fait machine; then
  { echo "== nvidia-smi topo -m"; nvidia-smi topo -m 2>&1; echo "== numactl -H"; numactl -H 2>&1; echo "== lscpu"; lscpu 2>&1
    echo "== cgroup cpu.max"; cat /sys/fs/cgroup/cpu.max 2>&1; echo "== nproc"; nproc 2>&1; echo "== nsys"; command -v nsys 2>&1
    echo "== dcgmi"; command -v dcgmi 2>&1; echo "== pidstat"; command -v pidstat 2>&1; } > "$SEANCE/machine.txt" 2>&1
  marquer machine
fi
# l'état de la carte AVANT TOUT (analyse v9 § 8 point 4) : mode de calcul, type des processus (C, ou M+C sous MPS), un
# MPS de l'hôte (serveur ou répertoire de tubes) qui changerait le sens du bras « sans MPS »
if ! fait carte-avant; then
  "$SMI_Q" -q > "$SEANCE/carte-avant.txt" 2>&1
  { echo "== tubes MPS"; ls -d /tmp/nvidia-mps "${CUDA_MPS_PIPE_DIRECTORY:-/nonexistent}" 2>&1; } >> "$SEANCE/carte-avant.txt"
  py -m charge.cloture etat_carte "$SEANCE/carte-avant.txt" > "$SEANCE/carte.json" 2>/dev/null
  journal "CARTE AVANT TOUT : $(cut -c1-300 < "$SEANCE/carte.json")"
  grep -q '"mps_hote": true' "$SEANCE/carte.json" && journal "ATTENTION : un MPS de l'hôte est visible : le bras « sans MPS » n'en est pas un (noté dans le diagnostic)"
  marquer carte-avant
fi
# DCGM (analyse v9 § 8 point 7 : SM actifs, cœurs tenseurs, activité mémoire) : dcgmi a besoin du moteur d'hôte
# (nv-hostengine) ; lancé ici s'il manque, arrêté par son pid en fin de séance ; sinon nvidia-smi seul
if command -v dcgmi > /dev/null 2>&1; then
  if ! dcgmi discovery -l > "$SEANCE/dcgm.txt" 2>&1 && command -v nv-hostengine > /dev/null 2>&1 && [ ! -s "$W/nv-hostengine.pid" ]; then
    detache nohup nv-hostengine -n > "$SEANCE/nv-hostengine.log" 2>&1 < /dev/null & echo $! > "$W/nv-hostengine.pid"; sleep 3
    dcgmi discovery -l > "$SEANCE/dcgm.txt" 2>&1
  fi
  if grep -qi "GPU" "$SEANCE/dcgm.txt" && ! grep -qi "error\|unable" "$SEANCE/dcgm.txt"; then journal "DCGM : disponible (SM actifs, occupation, cœurs tenseurs, mémoire relevés par la collecte)"
  else journal "DCGM : dcgmi présent mais indisponible ($(tail -1 "$SEANCE/dcgm.txt" | cut -c1-160)) : nvidia-smi seul"; fi
else journal "DCGM : dcgmi absent de l'image : nvidia-smi seul"; fi
# les crochets des instances (charge/crochets_vllm.py) : la durée de chaque pas et le détail de chaque requête, écrits
# tant que la collecte tourne (CROCHETS_ACTIF : absent au palier sans profilage, pour mesurer leur coût avec elle)
CROCHETS_ACTIF="$W/crochets-actifs"
py -m charge.crochets_vllm "$W/crochets" > /dev/null || journal "crochets : non posés (les pas et les requêtes ne seront pas détaillés)"
BUS_PCI=$( [ "$CARTE" = nvidia-smi ] && nvidia-smi --query-gpu=pci.bus_id --format=csv,noheader 2>/dev/null | head -1 | tr -d ' ' )
export AGENT_OFFLOAD_PRIO=normale BANQUE_VARIANTE="$VARIANTE_FINALE"

# ------------------------------------------------------------------------------------------- la collecte continue
C_DIR="$SEANCE/collecte"; mkdir -p "$C_DIR"
COLLECTE_PID=""
collecte_demarrer() {   # collecte_demarrer [smi_ms] [periode py-spy] : un seul processus, détaché
  [ -n "$COLLECTE_PID" ] && kill -0 "$COLLECTE_PID" 2>/dev/null && return 0
  rm -f "$C_DIR/ARRET"; touch "$CROCHETS_ACTIF"
  (cd "$DEPOT" && PYTHONPATH="$DEPOT" detache nohup "$VTAU/bin/python" -m charge.collecte --sortie "$C_DIR" --cibles "$C_DIR/cibles.json" \
     --arret "$C_DIR/ARRET" --carte "$( [ "$CARTE" = nvidia-smi ] && echo nvidia-smi || echo simulee)" --smi-ms "${1:-$SMI_MS}" \
     --pyspy "${PYSPY:-}" --pyspy-periode-s "${2:-$PYSPY_PERIODE_S}" --pyspy-duree-s "$PYSPY_DUREE_S" --file-copie "$A_COPIER" --trafic-fichier "$W/fin/trafic-montant" --seance-racine "$SEANCE" --plafond-octets "$PLAFOND_MONTANT_OCTETS" >> "$C_DIR/collecte.log" 2>&1 < /dev/null & echo $! > "$W/collecte.pid")
  COLLECTE_PID=$(cat "$W/collecte.pid"); journal "collecte continue lancée (processus $COLLECTE_PID, nvidia-smi toutes les ${1:-$SMI_MS} ms, py-spy ${PYSPY:+${2:-$PYSPY_PERIODE_S} s}${PYSPY:-absent})"
}
collecte_arreter() {
  rm -f "$CROCHETS_ACTIF"
  [ -n "$COLLECTE_PID" ] || return 0
  touch "$C_DIR/ARRET"
  for _ in $(seq 30); do kill -0 "$COLLECTE_PID" 2>/dev/null || break; sleep 1; done
  kill -0 "$COLLECTE_PID" 2>/dev/null && tuer_arbre "$COLLECTE_PID"
  COLLECTE_PID=""; journal "collecte arrêtée"
}
ALLEGER=0; [ -f "$SEANCE/alleger" ] && ALLEGER=1
collecte_standard() { if [ "$ALLEGER" = 1 ]; then collecte_demarrer 1000 0; else collecte_demarrer; fi; }

# ------------------------------------------------------------------------------------------- service d'un bras
PIDS_26=""; ROUTEUR_PID=""; BRAS_SERVI=""
# un arrêt qui échoue (processus vivants, mémoire de la carte, ports occupés) marque la carte NON LIBÉRÉE : plus aucun
# service ensuite (relecture de Sol, P0-4 : jamais de redémarrage sur une carte qui n'est pas libre)
CARTE_BLOQUEE="$SEANCE/carte-non-liberee"
arreter_deux() {
  local k ports="$PORT_VLLM"
  for k in $(seq "$N_INSTANCES"); do ports="$ports $((PORT_VLLM + k))"; done
  if ! arreter_arbre ${PIDS_26:-} ${ROUTEUR_PID:-} || ! attendre_ports_arretes $ports; then
    journal "CARTE NON LIBÉRÉE : l'arrêt des instances a échoué ; plus aucun service sur cette carte"; touch "$CARTE_BLOQUEE"; return 1
  fi
  PIDS_26=""; ROUTEUR_PID=""; SERVICE=""; PIDS_JSON=""; BRAS_SERVI=""; rm -f "$W/routeur.pid"
}
# servir_bras <bras> : les deux instances avec les réglages du bras (charge.cloture args_bras), puis le routeur (--mesures)
# ; « nsys » : le témoin, chaque instance sous son nsys launch (sessions cloture1, cloture2), --cudagraph-metrics et
# --enable-mfu-metrics
servir_bras() {
  local b="$1" D k amonts="" port_avant="$PORT_VLLM" hote_avant=("${ARGS_HOTE[@]}") s a spec_k=3 en_plus=() lanceur="" numa_l=""
  D="$SEANCE/services-$(printf '%s' "$b" | tr ':' '-')"; mkdir -p "$D"
  if [ "$b" != nsys ] && [ "$b" != temoin ] && [ "$b" != mps ] && [ "$b" != nsys-mps ] && [ "$b" != seule ]; then
    a=$(py -m charge.cloture args_bras "$b") || { journal "bras $b inconnu"; return 1; }
    k=$(py -c "import json, sys; print(json.loads(sys.argv[1]).get('spec', 3))" "$a"); spec_k="$k"
    local arg_bras; while IFS= read -r arg_bras; do [ -n "$arg_bras" ] && en_plus+=("$arg_bras"); done < <(py -c "import json, sys; print('\n'.join(json.loads(sys.argv[1]).get('args', [])))" "$a")
    if py -c "import json, sys; sys.exit(0 if json.loads(sys.argv[1]).get('numa') else 1)" "$a"; then
      local n; n=$(py -m charge.cloture numa --bus "${BUS_PCI:-}" | py -c "import json, sys; n = json.load(sys.stdin).get('noeud_carte'); print('' if n is None else n)")
      if [ -z "$n" ] || [ "$n" -lt 0 ] 2>/dev/null; then journal "bras numa : nœud de la carte inconnu : bras sans objet"; return 1; fi
      if command -v numactl > /dev/null 2>&1; then numa_l="numactl --cpunodebind=$n --preferred=$n"
      else numa_l="taskset -c $(cat /sys/devices/system/node/node$n/cpulist)"; fi
      journal "bras numa : instances lancées sous « $numa_l »"
    fi
  fi
  # sur tous les bras, dès le premier palier (analyse v9 § 8 point 2) : la durée de chaque pas et les graphes CUDA par pas
  en_plus+=(--enable-logging-iteration-details --cudagraph-metrics)
  case "$b" in nsys|nsys-mps) en_plus+=(--enable-mfu-metrics) ;; esac
  export GABARIT_OUTILS="$GABARIT_ACTUEL"
  # la place par instance ne change pas avec le nombre d'instances (N_HOTE : l'instance seule garde celle des deux)
  ARGS_HOTE=(--kv-offloading-size "$((HOTE_GIO / ${N_HOTE:-$N_INSTANCES}))" --kv-offloading-backend native)
  REGLAGE=(--max-num-batched-tokens "$MBT_26" --max-num-seqs "$MNS_26")
  ARGS_EN_PLUS=(--limit-mm-per-prompt '{"image":0,"audio":0,"video":0}' --prefix-cache-retention-interval "$RETENTION_26"
                --gpu-memory-utilization "$U_INSTANCE" --stream-interval "$STREAM_INTERVAL" --prefix-caching-hash-algo xxhash)
  [ "$spec_k" != 0 ] && ARGS_EN_PLUS+=(--speculative-config "$(spec26 "$spec_k")")
  ARGS_EN_PLUS+=(${en_plus[@]+"${en_plus[@]}"})   # le dernier --max-num-batched-tokens l'emporte (bras budget)
  PIDS_26=""
  for k in $(seq "$N_INSTANCES"); do
    PORT_VLLM=$((port_avant + k)); s="$D/service$( [ "$k" = 1 ] || echo "-$k")"
    lanceur="$numa_l"
    if [ "$b" = nsys ] || [ "$b" = nsys-mps ]; then   # les deux moteurs tracés (relecture de Sol : l'un peut remplir les trous de l'autre)
      lanceur="nsys launch --session-new=cloture$k --trace=cuda,nvtx --cuda-graph-trace=node --trace-fork-before-exec=true"
    fi
    if ! CHARGE_CROCHETS="$s" CHARGE_CROCHETS_ACTIF="$CROCHETS_ACTIF" PYTHONPATH="$W/crochets${PYTHONPATH:+:$PYTHONPATH}" \
         LANCEUR_SERVICE="$lanceur" servir "$s" gemma26-figes 1; then
      PORT_VLLM="$port_avant"; ARGS_HOTE=("${hote_avant[@]}"); PIDS_26="$PIDS_26 ${SERVICE:-}"
      journal "ÉCHEC : bras $b : l'instance $k ne démarre pas ($(grep -hE "Error|error" "$s/vllm.log" 2>/dev/null | tail -1 | cut -c1-240))"; arreter_deux; return 1
    fi
    PIDS_26="$PIDS_26 $SERVICE"; amonts="$amonts${amonts:+,}http://127.0.0.1:$PORT_VLLM"
    journal "bras $b, instance $k (port $PORT_VLLM) : $(grep -hoE "Model loading took [0-9.]+ GiB|Available KV cache memory: [0-9.]+ GiB|GPU KV cache size: [0-9,]+ tokens|Using [A-Z_]+ Fp8 MoE backend" "$s/vllm.log" 2>/dev/null | sort -u | tr '\n' ';')"
  done
  PORT_VLLM="$port_avant"; ARGS_HOTE=("${hote_avant[@]}")
  (cd "$DEPOT" && PYTHONPATH="$DEPOT" detache nohup "$VTAU/bin/python" -m charge.routeur --port "$PORT_VLLM" --amont "$amonts" --mesures \
     --traces "$D/routeur-traces.jsonl" --traces-actif "$CROCHETS_ACTIF" \
     > "$D/routeur.log" 2>&1 < /dev/null & echo $! > "$W/routeur.pid")
  ROUTEUR_PID=$(cat "$W/routeur.pid")
  for _ in $(seq 60); do curl -sf "http://127.0.0.1:$PORT_VLLM/health" > /dev/null && break; sleep 1; done
  curl -sf "http://127.0.0.1:$PORT_VLLM/health" > /dev/null || { journal "ÉCHEC : le routeur ne répond pas"; arreter_deux; return 1; }
  ID=$(curl -s "http://127.0.0.1:$PORT_VLLM/v1/models" | "$VTAU/bin/python" -c "import json,sys; print(json.load(sys.stdin)['data'][0]['id'])")
  set -- $PIDS_26; SERVICE="$1"
  PIDS_JSON="{\"modele\": $1${2:+, \"modele_2\": $2}, \"routeur\": $ROUTEUR_PID}"
  BRAS_SERVI="$b"
  printf '{"racines": %s, "instances": [%s], "routeur": "http://127.0.0.1:%s", "etiquette": "%s"}\n' "$PIDS_JSON" \
    "$(echo "$amonts" | sed 's/[^,]*/"&"/g')" "$PORT_VLLM" "$b" > "$C_DIR/cibles.json"
  journal "bras $b servi : $N_INSTANCES instances, $(echo "${ARGS_EN_PLUS[@]}" | grep -oE "num_speculative_tokens\":[0-9]+|--api-server-count [0-9]+|--moe-backend [a-z_]+|--max-num-batched-tokens [0-9]+|--cudagraph-capture-sizes" | tr '\n' ' ')${numa_l:+; $numa_l}"
  prefixe "$D" || { [ "$PREFIXE_BLOQUANT" = 1 ] && { journal "GABARIT INACTIF (voir $D/prefixe.json)"; arreter_deux; return 1; }; }
  # la carte vue avec les instances : le type de chaque processus (C, ou M+C sous MPS)
  "$SMI_Q" -q > "$D/smi-q.txt" 2>&1
  local demon=""; [ "$b" = mps ] || [ "$b" = nsys-mps ] && demon=--demon
  py -m charge.cloture etat_carte "$D/smi-q.txt" $demon > "$D/carte.json" 2>/dev/null
  journal "bras $b : carte : $(py -c "import json, sys; c = json.load(open(sys.argv[1])); print(f\"mode {c['mode_de_calcul']}, processus {c['types_de_processus']}\" + (' ; MPS DE L HÔTE' if c['mps_hote'] else ''))" "$D/carte.json" 2>/dev/null)"
  # les processus de chaque instance (frontaux, cœurs moteurs), relevés par l'arbre ; py-spy autorisé (ptrace) ?
  py - "$PIDS_JSON" > "$D/processus.json" <<'EOF'
import json, sys
from charge.sondes import ArbreProcessus
a = ArbreProcessus(json.loads(sys.argv[1]), fils=False)
a.refaire()
print(json.dumps([{k: v for k, v in e.items() if k != "famille"} | {"pid": q.pid} for e, q in a.suivis]))
EOF
  journal "bras $b : processus : $(py -c "import json, sys; print(', '.join(f\"{p['nom']}={p['pid']}\" for p in json.load(open(sys.argv[1]))))" "$D/processus.json" 2>/dev/null)"
  if [ "$b" = api2 ]; then
    local n_api; n_api=$(py -c "import json, sys; print(sum(1 for p in json.load(open(sys.argv[1])) if p['role'] == 'api'))" "$D/processus.json")
    if [ "${n_api:-0}" -lt 4 ] && ! grep -qE "api_server_count': 2|api_server_count=2" "$D/service/vllm.log"; then
      journal "bras api2 : vLLM n'a pas pris --api-server-count 2 ($n_api frontaux trouvés, rien dans le journal) : bras arrêté proprement"
      arreter_deux; return 1
    fi
    journal "bras api2 : pris par vLLM ($n_api frontaux pour $N_INSTANCES instances ; $(grep -ohE "api_server_count': [0-9]+" "$D/service/vllm.log" | head -1))"
  fi
  if [ -n "$PYSPY" ] && ! fait pyspy-ptrace; then
    local m; m=$(py -c "import json, sys; print(next((p['pid'] for p in json.load(open(sys.argv[1])) if p['role'] == 'moteur'), ''))" "$D/processus.json")
    if [ -n "$m" ] && "$PYSPY" dump --pid "$m" > "$SEANCE/pyspy-essai.txt" 2>&1; then journal "py-spy : ptrace permis (dump du cœur moteur $m)"; marquer pyspy-ptrace
    else journal "py-spy : refusé sur le cœur moteur ${m:-introuvable} ($(tail -1 "$SEANCE/pyspy-essai.txt" 2>/dev/null | cut -c1-160)) : pas d'échantillons Python"; PYSPY=""; fi
  fi
  if ! fait numa-releve; then
    py -m charge.cloture numa --bus "${BUS_PCI:-}" $(py -c "import json, sys; print(' '.join(str(p['pid']) for p in json.load(open(sys.argv[1])) if p['role'] == 'moteur'))" "$D/processus.json") \
      > "$SEANCE/numa.json" 2>/dev/null && journal "NUMA : $(cut -c1-300 < "$SEANCE/numa.json")"; marquer numa-releve
  fi
}
assurer_bras() {
  [ "$BRAS_SERVI" = "$1" ] && return 0
  [ -f "$CARTE_BLOQUEE" ] && { journal "bras $1 : refusé, la carte n'a pas été libérée"; return 1; }
  [ -n "$BRAS_SERVI" ] && { journal "arrêt du bras « $BRAS_SERVI » pour servir « $1 »"; arreter_deux || return 1; }
  servir_bras "$1"
}

# ------------------------------------------------------------------------------------------- un palier rejoué
# rejouer <dossier> <débit> [court|nsys|a] : un palier rejoué sans robots, instrumenté ; écrit l'état (dernière ligne)
rejouer() {
  local d="$1" deb="$2" mode="${3:-capacite}" ch_min="$CHAUFFE_MIN_S" ch_max="$CHAUFFE_MAX_S" fen="$FENETRE_S" vid="$VIDAGE_MAX_S" stab="$STABILITE_S" k
  case "$mode" in court) vid="$VIDAGE_COURT_S" ;; nsys) ch_min="$NSYS_CHAUFFE_S"; ch_max="$NSYS_CHAUFFE_S"; fen="$NSYS_FENETRE_S"; vid=30; stab=30 ;;
                  a) fen="$FENETRE_A_S" ;; esac
  rm -rf "$d"; mkdir -p "$d"; actif
  curl -s "http://127.0.0.1:$PORT_VLLM/metrics" > "$d/metrics-avant.prom"
  for k in $(seq "$N_INSTANCES"); do curl -s "http://127.0.0.1:$((PORT_VLLM + k))/metrics" > "$d/metrics-i$k-avant.prom"; done
  # py-spy au cœur de la fenêtre (60 s : cœurs moteurs, frontaux, routeur), par la collecte
  if [ -n "$PYSPY" ] && [ -n "$COLLECTE_PID" ] && [ "$mode" != nsys ] && lourd_permis "$PYSPY_OCTETS_ESTIMES" "py-spy du palier" && [ "$ALLEGER" = 0 ]; then
    ( sleep $(( ch_max + fen / 2 - PYSPY_FENETRE_S / 2 )); printf '{"duree_s": %s, "etiquette": "%s", "cibles": ["moteur", "api", "routeur"], "natif": ["moteur"]}\n' \
        "$PYSPY_FENETRE_S" "$(basename "$(dirname "$d")")-$(basename "$d")" > "$C_DIR/demande-pyspy.json" ) &
    echo $! > "$d/pyspy-demande.pid"
  fi
  py -m charge.moteur_multi --travailleurs "$TRAVAILLEURS" ${GEN_UVLOOP[@]+"${GEN_UVLOOP[@]}"} --rejeu "$ENREG" --rejeu-journal "$ENREG_JOURNAL" --gel-gc --url "http://127.0.0.1:$PORT_VLLM" --modele "$ID" \
    --graine "${GRAINE_PALIER:-$GRAINE_REJEU}" --paliers "$deb" --carte "$CARTE" --chauffe-min-s "$ch_min" --chauffe-max-s "$ch_max" \
    --stabilite-s "$stab" --fenetre-s "$fen" --vidage-max-s "$vid" --facteur-reflexion "$FACTEUR_REFLEXION" \
    --arret-p95-s "$ARRET_P95_S" --traces non --pids "$PIDS_JSON" --sortie "$d" > "$d/moteur.log" 2>&1 \
    || journal "palier à $deb/min ($d) : charge.moteur en erreur (voir moteur.log)"
  [ -f "$d/pyspy-demande.pid" ] && { kill "$(cat "$d/pyspy-demande.pid")" 2>/dev/null; rm -f "$d/pyspy-demande.pid"; }
  curl -s "http://127.0.0.1:$PORT_VLLM/metrics" > "$d/metrics-apres.prom"
  for k in $(seq "$N_INSTANCES"); do curl -s "http://127.0.0.1:$((PORT_VLLM + k))/metrics" > "$d/metrics-i$k-apres.prom"; done
  local ma="$d/metrics-avant.prom" mb="$d/metrics-apres.prom"
  [ -s "$d/metrics-fenetre-0-debut.prom" ] && [ -s "$d/metrics-fenetre-0-fin.prom" ] && { ma="$d/metrics-fenetre-0-debut.prom"; mb="$d/metrics-fenetre-0-fin.prom"; }
  py -m charge.marches_outils cache_hote "$ma" "$mb" "$fen" "$HOTE_GIO" > "$d/cache.json" 2>/dev/null
  py -m charge.marches_outils spec "$ma" "$mb" > "$d/spec.json" 2>/dev/null
  [ -f "$d/journal.jsonl" ] && py -m charge.analyse "$d/journal.jsonl" > "$d/analyse.txt" 2>&1
  [ -f "$d/journal.jsonl" ] && py -m charge.export_palier "$d" --collecte "$C_DIR" --bras "${BRAS_SERVI:-}" > "$d/export.log" 2>&1
  # le résumé compact du palier, écrit tout de suite, et le palier mis en file de copie
  local etat_p; etat_p=$(py -m charge.marches_outils palier_etat "$d" 2>/dev/null || echo rejete)
  py - "$d" "$deb" "$etat_p" "${BRAS_SERVI:-}" > "$d/resume-palier.json" 2>/dev/null <<'EOF'
import json, sys
from charge.cloture import palier, instrument
d, deb, etat, bras = sys.argv[1:5]
r = {"palier": d.rstrip("/").split("/")[-1], "debit": int(deb), "etat": etat, "bras": bras}
try:
    r["mesures"] = palier(d)
    i = instrument(d + "/journal.jsonl")
    r["instrument"] = {"ok": i["ok"], "raisons": i["raisons"], "retard_p99_s": i["retard_injection_s"]["p99"]}
except Exception as e:  # noqa: BLE001
    r["erreur"] = repr(e)[:200]
print(json.dumps(r, ensure_ascii=False))
EOF
  a_copier "$d/resume-palier.json" "$d/export.jsonl.gz" "$d/journal.jsonl" "$d/analyse.txt"
  echo "$etat_p"
}
# jouer <dossier de la grille> <sous-dossier> <débit> [mode] : le palier (rejoué une fois s'il tombe pour l'instrument)
jouer() {
  local G="$1" sous="$2" deb="$3" mode="${4:-capacite}" etat
  DERNIER="$sous"
  etat=$(rejouer "$G/$sous" "$deb" "$mode" | tail -1)
  echo "$deb $sous $etat" >> "$G/grille.txt"
  journal "$(basename "$G") : $sous à $deb/min : $etat ($(py -m charge.marches_outils palier_ligne "$G/$sous" 2>/dev/null) ; instrument : $(py -m charge.cloture instrument "$G/$sous" 2>/dev/null | py -c "import json, sys; i = json.load(sys.stdin); print(('sain' if i['ok'] else 'À RÉPARER') + f\" (retard p99 {i['retard_injection_s']['p99']} s, offert {i['ecart_offert']})\")" 2>/dev/null))"
  if [ "$etat" = instrument ] && [ "$mode" = capacite -o "$mode" = a ]; then
    etat=$(rejouer "$G/$sous-r1" "$deb" "$mode" | tail -1)
    DERNIER="$sous-r1"   # le dernier essai fait foi (instrument, criblage, témoin)
    echo "$deb $sous-r1 $etat" >> "$G/grille.txt"
    journal "$(basename "$G") : $sous rejoué pour l'instrument : $etat"
  fi
  ETAT="$etat"
}

# =========================================================================================== D. diagnostic
DG="$SEANCE/diagnostic"; mkdir -p "$DG"; touch "$DG/grille.txt" "$DG/temoin-grille.txt"
instrument_sain() { [ -f "$SEANCE/instrument.json" ] && py -c "import json, sys; sys.exit(0 if json.load(open(sys.argv[1]))['ok'] else 1)" "$SEANCE/instrument.json"; }
# capturer_nsys <dossier> <débit> : un palier court rejoué, les deux moteurs capturés NSYS_DUREE_S au cœur de sa fenêtre
capturer_nsys() {
  local N="$1" deb="$2" k charge
  mkdir -p "$N"
  lourd_permis $(( N_INSTANCES * NSYS_OCTETS_ESTIMES )) "capture nsys à $deb/min" || return 0
  ( rejouer "$N/charge" "$deb" nsys > /dev/null ) & charge=$!
  sleep $(( NSYS_CHAUFFE_S + 5 )); actif
  for k in $(seq "$N_INSTANCES"); do
    nsys start --session=cloture$k --sample=none --cpuctxsw=none --output="$N/capture-$k" >> "$N/start.log" 2>&1
  done
  sleep "$NSYS_DUREE_S"
  for k in $(seq "$N_INSTANCES"); do nsys stop --session=cloture$k >> "$N/stop.log" 2>&1; done
  wait "$charge"
  journal "nsys : $(ls "$N"/capture-*.nsys-rep 2>/dev/null | wc -l | tr -d ' ') captures prises à $deb/min ($(basename "$N"))"
  a_copier "$N"/capture-*.nsys-rep
}
# analyser_nsys_fond <dossier>… : en tâche de fond, chaque capture exportée en SQLite (vraies bornes de capture, début
# de session en heure UTC : charge.cloture.nsys_sqlite), les deux moteurs recoupés ; les noyaux les plus coûteux
analyser_nsys_fond() {
  ( for N in "$@"; do
      bases=()
      for k in $(seq "$N_INSTANCES"); do
        f="$N/capture-$k.nsys-rep"; [ -f "$f" ] || continue
        timeout 600 nice -n 19 nsys export --type sqlite --force-overwrite true --output "$N/capture-$k.sqlite" "$f" > "$N/export-$k.log" 2>&1 \
          && bases+=("$N/capture-$k.sqlite")
        timeout 300 nice -n 19 nsys stats --report cuda_gpu_kern_sum --format csv --output "$N/noyaux-$k" "$f" > /dev/null 2>&1 || true
      done
      a_copier "$N"/noyaux-*.csv
      if [ ${#bases[@]} -gt 0 ]; then
        PYTHONPATH="$DEPOT" nice -n 19 "$VTAU/bin/python" -m charge.cloture nsys_sqlite "${bases[@]}" --attendues "$N_INSTANCES" \
          --sortie "$N/trous.json" > /dev/null 2>&1 && rm -f "${bases[@]}"
      else
        echo '{"exploitable": false, "raisons": ["aucun export SQLite"], "traces": 0}' > "$N/trous.json"
      fi
      a_copier "$N/trous.json"
    done ) > /dev/null 2>&1 &
  echo $! > "$SEANCE/nsys-stats.pid"
}
if etape D && ! fait etape-d; then
  # arrêt immédiat : une installation trop longue (depuis la location)
  inst=$(( ($(date +%s) - $(lire_echeance debut_facturation)) / 60 ))
  if ! fait d-service && [ "$inst" -gt "$INSTALLATION_MAX_MIN" ]; then
    journal "ARRÊT IMMÉDIAT : installation trop longue ($inst min depuis la location, $INSTALLATION_MAX_MIN au plus)"
    etat_unite etape-d incompatible; touch "$SEANCE/arret-immediat"
  fi
fi
if etape D && ! fait etape-d && [ ! -f "$SEANCE/arret-immediat" ]; then
  vider_cache_compilation() { local c="$CACHE_VLLM/torch_compile_cache/torch_aot_compile"; [ -d "$c" ] && { journal "cache de compilation AOT vidé"; rm -rf "$c"; }; return 0; }
  fait d-service || vider_cache_compilation
  assurer_bras temoin || { echouer etape-d "le témoin ne démarre pas"; terminer_seance "service en échec"; exit 1; }
  marquer d-service
  # 1. au genou, sans profilage : la collecte arrêtée, pas de détail des processus dans le générateur
  if ! fait d-sans-profil && tient "$EST_PALIER_MIN" "diagnostic : $G_REF/min sans profilage" "$FIN_D_EPOCH"; then
    collecte_arreter
    export CHARGE_DETAIL_PROCESSUS=0; jouer "$DG" "sans-profil-$G_REF" "$G_REF"; export CHARGE_DETAIL_PROCESSUS=1
    echo "$G_REF $DERNIER $ETAT" >> "$DG/temoin-grille.txt"
    py -m charge.cloture instrument "$DG/$DERNIER" > "$SEANCE/instrument.json"   # le dernier essai (rejeu compris)
    journal "INSTRUMENT (palier sans profilage, $DERNIER) : $(cut -c1-400 < "$SEANCE/instrument.json")"
    marquer d-sans-profil
    # arrêt immédiat : le générateur au-delà de 50 ms au premier palier (rien d'autre ne vaudrait)
    if ! instrument_sain; then
      journal "ARRÊT IMMÉDIAT : instrument à réparer au premier palier ; ni montée, ni nsys, ni MPS"
      touch "$SEANCE/arret-immediat"; etat_unite etape-d incompatible
    fi
  fi
fi
if etape D && ! fait etape-d && [ ! -f "$SEANCE/arret-immediat" ]; then
  collecte_standard
  # 2. au genou, profilé : le coût de la collecte (la règle : > 2 % ⇒ alléger, puis le témoin refait ainsi)
  if fait d-sans-profil && ! fait d-haut && tient "$EST_COURT_MIN" "diagnostic : $G_REF/min profilé" "$FIN_D_EPOCH"; then
    jouer "$DG" "haut-$G_REF" "$G_REF" court
    c=$(py - "$DG/$(py -m charge.cloture dernier "$DG/temoin-grille.txt" "$G_REF")" "$DG/$DERNIER" <<'EOF'
import json, sys
from charge.cloture import palier, cout_instrumentation
print(json.dumps(cout_instrumentation(palier(sys.argv[1]), palier(sys.argv[2])), ensure_ascii=False))
EOF
)
    journal "coût de l'instrumentation (profilé contre sans profilage, $G_REF/min ; la collecte, la durée de chaque pas et le détail des requêtes compris ; comparaison successive : l'évolution du cache s'y mêle) : $c"
    journal "crochets : $(cat "$SEANCE"/services-temoin/service*/iterations-*.jsonl 2>/dev/null | wc -l | tr -d ' ') pas et $(cat "$SEANCE"/services-temoin/service*/traces-*.jsonl 2>/dev/null | wc -l | tr -d ' ') requêtes détaillés, $(cat "$SEANCE"/services-temoin/routeur-traces.jsonl 2>/dev/null | wc -l | tr -d ' ') au routeur ; erreurs : $(cat "$SEANCE"/services-temoin/service*/crochets-*.err 2>/dev/null | head -2 | tr '\n' ' ')"
    if printf '%s' "$c" | grep -q '"alleger": true'; then
      ALLEGER=1; touch "$SEANCE/alleger"; collecte_arreter; collecte_demarrer 1000 0
      journal "ALLÉGER : la collecte dégradait la mesure : nvidia-smi à 1 s, plus de py-spy pendant les paliers ; le témoin est refait ainsi"
    fi
    marquer d-haut
  fi
  # 2 bis. après un allègement : le témoin refait avec l'instrumentation retenue (celle de la montée et du bras MPS)
  if [ "$ALLEGER" = 1 ] && fait d-haut && ! fait d-retenu; then
    if tient "$EST_PALIER_MIN" "diagnostic : témoin refait après allègement" "$FIN_D_EPOCH"; then
      jouer "$DG" "retenu-$G_REF" "$G_REF"
      journal "témoin refait avec l'instrumentation retenue ($DERNIER) : $ETAT"
      etat_unite d-retenu complet
    else etat_unite d-retenu incomplet; fi
  fi
  # 3. la montée en rejeu : 378 → 438 → 500, puis +10 % tant que ça tient, jusqu'au premier échec (le plafond de référence)
  if ! fait d-temoin; then
    complet=1
    while :; do
      deb=$(py -m charge.cloture suivant_temoin "$DG/temoin-grille.txt"); [ -n "$deb" ] || break
      # la montée garde le temps des deux captures nsys (plus prioritaires) : elle s'arrête avant de les manger
      reserve=0; fait d-nsys || reserve=$((EST_SERVICE_MIN + 2 * EST_NSYS_MIN + 2))
      tient $((EST_PALIER_MIN + reserve)) "montée à $deb/min (et les captures nsys)" "$FIN_D_EPOCH" || { complet=0; break; }
      jouer "$DG" "seuil-$deb" "$deb"; echo "$deb $DERNIER $ETAT" >> "$DG/temoin-grille.txt"
    done
    etat_unite d-temoin "$( [ "$complet" = 1 ] && echo complet || echo incomplet)"
  fi
  py -m charge.cloture temoin "$SEANCE" --sortie "$SEANCE/temoin.json" > /dev/null 2>&1 && journal "montée (sans MPS) : $(cut -c1-300 < "$SEANCE/temoin.json")"
  # répétition à sec seulement : un genou forcé (le Mac partagé ne tient pas toujours un palier du faux serveur)
  if [ "$A_SEC" = 1 ] && [ -n "${GENOU_FORCE:-}" ]; then
    py -c "import json, math, sys; g = int(sys.argv[1]); t = json.load(open(sys.argv[2])) if __import__('os').path.exists(sys.argv[2]) else {}; t.update(genou=g, seuil=math.ceil(g * 1.15), force=True); t.setdefault('premier_token_p99_au_genou', 1.0); json.dump(t, open(sys.argv[2], 'w'))" "$GENOU_FORCE" "$SEANCE/temoin.json"
    journal "témoin : genou FORCÉ à $GENOU_FORCE (répétition à sec)"
  fi
  # 4. nsys : les deux instances sous nsys (trace CUDA seule), au genou de référence et au dernier débit tenu de la montée
  export PATH="$PATH:$W/venv/bin"
  if ! fait d-nsys; then
    # la seconde capture : au dernier débit tenu de la montée, sinon au bas de la grille officielle
    haut=$(py -c "import json; t = json.load(open('$SEANCE/temoin.json')); g = t.get('genou') or 0; print(g if g and g > $G_REF else $BAS)" 2>/dev/null || echo "$BAS")
    if ! command -v nsys > /dev/null 2>&1; then journal "nsys absent de l'image : les trous du GPU se lisent sur nvidia-smi à 100 ms et DCGM"; etat_unite d-nsys incompatible
    elif tient $((EST_SERVICE_MIN + 2 * EST_NSYS_MIN + 2)) "diagnostic : captures nsys" "$FIN_D_EPOCH"; then
      if assurer_bras nsys; then
        dossiers=()
        for deb in "$G_REF" ${haut:+"$haut"}; do capturer_nsys "$DG/nsys-$deb" "$deb"; dossiers+=("$DG/nsys-$deb"); done
        curl -s "http://127.0.0.1:$PORT_VLLM/routeur" > "$DG/routeur-nsys.json"
        arreter_deux || journal "nsys : arrêt en échec après les captures : ni MPS ni instance seule"
        analyser_nsys_fond "${dossiers[@]}"
        etat_unite d-nsys complet
      else
        journal "nsys : le service sous nsys ne démarre pas (voir services-nsys/service/vllm.log)"
        etat_unite d-nsys incompatible
      fi
    else etat_unite d-nsys incomplet
    fi
  fi
  manque=""; for u in d-sans-profil d-haut d-temoin d-nsys; do fait "$u" || manque="$manque $u"; done
  [ "$ALLEGER" = 1 ] && ! fait d-retenu && manque="$manque d-retenu"
  if [ -z "$manque" ]; then etat_unite etape-d complet; else etat_unite etape-d incomplet; journal "diagnostic incomplet (temps) :$manque"; fi
fi
attendre_stats_nsys() {
  [ -f "$SEANCE/nsys-stats.pid" ] || return 0
  local p; p=$(cat "$SEANCE/nsys-stats.pid")
  for _ in $(seq 600); do kill -0 "$p" 2>/dev/null || break; actif; sleep 1; done
  kill -0 "$p" 2>/dev/null && { journal "statistiques nsys trop longues : arrêtées"; tuer_arbre "$p"; }
  rm -f "$SEANCE/nsys-stats.pid"
}
if ! fait diagnostic-ecrit; then
  attendre_stats_nsys
  # arrêt immédiat : des profils inexploitables (ni capture nsys analysée, ni échantillon py-spy)
  # (relecture de Sol, P0-5) : une capture ne compte que si elle est EXPLOITABLE (deux traces, des noyaux dans chacune,
  # des bornes valides, une horloge commune, une intersection positive : charge.cloture.nsys_sqlite)
  nsys_ok=$(py -c "import glob, json, sys; print(sum(1 for f in glob.glob(sys.argv[1] + '/nsys-*/trous.json') if json.load(open(f)).get('exploitable')))" "$DG" 2>/dev/null || echo 0)
  for f in "$DG"/nsys-*/trous.json; do
    [ -f "$f" ] && ! grep -q '"exploitable": true' "$f" && journal "PROFIL INEXPLOITABLE : $(dirname "$f" | xargs basename) : $(py -c "import json, sys; print('; '.join(json.load(open(sys.argv[1])).get('raisons') or []))" "$f")"
  done
  if fait d-nsys && [ ! -f "$SEANCE/arret-immediat" ] && [ "${nsys_ok:-0}" = 0 ] \
     && ! grep -q '"resume"' "$C_DIR/pyspy.jsonl" 2>/dev/null; then
    journal "ARRÊT IMMÉDIAT : profils inexploitables (ni nsys ni py-spy) : pas de bras MPS"; touch "$SEANCE/profils-inexploitables"
  fi
  if py -m charge.cloture diagnostic "$SEANCE" --collecte "$C_DIR" --sortie "$SEANCE/diagnostic.json" > /dev/null 2>"$SEANCE/diagnostic.err"; then
    journal "DIAGNOSTIC : $(tr '\n' ' ' < "$SEANCE/diagnostic.txt" | cut -c1-1500)"; marquer diagnostic-ecrit
  else journal "diagnostic en erreur : $(tail -2 "$SEANCE/diagnostic.err" | tr '\n' ' ')"; fi
fi

# =========================================================================================== M. le bras MPS
# Suspect numéro un de la ligne droite (17/11) : sans MPS, les deux instances se partagent la carte par tranches de temps.
# Les deux instances arrêtées (mémoire de la carte libérée : arreter_deux l'attend), le démon MPS démarré, les deux
# instances relancées à l'identique (elles héritent de CUDA_MPS_PIPE_DIRECTORY), leur passage par le serveur MPS vérifié
# (nvidia-smi : clients « M+C »), puis le même 328/min et la même montée, et une capture nsys si le temps le permet. Sans
# les droits dans le conteneur : « MPS indisponible », le bras finit sans échec.
MD="$SEANCE/mps"; mkdir -p "$MD"; touch "$MD/grille.txt" "$MD/temoin-grille.txt"
# (relecture de Sol, P0-3) : mps_demarrer est appelé dans le shell principal, JAMAIS dans $(…) : ses exports
# (CUDA_MPS_PIPE_DIRECTORY, CUDA_MPS_LOG_DIRECTORY) servent aux instances relancées ; la raison d'un refus va dans
# $MD/raison.txt ; le démon est arrêté sur toute sortie (trap), et son arrêt est vérifié (processus « nvidia-cuda-mps »)
MPS_LANCE=0
mps_oublier() { unset CUDA_MPS_PIPE_DIRECTORY CUDA_MPS_LOG_DIRECTORY; }
mps_actif() { pgrep -x nvidia-cuda-mps > /dev/null 2>&1 || [ -f "${CUDA_MPS_PIPE_DIRECTORY:-/nonexistent}/faux-demon" ]; }
mps_demarrer() {
  rm -f "$MD/raison.txt"
  export CUDA_MPS_PIPE_DIRECTORY="$MPS_DIR/mps-pipe" CUDA_MPS_LOG_DIRECTORY="$MPS_DIR/mps-log"
  mkdir -p "$CUDA_MPS_PIPE_DIRECTORY" "$CUDA_MPS_LOG_DIRECTORY"
  if ! command -v nvidia-cuda-mps-control > /dev/null 2>&1; then
    echo "nvidia-cuda-mps-control absent de l'image" > "$MD/raison.txt"; mps_oublier; return 1
  fi
  if ! nvidia-cuda-mps-control -d > "$MD/demarrage.log" 2>&1; then
    echo "nvidia-cuda-mps-control -d refusé : $(tail -1 "$MD/demarrage.log" | cut -c1-200)" > "$MD/raison.txt"; mps_oublier; return 1
  fi
  MPS_LANCE=1
  sleep 2
}
mps_arreter() {   # code 1 si le démon tourne encore 30 s après « quit »
  [ "$MPS_LANCE" = 1 ] || { mps_oublier; return 0; }
  echo quit | nvidia-cuda-mps-control > "$MD/arret.log" 2>&1
  local _i; for _i in $(seq 30); do mps_actif || break; sleep 1; done
  mps_actif && return 1
  MPS_LANCE=0; mps_oublier
}
fin_cloture() {
  if [ "$MPS_LANCE" = 1 ]; then mps_arreter && journal "MPS : démon arrêté à la sortie" || journal "MPS : le démon tourne encore à la sortie"; fi
  [ "$(cat "$W/seance.pid" 2>/dev/null)" = "$$" ] && rm -f "$W/seance.pid"; liberer_verrou_a_sec
}
trap fin_cloture EXIT
trap 'exit 143' TERM INT
mps_clients() { "$SMI_MPS" 2>/dev/null | grep -cE "M\+C"; }
if etape M && ! fait etape-m; then
  if [ -f "$SEANCE/arret-immediat" ] || ! instrument_sain; then journal "MPS : non joué (arrêt immédiat ou instrument à réparer)"; etat_unite etape-m incompatible
  elif [ -f "$SEANCE/profils-inexploitables" ]; then journal "MPS : non joué (profils inexploitables)"; etat_unite etape-m incompatible
  elif [ -f "$CARTE_BLOQUEE" ]; then journal "MPS : non joué (la carte n'a pas été libérée)"; etat_unite etape-m incompatible
  elif ! fait m-service && ! tient $((2 * EST_SERVICE_MIN + EST_PALIER_MIN)) "MPS : service et $G_REF/min"; then etat_unite etape-m incomplet
  else
    attendre_stats_nsys
    export PATH="$PATH:$W/venv/bin"
    if [ -n "$BRAS_SERVI" ] && { journal "MPS : arrêt des deux instances (mémoire de la carte libérée avant le démon)"; ! arreter_deux; }; then
      journal "MPS : abandonné (la carte n'est pas libérée : pas de démon sur une carte occupée)"
      echo '{"etat": "abandonne", "raison": "carte non libérée"}' > "$MD/etat.json"; etat_unite etape-m incompatible
    elif ! mps_demarrer; then
      raison=$(cat "$MD/raison.txt" 2>/dev/null)
      journal "MPS indisponible : $raison ; le bras s'arrête sans échec"
      py -c "import json, sys; json.dump({'etat': 'indisponible', 'raison': sys.argv[1]}, open(sys.argv[2], 'w'), ensure_ascii=False)" "$raison" "$MD/etat.json"
      etat_unite etape-m incompatible
    else
      journal "MPS : démon lancé ($CUDA_MPS_PIPE_DIRECTORY)"
      if assurer_bras mps && [ "$(mps_clients)" -ge "$N_INSTANCES" ]; then
        journal "MPS : les instances passent par le serveur MPS ($(mps_clients) clients M+C dans nvidia-smi)"
        marquer m-service
        complet=1
        while :; do
          deb=$(py -m charge.cloture suivant_temoin "$MD/temoin-grille.txt"); [ -n "$deb" ] || break
          tient "$EST_PALIER_MIN" "MPS : $deb/min" || { complet=0; break; }
          jouer "$MD" "mps-$deb" "$deb"; echo "$deb $DERNIER $ETAT" >> "$MD/temoin-grille.txt"
        done
        if [ "$complet" = 1 ] && command -v nsys > /dev/null 2>&1 && tient $((EST_SERVICE_MIN + EST_NSYS_MIN + 2)) "MPS : capture nsys"; then
          if assurer_bras nsys-mps; then
            capturer_nsys "$MD/nsys-mps-$G_REF" "$G_REF"
            arreter_deux || journal "MPS : arrêt en échec après la capture nsys"
            analyser_nsys_fond "$MD/nsys-mps-$G_REF"
          fi
        fi
        echo '{"etat": "joue"}' > "$MD/etat.json"
        etat_unite etape-m "$( [ "$complet" = 1 ] && echo complet || echo incomplet)"
      else
        journal "MPS : démon lancé, mais les instances ne passent pas par lui ($(mps_clients) clients M+C) ou ne démarrent pas : bras arrêté"
        echo '{"etat": "non utilise"}' > "$MD/etat.json"; etat_unite etape-m incompatible
      fi
      [ -n "$BRAS_SERVI" ] && { arreter_deux || journal "MPS : arrêt des instances en échec à la fin du bras"; }
      if mps_arreter; then journal "MPS : démon arrêté (vérifié)"
      else journal "MPS : le démon tourne encore après « quit » : plus aucun service sur cette carte"; touch "$CARTE_BLOQUEE"; fi
    fi
  fi
fi

# =========================================================================================== U. une instance seule
# (analyse v9 § 8 point 3, en dernier et seulement si l'échéance le permet) : une instance, la même place mémoire
# (--gpu-memory-utilization U_INSTANCE, l'hôte d'une des deux), à la moitié du débit de référence : la durée de ses pas
# contre celle des deux instances au débit plein dit ce que coûte le partage de la carte. Jamais sur une carte non
# libérée, ni avec le démon MPS encore là.
UD="$SEANCE/seule"; mkdir -p "$UD"; touch "$UD/grille.txt"
if etape U && ! fait etape-u; then
  DEB_U=$(( (G_REF + 1) / 2 ))
  if [ -f "$SEANCE/arret-immediat" ] || ! instrument_sain; then
    journal "instance seule : non jouée (arrêt immédiat ou instrument à réparer)"; echo '{"etat": "non joue"}' > "$UD/etat.json"; etat_unite etape-u incompatible
  elif [ -f "$CARTE_BLOQUEE" ] || [ "$MPS_LANCE" = 1 ] || mps_actif; then
    journal "instance seule : non jouée (carte non libérée ou démon MPS encore là)"; echo '{"etat": "carte non liberee"}' > "$UD/etat.json"; etat_unite etape-u incompatible
  elif ! tient $((EST_SERVICE_MIN + EST_PALIER_MIN)) "instance seule à $DEB_U/min"; then
    echo '{"etat": "temps"}' > "$UD/etat.json"; etat_unite etape-u incomplet
  else
    attendre_stats_nsys
    if [ -n "$BRAS_SERVI" ] && { journal "instance seule : arrêt des deux instances"; ! arreter_deux; }; then
      journal "instance seule : abandonnée (la carte n'est pas libérée)"; echo '{"etat": "carte non liberee"}' > "$UD/etat.json"; etat_unite etape-u incompatible
    else
      collecte_standard
      N_DEUX="$N_INSTANCES"; N_HOTE="$N_INSTANCES"; N_INSTANCES=1
      if assurer_bras seule; then
        jouer "$UD" "seule-$DEB_U" "$DEB_U"
        echo "{\"etat\": \"joue\", \"debit\": $DEB_U, \"palier\": \"$ETAT\"}" > "$UD/etat.json"
        curl -s "http://127.0.0.1:$PORT_VLLM/routeur" > "$UD/routeur.json"
        arreter_deux || journal "instance seule : arrêt en échec"
        etat_unite etape-u complet
      else
        journal "instance seule : le service ne démarre pas (voir services-seule/service/vllm.log)"
        echo '{"etat": "echec du service"}' > "$UD/etat.json"; etat_unite etape-u incompatible
      fi
      N_INSTANCES="$N_DEUX"; unset N_HOTE
      py -m charge.cloture seule "$SEANCE" > "$SEANCE/seule.json" 2>/dev/null && journal "INSTANCE SEULE : $(cut -c1-500 < "$SEANCE/seule.json")"
    fi
  fi
fi

# =========================================================================================== C. criblage
CR="$SEANCE/criblage"; mkdir -p "$CR"
G=$(py -c "import json; print(json.load(open('$SEANCE/temoin.json')).get('genou') or '')" 2>/dev/null)
S=$(py -c "import json; print(json.load(open('$SEANCE/temoin.json')).get('seuil') or '')" 2>/dev/null)
if etape C && ! fait etape-c; then
  if ! instrument_sain; then journal "criblage : non joué (instrument à réparer)"
  elif [ -z "$G" ]; then journal "criblage : non joué (pas de genou du témoin)"
  else
    LISTE=$(py -m charge.cloture candidats "$SEANCE/diagnostic.json" 2>/dev/null)
    journal "criblage : candidats $LISTE (règle de charge.cloture.choisir_candidats$( [ -n "$CANDIDATS" ] && echo ", imposés par CANDIDATS")) ; au seuil $S/min puis au genou $G/min"
    attendre_stats_nsys
    collecte_standard
    for b in $(echo "$LISTE" | tr ',' ' '); do
      B="$CR/$(printf '%s' "$b" | tr ':' '-')"; mkdir -p "$B"; touch "$B/grille.txt"
      fait "c-$b" && continue
      tient $((EST_SERVICE_MIN + EST_PALIER_MIN)) "criblage : $b" "$FIN_C_EPOCH" || { etat_unite "c-$b" incomplet; break; }
      if ! assurer_bras "$b"; then echouer "c-$b" "le bras $b ne démarre pas"; echo "$b arret" > "$B/arret.txt"; etat_unite "c-$b" incompatible; continue; fi
      complet=1
      while :; do
        deb=$(py -m charge.cloture suivant_criblage "$B/grille.txt" --genou "$G" --seuil "$S"); [ -n "$deb" ] || break
        tient "$EST_PALIER_MIN" "criblage : $b à $deb/min" "$FIN_C_EPOCH" || { complet=0; break; }
        jouer "$B" "p$deb" "$deb"
      done
      etat_unite "c-$b" "$( [ "$complet" = 1 ] && echo complet || echo incomplet)"
    done
  fi
  r=$(py -m charge.cloture criblage "$SEANCE" --sortie "$SEANCE/criblage.json" 2>&1) && journal "CRIBLAGE : $(printf '%s' "$r" | tail -1 | cut -c1-600)"
  manque=""; for b in $(echo "${LISTE:-}" | tr ',' ' '); do fait "c-$b" || manque="$manque $b"; done
  if [ -z "$manque" ]; then etat_unite etape-c complet; else etat_unite etape-c incomplet; journal "criblage incomplet (temps) :$manque"; fi
fi

# =========================================================================================== A. comparaison du gagnant
CP="$SEANCE/comparaison"
GAGNANT=$(py -c "import json; print(json.load(open('$SEANCE/criblage.json')).get('gagnant') or '')" 2>/dev/null)
# répétition à sec seulement : un gagnant forcé, pour emprunter le chemin de la comparaison sur le faux serveur
[ "$A_SEC" = 1 ] && [ -n "${GAGNANT_FORCE:-}" ] && { GAGNANT="$GAGNANT_FORCE"; journal "comparaison : gagnant FORCÉ à « $GAGNANT » (répétition à sec)"; }
if etape A && ! fait etape-a; then
  if [ -z "$GAGNANT" ]; then journal "comparaison : aucun gagnant au criblage : non jouée"
  else
    collecte_standard
    mkdir -p "$CP"; ORDRE=$(py -m charge.cloture ordre_paires "$N_PAIRES" --graine "$GRAINE_REJEU")
    journal "comparaison : témoin (A) contre $GAGNANT (B), ordre préécrit $ORDRE, grille $(py -m charge.cloture grille "$G"), fenêtres de $FENETRE_A_S s"
    k=0
    for o in $ORDRE; do
      k=$((k + 1))
      for x in $(echo "$o" | sed 's/./& /g'); do
        P="$CP/paire-$k-$x"; mkdir -p "$P"; touch "$P/grille.txt"
        fait "a-$k-$x" && continue
        # une graine fraîche par paire, la même pour ses deux passages (les passages d'une paire sont appariés ; les
        # paires ne réutilisent ni entre elles ni avec le criblage le même calendrier)
        export GRAINE_PALIER=$(( GRAINE_REJEU + 1000 * k ))
        b=$( [ "$x" = A ] && echo temoin || echo "$GAGNANT")
        tient $((EST_SERVICE_MIN + 2 * EST_PALIER_A_MIN)) "comparaison : paire $k, $x ($b)" || { etat_unite "a-$k-$x" incomplet; break 2; }
        assurer_bras "$b" || { journal "comparaison : $b ne démarre pas"; etat_unite "a-$k-$x" incompatible; break 2; }
        while :; do
          deb=$(py -m charge.cloture suivant_grille "$G" "$P/grille.txt"); [ -n "$deb" ] || break
          tient "$EST_PALIER_A_MIN" "comparaison : paire $k, $x à $deb/min" || { etat_unite "a-$k-$x" incomplet; break 3; }
          jouer "$P" "p$deb" "$deb" a
        done
        etat_unite "a-$k-$x" complet
      done
    done
    unset GRAINE_PALIER
    py -m charge.cloture paires "$CP" > "$SEANCE/comparaison.json" 2>/dev/null && journal "COMPARAISON : $(cat "$SEANCE/comparaison.json")"
  fi
  manque=""; k=0; for o in ${ORDRE:-}; do k=$((k + 1)); for x in A B; do fait "a-$k-$x" || manque="$manque $k$x"; done; done
  if [ -z "$GAGNANT" ] || [ -z "$manque" ]; then etat_unite etape-a complet; else etat_unite etape-a incomplet; journal "comparaison incomplète (temps) :$manque"; fi
fi
[ -n "$BRAS_SERVI" ] && { curl -s "http://127.0.0.1:$PORT_VLLM/routeur" > "$SEANCE/routeur.json"; arreter_deux; }
collecte_arreter
[ -s "$W/nv-hostengine.pid" ] && { tuer_arbre "$(cat "$W/nv-hostengine.pid")"; rm -f "$W/nv-hostengine.pid"; }
attendre_stats_nsys
[ -f "$SEANCE/seule.json" ] || py -m charge.cloture seule "$SEANCE" > "$SEANCE/seule.json" 2>/dev/null
py -m charge.cloture mps "$SEANCE" > "$SEANCE/mps.json" 2>/dev/null && journal "MPS AIDE-T-IL ? $(cut -c1-500 < "$SEANCE/mps.json")"
fait diagnostic-ecrit || py -m charge.cloture diagnostic "$SEANCE" --collecte "$C_DIR" --sortie "$SEANCE/diagnostic.json" > /dev/null 2>&1

# ------------------------------------------------------------------------------------------- résumé
py - "$SEANCE" <<'EOF'
import json, os, sys
s = sys.argv[1]
j = lambda *p: json.load(open(os.path.join(s, *p))) if os.path.exists(os.path.join(s, *p)) else None  # noqa: E731
from charge.cloture import lire
d, c, a, t, i = j("diagnostic.json") or {}, j("criblage.json"), j("comparaison.json"), j("temoin.json"), j("instrument.json")
mps, seule, carte = j("mps.json"), j("seule.json"), j("carte.json")
cout = [l for l in lire(os.path.join(s, "collecte", "cout.jsonl"))] if os.path.exists(os.path.join(s, "collecte", "cout.jsonl")) else []
cc = {"cpu_collecte_pc_moyen": round(sum(l["cpu_collecte_pc"] for l in cout) / len(cout), 2) if cout else None,
      "enfants_pc_moyen": {k: round(sum(l["cpu_enfants_pc"].get(k, 0) for l in cout) / len(cout), 2) for k in sorted({k for l in cout for k in l["cpu_enfants_pc"]})} if cout else None}
sautees = open(os.path.join(s, "sautees.txt")).read().splitlines() if os.path.exists(os.path.join(s, "sautees.txt")) else []
etats = {f[:-5]: open(os.path.join(s, "etapes", f)).read().strip() for f in sorted(os.listdir(os.path.join(s, "etapes"))) if f.endswith(".etat")}
pas = ((d.get("haut") or {}).get("iterations") or {})
r = {"mps": mps, "seule": seule, "carte_avant": carte, "pas_au_palier_profile": pas, "traces_au_palier_profile": (d.get("haut") or {}).get("traces"),
     "etats": etats, "echeance": j("echeance.json"), "robots": "aucun (rejeu sans robots) : pas de coût de robot, même sans réponse",
     "instrument": i, "temoin": t, "verdict_au_genou": d.get("verdict_haut"), "verdict_sous_le_genou": d.get("verdict_bas"),
     "cout_instrumentation": d.get("cout_instrumentation"), "cout_collecte": cc, "candidats": d.get("candidats"), "criblage": c,
     "comparaison": a, "sautees": sautees}
json.dump(r, open(os.path.join(s, "resume.json"), "w"), ensure_ascii=False, indent=1, default=str)
L = ["== clôture v9 (pod/cloture-26b.sh) : repérage, rien d'officiel"]
L.append(f"  instrument : {'sain' if i and i['ok'] else 'À RÉPARER : ' + '; '.join((i or {}).get('raisons') or ['non mesuré'])}")
L.append(f"  témoin : genou {(t or {}).get('genou')}/min, seuil {(t or {}).get('seuil')}/min ({(t or {}).get('etat_au_seuil')}) ; paliers {(t or {}).get('joues')}")
for k in ("verdict_haut", "verdict_bas"):
    v = d.get(k) or {}
    L.append(f"  qui limite ({'au genou' if k.endswith('haut') else 'sous le genou'}) : {v.get('limite')} — {'; '.join(v.get('signaux') or [])}")
L.append(f"  coût de l'instrumentation : {d.get('cout_instrumentation')} ; CPU de la collecte : {cc}")
L.append(f"  montée sans MPS : genou {((mps or {}).get('sans_mps') or {}).get('genou')}/min, paliers {((mps or {}).get('sans_mps') or {}).get('joues')}")
L.append(f"  bras MPS : {(mps or {}).get('etat') or 'non joué'} ; genou {((mps or {}).get('mps') or {}).get('genou')}/min ; gain {(mps or {}).get('gain_au_genou')} ; "
         f"recouvrement des moteurs sans/avec MPS {(((mps or {}).get('sans_mps') or {}).get('nsys') or {}).get('part_recouvrement')} / {(((mps or {}).get('mps') or {}).get('nsys') or {}).get('part_recouvrement')}")
L.append(f"  carte avant tout : mode {(carte or {}).get('mode_de_calcul')}, processus {(carte or {}).get('types_de_processus')}, MPS de l'hôte {(carte or {}).get('mps_hote')}")
for k_, q_ in (pas.get("instances") or {}).items():
    L.append(f"  pas de l'instance {k_} (profilé, {d.get('haut', {}).get('palier', {}).get('debit')}/min) : période p50 {q_.get('periode_ms_p50')} ms, durée p50 {q_.get('duree_ms_p50')} ms, droite {q_.get('droite')}")
if pas.get("recoupement_des_pas"):
    L.append(f"  les pas des deux instances se recouvrent {pas['recoupement_des_pas']['part_recouvrement']} du temps (un seul : {pas['recoupement_des_pas']['part_un_seul_moteur']})")
L.append(f"  instance seule : {(seule or {}).get('etat')} ; coût du partage (période) {(seule or {}).get('cout_du_partage_periode')}, (durée) {(seule or {}).get('cout_du_partage_duree')}")
L.append("  criblage et comparaison : supprimés (clôture réduite à 6 $)")
L.append(f"  non joués faute de temps : {sautees or 'aucun'}")
L.append(f"  états : {etats}")
L.append("  décomposition du temps : une approximation (moyennes de populations différentes) ; robots : aucun (rejeu)")
open(os.path.join(s, "resume.txt"), "w").write("\n".join(L) + "\n")
EOF
journal "résumé : $(tr '\n' ' ' < "$SEANCE/resume.txt" | cut -c1-1200)"
terminer_seance "résumé dans $SEANCE/resume.txt, diagnostic dans $SEANCE/diagnostic.txt"
