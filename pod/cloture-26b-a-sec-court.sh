#!/usr/bin/env bash
# Répétition à sec COURTE de la clôture : seulement les deux chemins touchés par la quatrième relecture de Sol (17/11),
# avec les commandes exactes (pod/cloture-26b-mac.sh → pod/essai-h100-mac.sh → pod/cloture-26b.sh, fin de la machine en
# simulation) ; la répétition complète reste pod/cloture-26b-a-sec.sh.
# 1. Un producteur qui survit à l'arrêt (simulé) : l'archive est faite (« destructible »: false), le Mac la copie, la
#    vérifie et dépose la preuve, mais la machine s'ARRÊTE, jamais détruite.
# 2. Le trafic montant saturé (plafond de 30 Mo, des deux côtés) : les captures lourdes (py-spy du palier, nsys) sont
#    refusées avant d'être prises, rien n'est élagué ; l'archive finale passe ou, sinon, la machine s'arrête sans preuve.
#   bash pod/cloture-26b-a-sec-court.sh     # environ 20 min ; code 0 = tout passe
#   bash pod/cloture-26b-a-sec.sh          # environ 50 min ; code 0 = tout passe
set -uo pipefail
DEPOT="$(cd "$(dirname "$0")/.." && pwd)"
# shellcheck source=verrou-a-sec.sh
source "$DEPOT/pod/verrou-a-sec.sh"; prendre_verrou_a_sec cloture-26b-a-sec-court
BASE="$HOME/.cache/agent-sous-charge/a-sec-cloture/court-$(date +%Y%m%d-%H%M%S)"
machine() { mkdir -p "$1/venv/bin"; for o in vllm hf nsys py-spy nvidia-cuda-mps-control; do ln -sf "$DEPOT/pod/a-sec-h100/$o" "$1/venv/bin/$o"; done
            printf 'export PATH="%s/venv/bin:$PATH"\n' "$1" > "$1/venv/bin/activate"; }
GIO=1073741824
VTAU="$HOME/.cache/agent-sous-charge/venv-tau"; PY="$VTAU/bin/python"
export A_SEC=1 VTAU CARTE=simulee PY_MAC=python3 PY_TAU="$PY"
export FAUX_DEPOT="$DEPOT" FAUX_ARGS="$BASE/faux-args.log" VLLM_CACHE_ROOT="$BASE/vllm-cache"
export DEST_RACINE="$BASE/mac" SHM_LIBRE_OCTETS=$((300 * GIO)) MEMOIRE_OCTETS=$((684 * GIO))
export G_REF=60 BAS=48 CHAUFFE_MIN_S=30 CHAUFFE_MAX_S=30 STABILITE_S=15 FENETRE_S=30 VIDAGE_MAX_S=60 VIDAGE_COURT_S=20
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

if [ "${SEULEMENT:-}" != 2 ]; then
echo "== 1. un producteur qui survit : copie prouvée, mais arrêt sans destruction"
machine "$BASE/machine-s1"
VARS_EN_PLUS="ENREG_SHA256=$(printf '0%.0s' $(seq 64)) PRODUCTEUR_IMMORTEL_TEST=4242" clo --a-sec "$BASE/machine-s1" --nom s1 --periode 5 --enregistrement "$BASE/enreg" > "$BASE/s1.log" 2>&1
echo "code $?" >> "$BASE/s1.log"
fi

echo "== 2. le trafic montant saturé : captures lourdes refusées"
WT="$BASE/machine-tr"; machine "$WT"
COPIE_PLAFOND_OCTETS=30000000 VARS_EN_PLUS="PLAFOND_MONTANT_OCTETS=30000000" CLOTURE_RETARD_P99_MAX_S=5 \
  clo --a-sec "$WT" --nom tr --periode 20 --etapes D --enregistrement "$BASE/enreg" > "$BASE/tr.log" 2>&1
echo "code $?" >> "$BASE/tr.log"
tuer() { local p; for p in $(pgrep -P "$1" 2>/dev/null); do tuer "$p"; done; kill "$1" 2>/dev/null; }
for x in s1 tr; do for f in minuterie.pid mcp.pid routeur.pid collecte.pid; do [ -f "$BASE/machine-$x/$f" ] && tuer "$(cat "$BASE/machine-$x/$f")"; done; done

SEULEMENT="${SEULEMENT:-}" "$PY" - "$BASE" <<'CONTROLE'
import glob, json, os, sys
base = sys.argv[1]; M = os.path.join(base, "mac")
lire = lambda *p: open(os.path.join(*p), errors="replace").read() if os.path.exists(os.path.join(*p)) else ""
ok = []
def v(x, t): ok.append(bool(x)); print(("  OK    " if x else "  ÉCHEC ") + t)
print("\nCONTRÔLE DE LA RÉPÉTITION À SEC COURTE")
f1 = lire(base, "machine-s1", "fin", "fin.log")
if os.environ.get("SEULEMENT") != "2": v(lire(base, "machine-s1", "fin", "action").strip() == "arret" and '"destructible": false' in lire(base, "machine-s1", "fin", "archive.json")
  and "preuve reconnue" in f1 and "destruction interdite" in f1 and "DESTRUCTION" not in f1
  and glob.glob(os.path.join(M, "s1-archive-*.tar.zst")) and "s'est arrêtée au lieu de se détruire" in lire(M, "s1.log"),
  "1 : producteur survivant : archive non destructible, copiée et prouvée par le Mac, puis ARRÊT de la machine, jamais la destruction")
jt = lire(base, "machine-tr", "seance", "seance.log"); ft = lire(base, "machine-tr", "fin", "fin.log"); mt = lire(M, "tr.log")
cp = [json.loads(l) for l in open(os.path.join(M, "tr-copies.jsonl"))] if os.path.exists(os.path.join(M, "tr-copies.jsonl")) else []
compte = json.load(open(os.path.join(M, "tr-trafic.json")))["octets"] if os.path.exists(os.path.join(M, "tr-trafic.json")) else None
# la machine finit seule : sans preuve, elle attend ATTENTE_PREUVE_S avant de s'arrêter (on l'attend, 6 min au plus)
import time
for _ in range(360):
    if lire(base, "machine-tr", "fin", "action").strip():
        break
    time.sleep(1)
action = lire(base, "machine-tr", "fin", "action").strip()
v("TRAFIC : py-spy du palier refusée" in jt and not glob.glob(os.path.join(base, "machine-tr", "seance", "collecte", "pyspy", "*-moteur_*.raw"))
  and ("TRAFIC : capture nsys" in jt or "nsys" not in jt.split("TRAFIC")[-1]) and not glob.glob(os.path.join(base, "machine-tr", "seance", "diagnostic", "nsys-*", "*.nsys-rep")),
  "2 : trafic saturé : py-spy du palier et captures nsys refusées AVANT d'être prises (rien n'est élagué)")
v(compte is not None and compte <= 30000000 and any(c.get("sature") for c in cp)
  and all(x["reserve"] == x["T"] * 5_000_000 for c in cp for x in c.get("tentatives", []) if not x.get("sature"))
  and ((action == "destruction" and "détruite d'elle-même" in mt) or (action == "arret" and "plafond de trafic : l'archive" in mt)),
  f"2 : chaque tentative bornée et B × T réservé avant ({compte} octets ≤ 30 Mo, puis saturé : plus rien ne part) ; fin : {action or '?'} "
  f"({'archive passée sous le plafond, preuve, destruction' if action == 'destruction' else 'archive restée sur la machine, arrêt sans preuve'})")
print("RÉSULTAT :", "réussi" if all(ok) else "ÉCHEC", f"({sum(ok)}/{len(ok)})", "·", base)
sys.exit(0 if all(ok) else 1)
CONTROLE
