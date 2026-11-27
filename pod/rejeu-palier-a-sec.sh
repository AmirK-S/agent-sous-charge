#!/usr/bin/env bash
# Test à sec du rejeu d'un palier rejeté pour panne de l'instrument (protocole, point 4 ; le 09/11, marche 3, le palier
# à 60/min a été rejeté pour une seule panne de robot). Le script de la séance des marches tourne seul sur le faux vLLM ;
# dès que la fenêtre de la marche 1 s'ouvre, une seule réponse de robot échoue (ROBOT_PANNE_FICHIER). Le palier doit
# être rejoué seul, la tentative rejetée gardée, le rapport de la marche prendre le rejeu.
#   bash pod/rejeu-palier-a-sec.sh          # environ 10 minutes ; code 0 = tout passe
set -uo pipefail
DEPOT="$(cd "$(dirname "$0")/.." && pwd)"
# shellcheck source=verrou-a-sec.sh
source "$DEPOT/pod/verrou-a-sec.sh"; prendre_verrou_a_sec rejeu-palier-a-sec   # une seule répétition à la fois (mêmes ports)
BASE="$HOME/.cache/agent-sous-charge/a-sec-rejeu-palier/$(date +%Y%m%d-%H%M%S)"
W="$BASE/machine"; S="$W/seance"
mkdir -p "$W/venv/bin"
for o in vllm hf nsys; do ln -sf "$DEPOT/pod/a-sec-h100/$o" "$W/venv/bin/$o"; done
printf 'export PATH="%s/venv/bin:$PATH"\n' "$W" > "$W/venv/bin/activate"
GIO=1073741824
tuer() { local p; for p in $(pgrep -P "$1" 2>/dev/null); do tuer "$p"; done; kill "$1" 2>/dev/null; }
echo "Test à sec du rejeu d'un palier · sortie $BASE"
env -i HOME="$HOME" PATH="$PATH" A_SEC=1 A_SEC_VERROU="$A_SEC_VERROU" W="$W" VTAU="$HOME/.cache/agent-sous-charge/venv-tau" FAUX_DEPOT="$DEPOT" \
  FAUX_ARGS="$BASE/faux-args.log" SHM_LIBRE_OCTETS=$((300 * GIO)) MEMOIRE_OCTETS=$((684 * GIO)) ATTENTE_COPIE_MIN=0 \
  ROBOT_PANNE_FICHIER="$BASE/panne" HOTE_GIO=200 SHM_MIN_GIO=220 MEMOIRE_MIN_GIO=230 ROBOT=scripte ROBOTS_IA=0 \
  CARTE=simulee BENCH_S=5 N_CALME=4 DEBITS_REFERENCE=20 DEBITS_HOTE=20 DEBITS_GABARIT=20 DEBITS_CUMUL=20 \
  CHAUFFE_MIN_S=10 CHAUFFE_MAX_S=15 STABILITE_S=10 FENETRE_S=40 VIDAGE_MAX_S=60 FACTEUR_REFLEXION=0.12 \
  bash "$DEPOT/pod/marches-h100.sh" > "$BASE/seance.log" 2>&1 &
p=$!
until grep -q '"evenement":"fenetre"' "$S/m1-reference/journal.jsonl" 2>/dev/null; do sleep 1; kill -0 $p 2>/dev/null || break; done
sleep 5; date +%s > "$BASE/panne"; echo "== une réponse de robot va échouer (fenêtre de la marche 1)"
wait $p
for f in minuterie.pid mcp.pid; do [ -f "$W/$f" ] && tuer "$(cat "$W/$f")"; done
python3 - "$BASE" <<'PYEOF'
import json, os, sys
base = sys.argv[1]; S = os.path.join(base, "machine", "seance"); D = os.path.join(S, "m1-reference")
j = open(os.path.join(S, "seance.log")).read()
ok = []
def c(v, t): ok.append(bool(v)); print(("  OK    " if v else "  ÉCHEC ") + t)
print("\nCONTRÔLE DU REJEU D'UN PALIER")
c(not os.path.exists(os.path.join(base, "panne")), "la panne de robot a eu lieu")
ini = json.load(open(os.path.join(D, "rapport-initial.json")))["paliers"][0]
c(ini["instrument"] >= 1 and not ini["valide"], f"tentative d'origine rejetée pour l'instrument ({ini['instrument']} panne), gardée dans rapport-initial.json")
c("palier à 20/min rejeté pour panne de l'instrument : rejoué seul (1/2)" in j, "le journal annonce le rejeu")
r = json.load(open(os.path.join(D, "rapport.json")))["paliers"][0]
c(len(r["tentatives"]) == 2 and r["source_journal"] == "rejeu-20-1/journal.jsonl" and r["instrument"] == 0,
  f"le rapport de la marche prend le rejeu : {r['tentatives']}")
c(os.path.exists(os.path.join(D, "rejeu-20-1", "journal.jsonl")) and "rejeu-20-2" not in os.listdir(D), "un seul rejeu, le second n'est pas joué")
res = json.load(open(os.path.join(S, "resume.json")))
p = res["marches"]["m1-reference"]["paliers"][0]
c(p["tentatives"] == 2 and p["tokens_neufs_par_s"], "le résumé lit les relevés dans le journal du rejeu")
c("marche 4 (cumul) : service" in j, "la séance continue jusqu'à la marche 4")
print("RÉSULTAT :", "réussi" if all(ok) else "ÉCHEC", "·", base)
sys.exit(0 if all(ok) else 1)
PYEOF
