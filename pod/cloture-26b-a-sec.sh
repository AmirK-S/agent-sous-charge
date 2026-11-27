#!/usr/bin/env bash
# Répétition à sec de la clôture v9 sur le Mac, avec les commandes exactes (pod/cloture-26b-mac.sh → pod/essai-h100-mac.sh
# → pod/cloture-26b.sh) : faux vLLM (deux instances, chacune avec un faux « VLLM::EngineCore » et, avec
# --api-server-count 2, deux faux « VLLM::APIServer_k », comme les titres de processus de vLLM 0.32), faux nsys, faux
# py-spy, vrai routeur (--mesures), vraie collecte continue, vrai générateur en rejeu (--gel-gc), un faux adaptateur
# (fusion simulée) et un petit enregistrement fait ici (16 conversations, robots scriptés : **aucune API payante**).
# Le déroulé RÉDUIT du 17/11 soir (6 $ : le diagnostic D, puis le bras MPS ; ni criblage ni comparaison). Durées réduites
# (G_REF 60/min : le Mac est partagé ; chauffe 90 s ; fenêtre 90 s ; captures nsys de 3 s ; montée 69 → 80 → 91).
# 1. Quatre refus côté Mac : enregistrement absent ; enregistrement qui n'est pas du développement ; vraie machine sans
#    l'heure de la location ; budget épuisé depuis la location.
# 2. Le Mac coupé au démarrage, avant tout SSH (louer_vast.py contre une fausse API de Vast, tests de charge/tests) : la
#    fin de la machine part dans l'onstart et l'ARRÊTE à l'échéance ; la garde du Mac ne détruit jamais ; la fin de la
#    machine (producteurs arrêtés, archive atomique, destruction seulement sur preuve liée, preuve périmée refusée).
#    La séance T : le téléchargement des poids figé : arrêt immédiat pendant l'installation.
#    Le Mac coupé 100 s en plein palier : ce qui manque est conservé sur la machine ; le Mac coupé à l'échéance : la
#    machine archive et s'ARRÊTE ; chaque séance finit par archive, copie vérifiée, preuve liée, destruction par la machine.
#    Un arrêt côté machine avant tout service : enregistrement d'une autre empreinte.
# 3. La séance I : l'instrument déclaré à réparer (seuil de 1 µs) : ARRÊT IMMÉDIAT au premier palier : ni montée, ni nsys,
#    ni MPS ; py-spy refusé (ptrace) : la séance continue sans échantillons Python.
# 4. La séance P : le diagnostic (sans profilage, profilé, montée jusqu'au premier échec, nsys des deux instances exporté
#    en SQLite : les moteurs ALTERNENT sans MPS), puis le bras MPS (démon démarré, instances clientes « M+C », même 328 et
#    même montée, capture nsys : les moteurs se RECOUVRENT), puis une instance seule à la moitié du débit (le coût du
#    partage) ; les mesures directes de l'analyse v9 (§ 8) : la carte avant tout (nvidia-smi -q), la durée de chaque pas
#    des deux instances (crochets dans le faux vLLM, absents au palier sans profilage), le détail de chaque requête
#    (routeur et vLLM joints), py-spy dump --native du frontal et du moteur, DCGM absent dit ; le générateur en 4
#    travailleurs ; criblage et comparaison jamais lancés.
# 5. La séance S : reprise de P au bras MPS (copie de sa machine), le démon MPS refusé (comme un conteneur sans droits) :
#    « MPS indisponible », la séance finit sans échec, le diagnostic n'est pas rejoué.
#   bash pod/cloture-26b-a-sec.sh          # environ 50 min ; code 0 = tout passe
set -uo pipefail
DEPOT="$(cd "$(dirname "$0")/.." && pwd)"
# shellcheck source=verrou-a-sec.sh
source "$DEPOT/pod/verrou-a-sec.sh"; prendre_verrou_a_sec cloture-26b-a-sec
BASE="$HOME/.cache/agent-sous-charge/a-sec-cloture/$(date +%Y%m%d-%H%M%S)"
machine() { mkdir -p "$1/venv/bin"; for o in vllm hf nsys py-spy nvidia-cuda-mps-control; do ln -sf "$DEPOT/pod/a-sec-h100/$o" "$1/venv/bin/$o"; done
            printf 'export PATH="%s/venv/bin:$PATH"\n' "$1" > "$1/venv/bin/activate"; }
GIO=1073741824
VTAU="$HOME/.cache/agent-sous-charge/venv-tau"; PY="$VTAU/bin/python"
export A_SEC=1 VTAU CARTE=simulee PY_MAC=python3 PY_TAU="$PY"
export FAUX_DEPOT="$DEPOT" FAUX_ARGS="$BASE/faux-args.log" VLLM_CACHE_ROOT="$BASE/vllm-cache"
export DEST_RACINE="$BASE/mac" SHM_LIBRE_OCTETS=$((300 * GIO)) MEMOIRE_OCTETS=$((684 * GIO))
export G_REF=60 BAS=48 CHAUFFE_MIN_S=60 CHAUFFE_MAX_S=60 STABILITE_S=20 FENETRE_S=60 VIDAGE_MAX_S=90 VIDAGE_COURT_S=20
export ATTENTE_PREUVE_S=300 GRACE_S=120   # la fin de la machine, à sec (charge/pod/fin_machine.sh en simulation)
export NSYS_CHAUFFE_S=20 NSYS_FENETRE_S=20 NSYS_DUREE_S=3 FENETRE_A_S=40 N_PAIRES=1 FACTEUR_REFLEXION=0.12 ARRET_P95_S=15
export PYSPY_PERIODE_S=120 PYSPY_DUREE_S=2 PYSPY_FENETRE_S=4 SMI_MS=1000
export EST_PALIER_MIN=3 EST_COURT_MIN=2 EST_NSYS_MIN=1 EST_SERVICE_MIN=1 EST_PALIER_A_MIN=3 MARGE_FIN_MIN=2
export PORT_VLLM=8600 PORT_MCP=9665
export CLOTURE_MONTEE_MAX=0 SMI_MPS="$DEPOT/pod/a-sec-h100/faux-smi-mps" SMI_Q="$DEPOT/pod/a-sec-h100/faux-smi-mps" MPS_DIR="$BASE/mps"
mkdir -p "$DEST_RACINE" "$BASE/distillation/entrainement" "$BASE/enreg" "$BASE/enreg-test"
echo "Répétition à sec de la clôture v9 · sortie $BASE"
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
clo() { bash "$DEPOT/pod/cloture-26b-mac.sh" --adaptateur "$AD" "$@"; }

echo "== quatre refus côté Mac"
clo --a-sec "$BASE/jamais" --nom refus-1 --enregistrement "$BASE/absent" > "$BASE/refus-1.log" 2>&1; echo "code $?" >> "$BASE/refus-1.log"
clo --a-sec "$BASE/jamais" --nom refus-2 --enregistrement "$BASE/enreg-test" > "$BASE/refus-2.log" 2>&1; echo "code $?" >> "$BASE/refus-2.log"
# le budget : une vraie machine sans l'heure de la location, et une location trop ancienne (budget épuisé)
clo --machine "vast 1 root@192.0.2.1 22" --nom refus-3 --enregistrement "$BASE/enreg" --prix-h 1.9 > "$BASE/refus-3.log" 2>&1; echo "code $?" >> "$BASE/refus-3.log"
clo --a-sec "$BASE/jamais" --nom refus-4 --enregistrement "$BASE/enreg" --debut-facturation 1000 --prix-h 1.9 > "$BASE/refus-4.log" 2>&1; echo "code $?" >> "$BASE/refus-4.log"

echo "== le Mac coupé au démarrage, avant tout SSH : la fin de la machine (onstart) et la garde du Mac (fausse API de Vast)"
( cd "$DEPOT" && PYTHONPATH="$DEPOT" "$PY" -W ignore -m unittest -v charge.tests.test_louer_vast.TestLouerVast.test_cloture_fin_de_la_machine_armee_au_demarrage \
    charge.tests.test_louer_vast.TestLouerVast.test_cloture_garde_ne_detruit_jamais_arrete_une_instance_muette \
    charge.tests.test_louer_vast.TestLouerVast.test_cloture_garde_s_efface_quand_la_machine_se_detruit \
    charge.tests.test_louer_vast.TestLouerVast.test_cloture_trafic_inconnu_ou_trop_cher charge.tests.test_fin_machine ) > "$BASE/garde.log" 2>&1
echo "code $?" >> "$BASE/garde.log"

echo "== la séance T : le téléchargement des poids figé pendant l'installation"
machine "$BASE/machine-t"
VARS_EN_PLUS="FAUX_HF_FIGE=1 TELECHARGEMENT_FIGE_S=6 TELECHARGEMENT_PERIODE_S=1" clo --a-sec "$BASE/machine-t" --nom t --periode 5 --enregistrement "$BASE/enreg" > "$BASE/t.log" 2>&1
echo "code $?" >> "$BASE/t.log"

echo "== un arrêt côté machine : enregistrement d'une autre empreinte"
machine "$BASE/machine-m1"
VARS_EN_PLUS="ENREG_SHA256=$(printf '0%.0s' $(seq 64))" clo --a-sec "$BASE/machine-m1" --nom m1 --periode 5 --enregistrement "$BASE/enreg" > "$BASE/m1.log" 2>&1
echo "code $?" >> "$BASE/m1.log"

echo "== la séance I : instrument à réparer, py-spy refusé"
machine "$BASE/machine-i"
CLOTURE_RETARD_P99_MAX_S=0.000001 FAUX_PYSPY_REFUS=1 clo --a-sec "$BASE/machine-i" --nom i --periode 5 --enregistrement "$BASE/enreg" > "$BASE/i.log" 2>&1
code_i=$?

echo "== la séance P : le diagnostic, puis le bras MPS (démon présent)"
WP="$BASE/machine-p"; machine "$WP"
# le Mac coupé en plein palier (100 s, au palier profilé) : ce qui manquerait si la machine disparaissait à cet instant
COUPE="$BASE/coupure-p"
( for _ in $(seq 5400); do [ -d "$WP/seance/diagnostic/haut-60" ] && break; sleep 1; done
  sleep 100
  "$PY" - "$WP/seance" "$BASE/mac/p" "$BASE/coupure.json" <<'INSTANT'
import json, os, sys, time
def etat(r):
    out = {}
    for d, _, fs in os.walk(r):
        for f in fs:
            q = os.path.join(d, f)
            try:
                st = os.stat(q)
                out[os.path.relpath(q, r)] = [st.st_size, st.st_mtime]
            except OSError:
                pass
    return out
json.dump({"t": time.time(), "machine": etat(sys.argv[1]), "mac": etat(sys.argv[2])}, open(sys.argv[3], "w"))
INSTANT
  touch "$COUPE"; sleep 100; rm -f "$COUPE" ) > /dev/null 2>&1 &
COUPEUR=$!
COUPURE="$COUPE" CLOTURE_RETARD_P99_MAX_S=5 clo --a-sec "$WP" --nom p --periode 60 --enregistrement "$BASE/enreg" > "$BASE/p.log" 2>&1
code_p=$?
kill "$COUPEUR" 2>/dev/null; rm -f "$COUPE"

echo "== le Mac coupé à l'échéance : la machine archive et s'ARRÊTE (aucune preuve), jamais détruite"
WX="$BASE/machine-x"; mkdir -p "$WX"; cp -R "$WP/seance" "$WX/seance"
W="$WX" FIN_ABSOLUE_EPOCH=$(( $(date +%s) + 3 )) SIMULATION=1 ID_INSTANCE=a-sec ATTENTE_PREUVE_S=5 MARGE_S=0 PERIODE_S=0.5 PERIODE_PREUVE_S=0.5 \
  bash "$DEPOT/charge/pod/fin_machine.sh" > /dev/null 2>&1

echo "== la séance S : reprise de P au bras MPS, démon MPS refusé (MPS indisponible)"
WM="$BASE/machine-m"; cp -R "$WP" "$WM"
rm -f "$WM/seance/FIN" "$WM/seance/COPIE_OK" "$WM/seance.pid" "$WM/minuterie.pid" "$WM/seance/minuterie-suppression" "$WM/seance/mps.json" \
      "$WM/seance/resume.json" "$WM/seance/resume.txt"
rm -f "$WM"/seance/etapes/etape-m.* "$WM"/seance/etapes/m-*; rm -rf "$WM/seance/mps"
rm -f "$WM"/fin/action "$WM"/fin/pid "$WM"/fin/archive.json "$WM"/fin/demande-fin "$WM"/fin/arretee   # preuve.txt de P gardée
REGLAGES_NEUFS=1 CLOTURE_RETARD_P99_MAX_S=5 FAUX_MPS_ABSENT=1 clo --a-sec "$WM" --nom m --periode 5 --enregistrement "$BASE/enreg" --etapes M > "$BASE/m.log" 2>&1
code_m=$?
tuer() { local p; for p in $(pgrep -P "$1" 2>/dev/null); do tuer "$p"; done; kill "$1" 2>/dev/null; }
for x in i p m m1 t; do for f in minuterie.pid mcp.pid routeur.pid collecte.pid; do [ -f "$BASE/machine-$x/$f" ] && tuer "$(cat "$BASE/machine-$x/$f")"; done; done
pkill -P $$ sleep 2>/dev/null

"$PY" - "$BASE" "$code_i" "$code_p" "$code_m" <<'CONTROLE'
import glob, gzip, json, os, sys
sys.path.insert(0, os.environ["FAUX_DEPOT"])
from charge import cloture as c
base, code_i, code_p, code_m = sys.argv[1], int(sys.argv[2]), int(sys.argv[3]), int(sys.argv[4])
M = os.path.join(base, "mac")
lire = lambda *p: open(os.path.join(*p), errors="replace").read() if os.path.exists(os.path.join(*p)) else ""
existe = lambda *p: os.path.exists(os.path.join(*p))
args = lire(base, "faux-args.log").splitlines()
ok = []
def v(x, t): ok.append(bool(x)); print(("  OK    " if x else "  ÉCHEC ") + t)
def services(x):
    return [l for l in args if l.startswith("vllm serve ") and f"/machine-{x}/" in l]
def jl(*p):
    f = os.path.join(*p)
    return [json.loads(l) for l in open(f)] if os.path.exists(f) else []
print("\nCONTRÔLE DE LA RÉPÉTITION À SEC DE LA CLÔTURE V9")
v("REFUS : enregistrement absent" in lire(base, "refus-1.log") and "code 3" in lire(base, "refus-1.log"), "refus : enregistrement absent")
v("n'est pas du développement" in lire(base, "refus-2.log") and "code 3" in lire(base, "refus-2.log"), "refus : enregistrement qui n'est pas du développement")
v("--location" in lire(base, "refus-3.log") and "code 3" in lire(base, "refus-3.log") and not existe(M, "refus-3"),
  "refus : une vraie machine sans le fichier de la location (heure d'avant la création, prix, trafic, garde)")
v("ne laisse que" in lire(base, "refus-4.log") and "code 3" in lire(base, "refus-4.log"), "refus : budget (arrêt dur à 5 $) épuisé depuis la location")
g = lire(base, "garde.log")
import re as _re
_n = int((_re.search(r"Ran (\d+) tests", g) or [0, 0])[1])
# (le nombre de tests n'est plus figé : 10 jusqu'à d054d06, 12 depuis 646d839 ; TOUS ceux lancés doivent passer)
v("code 0" in g and _n >= 12 and g.count(" ... ok") == _n,
  "le Mac coupé au démarrage avant tout SSH : la fin de la machine part dans l'onstart de la création et l'ARRÊTE à l'échéance ; "
  "la garde du Mac ne détruit jamais (elle arrête une instance muette après l'échéance) ; la fin de la machine : producteurs arrêtés, "
  "archive atomique, destruction seulement sur preuve liée, preuve d'une autre exécution refusée, archive gardée au redémarrage")
def fin_par_machine(W, mac_log):
    j_ = lire(W, "fin", "fin.log")
    return (lire(W, "fin", "action").strip() == "destruction" and "preuve reconnue" in j_ and "DESTRUCTION" in j_
            and j_.index("ARCHIVE publiée") < j_.index("preuve reconnue") < j_.index("DESTRUCTION")
            and "la machine s'est détruite d'elle-même après la preuve" in lire(M, mac_log))
jt = lire(base, "machine-t", "seance", "seance.log")
v("ARRÊT IMMÉDIAT : téléchargement figé" in jt and not services("t") and fin_par_machine(os.path.join(base, "machine-t"), "t.log"),
  "T : téléchargement figé pendant l'installation : arrêt immédiat (surveillé pendant qu'il tourne), rien servi ; la machine archive, "
  "le Mac vérifie et prouve, la machine se détruit")
j = lire(base, "machine-m1", "seance", "seance.log")
v("ARRÊT : enregistrement absent ou d'une autre empreinte" in j and not services("m1") and fin_par_machine(os.path.join(base, "machine-m1"), "m1.log"),
  "arrêt avant tout service : enregistrement d'une autre empreinte ; archive, preuve, destruction par la machine elle-même")
def jamais_crible(S, j):
    return ("criblage : candidats" not in j and "COMPARAISON" not in j and not (existe(S, "criblage") and os.listdir(os.path.join(S, "criblage")))
            and not existe(S, "comparaison") and not existe(S, "criblage.json"))
# ---------------------------------------------------------------- I
SI = os.path.join(M, "i"); ji = lire(SI, "seance.log")
inst = json.load(open(os.path.join(SI, "instrument.json"))) if existe(SI, "instrument.json") else {}
eti = json.load(open(os.path.join(SI, "resume.json"))).get("etats", {}) if existe(SI, "resume.json") else {}
v(code_i == 0 and inst and not inst["ok"] and "ARRÊT IMMÉDIAT : instrument à réparer au premier palier" in ji
  and not glob.glob(os.path.join(SI, "diagnostic", "seuil-*")) and not glob.glob(os.path.join(SI, "diagnostic", "nsys-*"))
  and not glob.glob(os.path.join(SI, "diagnostic", "haut-*")) and "MPS : non joué" in ji and eti.get("etape-d") == "incompatible"
  and eti.get("etape-m") == "incompatible" and jamais_crible(SI, ji),
  "I : instrument à réparer au premier palier : arrêt immédiat (ni montée, ni nsys, ni MPS, ni criblage)")
v("py-spy : refusé sur le cœur moteur" in ji and existe(SI, "diagnostic.json"), "I : py-spy refusé (ptrace) : la séance continue, diagnostic écrit")
# ---------------------------------------------------------------- P
SP = os.path.join(M, "p"); jp = lire(SP, "seance.log"); D = os.path.join(SP, "diagnostic"); MD = os.path.join(SP, "mps")
pr_ = json.load(open(os.path.join(M, "p-copie-verifiee.json"))) if existe(M, "p-copie-verifiee.json") else {}
ex_p = lire(SP, "execution").strip()
v(code_p == 0 and fin_par_machine(os.path.join(base, "machine-p"), "p.log") and pr_.get("execution") == ex_p
  and existe(M, "p.finale", "seance", "resume.txt") and "DELETE" not in lire(M, "p.log"),
  f"P finie (code {code_p}) : fin normale ⇒ archive publiée, copiée et vérifiée par le Mac, preuve liée (exécution {ex_p}), puis "
  f"seulement la destruction, par la machine ; le Mac ne détruit rien")
ech = json.load(open(os.path.join(SP, "echeance.json"))) if existe(SP, "echeance.json") else {}
_bud = float(next(l.split("=", 1)[1] for l in open(os.path.join(os.environ["FAUX_DEPOT"], "pod", "budget-cloture.env")) if l.startswith("BUDGET_CLOTURE_USD=")))
v(ech.get("fin_absolue") and abs(ech["fin_absolue"] - ech["debut_facturation"] - (_bud - 0.2) / 1.94 * 3600) < 2
  and ech["fin_seance"] == min(ech["fin_absolue"] - 600 - 120 - 300, int(ech["debut_facturation"] + (_bud - 1) / 1.94 * 3600))
  and ech.get("debut_minuterie") and f"échéance {ech['fin_absolue']}," in lire(base, "machine-p", "fin", "fin.log"),
  f"P : budget de {_bud:g} $ en échéance absolue, arrêt dur à {_bud - 1:g} $ (fin de séance +{(ech.get('fin_seance', 0) - ech.get('debut_facturation', 0)) // 60} min), portée par la fin de la machine")
sp = services("p")
def conforme(l, k=3):
    return ("/gemma-4-26B-A4B-distille " in l and "--quantization fp8" in l and "outils_figes.jinja" in l and f'"num_speculative_tokens":{k}' in l
            and "--prefix-cache-retention-interval 32" in l and "--kv-offloading-size 200" in l and "--gpu-memory-utilization 0.47" in l
            and "--max-num-seqs 64" in l and "--stream-interval 4" in l and "--prefix-caching-hash-algo xxhash" in l and "--enable-prompt-tokens-details" in l)
v(len(sp) >= 2 and all(conforme(l) and "--max-num-batched-tokens 4096" in l and "--api-server-count" not in l for l in sp),
  f"P : toutes les instances ({len(sp)}) servies comme la finale v9 (distillé, FP8, MTP 3, gabarit actuel, rétention 32, 4 096 × 64, 0,47, hôte 200 Gio, xxhash)")
sans = jl(D, "sans-profil-60", "journal.jsonl")
gen = (next((l for l in sans if l.get("type") == "seance"), {}).get("robot") or {}).get("generateur") or {}
v(sans and sans[0].get("type") == "seance" and not any(l.get("src") == "processus" for l in sans) and sum(1 for l in sans if l.get("type") == "gc_gele") == 5
  and gen.get("travailleurs") == 4 and any(l.get("type") == "conversation" for l in sans),
  f"P : palier sans profilage : l'en-tête d'abord, pas de détail des processus ; générateur en 4 travailleurs ({gen.get('boucle')}), tas gelés")
haut = jl(D, "haut-60", "journal.jsonl")
pr = [l for l in haut if l.get("src") == "processus"]
noms = {p["nom"] for l in pr for p in l["procs"]}
v({"moteur_1", "moteur_2", "api_1", "api_2", "routeur"} <= noms and all("cout_releve_ms" in l for l in pr) and "coût de l'instrumentation" in jp,
  f"P : 328 (ici 60) profilé : chaque processus de vLLM relevé ({sorted(noms)}), coût de la collecte mesuré")
C = os.path.join(SP, "collecte")
cp = jl(C, "processus.jsonl"); ci = jl(C, "instances.jsonl"); ps = jl(C, "pyspy.jsonl")
nomsc = {p.get("nom") for l in cp for p in l["procs"]}
fils_ok = sys.platform == "darwin" or any(p.get("par_fil") for l in cp for p in l["procs"])
# (les /metrics bruts sont des artefacts lourds : depuis 75444fc ils ne partent pas en continu, ils arrivent avec l'archive)
v({"moteur_1", "api_1", "routeur", "collecte"} <= nomsc and fils_ok and glob.glob(os.path.join(M, "p.finale", "seance", "collecte", "metrics-brut-i*.prom.gz")),
  f"P : collecte continue : processus, CPU par fil (sauf sur macOS, qui refuse les fils d'un autre processus), /metrics brut compressé (dans l'archive)")
nat = [l for l in ps if l.get("natif") and l.get("resume")]
v(nat and all(l["cible"].startswith("moteur") for l in nat) and any((l["resume"].get("feuille_native") or 0) > 0 for l in nat)
  and any(l.startswith("py-spy record") and " --native " in l + " " for l in args),
  f"P : py-spy --native sur les cœurs moteurs au cœur des fenêtres ({len(nat)} échantillons : Python ou code natif)")
from charge.mise_au_point import lire_grille
attendu = [60] + c.montee_temoin(60, 0)
def montee_ok(gr):
    d_ = [x for x, _ in gr]
    if not gr or d_[0] != 60:
        return False
    if gr[0][1] != "valide":                      # le premier palier rejeté (Mac chargé) : une descente, une seule
        return d_[1:] in ([57], [])
    # la montée s'arrête au premier échec, ou au bout de la liste
    return d_ == attendu[:len(d_)] and (gr[-1][1] != "valide" or d_ == attendu) and all(e == "valide" for _, e in gr[:-1])
gr = lire_grille(os.path.join(D, "temoin-grille.txt"))
v(montee_ok(gr), f"P : montée 60 → 69 → 80 → 91 jusqu'au premier échec : {gr}")
ns = {x for l in args if l.startswith("nsys launch") and "--trace=cuda,nvtx" in l and "/machine-p/" in l for x in ("cloture1", "cloture2") if f"--session-new={x} " in l}
ex = [l for l in args if l.startswith("nsys export --type sqlite") and "/machine-p/" in l]
v(ns == {"cloture1", "cloture2"} and len(ex) >= 6, f"P : les DEUX instances sous nsys, captures exportées en SQLite ({len(ex)} exports)")
trd = [json.load(open(f)) for f in glob.glob(os.path.join(D, "nsys-*", "trous.json"))]
v(len(trd) == 2 and all(x.get("horloge_commune") and x["traces"] == 2 and x["part_recouvrement"] == 0.0 and x["part_occupee"] > 0.95 for x in trd),
  f"P : sans MPS, vraies bornes et horloge commune : les deux moteurs ALTERNENT (recouvrement {[x.get('part_recouvrement') for x in trd]})")
dg = json.load(open(os.path.join(SP, "diagnostic.json"))) if existe(SP, "diagnostic.json") else {}
vh = dg.get("verdict_haut") or {}
v(dg.get("haut", {}).get("decomposition", {}).get("postes") and vh.get("limite") and any("alternent" in x for x in vh.get("signaux") or []),
  f"P : diagnostic : où va le temps (approximation), qui limite ({vh.get('limite')}), signal d'alternance des moteurs")
v("MPS : démon lancé" in jp and "MPS : les instances passent par le serveur MPS (2 clients M+C" in jp
  and any(l.startswith("nvidia-cuda-mps-control -d") for l in args) and "client MPS" in lire(SP, "services-mps", "service", "vllm.log")
  and "MPS : démon arrêté (vérifié)" in jp and not existe(base, "mps", "mps-pipe", "faux-demon")
  and [l for l in args if l.startswith("nvidia-cuda-mps-control")]
  and all(l.endswith("(CUDA_MPS_PIPE_DIRECTORY=" + os.path.join(base, "mps", "mps-pipe") + ")") for l in args if l.startswith("nvidia-cuda-mps-control")),
  "P : bras MPS : instances arrêtées, démon lancé dans le shell principal (le répertoire de tubes reçu par les instances), clientes M+C, démon arrêté et vérifié")
gm = lire_grille(os.path.join(MD, "temoin-grille.txt"))
v(montee_ok(gm), f"P : bras MPS : le même 60 et la même montée : {gm}")
trm = [json.load(open(f)) for f in glob.glob(os.path.join(MD, "nsys-*", "trous.json"))]
v(len(trm) == 1 and trm[0].get("horloge_commune") and trm[0]["part_recouvrement"] > 0.5,
  f"P : sous MPS, les deux moteurs se RECOUVRENT sur la carte (recouvrement {[x.get('part_recouvrement') for x in trm]})")
mj = json.load(open(os.path.join(SP, "mps.json"))) if existe(SP, "mps.json") else {}
v(mj.get("etat") == "joue" and mj.get("sans_mps", {}).get("nsys") and mj.get("mps", {}).get("nsys") and "MPS AIDE-T-IL ?" in jp,
  f"P : MPS aide-t-il ? genou {mj.get('sans_mps', {}).get('genou')} → {mj.get('mps', {}).get('genou')}, gain {mj.get('gain_au_genou')}")
# ---- les mesures directes de l'analyse v9 (§ 8)
v(sp and all("--enable-logging-iteration-details" in l and "--cudagraph-metrics" in l for l in sp),
  "P : la durée de chaque pas et les graphes par pas demandés à vLLM sur toutes les instances, dès le premier palier")
ca = json.load(open(os.path.join(SP, "carte.json"))) if existe(SP, "carte.json") else {}
cm = json.load(open(os.path.join(SP, "services-mps", "carte.json"))) if existe(SP, "services-mps", "carte.json") else {}
v(ca.get("mode_de_calcul") == ["Default"] and ca.get("mps_hote") is False and "CARTE AVANT TOUT" in jp and cm.get("types_de_processus", []).count("M+C") == 2
  and not cm.get("mps_hote") and dg.get("carte_avant"),
  f"P : la carte avant tout (nvidia-smi -q) : mode {ca.get('mode_de_calcul')}, processus {ca.get('types_de_processus')}, pas de MPS de l'hôte ; sous MPS : {cm.get('types_de_processus')}")
bs = c.bornes_palier(sans)
pi = c.services_par_instance(SP)
it_sans = c.iterations_fenetre(pi, bs["f0_mur"], bs["f1_mur"])
it = (dg.get("haut") or {}).get("iterations") or {}
ii = it.get("instances") or {}
v(len(ii) >= 2 and all((x.get("pas") or 0) > 20 and x.get("periode_ms_p50") and x.get("droite") for x in ii.values())
  and it.get("recoupement_des_pas") and all(not x.get("pas") for x in it_sans["instances"].values())
  and "Iteration(" not in lire(SP, "services-temoin", "service", "vllm.log"),
  f"P : la durée de chaque pas des deux instances (profilé : {[x.get('pas') for x in ii.values()]} pas, période p50 {[x.get('periode_ms_p50') for x in ii.values()]} ms ; "
  f"sans profilage : aucun), hors de vllm.log, recoupement en heure commune")
tr = (dg.get("haut") or {}).get("traces") or {}
v(tr.get("jointes", 0) > 10 and tr["jointes"] >= 0.9 * tr.get("requetes_routeur", 1) and "file du moteur" in (tr.get("postes") or {})
  and "vers vLLM, HTTP, gabarit, découpage" in tr["postes"] and not glob.glob(os.path.join(SP, "services-*", "service*", "crochets-*.err")),
  f"P : le détail du premier token, requête par requête : {tr.get('jointes')} jointes sur {tr.get('requetes_routeur')} (routeur et vLLM), aucune erreur des crochets")
dumps = [l for l in args if l.startswith("py-spy dump") and "--native" in l and "/machine-p/" not in l]
pids_nat = {l.split("--pid ")[1].split()[0] for l in args if l.startswith("py-spy dump") and "--native" in l}
v(len(pids_nat) >= 4 and glob.glob(os.path.join(C, "pyspy", "*-api_1.dump.txt")) and glob.glob(os.path.join(C, "pyspy", "*-moteur_1.dump.txt")),
  f"P : py-spy dump --native du frontal et du moteur ({len(pids_nat)} processus)")
v("DCGM : dcgmi absent de l'image" in jp, "P : DCGM : son absence dite (nvidia-smi seul) ; la collecte le lit s'il est là")
su = json.load(open(os.path.join(SP, "seule.json"))) if existe(SP, "seule.json") else {}
# (la ligne de vllm serve ne porte pas le dossier du service : une instance seule se lit dans ses processus et le journal ;
# toutes les lignes de P, la sienne comprise, sont déjà contrôlées conformes : 0,47, hôte 200 Gio)
pu = json.load(open(os.path.join(SP, "services-seule", "processus.json"))) if existe(SP, "services-seule", "processus.json") else []
gu = lire_grille(os.path.join(SP, "seule", "grille.txt"))
v(su.get("etat") == "joue" and (su.get("iterations") or {}).get("pas") and su.get("cout_du_partage_periode") is not None
  and sum(1 for x in pu if x["role"] == "moteur") == 1 and "bras seule servi : 1 instances" in jp and gu[:1] and gu[0][0] == 30,
  f"P : une instance seule à 30/min (même place mémoire, hôte 200 Gio) : coût du partage (période) {su.get('cout_du_partage_periode')}, (durée) {su.get('cout_du_partage_duree')}")
et = json.load(open(os.path.join(SP, "resume.json"))).get("etats", {}) if existe(SP, "resume.json") else {}
v(et.get("etape-d") == "complet" and et.get("etape-m") == "complet" and et.get("etape-u") == "complet" and jamais_crible(SP, jp)
  and "criblage et comparaison : supprimés" in lire(SP, "resume.txt") and "instance seule : joue" in lire(SP, "resume.txt"),
  f"P : états : D {et.get('etape-d')}, MPS {et.get('etape-m')}, instance seule {et.get('etape-u')} ; criblage et comparaison jamais lancés")
# ---- le Mac coupé en plein palier : perte ≤ 2 min
co = json.load(open(os.path.join(base, "coupure.json"))) if existe(base, "coupure.json") else {}
tours = [x for x in jl(M, "p-copies.jsonl") if not x.get("erreur") and x.get("debut")]
avant = [x["debut"] for x in tours if co and x["debut"] < co["t"]]
perte = round(co["t"] - max(avant), 1) if avant else None
import fnmatch as _fn
sys.path.insert(0, os.path.join(os.environ["FAUX_DEPOT"], "charge", "pod"))
from copier import LOURDS as _LOURDS
_lourd = lambda f: any(_fn.fnmatch(os.path.basename(f), m) for m in _LOURDS)  # noqa: E731
_mach = co.get("machine") or {}
_seulement_archive = [f for f in _mach if _lourd(f) and not f.startswith("envoi/") and "envoi/" + f not in _mach]
manque = [f for f, (taille, mt) in _mach.items()
          if avant and mt < max(avant) - 2 and f not in _seulement_archive
          and (co["mac"].get("envoi/" + f if _lourd(f) and not f.startswith("envoi/") else f) or [None])[0] != taille]
manque += [f for f in _seulement_archive if not existe(M, "p.finale", "seance", f) and existe(base, "machine-p", "seance", f)]
v(co and perte is not None and not manque and any(x.get("prioritaires") for x in tours) and code_p == 0,
  f"P : le Mac coupé 100 s en plein palier : au pire les {perte} s non copiées (conservées sur la machine, puis dans son archive), "
  f"rien d'ancien manquant ({len(manque)} : {manque[:3]}), la file des artefacts lourds copiée d'abord")
rp = jl(D, "haut-60", "resume-palier.json") or jl(D, "retenu-60", "resume-palier.json")
# (depuis 75444fc le compte n'est plus la mesure après coup, nulle en mode borné, mais la réservation B × T faite AVANT
# chaque tentative : le compteur persistant du Mac, écrit sur la machine)
tr_ = (json.load(open(os.path.join(M, "p-trafic.json"))) if existe(M, "p-trafic.json") else {}).get("octets") or 0
res_ = sum(x.get("reserve") or 0 for x in tours)
v(tr_ > 0 and res_ > 0 and tr_ >= res_ and lire(base, "machine-p", "fin", "trafic-montant").strip().isdigit() and not manque,
  f"P : le trafic montant réservé avant chaque tentative ({tr_ // 1048576} Mio au compteur, dont {res_ // 1048576} Mio pour les "
  f"copies continues, le reste pour le suivi et l'archive) et écrit sur la machine ; rien n'est élagué")
v(rp and rp[0].get("mesures") and rp[0].get("instrument") and "haut-60/export.jsonl.gz" in lire(SP, "a-copier.txt"),
  "P : un résumé compact par palier (resume-palier.json), écrit tout de suite ; chaque palier mis en file de copie")
# ---- le Mac coupé à l'échéance : la machine archive et s'arrête, l'archive se récupère au retour
X = os.path.join(base, "machine-x")
import hashlib, tempfile
arc = os.path.join(X, "seance-finale.tar.zst")
sup = lire(X, "fin", "action")
recup_ok = False
if existe(X, "seance-finale.tar.zst") and hashlib.sha256(open(arc, "rb").read()).hexdigest() == lire(X, "seance-finale.tar.zst.sha256").split()[0]:
    t = tempfile.mkdtemp()
    import subprocess
    subprocess.run(["tar", "-xf", arc, "-C", t], check=False)   # tar du Mac : zstd ou gzip, reconnus seuls
    a_ = {os.path.relpath(os.path.join(d_, f), os.path.join(t, "seance")) for d_, _, fs in os.walk(os.path.join(t, "seance")) for f in fs}
    b_ = {os.path.relpath(os.path.join(d_, f), os.path.join(X, "seance")) for d_, _, fs in os.walk(os.path.join(X, "seance")) for f in fs}
    b_ = {f for f in b_ if not f.startswith("envoi/")}   # (l'archive exclut le dossier d'envoi figé depuis 75444fc : des doubles)
    recup_ok = a_ == b_ and len(a_) > 100
v(sup.strip() == "arret" and "ARCHIVE publiée" in lire(X, "fin", "fin.log") and recup_ok,
  f"le Mac coupé à l'échéance : la machine publie son archive (empreinte vérifiée au retour, {len(a_) if recup_ok else 0} fichiers identiques) "
  f"puis s'ARRÊTE, jamais détruite (aucune preuve)")
# ---------------------------------------------------------------- S : MPS indisponible
SM = os.path.join(M, "m"); jm = lire(SM, "seance.log")
etm = json.load(open(os.path.join(SM, "resume.json"))).get("etats", {}) if existe(SM, "resume.json") else {}
v(code_m == 0 and jm.count("sans-profil-60 à 60/min") == 1 and jm.count("début de cloture-26b") >= 2,
  f"S finie (code {code_m}) en reprise : le diagnostic n'est pas rejoué")
v("MPS indisponible" in jm and etm.get("etape-m") == "incompatible" and (json.load(open(os.path.join(SM, "mps", "etat.json"))) if existe(SM, "mps", "etat.json") else {}).get("etat") == "indisponible"
  and not glob.glob(os.path.join(SM, "mps", "mps-*")),
  "S : démon MPS refusé : « MPS indisponible », bras incompatible, aucun palier, la séance finit sans échec")
ex_m = lire(SM, "execution").strip()
aj_m = json.loads(lire(base, "machine-m", "fin", "archive.json") or "{}")
v(ex_m and ex_m != ex_p and aj_m.get("execution") == ex_m and fin_par_machine(os.path.join(base, "machine-m"), "m.log")
  and "preuve REFUSÉE" not in lire(base, "machine-m", "fin", "fin.log") and json.load(open(os.path.join(M, "m-copie-verifiee.json"))).get("execution") == ex_m,
  f"S (reprise) : une nouvelle exécution ({ex_m}) ; l'ancienne preuve de P effacée au départ, l'archive et la preuve liées à la nouvelle, "
  f"destruction seulement après elle")
print("RÉSULTAT :", "réussi" if all(ok) else "ÉCHEC", f"({sum(ok)}/{len(ok)})", "·", base)
sys.exit(0 if all(ok) else 1)
CONTROLE
