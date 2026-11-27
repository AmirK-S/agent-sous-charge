#!/usr/bin/env bash
# Répétition cumul : faux vLLM, vrais rejeu et routeur ; séance complète puis coupe avant la priorité 0.
set -uo pipefail
DEPOT="$(cd "$(dirname "$0")/.." && pwd)"
# shellcheck source=verrou-a-sec.sh
export VERROU_A_SEC="${VERROU_A_SEC:-/tmp/agent-cumul-a-sec.verrou}"
source "$DEPOT/pod/verrou-a-sec.sh"; prendre_verrou_a_sec cumul-h100-a-sec
BASE="${BASE_CUMUL_A_SEC:-/tmp/agent-cumul-$(date +%Y%m%d-%H%M%S)}"
machine() {
  mkdir -p "$1/venv/bin"
  for o in vllm hf nsys ncu ninja; do ln -sf "$DEPOT/pod/a-sec-h100/$o" "$1/venv/bin/$o"; done
  ln -sf "$DEPOT/pod/a-sec-h100/python-r1" "$1/venv/bin/python"
  printf 'export PATH="%s/venv/bin:$PATH"\n' "$1" > "$1/venv/bin/activate"
}
GIO=1073741824
VTAU="$HOME/.cache/agent-sous-charge/venv-tau"
export A_SEC=1 VTAU ROBOT=scripte ROBOTS_IA=1 CARTE=simulee BENCH_S=5 PY_MAC=python3 FAUX_DEPOT="$DEPOT" FAUX_NSYS_STATUS=echec
export FAUX_ARGS="$BASE/faux-args.log" VLLM_CACHE_ROOT="$BASE/vllm-cache" DEST="$BASE/mac"
export SHM_LIBRE_OCTETS=$((125 * GIO)) MEMOIRE_OCTETS=$((684 * GIO))
# le faux agent tient vers 40 à 60/min (sous 60/min, une fenêtre de 120 s n'a pas assez d'appels pour certifier le premier
# token p99 : rejeté) : le 31B à 60, 90, 135/min ; le 26B (deux instances, deux faux agents) dès 60/min × 1,5
export DEBITS_31_CUMUL="60,90,135" DEBITS_FLUX_31="60 90 135" NSYS_DEBIT_F2=60
export DEBIT_26_CUMUL=60 MAX_PALIERS_26=3 DEBITS_FLUX_26="60 90 135 40" PAS_26=1.5
export N_QUALITE_CUMUL=6 CHAUFFE_MIN_S=45 CHAUFFE_MAX_S=60 STABILITE_S=20 FENETRE_S=120 VIDAGE_MAX_S=120 FACTEUR_REFLEXION=0.15
export CONCURRENCE_CALME=4 NSYS_ATTENTE_S=30 NSYS_DUREE_S=5 LENTEUR_S=1
mkdir -p "$DEST"
echo "Répétition à sec de la séance cumul · sortie $BASE"
seance() {   # seance <nom> <variables…>
  local nom="$1"; shift
  local W="$BASE/machine-$nom"; machine "$W"
  echo "== séance $nom ($*)"
  env "$@" bash "$DEPOT/pod/cumul-h100-mac.sh" --a-sec "$W" --nom "$nom" --periode 5 > "$BASE/$nom.log" 2>&1
  echo "code $?" >> "$BASE/$nom.log"
  for f in minuterie.pid mcp.pid routeur.pid; do [ -f "$W/$f" ] && kill "$(cat "$W/$f")" 2>/dev/null; done
}
python3 -c 'import socket; s=socket.socket(); s.bind(("127.0.0.1", 0)); s.close()' || { echo "Répétition impossible : écoute locale interdite par le bac à sable"; exit 3; }
seance complete R1R_ECHELLE=0.02 DUREE_MAX_MIN=600
seance coupee R1R_ECHELLE=1 DUREE_MAX_MIN=16 MARGE_FIN_MIN=2

python3 - "$BASE" <<'CONTROLE'
import json, pathlib, sys
base = pathlib.Path(sys.argv[1]); args = (base/'faux-args.log').read_text(errors='replace')
s = base/'machine-complete'/'seance'
j = (s/'seance.log').read_text(errors='replace')
assert 'code 0' in (base/'complete.log').read_text(errors='replace')
for nom in ('base-folie2', 'cascade-seule', 'natif-seul', 'priorite-seule', 'cumul'):
    assert nom in j, nom
for p in s.glob('m1*/grille.txt'):
    g = [l.split() for l in p.read_text(errors='replace').splitlines()]
    assert g and all(x[2] == 'valide' for x in g[:-1]), p
assert json.loads((s/'m14-cumul/qualite/rapport-calme.json').read_text(errors='replace'))['conversations'] == 6
assert json.loads((s/'hote.json').read_text(errors='replace'))['hote_gio'] == 400
assert (s/'micro/copie.json').exists() and (s/'micro/cascade.json').exists()
for c in ('3','8'):
    assert (s/f'pas-verification/{c}.json').exists()
for c in ('cutlass','triton','torch'):
    assert (s/f'pas-fp8/{c}.json').exists()
g26 = [l for l in args.splitlines() if l.startswith('vllm serve google/gemma-4-26B-A4B-it ')]
assert len(g26) == 2 and all('--kv-offloading-size 200' in l and '--stream-interval 4' in l and '--prefix-caching-hash-algo xxhash' in l for l in g26)
assert 'AGENT_OFFLOAD_PRIVE=1' in args and 'AGENT_CASCADE_PREFIXE=1' in args
assert (base/'mac/complete-copie-verifiee.json').exists()
c = base/'machine-coupee/seance'
assert (c/'sautees.txt').exists() and not (c/'m3-g26-deux').exists()
print('Répétition cumul réussie : complète et coupe par la fin ·', base)
CONTROLE
