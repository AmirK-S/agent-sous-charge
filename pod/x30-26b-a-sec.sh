#!/usr/bin/env bash
# Répétition à sec COURTE de l'atelier ×30 sur le Mac, de bout en bout, avec les commandes exactes (pod/x30-26b-mac.sh →
# pod/essai-h100-mac.sh → pod/x30-26b.sh → pod/atelier/*) : faux vLLM (deux ou trois instances, le 4 bits compris), faux
# nsys, faux py-spy, faux MPS, vrai routeur, vraie collecte, vrai générateur en rejeu (4 travailleurs, --gel-gc), vraie
# fin de la machine (charge/pod/fin_machine.sh en simulation), un faux adaptateur (fusion simulée), une quantification
# simulée, et un petit enregistrement de développement fait ici (robots scriptés : AUCUNE API payante).
#   1. refus côté Mac : enregistrement qui n'est pas du développement ; vraie machine sans le fichier de la location ;
#   2. les tests (charge.tests.test_x30 : règles, grille, location --seance x30 contre une fausse API ; test_fin_machine) ;
#   3. la séance : installation (fusion, outils ; sans le 4 bits), ATELIER OUVERT ; l'orchestrateur simulé pilote par
#      pod/atelier/sur-machine.sh, dans l'ordre du mode d'emploi : une grille envoyée et ajoutée, le balayage lancé (le FP8
#      joué, le 4 bits EN ATTENTE de la quantification), une SECONDE grille ajoutée pendant qu'il tourne (jouée à son tour,
#      par le même balayage), une configuration refusée (trois FP8 : la place ne tient pas), la qualité au calme du FP8, la
#      quantification 4 bits (simulée, développement seul), le balayage relancé (le 4 bits joué), la qualité du 4 bits et la
#      comparaison, le tableau, la fermeture ; puis l'archive, la copie vérifiée, la preuve liée et la destruction par la
#      machine elle-même.
# Durées réduites (essais : chauffe 30 s, fenêtre 60 s, vidage jusqu'à 90 s ; départ 60/min : le Mac est partagé ; en
# dessous, le premier token n'a pas ses 459 appels et les conversations coupées comptent en pannes : répétition du 18/11).
# Contrôle assoupli, et pourquoi : CONTROLE_TEXTE_BLOQUANT=0 (le faux vLLM ne calcule pas « 2 + 3 » ; le contrôle est
# joué et journalisé, il ne bloque pas). Aucun autre contrôle n'est changé.
#   bash pod/x30-26b-a-sec.sh          # environ 30 min ; code 0 = tout passe
#   X30_A_SEC_DEBUG=1 /bin/bash pod/x30-26b-a-sec.sh  # la séance debug-mps (pod/atelier/a-sec-debug-mps.sh, ≈ 35 min depuis le 19/11)
#   X30_A_SEC_SFT=1 /bin/bash pod/x30-26b-a-sec.sh      # la location 1 du 22/11, SFT de LFM2 (pod/atelier/a-sec-sft-lfm2.sh, ≈ 25 min)
#   X30_A_SEC_PLAFOND=1 /bin/bash pod/x30-26b-a-sec.sh  # le plafond épinglé (pod/atelier/a-sec-plafond-epinglage.sh, ≈ 30 min)
#   X30_A_SEC_V10=1 /bin/bash pod/x30-26b-a-sec.sh      # la campagne v10 (pod/atelier/a-sec-campagne-v10.sh)
#   X30_A_SEC_REPARATION_V2=1 /bin/bash pod/x30-26b-a-sec.sh  # la réparation v2 du 26B (pod/atelier/a-sec-reparation-26b-v2.sh)
#   X30_A_SEC_DAGGER_LFM2=1 /bin/bash pod/x30-26b-a-sec.sh  # collecte DAgger LFM2
#   X30_A_SEC_LFM2_GARDEE=1 /bin/bash pod/x30-26b-a-sec.sh    # LFM2 gardé, 23/11 (pod/atelier/a-sec-lfm2-gardee.sh)
#   X30_A_SEC_COURTE=1 bash pod/x30-26b-a-sec.sh   # la courte (≈ 12 min) : ni la grille ajoutée en cours, ni l'A/B/A/B,
#                                                  # ni py-spy parent (leurs contrôles sautés, dits) ; le reste identique
set -uo pipefail
DEPOT="$(cd "$(dirname "$0")/.." && pwd)"
# shellcheck source=verrou-a-sec.sh
source "$DEPOT/pod/verrou-a-sec.sh"; prendre_verrou_a_sec x30-26b-a-sec
BASE="$HOME/.cache/agent-sous-charge/a-sec-x30/$(date +%Y%m%d-%H%M%S)"
machine() { mkdir -p "$1/venv/bin"; for o in vllm hf nsys py-spy nvidia-cuda-mps-control; do ln -sf "$DEPOT/pod/a-sec-h100/$o" "$1/venv/bin/$o"; done
            printf 'export PATH="%s/venv/bin:$PATH"\n' "$1" > "$1/venv/bin/activate"; }
GIO=1073741824
VTAU="$HOME/.cache/agent-sous-charge/venv-tau"; PY="$VTAU/bin/python"
export A_SEC=1 VTAU CARTE=simulee PY_MAC=python3 PY_TAU="$PY"
export FAUX_DEPOT="$DEPOT" FAUX_ARGS="$BASE/faux-args.log" VLLM_CACHE_ROOT="$BASE/vllm-cache"
export DEST_RACINE="$BASE/mac" SHM_LIBRE_OCTETS=$((300 * GIO)) MEMOIRE_OCTETS=$((684 * GIO))
export ATTENTE_PREUVE_S=300 GRACE_S=120
export PORT_VLLM=8600 PORT_MCP=9665 SMI_MPS="$DEPOT/pod/a-sec-h100/faux-smi-mps" SMI_Q="$DEPOT/pod/a-sec-h100/faux-smi-mps" MPS_DIR="$BASE/mps"
export X30_MOTEUR_CHAUFFE_S=30 X30_MOTEUR_CHAUFFE_MAX_S=60 X30_MOTEUR_FENETRE_S=60 X30_MOTEUR_VIDAGE_S=90 X30_VIDAGE_MIN_S=60 FACTEUR_REFLEXION=0.12 ARRET_P95_S=15
# l'A/B/A/B joué ici sur le premier candidat (sur la machine : seulement à +5 % sur la base confirmée)
export X30_MARGE_PROMETTEUR=-1 X30_ABAB_MAX=1
# un lien lent pour la copie de l'archive finale (200 Ko/s : défaut vu au diagnostic du 18/11, 26 s supposés pour 127 Mo)
export LIEN_LENT_A_SEC=200000
export EST_SERVICE_MIN=1 EST_ESSAI_MIN=1 EST_QUALITE_MIN=1 SMI_MS=1000 PYSPY_PERIODE_S=120 PYSPY_DUREE_S=2
# comme Vast au diagnostic du 18/11 (61151711) : py-spy refusé sur un processus étranger, permis en parent
export FAUX_PYSPY_ETRANGER_REFUS=1 PYSPY_ARRET_S=3
export X30_DEPART_DEFAUT=60 CONTROLE_TEXTE_BLOQUANT=0 N_QUALITE=6 CONCURRENCE_QUALITE=3 ROBOT_QUALITE=scripte ATTENTE_GRILLE_S=2 GUET_S=2
export AUTO_APRES_MIN=120 INACTIF_MIN=60 PERIODE_FILE_S=2 COMPTEUR="$DEST_RACINE/a-trafic.json"   # les lectures de sur-machine.sh, comptées comme sur une vraie machine
mkdir -p "$DEST_RACINE" "$BASE/distillation/entrainement" "$BASE/enreg" "$BASE/enreg-test"
echo "Répétition à sec de l'atelier ×30 · sortie $BASE"
AD="$BASE/distillation/entrainement"
head -c 4096 /dev/urandom > "$AD/adaptateur.safetensors"
echo '{"rang": 32, "alpha": 32, "cibles": ["model.language_model.layers.0.self_attn.q_proj"]}' > "$AD/adaptateur.json"
python3 -c "import json; json.dump({'simule': True, 'adaptateur': json.load(open('$AD/adaptateur.json'))}, open('$BASE/distillation/fusion.json', 'w'))"

echo "== un petit enregistrement de développement (faux serveur, robots scriptés)"
E="$BASE/enreg/conversations.jsonl"
( cd "$DEPOT" && PYTHONPATH="$DEPOT" exec "$PY" -m charge.faux_agent --port 8690 --vitesse 4 --nom gemma-4-26B-A4B-distille --outils-figes ) > "$BASE/enreg/faux.log" 2>&1 &
FAUX=$!
( cd "$DEPOT" && PYTHONPATH="$DEPOT" exec "$PY" -m mcp_banque.serveur --domaine banque --port 9690 --delai-outil 0.3 ) > "$BASE/enreg/mcp.log" 2>&1 &
MCP=$!
for _ in $(seq 60); do curl -s -o /dev/null http://127.0.0.1:8690/health && curl -s -o /dev/null http://127.0.0.1:9690/mcp && break; sleep 1; done
echo '{"type": "entete", "modele": "gemma-4-26B-A4B-distille", "partie": "dev", "graine": 7301117, "variante": "maxi", "note": "répétition à sec"}' > "$E"
BANQUE_MCP_URL=http://127.0.0.1:9690/mcp BANQUE_VARIANTE=maxi PYTHONPATH="$DEPOT" "$PY" -m charge.calme --banc e1 --url http://127.0.0.1:8690 \
  --modele gemma-4-26B-A4B-distille --n 16 --concurrence 4 --partie dev --graine 7301117 --robot scripte --robots-ia 0 --max-tokens 512 \
  --carte simulee --traces non --tokens "$E" --sortie "$BASE/enreg/calme" > "$BASE/enreg/calme.log" 2>&1
cp "$BASE/enreg/calme/journal.jsonl" "$BASE/enreg/journal-enregistrement.jsonl"
kill "$FAUX" "$MCP" 2>/dev/null; wait "$FAUX" "$MCP" 2>/dev/null
echo "   $(grep -c '"type": "appel"' "$E") appels enregistrés"
sed 's/"partie": "dev"/"partie": "test"/' "$E" > "$BASE/enreg-test/conversations.jsonl"; cp "$BASE/enreg/journal-enregistrement.jsonl" "$BASE/enreg-test/"
x30mac() { bash "$DEPOT/pod/x30-26b-mac.sh" --adaptateur "$AD" "$@"; }

echo "== refus côté Mac"
x30mac --a-sec "$BASE/jamais" --nom refus-1 --enregistrement "$BASE/enreg-test" > "$BASE/refus-1.log" 2>&1; echo "code $?" >> "$BASE/refus-1.log"
x30mac --machine "vast 1 root@192.0.2.1 22" --nom refus-2 --enregistrement "$BASE/enreg" --prix-h 1.9 > "$BASE/refus-2.log" 2>&1; echo "code $?" >> "$BASE/refus-2.log"
# le fichier de la location lu par le bash 3.2 du Mac (/bin/bash) : une instance détruite refusée, une valide lue
python3 -c "import json; json.dump({'id': 7, 'fin_absolue': 1, 'detruite': 'oui', 'debut_facturation': 1, 'prix_h': 1.9, 'reserve_trafic_usd': 3.4, 'hote': 'root@192.0.2.1', 'port_ssh': 22}, open('$BASE/loc-detruite.json', 'w'))"
python3 -c "import json; json.dump({'id': 7, 'fin_absolue': 1, 'debut_facturation': 1794960000, 'prix_h': 1.9, 'reserve_trafic_usd': 3.4, 'hote': 'root@192.0.2.1', 'port_ssh': 22}, open('$BASE/loc-valide.json', 'w'))"
/bin/bash "$DEPOT/pod/x30-26b-mac.sh" --adaptateur "$AD" --nom refus-3 --enregistrement "$BASE/enreg" --location "$BASE/loc-detruite.json" > "$BASE/refus-3.log" 2>&1; echo "code $?" >> "$BASE/refus-3.log"
/bin/bash -c 'eval "$(python3 "$1" "$2")"; echo "$LOC_OK|$DEBUT_F|$PRIX|$RESERVE|$MACHINE"' _ "$DEPOT/pod/atelier/lire_location.py" "$BASE/loc-valide.json" > "$BASE/location-lue.txt" 2>&1

echo "== les tests (règles, grille, location --seance x30, fin de la machine)"
( cd "$DEPOT" && PYTHONPATH="$DEPOT" "$PY" -W ignore -m unittest charge.tests.test_x30 charge.tests.test_fin_machine ) > "$BASE/tests.log" 2>&1
echo "code $?" >> "$BASE/tests.log"

# la séance debug-mps (X30_A_SEC_DEBUG=1) : pod/atelier/a-sec-debug-mps.sh à la place de la séance de l'atelier
if [ "${X30_A_SEC_DEBUG:-0}" = 1 ]; then
  # shellcheck source=atelier/a-sec-debug-mps.sh
  source "$DEPOT/pod/atelier/a-sec-debug-mps.sh"; exit $?
fi
# l'atelier SGLang et 4 bits (X30_A_SEC_SGLANG=1) : pod/atelier/a-sec-sglang.sh à la place de la séance de l'atelier
if [ "${X30_A_SEC_SGLANG:-0}" = 1 ]; then
  # shellcheck source=atelier/a-sec-sglang.sh
  source "$DEPOT/pod/atelier/a-sec-sglang.sh"; exit $?
fi
# la porte 0 du moonshot (X30_A_SEC_PORTE0=1) : pod/atelier/a-sec-porte0.sh à la place de la séance de l'atelier
if [ "${X30_A_SEC_PORTE0:-0}" = 1 ]; then
  # shellcheck source=atelier/a-sec-porte0.sh
  source "$DEPOT/pod/atelier/a-sec-porte0.sh"; exit $?
fi
# la location 1 du 22/11, SFT de LFM2 (X30_A_SEC_SFT=1, ou pod/sft-lfm2-a-sec.sh) : pod/atelier/a-sec-sft-lfm2.sh
if [ "${X30_A_SEC_SFT:-0}" = 1 ]; then
  # shellcheck source=atelier/a-sec-sft-lfm2.sh
  source "$DEPOT/pod/atelier/a-sec-sft-lfm2.sh"; exit $?
fi
# la réparation du 26B distillé (X30_A_SEC_REPARATION=1, ou pod/reparation-26b-a-sec.sh) : pod/atelier/a-sec-reparation-26b.sh
if [ "${X30_A_SEC_REPARATION:-0}" = 1 ]; then
  # shellcheck source=atelier/a-sec-reparation-26b.sh
  source "$DEPOT/pod/atelier/a-sec-reparation-26b.sh"; exit $?
fi
# la réparation v2 du 26B distillé (X30_A_SEC_REPARATION_V2=1, ou pod/reparation-26b-v2-a-sec.sh) : pod/atelier/a-sec-reparation-26b-v2.sh
if [ "${X30_A_SEC_REPARATION_V2:-0}" = 1 ]; then
  # shellcheck source=atelier/a-sec-reparation-26b-v2.sh
  source "$DEPOT/pod/atelier/a-sec-reparation-26b-v2.sh"; exit $?
fi
# la collecte DAgger LFM2
if [ "${X30_A_SEC_DAGGER_LFM2:-0}" = 1 ]; then
  source "$DEPOT/pod/atelier/a-sec-dagger-lfm2.sh"; exit $?
fi
# la séance « LFM2 gardé » du 23/11 (X30_A_SEC_LFM2_GARDEE=1, ou pod/lfm2-gardee-a-sec.sh) : pod/atelier/a-sec-lfm2-gardee.sh
if [ "${X30_A_SEC_LFM2_GARDEE:-0}" = 1 ]; then
  # shellcheck source=atelier/a-sec-lfm2-gardee.sh
  source "$DEPOT/pod/atelier/a-sec-lfm2-gardee.sh"; exit $?
fi
# la campagne officielle v10 (X30_A_SEC_V10=1, ou pod/campagne-v10-a-sec.sh) : pod/atelier/a-sec-campagne-v10.sh
if [ "${X30_A_SEC_V10:-0}" = 1 ]; then
  # shellcheck source=atelier/a-sec-campagne-v10.sh
  source "$DEPOT/pod/atelier/a-sec-campagne-v10.sh"; exit $?
fi
# le plafond épinglé (X30_A_SEC_PLAFOND=1) : pod/atelier/a-sec-plafond-epinglage.sh à la place de la séance de l'atelier
if [ "${X30_A_SEC_PLAFOND:-0}" = 1 ]; then
  # shellcheck source=atelier/a-sec-plafond-epinglage.sh
  source "$DEPOT/pod/atelier/a-sec-plafond-epinglage.sh"; exit $?
fi
echo "== la séance : installation, atelier ouvert, pilotage par sur-machine.sh"
WA="$BASE/machine-a"; machine "$WA"
# (corrigé le 18/11, séance debug-mps) la courte se dit « sans A/B/A/B », mais X30_ABAB_MAX=0 n'était exporté qu'APRÈS le
# lancement de la séance, qui jouait donc l'A/B/A/B ; exporté maintenant avant
[ "${X30_A_SEC_COURTE:-0}" = 1 ] && export X30_ABAB_MAX=0
x30mac --a-sec "$WA" --nom a --periode 20 --enregistrement "$BASE/enreg" > "$BASE/a.log" 2>&1 &
MAC=$!
for _ in $(seq 600); do [ -f "$WA/seance/atelier/PRET" ] && break; kill -0 "$MAC" 2>/dev/null || break; sleep 1; done
SM=(bash "$DEPOT/pod/atelier/sur-machine.sh" --a-sec "$WA")
G1="$BASE/rep-1.yaml"; G2="$BASE/rep-2.yaml"
# (protocole v10) le témoin de la grille : joué à l'ouverture du balayage, puis à la clôture (commande « temoin cloture »)
printf '%s\n' "nom: rep-1" "mode: moteur" "depart: 60" "temoin: {config: t-fp8x2-mtp3, debit: 60}" "configs:" \
  "  - {NOM: t-fp8x2-mtp3, N_INSTANCES: 2, MPS: 0, POIDS: fp8, MTP_K: 3, max_essais: 2}" \
  "  - {NOM: w4x3-mps-mtp3, N_INSTANCES: 3, MPS: 1, POIDS: w4a16, MTP_K: 3, max_essais: 1}" > "$G1"
if [ "${X30_A_SEC_COURTE:-0}" = 1 ]; then
  printf '%s\n' "nom: rep-2" "configs:" "  - {NOM: fp8x3-trop, N_INSTANCES: 3, MPS: 1, POIDS: fp8, MTP_K: 3}" > "$G2"
  export X30_ABAB_MAX=0
else
  printf '%s\n' "nom: rep-2" "configs:" "  - {NOM: fp8x3-trop, N_INSTANCES: 3, MPS: 1, POIDS: fp8, MTP_K: 3}" \
    "  - {NOM: fp8x2-mps-mtp4, N_INSTANCES: 2, MPS: 1, POIDS: fp8, MTP_K: 4, PYSPY_PARENT: 1, max_essais: 1}" > "$G2"
fi
{
  "${SM[@]}" --envoyer "$G1=seance/atelier/rep-1.yaml"
  "${SM[@]}" --attendre 120 -- '$VTAU/bin/python pod/atelier/balayer.py ajouter $SEANCE/atelier/rep-1.yaml'; echo "ajouter rep-1 : code $?"
  ID_T=$("${SM[@]}" -- '$VTAU/bin/python pod/atelier/balayer.py tourner' | tail -1); echo "tourner : $ID_T"
  # la seconde grille, ajoutée PENDANT le balayage (pendant son premier essai)
  for _ in $(seq 600); do [ -d "$WA/seance/atelier/essais" ] && break; sleep 1; done
  "${SM[@]}" --envoyer "$G2=seance/atelier/rep-2.yaml"
  "${SM[@]}" --attendre 120 -- '$VTAU/bin/python pod/atelier/balayer.py ajouter $SEANCE/atelier/rep-2.yaml'; echo "ajouter rep-2 (en cours) : code $?"
  # (P0-3) un service demandé à la main PENDANT le balayage : refusé par le verrou de la carte
  "${SM[@]}" --attendre 120 -- 'bash pod/atelier/servir.sh demarrer pod/atelier/configs/qualite-fp8.env'; echo "servir pendant le balayage : code $?"
  for _ in $(seq 2400); do [ -f "$WA/seance/atelier/commandes/$ID_T.code" ] && break; sleep 1; done
  echo "tourner fini : code $("${SM[@]}" --lire "seance/atelier/commandes/$ID_T.code")"
  "${SM[@]}" --attendre 900 -- 'bash pod/atelier/qualite_calme.sh pod/atelier/configs/qualite-fp8.env'; echo "qualité fp8 : code $?"
  "${SM[@]}" --attendre 900 -- 'bash pod/atelier/installer.sh'; echo "quantification : code $?"
  "${SM[@]}" --attendre 2400 -- '$VTAU/bin/python pod/atelier/balayer.py tourner'; echo "tourner (4 bits) : code $?"
  "${SM[@]}" --attendre 900 -- 'bash pod/atelier/qualite_calme.sh pod/atelier/configs/qualite-w4a16.env'; echo "qualité w4a16 : code $?"
  # (P0-4) la qualité du meilleur provisoire, mesurée avec SA configuration (pas celle d'une autre)
  "${SM[@]}" --attendre 900 -- 'M=$($VTAU/bin/python pod/atelier/balayer.py meilleure) && bash pod/atelier/qualite_calme.sh "$M"'; echo "qualité du meilleur : code $?"
  "${SM[@]}" --attendre 900 -- '$VTAU/bin/python pod/atelier/balayer.py temoin cloture'; echo "témoin de clôture : code $?"
  "${SM[@]}" --attendre 120 -- '$VTAU/bin/python pod/atelier/balayer.py tableau'; echo "tableau : code $?"
  "${SM[@]}" --fermer "fin de la répétition"
} > "$BASE/pilotage.log" 2>&1
wait "$MAC"; code_a=$?
tuer() { local p; for p in $(pgrep -P "$1" 2>/dev/null); do tuer "$p"; done; kill "$1" 2>/dev/null; }
for f in mcp.pid routeur.pid collecte.pid vllm.pid; do [ -f "$WA/$f" ] && tuer "$(cat "$WA/$f")"; done

"$PY" - "$BASE" "$code_a" <<'CONTROLE'
import glob, json, os, sys
COURTE = os.environ.get("X30_A_SEC_COURTE") == "1"
base, code_a = sys.argv[1], int(sys.argv[2])
M = os.path.join(base, "mac"); WA = os.path.join(base, "machine-a"); S = os.path.join(M, "a"); F = os.path.join(M, "a.finale", "seance")
lire = lambda *p: open(os.path.join(*p), errors="replace").read() if os.path.exists(os.path.join(*p)) else ""
existe = lambda *p: os.path.exists(os.path.join(*p))
def jl(*p):
    f = os.path.join(*p)
    return [json.loads(l) for l in open(f) if l.strip()] if os.path.exists(f) else []
args = lire(base, "faux-args.log").splitlines()
ok = []
def v(x, t): ok.append(bool(x)); print(("  OK    " if x else "  ÉCHEC ") + t)
print("\nCONTRÔLE DE LA RÉPÉTITION À SEC DE L'ATELIER ×30")
v("n'est pas du développement" in lire(base, "refus-1.log") and "code 3" in lire(base, "refus-1.log"), "refus : enregistrement qui n'est pas du développement")
v("--location" in lire(base, "refus-2.log") and "code 3" in lire(base, "refus-2.log") and not existe(M, "refus-2"), "refus : une vraie machine sans le fichier de la location")
v("instance déjà détruite" in lire(base, "refus-3.log") and "code 3" in lire(base, "refus-3.log")
  and lire(base, "location-lue.txt").strip() == "1|1794960000|1.9|3.4|vast 7 root@192.0.2.1 22",
  "le fichier de la location lu par /bin/bash 3.2 (sans document en ligne dans $( )) : instance détruite refusée, location valide lue")
t = lire(base, "tests.log")
v("code 0" in t and "OK" in t, "tests : règles de charge.x30, grille initiale, location --seance x30 (20 $, arrêt dur 19 $, fin de la machine dans l'onstart, garde), fin de la machine")
sl = lire(F, "seance.log") or lire(WA, "seance", "seance.log")
ech = json.load(open(os.path.join(WA, "seance", "echeance.json"))) if existe(WA, "seance", "echeance.json") else {}
v(ech.get("plafond_usd") == 20 and ech.get("arret_dur_usd") == 19 and abs(ech["fin_absolue"] - ech["debut_facturation"] - (20 - ech["stockage_usd"]) / ech["prix_h"] * 3600) < 2
  and ech["fin_seance"] == min(ech["fin_absolue"] - 1020, int(ech["debut_facturation"] + 19 / ech["prix_h"] * 3600)),
  f"budget : échéance absolue de 20 $ tout compris, arrêt dur à 19 $ (fin de l'atelier +{(ech.get('fin_seance', 0) - ech.get('debut_facturation', 0)) // 60} min)")
inst = json.load(open(os.path.join(WA, "seance", "atelier", "installation.json"))) if existe(WA, "seance", "atelier", "installation.json") else {}
q = inst.get("quantification") or {}
v(inst.get("fusion_ok") and inst.get("w4a16") and q.get("etat") == "fait" and (q.get("controle") or {}).get("ok")
  and (inst.get("calibration") or {}).get("partie") == "dev" and (inst.get("calibration") or {}).get("taches_de_test") == 0
  and "fusion : identique" in sl and "ATELIER OUVERT" in sl,
  f"installation : fusion vérifiée, quantification 4 bits (simulée) contrôlée (int4, groupes de 32, pack-quantized), calibration sur le développement seul ({(inst.get('calibration') or {}).get('echantillons')} échantillons)")
res = jl(WA, "seance", "atelier", "resultats.jsonl")
ess = [l for l in res if l.get("type") == "essai"]
par = {}
for e in ess:
    par.setdefault(e["config"], []).append(e)
v(len(par.get("t-fp8x2-mtp3", [])) >= 1 and par["t-fp8x2-mtp3"][0]["debit"] == 60 and len(par.get("w4x3-mps-mtp3", [])) >= 1,
  f"balayage : grille 1 jouée ({ {k: [(e['debit'], e['etat']) for e in x] for k, x in par.items()} })")
qf = os.path.getmtime(os.path.join(WA, "seance", "etapes", "quantification.fait")) if existe(WA, "seance", "etapes", "quantification.fait") else 1e18
v(COURTE or par.get("fp8x2-mps-mtp4") and min(e["t"] for e in par["fp8x2-mps-mtp4"]) > min(e["t"] for e in par["t-fp8x2-mtp3"])
  and max(e["t"] for e in par["fp8x2-mps-mtp4"]) < qf,
  "balayage : la grille ajoutée PENDANT le balayage est jouée à son tour, par le même balayage (avant la quantification)")
v(par.get("w4x3-mps-mtp3") and min(e["t"] for e in par["w4x3-mps-mtp3"]) > qf and "en attente de la quantification" in sl,
  "balayage : le 4 bits ATTEND la quantification (les FP8 passent avant), puis il est joué au balayage suivant")
ref = lire(WA, "seance", "atelier", "balayage", "fp8x3-trop", "etat").strip()
v(ref == "refuse" and "NE TIENT PAS" in sl and "fp8x3-trop" not in "".join(l for l in args if l.startswith("vllm serve")),
  "trois instances FP8 : la place calculée ne tient pas : refusée AVANT tout démarrage")
bases = [l for l in res if l.get("type") == "base"]
provs = [l for l in res if l.get("type") == "provisoire"]
ab = [l for l in res if l.get("type") == "abab"]
abe = sorted((e for e in ess if "-ab" in e["id"]), key=lambda e: e["t"])
v(bases and bases[0]["base"]["nature"] == "référence initiale" and bases[0]["base"]["config"] == "t-fp8x2-mtp3" and provs
  and all("rapport_a_la_base" in e for e in ess)
  and all(b["base"]["nature"] == "confirmée par A/B/A/B" for b in bases[1:])
  and len(bases) - 1 == sum(1 for a in ab if a["decision"]["verdict"] == "confirme"),
  f"base CONFIRMÉE (la référence initiale, puis seulement un A/B/A/B gagné) distincte du meilleur PROVISOIRE : "
  f"{[(b['base']['config'], b['base']['debit'], b['base']['nature']) for b in bases]} ; provisoires {[(p['provisoire']['config'], p['provisoire']['debit']) for p in provs]}")
# (contrôle corrigé le 18/11 : depuis la troisième relecture de Sol, un passage porte aussi son essai et son identité :
# [lettre, état, essai, identité] ; on lit la lettre, rien d'autre ne change)
# (protocole v10, § 2 point 1) l'ordre A/B/B/A, chaque paire au même trafic (manifestes comparés)
v((COURTE and not ab) or len(ab) == 1 and [x[0] for x in ab[0]["passages"]] == ["A", "B", "B", "A"] and len(abe) == 4
  and [e["config"] for e in abe] == [ab[0]["base"]["config"], ab[0]["candidat"], ab[0]["candidat"], ab[0]["base"]["config"]]
  and abe[0]["graine"] == abe[1]["graine"] and abe[2]["graine"] == abe[3]["graine"] and abe[0]["graine"] != abe[2]["graine"]
  and len({e["service_mesure"]["pret"] for e in abe}) == 4
  and len(ab[0]["decision"].get("trafic_des_paires") or []) == 2 and all(t_.get("identique") for t_ in ab[0]["decision"]["trafic_des_paires"]),
  f"A/B/B/A apparié : base, candidat, candidat, base ; une graine par paire, le même trafic vérifié ; un service relancé à chaque passage : {ab[0]['decision'].get('verdict') if ab else None}")
# (protocole v10, § 1 phases 1 et 7) le témoin d'ouverture (avant tout) et de clôture : même configuration, débit, graine, trafic
tem = [l for l in res if l.get("type") == "temoin"]
te_ = [e for e in ess if e.get("temoin")]
v([t_["moment"] for t_ in tem] == ["ouverture", "cloture"] and len(te_) == 2 and te_[0]["t"] <= min(e["t"] for e in ess)
  and te_[0]["graine"] == te_[1]["graine"] and te_[0]["debit"] == te_[1]["debit"] == 60 and (tem[1].get("trafic") or {}).get("identique")
  and (tem[1].get("comparaison") or {}).get("ecarts") is not None and "témoin de clôture : code 0" in lire(base, "pilotage.log")
  and "témoin ouverture" in lire(F, "resume.txt"),
  f"témoins : ouverture avant tout, clôture à la fin, même débit, même graine, même trafic ; écarts {(tem[-1].get('comparaison') or {}).get('ecarts') if tem else None}")
classes = {"tenu", "sature", "chauffe_insuffisante", "observation_interrompue"}
v(ess and all(e["etat"] in classes for e in ess) and all((e.get("service_mesure") or {}).get("empreinte") and (e.get("service_mesure") or {}).get("modele")
                                                        and (e.get("service_mesure") or {}).get("commit") for e in ess),
  f"chaque essai classé (tenu, saturé, chauffe insuffisante, observation interrompue : {sorted({e['etat'] for e in ess})}) et porte "
  f"l'empreinte du service mesuré (configuration, pids, modèle, commit)")
v("servir pendant le balayage : code 3" in lire(base, "pilotage.log") and "servir : REFUS : la carte est prise par balayer" in sl,
  "verrou unique de la carte : un service demandé à la main pendant le balayage est refusé")
v(existe(WA, "seance", "atelier", "qualite", "budget-robots.json"),
  "robots : le registre des réservations (coût maximal réservé avant chaque appel) ouvert par la qualité au calme")
# (contrôle corrigé le 18/11 : le faux vLLM écrit aussi « vllm serve (environnement) VLLM_USE_SIMPLE_KV_OFFLOAD=1 », une
# ligne par instance, qui n'est pas une ligne de commande ; elle est maintenant comptée à part : une par instance, exigée)
env_ = [l for l in args if l.startswith("vllm serve (environnement) VLLM_USE_SIMPLE_KV_OFFLOAD")]   # (19/11) les autres variables à part
sv = [l for l in args if l.startswith("vllm serve ") and not l.startswith("vllm serve (environnement)")]
v(sv and len(env_) == len(sv) and all("VLLM_USE_SIMPLE_KV_OFFLOAD=1" in l for l in env_),
  f"service : le connecteur simple de l'hôte (VLLM_USE_SIMPLE_KV_OFFLOAD=1, la v9) reçu par chaque instance ({len(env_)}/{len(sv)})")
w4 = [l for l in sv if "w4a16" in l]
fp = [l for l in sv if "distille " in l + " " and "w4a16" not in l]
v(w4 and all("--quantization" not in l for l in w4) and sum(1 for l in w4 if "--gpu-memory-utilization 0.313" in l and "--kv-offloading-size 133" in l) >= 3
  and fp and all("--quantization fp8" in l for l in fp)
  and all("--enable-logging-iteration-details" in l and "--cudagraph-metrics" in l and "outils_figes.jinja" in l for l in sv),
  f"service : le 4 bits sans --quantization (compressed-tensors), 3 × 0,313 de la carte, 133 Gio d'hôte chacune ; le FP8 à la volée ; durée de chaque pas partout ({len(sv)} instances)")
pl = [json.load(open(f)) for f in glob.glob(os.path.join(WA, "seance", "atelier", "services", "*", "place.json"))]
v(any(p["n"] == 3 and p["poids"] == "w4a16" and p["tient"] for p in pl) and "PLACE MÉMOIRE calculée" in sl,
  "place mémoire calculée et journalisée avant chaque démarrage (poids, activation, graphes, cache par instance)")
v("MPS : non" not in sl and "démon MPS lancé" in sl and "clients M+C" in sl and "service arrêté (processus, ports, mémoire de la carte et démon MPS vérifiés)" in sl,
  "MPS : démon lancé pour les configurations MPS, instances clientes M+C vérifiées, arrêts vérifiés (mémoire, ports, démon)")
e0 = json.load(open(os.path.join(par["t-fp8x2-mtp3"][0]["dossier"], "essai.json"))) if par.get("t-fp8x2-mtp3") and existe(par["t-fp8x2-mtp3"][0]["dossier"], "essai.json") else {}
pas = (e0.get("pas") or {}).get("instances") or {}
gen = next((l for l in jl(par["t-fp8x2-mtp3"][0]["dossier"], "journal.jsonl") if l.get("type") == "seance"), {}) if par.get("t-fp8x2-mtp3") else {}
v(e0 and e0.get("verdict") and len(pas) == 2 and all((x.get("pas") or 0) > 0 for x in pas.values()) and e0.get("tokens")
  and ((gen.get("robot") or {}).get("generateur") or {}).get("travailleurs") == 4 and e0["profils"].get("pyspy"),
  f"essai : verdict, durée et période des pas par instance ({[x.get('periode_ms_p50') for x in pas.values()]} ms), tokens/s, générateur en 4 travailleurs, py-spy dump --native au milieu de la fenêtre")
C = os.path.join(WA, "seance", "collecte")
v(jl(C, "processus.jsonl") and glob.glob(os.path.join(C, "metrics-brut-i*.prom.gz")) and existe(WA, "seance", "atelier", "carte.json"),
  "observabilité : collecte continue (processus, CPU), /metrics brut compressé, la carte avant tout")
# (deuxième relecture de Sol, P0-3 et P0-4) un rapport par empreinte complète du service ; à sec, le faux agent rate tout :
# le verdict honnête est « invalide » (jamais « tenue »)
QD = os.path.join(WA, "seance", "atelier", "qualite")
ref_ = lire(QD, "reference").strip()
cmp_ = {os.path.basename(os.path.dirname(f_)): json.load(open(f_)) for f_ in glob.glob(os.path.join(QD, "*", "comparaison.json"))}
noms_ = {os.path.basename(os.path.dirname(f_)): json.load(open(f_)).get("nom") for f_ in glob.glob(os.path.join(QD, "*", "cle.json"))}
v(ref_ and ref_ in cmp_ and len(cmp_) >= 2 and all(c_["verdict"] == "invalide" and not c_["tenue"] for c_ in cmp_.values())
  and set(noms_.values()) >= {"qualite-fp8", "qualite-w4a16"},
  f"qualité au calme : un rapport par empreinte de service ({sorted(noms_.values())}), comparé à la référence FP8 ; verdicts {sorted({c_['verdict'] for c_ in cmp_.values()})} (le faux agent rate tout : invalide)")
rj = json.load(open(os.path.join(F, "resume.json"))) if existe(F, "resume.json") else {}
rt = lire(F, "resume.txt")
v(rj.get("lignes") and all(k in rj["lignes"][0] for k in ("tenu_par_min", "x", "cout_carte_1000_usd", "qualite")) and "CONCLUSION" in rt
  and ("×30 atteignable" in rt or "×30 non atteint" in rt) and "le rejeu ne valide jamais la qualité" in rt,
  f"sortie : resume.json et resume.txt (débit tenu, ×N, coût par 1 000 conversations, qualité, conclusion) : {(rj.get('conclusion') or {}).get('texte')}")
fl = lire(WA, "fin", "fin.log")
v(code_a == 0 and lire(WA, "fin", "action").strip() == "destruction" and "preuve reconnue" in fl and fl.index("ARCHIVE publiée") < fl.index("preuve reconnue")
  and "la machine s'est détruite d'elle-même après la preuve" in lire(M, "a.log") and existe(M, "a.finale", "seance", "resume.txt"),
  f"fin (code {code_a}) : fermeture demandée ⇒ instances arrêtées, archive publiée par la machine, copiée et vérifiée par le Mac, preuve liée, puis seulement la destruction, par la machine")
v('copie de l\'archive : {"ok": true' in lire(M, "a.log") and "preuve_jusqu_a" in lire(WA, "fin", "archive.json"),
  "archive finale sur un lien lent (200 Ko/s) : tentatives dimensionnées sur le débit mesuré, reprenables, dans la fenêtre de preuve publiée par la machine")
v("FERMETURE DE L'ATELIER : fermeture demandée" in sl and (json.load(open(os.path.join(M, "a-trafic.json")))["octets"] if existe(M, "a-trafic.json") else 0) > 0,
  "pilotage : chaque lecture comptée dans le compteur de trafic montant de la séance ; fermeture par sur-machine.sh --fermer")
pt = json.load(open(os.path.join(WA, "seance", "atelier", "ptrace.json"))) if existe(WA, "seance", "atelier", "ptrace.json") else {}
v(pt.get("etranger") is False and pt.get("parent") is True and "PTRACE : py-spy sur un processus étranger : REFUSÉ" in sl,
  "ptrace vérifié au démarrage, journalisé : étranger refusé (comme Vast), parent permis")
pp_ = [l for l in args if l.startswith("py-spy record --subprocesses --native") and " -- bash " in l]
# (contrôle corrigé le 18/11 : l'A/B/A/B relance la configuration à chaque passage : deux py-spy par service, plus seulement deux)
v(COURTE or len(pp_) >= 2 and len(pp_) % 2 == 0 and glob.glob(os.path.join(WA, "seance", "atelier", "services", "fp8x2-mps-mtp4-*", "service-1", "pyspy-parent.raw"))
  and "py-spy parent : échantillons écrits" in sl and par.get("fp8x2-mps-mtp4"),
  f"PYSPY_PARENT=1 : py-spy parent de chaque instance ({len(pp_)}), échantillons écrits à l'arrêt, arbre arrêté et vérifié")
print("RÉSULTAT :", "réussi" if all(ok) else "ÉCHEC", f"({sum(ok)}/{len(ok)})", "·", base)
sys.exit(0 if all(ok) else 1)
CONTROLE
