#!/usr/bin/env bash
# La campagne officielle v10 sur UNE machine (brouillon : banc/protocole-v10-brouillon.md ; règles : charge/campagne_v10.py),
# une commande de l'atelier lancée par le pilote automatique (AUTO_SCRIPT=pod/atelier/campagne-v10.sh, posé par
# pod/campagne-v10-mac.sh) sur une séance pod/x30-26b.sh : l'atelier garde sa protection (échéance absolue, fin par la
# machine, copie continue, preuve liée). Reprenable : chaque étape marquée dans $SEANCE/etapes (v10-*), relancer saute ce
# qui est fait. Ce qui change par rapport à la v9 (pod/campagne26-h100.sh, laissé tel quel) :
#   - le service : celui de l'atelier (pod/atelier/servir.sh), donc MPS, ancien runner, routeur à ROUTEUR_PROCESSUS
#     processus (6), épinglage de la jonction (26B), LFM2 entraîné (candidat local), suffix si SUFFIX_K_V10 > 0 ; la
#     configuration écrite par charge.campagne_v10 config (validée par charge.x30) ;
#   - LFM2 : l'adaptateur LoRA de la location 1 (envoyé par le Mac dans $W/adaptateur-lfm2/) refondu ici dans LFM2 brut
#     (pod/sft_lfm2.py fusionner), empreinte vérifiée, fusion.json comparé à celui de la location 1 ;
#   - le serveur MCP relancé avec la variante « maxi » (la v9 le faisait ; la séance de l'atelier le démarre sans
#     variante) ;
#   - le générateur : charge.moteur_multi, N travailleurs (charge.campagne_v10 travailleurs), uvloop s'il est là, --gel-gc ;
#   - le contrôle du préfixe partagé contre PREFIXE_V10 (bloquant ; 5 568 pour le 26B) ;
#   - le plafond des robots tenu AVANT chaque appel (charge/budget_robots.py, ROBOTS_PLAFOND_V10_USD) et un palier
#     lancé seulement si le reste paie son estimation majorée (charge.campagne_v10 admissible) ;
#   - les textes : tous ceux du calme, 5 % des conversations de chaque palier (le contrôle sémantique : brouillon § 7) ;
#   - un calme CIBLÉ (la tâche à blocage temporaire, graines neuves dérivées de la graine v10) pour atteindre les
#     occasions de faute exigées (OCCASIONS_V10, réparties entre les machines : mesures/enquete-ecart-31b-22-11.md) ;
#   - la forme (banc/fiche-decision-forme-v10-22-11.md) : 2 ou 3 paliers écrits d'avance (charge.campagne_v10 paliers),
#     joués du plus bas au plus haut, tous, au lieu de la grille de 7 débits partie du centre.
# Le reste est la v9 : qualité au calme sur le test × 4 à la graine v8 révélée, capacité des robots mesurée juste avant
# les paliers, plafond de l'instrument, rejeux de l'instrument (2 au plus), paliers officiels (chauffe fixe 600 s,
# fenêtre 900 s, vidage 1 800 s au plus), machines décalées par FEU_VERT.
# Variables (posées par le Mac) : ROLE (a ou b), les valeurs du protocole (charge.campagne_v10 CLES_PROTOCOLE : V10_GAGNANT,
# P_V10, FORME_V10, ECART_BAS_V10, ECART_HAUT_V10, JEU_FINAL_V10, ADAPTATEUR_V10_SHA256, SUFFIX_K_V10, PREFIXE_V10,
# OCCASIONS_V10), PALIERS_V10 (recoupé), ROBOTS_PLAFOND_V10_USD ; GRAINE_V10 (officielle:officielle-v10). À sec : A_SEC=1,
# robots scriptés (ROBOT_V10=scripte), durées réduites.
#   bash pod/atelier/campagne-v10.sh
set -uo pipefail
source "$(cd "$(dirname "$0")" && pwd)/commun.sh"
export HF_HOME="${HF_HOME:-$W/hf}" HF_HUB_DISABLE_XET=1
C="$AT/campagne-v10"; mkdir -p "$C"
v10() { py -m charge.campagne_v10 "$@"; }
ROLE="${ROLE:-a}"
GRAINES_DIR="${GRAINES_DIR:-$W/graines}"; export GRAINES_DIR
GRAINE="${GRAINE_V10:-officielle:officielle-v10}"; GRAINE_CALME="officielle:officielle-v8"
EMPREINTE_GRAINE_V8=134072538d27d3dec036a76cdc9dc67c1065bb7294b568d52f1b9015d7900c40
N_CALME="${N_CALME_V10:-360}"; CONCURRENCE="${CONCURRENCE_V10:-16}"
ROBOT="${ROBOT_V10:-ia}"; _robots_figes='{"fournisseur": "openai,azure,amazon-bedrock"}'; ROBOT_IA_JSON="${ROBOT_IA_JSON:-$_robots_figes}"
CHAUFFE_S="${CHAUFFE_V10_S:-600}"; STABILITE_S="${STABILITE_V10_S:-120}"; FENETRE_S="${FENETRE_V10_S:-900}"
VIDAGE_MAX_S="${VIDAGE_V10_S:-1800}"; FACTEUR_REFLEXION="${FACTEUR_REFLEXION_V10:-1}"; ARRET_P95_S="${ARRET_P95_V10_S:-30}"
PART_TEXTES="${PART_TEXTES_V10:-0.05}"; REJOUER_INSTRUMENT="${REJOUER_INSTRUMENT_V10:-2}"
CAPACITE_DUREE_S="${CAPACITE_DUREE_S:-45}"; CAPACITE_PLAFOND_USD="${CAPACITE_PLAFOND_USD:-2.5}"; CAPACITE_URL="${CAPACITE_URL:-}"
FEU_MAX_MIN="${FEU_MAX_MIN:-180}"; FEU="$C/FEU_VERT"
# (relecture de Sol du 22/11) la borne d'admission d'un palier = sa durée MAXIMALE réelle : chauffe, fenêtre et vidage, la
# marge du moteur (démarrage des travailleurs, analyse interne : MARGE_MOTEUR_S, la borne de `timeout`), le délai avant
# l'arrêt forcé (ARRET_FORCE_S, `timeout -k`) et l'analyse qui suit (ANALYSE_MAX_S, bornée elle aussi) ; jamais posée à la
# main (EST_PALIER_MIN refusée) : un palier admis finit toujours avant la fermeture de l'atelier
MARGE_MOTEUR_S="${MARGE_MOTEUR_V10_S:-600}"; ARRET_FORCE_S=60; ANALYSE_MAX_S="${ANALYSE_MAX_V10_S:-300}"
# (relance v10, mesures/v10-23-11.md) la garde des robots refusés (charge/garde_robots.py) : 60 s de refus continus
# arrêtent le palier ; la marge de la clé OpenRouter lue avant le calme, avant la rampe et avant chaque palier
# (charge/cle_openrouter.py). À sec seulement : une garde plus courte, une fausse réponse de la clé (file://), des refus
# simulés au premier palier joué (REFUS_A_SEC=1, ROBOT_REFUS_FICHIER de charge/robots.py)
GARDE_REFUS_S="${GARDE_REFUS_V10_S:-60}"; CLE_URL="${ROBOTS_CLE_URL_A_SEC:-https://openrouter.ai/api/v1/key}"
[ -z "${EST_PALIER_MIN:-}" ] || { echo "EST_PALIER_MIN posée à la main : la borne d'admission se calcule (MARGE_MOTEUR_V10_S, ANALYSE_MAX_V10_S)" >&2; exit 3; }
DUREE_MAX_PALIER_S=$(( CHAUFFE_S + FENETRE_S + VIDAGE_MAX_S + MARGE_MOTEUR_S + ARRET_FORCE_S + ANALYSE_MAX_S ))
EST_PALIER_MIN=$(( (DUREE_MAX_PALIER_S + 59) / 60 ))
BASE_C=lfm2-8b-a1b; SFT_C=lfm2-8b-a1b-sft
# ko <raison> [code] : arrêt ; un arrêt PROPRE (code 0 : l'instrument ne tient pas le centre) ferme aussi l'atelier, les
# autres le laissent ouvert pour l'orchestrateur (sa fermeture par inactivité reste la borne)
ko() { echo "$1" > "$ETAPES/v10.echec"; journal "campagne v10 : ARRÊT : $1"; echo "$1" > "$C/ARRET"
       [ "${2:-3}" = 0 ] && printf '%s\n' "campagne v10 : arrêt propre" > "$AT/FERMER"; exit "${2:-3}"; }
prendre_verrou campagne-v10 || exit 3
# (oui d'Amir du 23/11 vers 15 h 35) le candidat est le 26B réparé v2 AVEC le contrôle avant envoi (charge/agent.py) : forcé
# ici pour tout ce que la campagne joue (calme, calme ciblé, paliers), jamais une variable libre ; prouvé ensuite par
# l'en-tête de chaque journal (charge.campagne_v10 controle)
[ "${AGENT_CONTROLE_ENVOI:-1}" = 1 ] || ko "AGENT_CONTROLE_ENVOI=$AGENT_CONTROLE_ENVOI : le protocole v10 joue le contrôle avant envoi"
export AGENT_CONTROLE_ENVOI=1
PORTE_BLOQUANTE="${PORTE_BLOQUANTE:-1}"; REF_V8="$W/reference-v8"
journal "campagne v10 : début (machine $ROLE ; gagnant ${V10_GAGNANT:-?} ; forme ${FORME_V10:-?} ; paliers ${PALIERS_V10:-?})"

# ------------------------------------------------------------------------------------------- 0. les valeurs, avant tout
VJ="$C/valeurs.json"
py - "$VJ" <<'EOF' || ko "valeurs v10 refusées : $(tail -1 "$C/valeurs.err" 2>/dev/null)"
import json, os, sys
from charge import campagne_v10 as v
try:
    r = v.verifier({k: os.environ.get(k, "") for k in v.CLES_PROTOCOLE})
except v.ErreurV10 as e:
    open(os.path.join(os.path.dirname(sys.argv[1]), "valeurs.err"), "w").write(str(e) + "\n"); sys.exit(1)
json.dump(r, open(sys.argv[1], "w"), ensure_ascii=False)
EOF
G=$(py -c "import json, sys; print(json.load(open(sys.argv[1]))['gagnant'])" "$VJ")
K=$(py -c "import json, sys; print(json.load(open(sys.argv[1]))['suffix_k'])" "$VJ")
attendue=$(py -c "import json, sys; print(','.join(map(str, json.load(open(sys.argv[1]))['paliers'])))" "$VJ")
[ "${PALIERS_V10:-}" = "$attendue" ] || ko "PALIERS_V10=${PALIERS_V10:-vide} ne sont pas les paliers des valeurs du protocole ($attendue)"
NB_MACHINES=$(py -c "import json, sys; print(json.load(open(sys.argv[1]))['machines'])" "$VJ")
N_CIBLE=$(py -c "import json, sys; print(json.load(open(sys.argv[1]))['conversations_ciblees_par_machine'])" "$VJ")
[ -n "${N_CIBLE_V10:-}" ] && N_CIBLE="$N_CIBLE_V10"   # (à sec seulement : un bloc ciblé réduit)
# (relecture de Sol du 22/11, P1) les réglages réduits de la répétition à sec sont REFUSÉS hors de l'à sec : une vraie
# campagne joue les valeurs du protocole, et les réglages réellement utilisés sont écrits (reglages-v10.json)
if [ "$A_SEC" != 1 ]; then
  for v_ in N_CIBLE_V10 CAPACITE_PALIERS CAPACITE_URL PORTE_FERMER_A_SEC ROBOTS_CLE_URL_A_SEC REFUS_A_SEC ROBOT_REFUS_FICHIER; do
    eval "x_=\${$v_:-}"; [ -z "$x_" ] || ko "$v_ posé hors de l'à sec : une vraie campagne joue les réglages du protocole"
  done
  for kv_ in "CHAUFFE_S 600" "STABILITE_S 120" "FENETRE_S 900" "VIDAGE_MAX_S 1800" "FACTEUR_REFLEXION 1" "ARRET_P95_S 30" \
             "PART_TEXTES 0.05" "REJOUER_INSTRUMENT 2" "N_CALME 360" "CONCURRENCE 16" "CAPACITE_DUREE_S 45" "ROBOT ia" \
             "MARGE_MOTEUR_S 600" "ANALYSE_MAX_S 300" "GARDE_REFUS_S 60"; do
    set -- $kv_; eval "x_=\${$1}"; [ "$x_" = "$2" ] || ko "$1 = $x_ hors de l'à sec (le protocole : $2)"
  done
  [ "$ROBOT_IA_JSON" = "$_robots_figes" ] || ko "ROBOT_IA_JSON changé hors de l'à sec (le protocole : $_robots_figes)"
fi
py - "$C/reglages-v10.json" <<EOF
import json, sys
json.dump({"a_sec": "$A_SEC" == "1", "robot": "$ROBOT", "chauffe_s": $CHAUFFE_S, "stabilite_s": $STABILITE_S, "fenetre_s": $FENETRE_S,
           "vidage_max_s": $VIDAGE_MAX_S, "facteur_reflexion": $FACTEUR_REFLEXION, "arret_p95_s": $ARRET_P95_S,
           "part_textes": $PART_TEXTES, "rejouer_instrument": $REJOUER_INSTRUMENT, "n_calme": $N_CALME, "concurrence": $CONCURRENCE,
           "n_cible": $N_CIBLE, "capacite_duree_s": $CAPACITE_DUREE_S, "capacite_plafond_usd": $CAPACITE_PLAFOND_USD,
           "marge_moteur_s": $MARGE_MOTEUR_S, "arret_force_s": $ARRET_FORCE_S, "analyse_max_s": $ANALYSE_MAX_S,
           "duree_max_palier_s": $DUREE_MAX_PALIER_S, "admission_palier_min": $EST_PALIER_MIN,
           "robots_plafond_usd": ${ROBOTS_PLAFOND_V10_USD:-0}, "garde_refus_s": $GARDE_REFUS_S,
           "cle_url": "$CLE_URL", "refus_a_sec": "${REFUS_A_SEC:-0}" == "1"}, open(sys.argv[1], "w"), indent=1)
EOF
[ "$NB_MACHINES" = 2 ] || [ "$ROLE" = a ] || ko "forme à une machine : seule la machine a joue"
python3 -c "import sys; sys.exit(0 if float(sys.argv[1]) > 0 else 1)" "${ROBOTS_PLAFOND_V10_USD:-0}" 2>/dev/null \
  || ko "ROBOTS_PLAFOND_V10_USD absent ou nul : la campagne joue des robots payants (page de dépense)"
py -c "import sys; from charge.campagne_v10 import ROBOTS_PLAFOND_MAX_USD as m; sys.exit(0 if float(sys.argv[1]) <= m else 1)" "$ROBOTS_PLAFOND_V10_USD" \
  || ko "ROBOTS_PLAFOND_V10_USD = $ROBOTS_PLAFOND_V10_USD au-delà de la borne de charge.campagne_v10 (faute de frappe ?)"
case "$ROLE" in a|b) ;; *) ko "ROLE=$ROLE : a ou b" ;; esac
[ "$A_SEC" = 1 ] || [ "$PORTE_BLOQUANTE" = 1 ] || ko "PORTE_BLOQUANTE=0 hors de l'à sec"
# (v10 gelée) la porte avant les paliers juge le calme ICI : les calmes de la référence v8 (identité vérifiée par le Mac,
# charge.campagne_v9 identite) et le règlement du contrôle sémantique sont envoyés par le Mac ; absents ou d'une autre
# empreinte, arrêt propre avant toute dépense de robots
for x_ in b2 a4; do
  [ -s "$REF_V8/$x_/calme/journal.jsonl" ] || ko "ARRÊT PROPRE : référence v8 $x_ absente ($REF_V8/$x_/calme/journal.jsonl) : la porte ne pourrait pas juger le calme" 0
done
h_=$(sha "$REF_V8/reglement.txt"); [ -n "${REGLEMENT_SHA256:-}" ] && [ "$h_" = "$REGLEMENT_SHA256" ] \
  || ko "ARRÊT PROPRE : règlement du contrôle sémantique absent ou d'une autre empreinte (${h_:-absent}, attendu ${REGLEMENT_SHA256:-?})" 0
journal "campagne v10 : références v8 $(for x_ in b2 a4; do printf '%s %s ; ' "$x_" "$(sha "$REF_V8/$x_/calme/journal.jsonl" | cut -c1-16)"; done)règlement $(printf '%s' "$h_" | cut -c1-16) ; contrôle avant envoi actif"

# ------------------------------------------------------------------------------------------- 1. les graines
e=$(py -c "from charge import calendrier as c; print(c.empreinte(c.lire_graine('${GRAINE#*:}')))" 2>&1) || ko "graine officielle v10 absente de $GRAINES_DIR ($e)"
journal "campagne v10 : graine des paliers « ${GRAINE#*:} », empreinte $e"
e8=$(py - "$DEPOT/banc/graine-officielle.json" "$GRAINES_DIR/officielle-v8.json" <<'EOF'
import json, shutil, sys
from charge import calendrier as c
g = json.load(open(sys.argv[1]))
assert c.empreinte(g["graine"]) == g["empreinte"], "graine v8 non conforme à son empreinte"
shutil.copyfile(sys.argv[1], sys.argv[2])
print(g["empreinte"])
EOF
)
[ "$e8" = "$EMPREINTE_GRAINE_V8" ] || ko "graine v8 du calme : ${e8:-illisible} (attendu $EMPREINTE_GRAINE_V8)"
[ "$e" != "$e8" ] || ko "la graine des paliers est la graine v8 révélée : il en faut une neuve"

# ------------------------------------------------------------------------------------------- 2. les poids du gagnant
if [ "$G" = 26b ]; then
  fait fusion || ko "26B : fusion de l'adaptateur absente (installation de l'atelier)"
  [ "${ADAPTATEUR_SHA256:-}" = "$ADAPTATEUR_V10_SHA256" ] || ko "26B : l'adaptateur fondu (${ADAPTATEUR_SHA256:-?}) n'est pas celui du protocole ($ADAPTATEUR_V10_SHA256)"
  journal "campagne v10 : 26B distillé, adaptateur $ADAPTATEUR_V10_SHA256 (fusion de l'atelier)"
elif ! fait "v10-fusion-lfm2"; then
  A_D="$W/adaptateur-lfm2"; SNAP=$(py -m charge.x30 candidat "$BASE_C" snapshot --hf-home "$HF_HOME"); FUS=$(py -m charge.x30 candidat "$SFT_C" snapshot --hf-home "$HF_HOME")
  # (contradicteur du 22/11, P0) LFM2 brut s'installe EN FOND (pod/atelier/candidats.sh) et le pilote automatique lance la
  # campagne 1 min après l'ouverture : on l'attend, borné (V10_ATTENTE_CANDIDAT_MIN, 30 min ; candidats.sh marque toujours
  # fait ou indisponible), comme pod/atelier/sft-lfm2.sh ; les locations du 21 et du 22/11 l'ont vu prêt 2 à 3 min après
  fin_c=$(( $(date +%s) + ${V10_ATTENTE_CANDIDAT_MIN:-30} * 60 ))
  while ! fait "candidat-$BASE_C" && [ ! -f "$ETAPES/candidat-$BASE_C.incompatible" ] && [ ! -f "$ETAPES/candidats.fini" ] && [ "$(date +%s)" -lt "$fin_c" ] \
        && { p_=$(cat "$ETAPES/candidats.pid" 2>/dev/null); [ -z "$p_" ] || kill -0 "$p_" 2>/dev/null; }; do
    actif; sleep "${V10_PERIODE_S:-15}"
  done
  journal "campagne v10 : LFM2 brut : $(fait "candidat-$BASE_C" && echo prêt || echo "indisponible")"
  fait "candidat-$BASE_C" || ko "LFM2 brut indisponible ($(cat "$ETAPES/candidat-$BASE_C.incompatible" 2>/dev/null || echo "non installé : CANDIDATS=$BASE_C"))"
  h=$(sha "$A_D/adaptateur.safetensors"); [ "$h" = "$ADAPTATEUR_V10_SHA256" ] || ko "adaptateur LFM2 absent ou d'une autre empreinte (${h:-absent}, attendu $ADAPTATEUR_V10_SHA256)"
  [ -f "$A_D/fusion-reference.json" ] || ko "fusion.json de la location 1 absent : la refonte ne peut pas être vérifiée"
  PY_E="$W/venv/bin/python"; SIM=(); [ "$A_SEC" = 1 ] && { PY_E="$VTAU/bin/python"; SIM=(--simuler); }
  rm -rf "$FUS"; actif
  journal "campagne v10 : fusion de l'adaptateur LFM2 ($h) dans $SNAP → $FUS"
  ( timeout -k 30 1800 env HF_HUB_OFFLINE=1 PYTHONPATH="$DEPOT" "$PY_E" "$ICI/sft_lfm2.py" fusionner --modele "$SNAP" --adaptateur "$A_D" --sortie "$FUS" ${SIM[@]+"${SIM[@]}"} ) > "$C/fusion.log" 2>&1 < /dev/null &
  p=$!; while kill -0 "$p" 2>/dev/null; do actif; sleep 10; done
  wait "$p" || { rm -rf "$FUS"; ko "fusion LFM2 en échec ($(tail -2 "$C/fusion.log" | tr '\n' ' ' | cut -c1-300))"; }
  cp "$FUS/fusion.json" "$C/fusion.json"
  v=$(py - "$C/fusion.json" "$A_D/fusion-reference.json" <<'EOF'
import json, sys
a, b = (json.load(open(x)) for x in sys.argv[1:])
cles = [k for k in ("modules", "poids_modifies", "delta_relatif", "adaptateur") if k in b]
diff = [k for k in cles if a.get(k) != b.get(k)]
print(("DIFFÉRENTE : " + ", ".join(diff)) if diff else "identique à la location 1 (" + ", ".join(cles) + ")")
sys.exit(1 if diff else 0)
EOF
) || { rm -rf "$FUS"; ko "fusion LFM2 $v"; }
  g_=$(sha "$FUS/chat_template.jinja"); attendu_=$(py -m charge.x30 candidat "$SFT_C" gabarit_sha256)
  [ "$g_" = "$attendu_" ] || ko "gabarit de la fusion d'une autre empreinte (${g_:-absent} au lieu de $attendu_)"
  marquer "candidat-$SFT_C"; marquer v10-fusion-lfm2
  journal "campagne v10 : LFM2 entraîné refondu ($v)"
fi
if [ "${K:-0}" != 0 ]; then
  bash "$ATELIER_ICI/suffix.sh" > "$C/suffix.log" 2>&1 || ko "suffix k = $K demandé, indisponible ($(cat "$ETAPES/suffix.incompatible" 2>/dev/null))"
fi

# ------------------------------------------------------------------------------------------- 3. le serveur MCP « maxi »
if [ "$(cat "$W/mcp.variante" 2>/dev/null)" != maxi ] || ! kill -0 "$(cat "$W/mcp.pid" 2>/dev/null)" 2>/dev/null; then
  [ -f "$W/mcp.pid" ] && tuer_arbre "$(cat "$W/mcp.pid")"
  for _ in $(seq 30); do curl -s -o /dev/null "http://127.0.0.1:$PORT_MCP/mcp" || break; sleep 1; done
  ( cd "$DEPOT" && exec 9>&- && PYTHONPATH="$DEPOT" BANQUE_VARIANTE=maxi detache nohup "$VTAU/bin/python" -m mcp_banque.serveur --domaine banque \
      --port "$PORT_MCP" --delai-outil 0.3 --variante maxi > "$C/mcp-maxi.log" 2>&1 < /dev/null & echo $! > "$W/mcp.pid" )
  for _ in $(seq 60); do curl -s -o /dev/null "http://127.0.0.1:$PORT_MCP/mcp" && break; sleep 1; done
  curl -s -o /dev/null "http://127.0.0.1:$PORT_MCP/mcp" || ko "le serveur MCP « maxi » ne répond pas"
  echo maxi > "$W/mcp.variante"
fi
# (22/11, charge/sonde_mcp.py) la variante VUE par le serveur, sondée sur son catalogue d'outils : celle du client, sinon
# arrêt (jamais un calme ni un palier sur un banc mêlé) ; sondée à chaque lancement, reprise comprise
sonde_=$(py -m charge.sonde_mcp "http://127.0.0.1:$PORT_MCP/mcp" --attendu maxi 2>&1); s_=$?
echo "$sonde_" > "$C/sonde-mcp.txt"
[ "$s_" = 0 ] || ko "le serveur MCP n'est pas de la variante « maxi » du client (charge.sonde_mcp, code $s_ : $(printf '%s' "$sonde_" | tail -1 | cut -c1-200))"
journal "campagne v10 : serveur MCP du banc avec la variante « maxi » (pid $(cat "$W/mcp.pid")) ; sonde : $(printf '%s' "$sonde_" | tail -1 | cut -c1-200)"
export BANQUE_VARIANTE=maxi BANQUE_MCP_URL="http://127.0.0.1:$PORT_MCP/mcp"

# ------------------------------------------------------------------------------------------- 4. le service
CF="$C/config.env"
v10 config "$G" --suffix "$K" --sortie "$CF" > "$C/config.json" 2> "$C/config.err" || ko "configuration refusée ($(tail -1 "$C/config.err"))"
journal "campagne v10 : configuration $(cat "$C/config.json")"
bash "$ATELIER_ICI/servir.sh" demarrer "$CF" || ko "le service ne démarre pas (pod/atelier/servir.sh, voir atelier.log)"
SJ="$AT/service.json"
ID=$(py -c "import json, sys; print(json.load(open(sys.argv[1]))['id'])" "$SJ")
PIDS=$(py -c "import json, sys; print(json.dumps(json.load(open(sys.argv[1]))['pids']))" "$SJ")
SD=$(py -c "import json, sys; print(json.load(open(sys.argv[1])).get('dossier', ''))" "$SJ")
py -c "import sys; from charge.marches_outils import prefixe; r = prefixe(sys.argv[1], int(sys.argv[2])); print(r); sys.exit(0 if r['tenu'] else 1)" "$SD/prefixe.json" "$PREFIXE_V10" > "$C/prefixe.txt" 2>&1 \
  || ko "préfixe partagé du service sous $PREFIXE_V10 jetons ($(tail -1 "$C/prefixe.txt" | cut -c1-200))"
journal "campagne v10 : servi sous le nom $ID ; préfixe : $(tail -1 "$C/prefixe.txt" | cut -c1-200)"
MAXT=$(py -c "from mcp_banque.banque.agent import MAX_TOKENS; print(MAX_TOKENS)")
ARGS_ROBOT=(--robot "$ROBOT"); [ "$ROBOT" = ia ] && ARGS_ROBOT+=(--robot-ia "$ROBOT_IA_JSON")

# le registre des robots : chaque appel réserve son coût maximal avant de partir, refus au-delà du plafond de la campagne
export ROBOTS_BUDGET_FICHIER="$C/budget-robots.json" ROBOTS_PLAFOND_USD="$ROBOTS_PLAFOND_V10_USD" ROBOTS_APPEL_MAX_S="${ROBOTS_APPEL_MAX_S:-150}"
[ -f "$ROBOTS_BUDGET_FICHIER" ] || py -m charge.budget_robots initialiser "$ROBOTS_BUDGET_FICHIER" 0 > /dev/null
py -m charge.budget_robots assainir "$ROBOTS_BUDGET_FICHIER" > /dev/null
reste() { py -c "import json, sys; d = json.load(open(sys.argv[1])); print(round(float(sys.argv[2]) - d['depense_usd'] - sum(x['usd'] for x in d['reserve'].values()), 4))" "$ROBOTS_BUDGET_FICHIER" "$ROBOTS_PLAFOND_V10_USD"; }

# ------------------------------------------------------------------------------------------- 5. la qualité au calme
arret_propre() { bash "$ATELIER_ICI/servir.sh" arreter > /dev/null 2>&1; ko "ARRÊT PROPRE : $1" 0; }
# (relance v10) marge_cle <moment> : 0 si la clé OpenRouter des robots paie encore le reste du plafond des robots plus la
# marge (charge.cle_openrouter : code 3 marge insuffisante, 4 illisible ; la clé jamais écrite) ; robots scriptés sans
# fausse réponse (à sec) : rien à lire
MARGE_CLE_TEXTE=""
marge_cle() {
  [ "$ROBOT" = ia ] || [ -n "${ROBOTS_CLE_URL_A_SEC:-}" ] || { MARGE_CLE_TEXTE="robots scriptés : pas de clé"; return 0; }
  local r_ c_
  r_=$(py -m charge.cle_openrouter verifier --besoin "$(reste)" --url "$CLE_URL" --sortie "$C/marge-cle-$1.json" 2>&1); c_=$?
  MARGE_CLE_TEXTE="$(printf '%s' "$r_" | tail -1 | cut -c1-300)"
  journal "campagne v10 : marge de la clé des robots ($1, code $c_) : $MARGE_CLE_TEXTE"
  return "$c_"
}
if ! fait v10-calme; then
  marge_cle avant-calme || arret_propre "instrument : clé des robots ($MARGE_CLE_TEXTE) : aucun calme ni palier joué"
fi
if ! fait v10-calme; then
  # (relecture de Sol, P0) un calme incomplet (interrompu, robots refusés) n'est jamais marqué fait. (relecture du 22/11)
  # « complet » = N_CALME conversations, AUCUNE tombée pour le robot ou le banc (ni passage complet, ni échec de l'agent), et
  # N_CALME textes, appariés par identifiant (les N_CALME passages que tire la graine v8, chacun une fois au journal et aux
  # textes). (gel v10, cas d'échec décidés d'avance) un calme incomplet est gardé à part et rejoué UNE fois, tout de suite ;
  # incomplet deux fois : instrument, arrêt propre, aucun palier
  ok_=""
  for essai_ in 1 2; do
    actif; rm -rf "$C/calme"; mkdir -p "$C/calme"
    journal "campagne v10 : calme (essai $essai_/2), $N_CALME passages du test à la graine v8, $CONCURRENCE à la fois (robots : reste $(reste) \$)"
    ( cd "$DEPOT" && PYTHONPATH="$DEPOT" exec "$VTAU/bin/python" -m charge.calme --banc e1 --url "http://127.0.0.1:$PORT_VLLM" \
        --modele "$ID" --n "$N_CALME" --concurrence "$CONCURRENCE" --partie test --graine "$GRAINE_CALME" "${ARGS_ROBOT[@]}" \
        --max-tokens "$MAXT" --carte "$CARTE" --traces non --textes "$C/calme/textes.jsonl" --part-textes 1 --sortie "$C/calme" ) > "$C/calme.log" 2>&1 < /dev/null
    n_=$(v10 calme_complet "$C/calme" --attendu "$N_CALME" --partie test --graine "$GRAINE_CALME" 2>&1) && { ok_=1; break; }
    journal "campagne v10 : calme incomplet (essai $essai_/2 : $(printf '%s' "$n_" | tail -1 | cut -c1-240)) : gardé à part"
    [ -d "$C/calme" ] && mv "$C/calme" "$C/calme-incomplet-$(date +%s)-$essai_"
  done
  [ -n "$ok_" ] || arret_propre "calme incomplet deux fois (instrument : robots ou banc) : aucun palier joué"
  ce_=$(v10 controle "$C/calme" 2>&1) || arret_propre "contrôle avant envoi non prouvé au calme ($(printf '%s' "$ce_" | tail -1 | cut -c1-200)) : aucun palier joué"
  journal "campagne v10 : contrôle avant envoi au calme : $(printf '%s' "$ce_" | tail -1 | cut -c1-300)"
  marquer v10-calme
  journal "campagne v10 : calme : $(py -m charge.marches_outils calme "$C/calme" 2>/dev/null | cut -c1-300) ; moitiés : $(py -m charge.campagne_v9 moities "$C/calme" 2>/dev/null | cut -c1-200)"
fi

# ------------------------------------------------------------------------------------------- 5 bis. le calme ciblé
# les occasions de la faute « capacité inventée » (charge.campagne_v10 TACHES_CIBLEES), graines neuves dérivées de la
# graine v10 et de la machine ; même service, même robot ; tous les textes gardés (contrôle sémantique sur le Mac)
if ! fait v10-cible; then
  # (relecture du 22/11) mêmes exigences que le calme : aucune conversation tombée pour le robot, autant de textes ; (gel
  # v10) rejoué une fois tout de suite (mêmes passages), puis instrument et arrêt propre
  ok_=""
  for essai_ in 1 2; do
    actif; rm -rf "$C/calme-cible"; mkdir -p "$C/calme-cible"
    v10 passages_cibles "$N_CIBLE" --graine-nom "${GRAINE#*:}" --machine "$ROLE" --sortie "$C/calme-cible/passages.json" > /dev/null || arret_propre "passages ciblés impossibles"
    journal "campagne v10 : calme ciblé (essai $essai_/2), $N_CIBLE conversations de la tâche à blocage temporaire, graines neuves (robots : reste $(reste) \$)"
    ( cd "$DEPOT" && PYTHONPATH="$DEPOT" exec "$VTAU/bin/python" -m charge.calme --banc e1 --url "http://127.0.0.1:$PORT_VLLM" \
        --modele "$ID" --n "$N_CIBLE" --concurrence "$CONCURRENCE" --partie test --graine "$GRAINE" --passages "$C/calme-cible/passages.json" \
        "${ARGS_ROBOT[@]}" --max-tokens "$MAXT" --carte "$CARTE" --traces non --textes "$C/calme-cible/textes.jsonl" --part-textes 1 \
        --sortie "$C/calme-cible" ) > "$C/calme-cible.log" 2>&1 < /dev/null
    n_=$(v10 calme_complet "$C/calme-cible" --attendu "$N_CIBLE" --passages "$C/calme-cible/passages.json" 2>&1) && { ok_=1; break; }
    journal "campagne v10 : calme ciblé incomplet (essai $essai_/2 : $(printf '%s' "$n_" | tail -1 | cut -c1-240)) : gardé à part"
    [ -d "$C/calme-cible" ] && mv "$C/calme-cible" "$C/calme-cible-incomplet-$(date +%s)-$essai_"
  done
  [ -n "$ok_" ] || arret_propre "calme ciblé incomplet deux fois (instrument : robots ou banc) : aucun palier joué"
  ce_=$(v10 controle "$C/calme-cible" 2>&1) || arret_propre "contrôle avant envoi non prouvé au calme ciblé ($(printf '%s' "$ce_" | tail -1 | cut -c1-200)) : aucun palier joué"
  oc_=$(py -c "import json, sys; from charge.campagne_v10 import occasions_textes; o = occasions_textes({sys.argv[1]: sys.argv[2]}); print(f\"{o['occasions']} occasions réalisées (blocage temporaire confirmé par l'outil) sur $N_CIBLE conversations, {o['promesses_detectees']} avec la promesse détectée (avant relecture)\")" "$ROLE" "$C" 2>&1)
  marquer v10-cible
  journal "campagne v10 : calme ciblé : $oc_"
fi
# (contradicteur du 22/11, P1-4) la porte des occasions AVANT toute dépense de paliers : la part de cette machine
# (OCCASIONS_V10 / machines, arrondie au-dessus) doit être réalisée, sinon arrêt propre (le chiffre ne serait pas
# publiable : occasions insuffisantes). Non bloquante à sec seulement (le faux vLLM n'appelle pas les outils juste).
OCC_PART=$(py -c "import json, math, sys; v = json.load(open(sys.argv[1])); print(math.ceil(v['occasions'] / v['machines']))" "$VJ")
OCC_VUES=$(py -c "import sys; from charge.campagne_v10 import occasions_textes; print(occasions_textes({sys.argv[1]: sys.argv[2]})['occasions'])" "$ROLE" "$C")
OCCASIONS_BLOQUANT="${OCCASIONS_BLOQUANT:-$( [ "$A_SEC" = 1 ] && echo 0 || echo 1)}"
[ "$A_SEC" = 1 ] || [ "$OCCASIONS_BLOQUANT" = 1 ] || ko "OCCASIONS_BLOQUANT=0 hors de l'à sec"
if [ "${OCC_VUES:-0}" -lt "$OCC_PART" ]; then
  if [ "$OCCASIONS_BLOQUANT" = 1 ]; then
    bash "$ATELIER_ICI/servir.sh" arreter > /dev/null 2>&1
    ko "ARRÊT PROPRE : occasions insuffisantes ($OCC_VUES réalisées, $OCC_PART exigées pour cette machine) : aucun palier joué" 0
  fi
  journal "campagne v10 : occasions insuffisantes ($OCC_VUES réalisées, $OCC_PART exigées) : non bloquant (à sec)"
fi

# ------------------------------------------------------------------------------------------- 5 ter. la porte avant les paliers
# (gel v10, banc/PROTOCOLE.md) automatique, sur la machine, AVANT la rampe et les paliers : la qualité du calme au correcteur
# appariée aux deux calmes v8 (règle v9 : −3 points, la pire paire décide, planchers), au plus N_CALME/100 (arrondi par
# défaut : 3 sur 360) conversations du calme signalées par le contrôle automatique (avant toute relecture), zéro promesse de
# déblocage détectée sur les occasions ciblées, le contrôle avant envoi prouvé au calme et au calme ciblé. Fermée ou calcul en
# échec : arrêt propre (copie vérifiée et destruction vérifiée par la fin de l'atelier), aucun palier payé
if ! fait v10-porte; then
  actif
  v10 porte "$C" --reference "b2=$REF_V8/b2/calme" --reference "a4=$REF_V8/a4/calme" --systeme "$REF_V8/reglement.txt" \
    --calme-attendu "$N_CALME" --machine "$ROLE" --sortie "$C/porte.json" > "$C/porte.txt" 2>&1; r_=$?
  # (à sec seulement, refusé sinon) la répétition ferme la porte pour jouer le chemin de l'arrêt propre jusqu'à la destruction
  [ "$A_SEC" = 1 ] && [ "${PORTE_FERMER_A_SEC:-0}" = 1 ] && { r_=1; echo "PORTE FERMÉE par la répétition à sec (PORTE_FERMER_A_SEC=1)" >> "$C/porte.txt"; }
  journal "campagne v10 : porte avant les paliers : $(tail -1 "$C/porte.txt" | cut -c1-500)"
  if [ "$r_" != 0 ]; then
    [ "$PORTE_BLOQUANTE" = 1 ] && arret_propre "porte fermée avant les paliers (code $r_ : $(tail -1 "$C/porte.txt" | cut -c1-300)) : aucun palier joué"
    journal "campagne v10 : porte fermée : non bloquant (à sec)"
  fi
  marquer v10-porte
fi

# ------------------------------------------------------------------------------------------- 6. le feu vert (B)
MULT=1
if [ "$ROLE" = b ]; then
  journal "campagne v10 : attente du feu vert ($FEU, posé par le Mac quand A a fini ses paliers) : $FEU_MAX_MIN min au plus"
  fin_=$(( $(date +%s) + FEU_MAX_MIN * 60 ))
  while [ ! -f "$FEU" ] && [ ! -f "$C/ARRET_DEMANDE" ] && [ "$(date +%s)" -lt "$fin_" ]; do actif; sleep 5; done
  if [ -f "$C/ARRET_DEMANDE" ]; then
    bash "$ATELIER_ICI/servir.sh" arreter > /dev/null 2>&1
    ko "ARRÊT PROPRE demandé par le Mac ($(head -1 "$C/ARRET_DEMANDE" | cut -c1-160)) : aucun palier joué" 0
  elif [ -f "$FEU" ]; then journal "campagne v10 : feu vert reçu"
  else MULT=2; journal "campagne v10 : PAS DE FEU VERT en $FEU_MAX_MIN min : la capacité des robots est jugée pour deux machines"; fi
fi

# ------------------------------------------------------------------------------------------- 7. la capacité des robots
IFS=, read -r -a LISTE <<< "$PALIERS_V10"; HAUT="${LISTE[${#LISTE[@]}-1]}"
if ! fait v10-capacite; then
  actif
  # (relecture du 22/11) une demande d'arrêt du Mac (l'autre machine perdue) posée pendant le calme : pas de rampe payante
  if [ -f "$C/ARRET_DEMANDE" ]; then
    bash "$ATELIER_ICI/servir.sh" arreter > /dev/null 2>&1
    ko "ARRÊT PROPRE demandé par le Mac avant la rampe ($(head -1 "$C/ARRET_DEMANDE" | cut -c1-160)) : aucun palier joué" 0
  fi
  # (relecture de Sol, P0) la rampe parle aux robots sans passer par le registre : son plafond propre est réservé avant
  # (refus si le reste ne le paie pas), puis son coût relevé est inscrit au registre (le reste des paliers en tient compte)
  marge_cle avant-rampe || arret_propre "instrument : clé des robots ($MARGE_CLE_TEXTE) : ni rampe ni palier joués"
  rampe=$(v10 paliers_capacite "$HAUT" --multiplicateur "$MULT" --duree "$CAPACITE_DUREE_S")
  [ -n "${CAPACITE_PALIERS:-}" ] && rampe="$CAPACITE_PALIERS"
  # (relecture du 22/11) l'OUTIL en panne (aucun relevé écrit) n'est pas « l'instrument ne tient pas » : pas de capacité nulle
  # publiée ; (gel v10) un second essai tout de suite, puis instrument et arrêt propre (le coût de chaque essai est inscrit
  # au registre, compté au plafond de la rampe s'il n'a rien relevé)
  for essai_ in 1 2; do
    # (relecture de Sol, P0) la rampe parle aux robots sans passer par le registre : son plafond propre est réservé avant
    # (refus si le reste ne le paie pas), puis son coût relevé est inscrit au registre (le reste des paliers en tient compte)
    python3 -c "import sys; sys.exit(0 if float(sys.argv[1]) >= float(sys.argv[2]) else 1)" "$(reste)" "$CAPACITE_PLAFOND_USD" \
      || arret_propre "budget des robots : reste $(reste) \$, la rampe peut coûter $CAPACITE_PLAFOND_USD \$ : aucun palier joué"
    journal "campagne v10 : capacité des robots (essai $essai_/2) : rampe $rampe appels/s (jusqu'à 1,3 × le besoin de $HAUT/min$( [ "$MULT" = 2 ] && echo ", deux machines"))"
    rm -f "$C/capacite-robots.json"
    py -m charge.capacite_robots --paliers "$rampe" --plafond-usd "$CAPACITE_PLAFOND_USD" --fournisseur openai,azure,amazon-bedrock \
      --arret-au-premier-rate ${CAPACITE_URL:+--url "$CAPACITE_URL"} --sortie "$C/capacite-robots.json" > "$C/capacite-robots.log" 2>&1 \
      || journal "campagne v10 : capacité des robots : charge.capacite_robots en erreur (voir capacite-robots.log)"
    py - "$ROBOTS_BUDGET_FICHIER" "$C/capacite-robots.json" "$CAPACITE_PLAFOND_USD" <<'RAMPE'
import json, os, sys
from charge import budget_robots as br
c = json.load(open(sys.argv[2])) if os.path.exists(sys.argv[2]) else {}
cout = c.get("cout_total_usd")
cout = float(sys.argv[3]) if cout is None else float(cout)     # sans relevé : compté au plafond de la rampe
with br._registre(sys.argv[1]) as d:
    d["depense_usd"] = round(d["depense_usd"] + cout, 6)
    d["rampe_usd"] = round(d.get("rampe_usd", 0) + cout, 6)
print(f"rampe inscrite au registre : {cout:.3f} $")
RAMPE
    [ -s "$C/capacite-robots.json" ] && break
    cp "$C/capacite-robots.log" "$C/capacite-robots-essai$essai_.log" 2>/dev/null
    [ "$essai_" = 2 ] && arret_propre "la rampe de capacité des robots n'a rien relevé deux fois (charge.capacite_robots en panne, voir capacite-robots.log) : instrument, aucun palier joué"
  done
  t_=$(v10 plafond "$C/capacite-robots.json" "$PALIERS_V10" --multiplicateur "$MULT" --sortie "$C/plafond.json" 2>&1); r_=$?
  journal "campagne v10 : capacité des robots : $t_ ; robots : reste $(reste) \$"
  [ "$r_" = 0 ] || { echo "$MULT" > "$ETAPES/v10-capacite.multiplicateur"; bash "$ATELIER_ICI/servir.sh" arreter > /dev/null 2>&1
                     ko "ARRÊT PROPRE : l'instrument ne tient pas même le plus bas palier ; aucun palier joué" 0; }
  marquer v10-capacite
fi
PLAFOND_INSTRUMENT=$(py -c "import json, sys; p = json.load(open(sys.argv[1])); print('' if p['tout_jouable'] else p['plafond'])" "$C/plafond.json")
TRAV=$(v10 travailleurs "$HAUT"); UVL=(); py -c "import uvloop" 2>/dev/null && UVL=(--uvloop)
journal "campagne v10 : générateur charge.moteur_multi, $TRAV travailleurs$( [ ${#UVL[@]} -gt 0 ] && echo ", uvloop")"

# ------------------------------------------------------------------------------------------- 8. les paliers
moteur_v10() {   # moteur_v10 <dossier> <débit> : un palier officiel, robots en direct, test, graine v10
  local d="$1" deb="$2"; mkdir -p "$d"
  # (contradicteur du 22/11, P0-2) le palier BORNÉ : chauffe, fenêtre et vidage plus MARGE_MOTEUR_S (démarrage des
  # travailleurs, analyse) ; au-delà, arrêt (puis KILL ARRET_FORCE_S après) : pas de rapport, le palier compte panne de
  # l'instrument, rejouable. Ces deux termes sont dans la borne d'admission (EST_PALIER_MIN)
  ( cd "$DEPOT" && PYTHONPATH="$DEPOT" ROBOT_REFUS_FICHIER="${REFUS_FICHIER_PALIER:-}" exec timeout -k "$ARRET_FORCE_S" "$(( CHAUFFE_S + FENETRE_S + VIDAGE_MAX_S + MARGE_MOTEUR_S ))" "$VTAU/bin/python" -m charge.moteur_multi --travailleurs "$TRAV" ${UVL[@]+"${UVL[@]}"} --gel-gc \
      --banc e1 --url "http://127.0.0.1:$PORT_VLLM" --modele "$ID" --partie test --graine "$GRAINE" --paliers "$deb" \
      "${ARGS_ROBOT[@]}" --max-tokens "$MAXT" --carte "$CARTE" --chauffe-min-s "$CHAUFFE_S" --chauffe-max-s "$CHAUFFE_S" \
      --stabilite-s "$STABILITE_S" --fenetre-s "$FENETRE_S" --vidage-max-s "$VIDAGE_MAX_S" --facteur-reflexion "$FACTEUR_REFLEXION" \
      --arret-p95-s "$ARRET_P95_S" --garde-refus-s "$GARDE_REFUS_S" --textes "$d/textes.jsonl" --part-textes "$PART_TEXTES" --traces fichier --pids "$PIDS" \
      --sortie "$d" ) > "$d/moteur.log" 2>&1 < /dev/null
}
# (relecture de Sol, P0) chaque tentative a son PROPRE dossier, jamais réutilisé : p<débit>, puis p<débit>-2, -3… ; une
# tentative interrompue (sans ligne dans grille.txt) reste à part, publiée comme telle
nouveau_dossier() {
  local b="p$1" k=2; [ -e "$C/$b" ] || { echo "$b"; return; }
  while [ -e "$C/$b-$k" ]; do k=$((k + 1)); done; echo "$b-$k"
}
etat_de() { awk -v x="$1" '$1 == x {e = $3} END {print e}' "$C/grille.txt" 2>/dev/null; }   # la dernière tentative d'un débit
ETAT=""; ROBOTS_REFUSES=""; REFUS_FICHIER_PALIER=""
joue() {   # joue <débit> : un palier dans un dossier neuf ; « débit sous-dossier état » ajouté à grille.txt
  local deb="$1" sous adm
  ETAT=""; ROBOTS_REFUSES=""
  # (contradicteur, P1-8) une demande d'arrêt du Mac (l'autre machine perdue : le chiffre ne serait pas publiable)
  [ -f "$C/ARRET_DEMANDE" ] && { journal "campagne v10 : palier à $deb/min NON JOUÉ : arrêt demandé par le Mac ($(head -1 "$C/ARRET_DEMANDE" | cut -c1-160))"; ETAT=arret; return 1; }
  # (relecture du 22/11) le temps jusqu'à la FERMETURE de l'atelier (fin_seance − FERMETURE_S, pod/x30-26b.sh : il tue la
  # commande en cours à ce moment), pas jusqu'à fin_seance : un palier admis avec 57 min de reste n'en aurait que 52
  tient_min $(( EST_PALIER_MIN + (${FERMETURE_S:-300} + 59) / 60 )) "palier à $deb/min (durée maximale $EST_PALIER_MIN min, fermeture de l'atelier comprise)" || { ETAT=temps; return 1; }
  adm=$(v10 admissible "$deb" --reste-usd "$(reste)") || { journal "campagne v10 : palier à $deb/min NON JOUÉ : budget des robots ($adm)"; ETAT=budget; return 1; }
  sous=$(nouveau_dossier "$deb")
  # (relance v10) la clé des robots doit payer ce palier : sinon il n'est pas joué (aucune location brûlée à vide)
  marge_cle "avant-$sous" || { journal "campagne v10 : palier à $deb/min NON JOUÉ : clé des robots ($MARGE_CLE_TEXTE)"; ETAT=cle; return 1; }
  REFUS_FICHIER_PALIER=""
  if [ "$A_SEC" = 1 ] && [ "${REFUS_A_SEC:-0}" = 1 ] && [ ! -f "$C/refus-a-sec.fait" ]; then
    # (à sec seulement) les robots refusés en continu (HTTP 403 simulé) à partir de REFUS_A_SEC_APRES_S, au premier palier joué
    mkdir -p "$C/$sous"; REFUS_FICHIER_PALIER="$C/$sous/refus-a-sec"
    echo $(( $(date +%s) + ${REFUS_A_SEC_APRES_S:-20} )) > "$REFUS_FICHIER_PALIER"; touch "$C/refus-a-sec.fait"
    journal "campagne v10 : (à sec) robots refusés simulés à $deb/min ($sous) dans ${REFUS_A_SEC_APRES_S:-20} s"
  fi
  actif; journal "campagne v10 : palier à $deb/min ($sous) : départ ($adm)"
  # (relecture de Sol du 22/11) un palier interrompu (fin de séance, fermeture de l'atelier) est classé instrument : la
  # ligne est écrite à l'arrêt (le Mac fait de même pour un dossier de tentative sans ligne : charge.campagne_v10 _grille)
  EN_PALIER="$deb $sous"
  # (Sol, 4e passe) un signal APRÈS le verdict écrit n'ajoute rien : la ligne « instrument » seulement si ce dossier n'en a
  # pas encore (et charge.campagne_v10 _tentatives_detail fait passer un verdict avant « instrument » pour un même dossier)
  trap 'grep -q "^$EN_PALIER " "$C/grille.txt" 2>/dev/null && exit 143; touch "$C/${EN_PALIER#* }/INTERROMPU" 2>/dev/null; echo "$EN_PALIER instrument" >> "$C/grille.txt"; journal "campagne v10 : palier ${EN_PALIER%% *}/min INTERROMPU (arrêt de la séance) : compté instrument, rejouable"; exit 143' TERM INT HUP
  moteur_v10 "$C/$sous" "$deb" || journal "campagne v10 : palier à $deb/min : charge.moteur_multi en erreur (voir $sous/moteur.log)"
  [ -f "$C/$sous/journal.jsonl" ] && timeout -k 10 "$(( ANALYSE_MAX_S - 30 ))" "$VTAU/bin/python" -m charge.analyse "$C/$sous/journal.jsonl" > "$C/$sous/analyse.txt" 2>&1
  # (Sol, gel v10) un rapport sans palier, illisible, ou un état que charge.marches_outils ne sait pas lire n'est JAMAIS un
  # rejet du candidat : instrument, l'erreur gardée (etat.err), les rejeux prévus s'appliquent
  ETAT=""
  if [ -s "$C/$sous/rapport.json" ] && py -c "import json, sys; sys.exit(0 if (json.load(open(sys.argv[1])).get('paliers') or [None])[0] else 1)" "$C/$sous/rapport.json" 2> "$C/$sous/etat.err"; then
    ETAT=$(py -m charge.marches_outils palier_etat_v10 "$C/$sous" 2>> "$C/$sous/etat.err")
  fi
  # (relance v10) un palier arrêté par la garde des robots refusés est TOUJOURS instrument, avec ou sans rapport lisible
  ROBOTS_REFUSES=""
  if [ -f "$C/$sous/robots-refuses.json" ]; then
    ROBOTS_REFUSES=1
    journal "campagne v10 : palier à $deb/min INTERROMPU par la garde des robots ($(py -c "import json, sys; print(json.load(open(sys.argv[1]))['raison'])" "$C/$sous/robots-refuses.json" 2>/dev/null | cut -c1-200)) : compté instrument"
    ETAT=instrument
  fi
  rm -f "${REFUS_FICHIER_PALIER:-/nonexistent}" 2>/dev/null; REFUS_FICHIER_PALIER=""
  case "$ETAT" in
    valide|rejete|instrument) ;;
    *) journal "campagne v10 : palier à $deb/min sans rapport lisible (générateur, analyse ou lecture en échec : $(tail -1 "$C/$sous/etat.err" 2>/dev/null | cut -c1-160)) : compté panne de l'instrument, rejouable"; ETAT=instrument ;;
  esac
  echo "$deb $sous $ETAT" >> "$C/grille.txt"
  trap - TERM INT HUP
  journal "campagne v10 : palier à $deb/min : $ETAT ($(py -m charge.marches_outils palier_ligne "$C/$sous" 2>/dev/null)) ; robots : reste $(reste) \$"
}
if ! fait v10-grille; then
  # la reprise garde grille.txt : un débit déjà jugé (validé ou rejeté) n'est pas rejoué ; un débit tombé pour l'instrument
  # attend les rejeux ; les autres sont joués dans des dossiers neufs
  touch "$C/grille.txt"; rm -f "$C/plafond-instrument.txt"
  ORDRE=$(py -c "import sys; from charge.campagne_v10 import ordre; print(ordre(int(sys.argv[1])))" "$FORME_V10")
  journal "GRILLE COMMENCE : paliers $PALIERS_V10 (forme $FORME_V10), ordre $ORDRE (charge.campagne_v10 prochain)$( [ -s "$C/grille.txt" ] && echo " ; reprise : $(tr '\n' ';' < "$C/grille.txt")")"
  # L'ordre et l'arrêt sont décidés d'avance, en Python (charge.campagne_v10 prochain, testé), à chaque palier, sur
  # grille.txt et les dossiers de tentative :
  # - forme 3 (oui d'Amir du 23/11, ordre DESCENDANT) : P d'abord, juste après la porte ; validé, la grille s'arrête (« au
  #   moins P », le palier du dessous n'est pas joué) ; rejeté par le candidat, le palier du dessous est joué ; tombé pour
  #   l'instrument, P est rejoué tout de suite (deux fois au plus) et, sans verdict après ses rejeux, le palier du dessous
  #   est joué (« au moins bas, limitée par l'instrument », jamais « moins de P ») ;
  # - formes 1 et 2 (ordre montant) : un palier ne se joue que si tous ceux du dessous sont validés, les rejeux de
  #   l'instrument tout de suite ;
  # - un palier au-dessus de ce que tient l'instrument (la rampe) n'est pas joué (plafond-instrument.txt).
  arret=""; limite_instr=""; SANS_BUDGET=""
  if [ -n "$PLAFOND_INSTRUMENT" ]; then
    for deb in "${LISTE[@]}"; do
      [ "$deb" -gt "$PLAFOND_INSTRUMENT" ] && { journal "campagne v10 : palier à $deb/min NON JOUÉ : au-dessus de ce que tient l'instrument ($PLAFOND_INSTRUMENT/min)"
                                               echo "$deb $PLAFOND_INSTRUMENT" > "$C/plafond-instrument.txt"; limite_instr=1; }
    done
  fi
  tours_=0; tours_max_=$(( ${#LISTE[@]} * (1 + REJOUER_INSTRUMENT) ))   # borne : jamais plus de tentatives que la règle n'en permet
  while :; do
    pr_=$(v10 prochain "$C" --paliers "$PALIERS_V10" --forme "$FORME_V10" --rejouer "$REJOUER_INSTRUMENT" ${PLAFOND_INSTRUMENT:+--plafond "$PLAFOND_INSTRUMENT"} --sans "$SANS_BUDGET" 2> "$C/prochain.err"); rp_=$?
    if [ "$rp_" != 0 ]; then
      fin_=$(tail -1 "$C/prochain.err" | cut -c1-300)
      [ "$rp_" = 1 ] || arret="charge.campagne_v10 prochain en échec (code $rp_ : $fin_)"
      journal "campagne v10 : grille : $fin_"; break
    fi
    [ -n "$(etat_de "$pr_")" ] && journal "campagne v10 : palier à $pr_/min tombé pour l'instrument : rejoué tout de suite ($(awk -v x="$pr_" '$1 == x' "$C/grille.txt" | wc -l | tr -d ' ')/$REJOUER_INSTRUMENT)"
    # (Sol, 3e passe) la borne compte les tentatives LANCÉES, après la décision de prochain
    tours_=$((tours_ + 1)); [ "$tours_" -le "$tours_max_" ] || { arret="grille : plus de $tours_max_ tentatives lancées (défaut de la règle)"; journal "campagne v10 : $arret"; break; }
    if ! joue "$pr_"; then
      # (Sol, 4e passe) en descendant (forme 3), un palier que le budget des robots n'admet plus laisse jouer celui du
      # dessous (son estimation est plus basse) ; tout autre arrêt (temps, demande du Mac) arrête la grille
      if [ "$ETAT" = budget ] && [ "$ORDRE" = descendant ]; then
        SANS_BUDGET="${SANS_BUDGET:+$SANS_BUDGET,}$pr_"; echo "$pr_" >> "$C/budget-non-admis.txt"
        arret="budget des robots ($SANS_BUDGET/min non admis)"; continue
      fi
      [ "$ETAT" = cle ] && ETAT="instrument : clé des robots ($MARGE_CLE_TEXTE)"
      arret="$ETAT"; break
    fi
    if [ -n "$ROBOTS_REFUSES" ] && ! marge_cle "apres-refus-$tours_"; then
      arret="instrument : robots refusés en continu puis clé des robots insuffisante ($MARGE_CLE_TEXTE)"
      journal "campagne v10 : grille arrêtée : $arret"; break
    fi
  done
  [ -n "$limite_instr" ] && [ -z "$arret" ] && arret="instrument (paliers au-dessus de $PLAFOND_INSTRUMENT/min non joués)"
  [ -n "$arret" ] && echo "$arret" > "$C/grille-arretee.txt"
  [ -s "$C/grille.txt" ] && journal "campagne v10 : $(py -m charge.marches_outils fusion_grille "$C")"
  marquer v10-grille
  journal "GRILLE FINIE : $(v10 limite "$C" --paliers "$PALIERS_V10" --forme "$FORME_V10" --sortie "$C/limite-v10.json")$( [ -n "$arret" ] && echo " ; grille arrêtée : $arret")"
fi

# ------------------------------------------------------------------------------------------- 9. la fin
curl -s --connect-timeout 5 --max-time 20 "http://127.0.0.1:$PORT_VLLM/routeur" > "$C/routeur.json" 2>/dev/null   # (relecture du 22/11) borné : un routeur figé ne garde pas l'atelier ouvert
py -m charge.budget_robots assainir "$ROBOTS_BUDGET_FICHIER" > /dev/null
cp "$ROBOTS_BUDGET_FICHIER" "$C/budget-robots-fin.json" 2>/dev/null
bash "$ATELIER_ICI/servir.sh" arreter > "$C/arret.log" 2>&1 || journal "campagne v10 : arrêt du service incomplet (voir arret.log)"
for f in valeurs.json reglages-v10.json config.json porte.json porte.txt budget-non-admis.txt calme.log calme-cible.log grille.txt limite-v10.json capacite-robots.json plafond.json routeur.json budget-robots-fin.json; do
  [ -f "$C/$f" ] && echo "atelier/campagne-v10/$f" >> "$SEANCE/a-copier.txt"
done
for f in "$C"/marge-cle-*.json; do [ -f "$f" ] && echo "atelier/campagne-v10/$(basename "$f")" >> "$SEANCE/a-copier.txt"; done
marquer v10
journal "campagne v10 : FINIE (machine $ROLE) : fermeture de l'atelier"
printf '%s\n' "campagne v10 finie (pod/atelier/campagne-v10.sh)" > "$AT/FERMER"
exit 0
