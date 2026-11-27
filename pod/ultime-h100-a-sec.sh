#!/usr/bin/env bash
# Répétition ultime : faux vLLM, vrais rejeu et routeur ; séance complète puis coupe avant la priorité 0.
set -uo pipefail
DEPOT="$(cd "$(dirname "$0")/.." && pwd)"
# shellcheck source=verrou-a-sec.sh
export VERROU_A_SEC="${VERROU_A_SEC:-/tmp/agent-ultime-a-sec.verrou}"
source "$DEPOT/pod/verrou-a-sec.sh"; prendre_verrou_a_sec ultime-h100-a-sec
BASE="${BASE_ULTIME_A_SEC:-/tmp/agent-ultime-$(date +%Y%m%d-%H%M%S)}"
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
export DEBITS_31_ULTIME="60,90,135" DEBITS_FLUX_31="60 90 135" NSYS_DEBIT_F2=60
export DEBIT_26_ULTIME=60 MAX_PALIERS_26=3 DEBITS_FLUX_26="60 90 135 40" PAS_26=1.5
export DEBIT_ULTIME_31=60 DEBIT_ULTIME_26=60 DEBITS_ULTIME_LIMITE=60,90,135
export N_QUALITE_ULTIME=6 CHAUFFE_MIN_S=45 CHAUFFE_MAX_S=60 STABILITE_S=20 FENETRE_S=120 VIDAGE_MAX_S=120 FACTEUR_REFLEXION=0.15
export CONCURRENCE_CALME=4 NSYS_ATTENTE_S=30 NSYS_DUREE_S=5 LENTEUR_S=1
mkdir -p "$DEST"
echo "Répétition à sec de la séance ultime · sortie $BASE"
seance() {   # seance <nom> <variables…>
  local nom="$1"; shift
  local W="$BASE/machine-$nom"; machine "$W"
  echo "== séance $nom ($*)"
  env "$@" bash "$DEPOT/pod/ultime-h100-mac.sh" --a-sec "$W" --nom "$nom" --periode 5 > "$BASE/$nom.log" 2>&1
  echo "code $?" >> "$BASE/$nom.log"
  for f in minuterie.pid mcp.pid routeur.pid; do [ -f "$W/$f" ] && kill "$(cat "$W/$f")" 2>/dev/null; done
}
python3 -c 'import socket; s=socket.socket(); s.bind(("127.0.0.1", 0)); s.close()' || { echo "Répétition impossible : écoute locale interdite par le bac à sable"; exit 3; }
seance complete R1R_ECHELLE=0.02 DUREE_MAX_MIN=600
seance coupee R1R_ECHELLE=1 DUREE_MAX_MIN=3 MARGE_FIN_MIN=2

python3 - "$BASE" <<'CONTROLE'
import json, pathlib, sys
base = pathlib.Path(sys.argv[1]); args = (base/'faux-args.log').read_text(errors='replace')
s = base/'machine-complete'/'seance'
j = (s/'seance.log').read_text(errors='replace')
assert 'code 0' in (base/'complete.log').read_text(errors='replace')
for nom in ('prefill1024', 'prefill512', 'mtp2', 'mtp4', 'combinaison', 'mtp26', 'api26'):
    d = s/'alternances'/nom
    for bras in ('t1','l1','t2','l2'):
        assert (d/f'{bras}.json').exists(), (nom, bras)
    assert json.loads((d/'difference.json').read_text(errors='replace'))['n_paires'] == 2
q = list(s.glob('m*-meilleure-combinaison/qualite/rapport-calme.json'))
assert q and json.loads(q[0].read_text(errors='replace'))['conversations'] == 6
assert json.loads((s/'hote.json').read_text(errors='replace'))['hote_gio'] == 400
for c in ('3','8'):
    assert (s/f'pas-verification/{c}.json').exists()
for c in ('cutlass','triton','torch'):
    assert (s/f'pas-fp8/{c}.json').exists()
assert '--max-num-batched-tokens 1024' in args and '--max-num-batched-tokens 512' in args
assert '--api-server-count 2' in args
assert 'AGENT_OFFLOAD_PRIVE=1' not in args
assert (base/'mac/complete-copie-verifiee.json').exists()
c = base/'machine-coupee/seance'
assert (c/'sautees.txt').exists() and not (c/'alternances').exists()
print('Répétition ultime réussie : complète et coupe par la fin (valeurs simulées) ·', base)
CONTROLE
