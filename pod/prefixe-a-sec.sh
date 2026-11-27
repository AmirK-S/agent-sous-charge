#!/usr/bin/env bash
# Test à sec du contrôle du préfixe : le gabarit figé n'agit pas (le défaut du 09/11 : vLLM passe en format de contenu
# « openai », FAUX_FORMAT_CONTENU=openai le force sur le faux vLLM). La séance d'après (pod/marches2-h100.sh) doit
# arrêter la marche de base sur le contrôle /tokenize, avant tout palier, avec un message clair, puis s'arrêter
# entière ; la copie finale vérifiée et la destruction se font quand même.
#   bash pod/prefixe-a-sec.sh          # environ 5 minutes ; code 0 = tout passe
set -uo pipefail
DEPOT="$(cd "$(dirname "$0")/.." && pwd)"
# shellcheck source=verrou-a-sec.sh
source "$DEPOT/pod/verrou-a-sec.sh"; prendre_verrou_a_sec prefixe-a-sec   # une seule répétition à la fois (mêmes ports)
BASE="$HOME/.cache/agent-sous-charge/a-sec-prefixe/$(date +%Y%m%d-%H%M%S)"
W="$BASE/machine"
mkdir -p "$W/venv/bin"
for o in vllm hf nsys; do ln -sf "$DEPOT/pod/a-sec-h100/$o" "$W/venv/bin/$o"; done
printf 'export PATH="%s/venv/bin:$PATH"\n' "$W" > "$W/venv/bin/activate"
GIO=1073741824
export A_SEC=1 W VTAU="$HOME/.cache/agent-sous-charge/venv-tau" ROBOT=scripte ROBOTS_IA=0 CARTE=simulee BENCH_S=10
export FAUX_DEPOT="$W/agent-sous-charge" FAUX_ARGS="$BASE/faux-args.log" DEST="$BASE/mac" PY_MAC=python3
export SHM_LIBRE_OCTETS=$((300 * GIO)) MEMOIRE_OCTETS=$((684 * GIO)) FAUX_FORMAT_CONTENU=openai
export DEBITS_BASE=20 N_ENREGISTRE=4 CONCURRENCE_CALME=2 CHAUFFE_MIN_S=20 CHAUFFE_MAX_S=30 STABILITE_S=20 FENETRE_S=60
export FACTEUR_REFLEXION=0.12
echo "Test à sec du contrôle du préfixe · sortie $BASE"
bash "$DEPOT/pod/marches2-h100-mac.sh" --a-sec "$W" --nom prefixe --periode 5
tuer_arbre_a_sec() { local p; for p in $(pgrep -P "$1" 2>/dev/null); do tuer_arbre_a_sec "$p"; done; kill "$1" 2>/dev/null; }
for f in minuterie.pid mcp.pid; do [ -f "$W/$f" ] && tuer_arbre_a_sec "$(cat "$W/$f")"; done   # l'arbre : le serveur MCP est un enfant

python3 - "$BASE" <<'EOF'
import os, sys
base = sys.argv[1]; S = os.path.join(base, "machine", "seance"); M = os.path.join(base, "mac")
lire = lambda *p: open(os.path.join(*p)).read()
j = lire(S, "seance.log"); args = lire(base, "faux-args.log")
ok = []
def c(v, t): ok.append(bool(v)); print(("  OK    " if v else "  ÉCHEC ") + t)
print("\nCONTRÔLE DU TEST DU PRÉFIXE")
c("préfixe partagé 3268 tokens" in j, "le contrôle /tokenize voit le gabarit inactif (3 268 tokens, comme sans gabarit)")
c("GABARIT INACTIF" in lire(S, "etapes", "m1.echec"), "la marche de base est arrêtée avec un message clair : " + lire(S, "etapes", "m1.echec").strip()[:120])
c(not os.path.exists(os.path.join(S, "m1-base", "journal.jsonl")), "aucun palier joué")
c("ARRÊT DE LA SÉANCE" in j and "marche 2" not in j, "la séance s'arrête : aucune autre marche")
c(sum(1 for l in args.splitlines() if l.startswith("vllm serve google/")) == 1, "un seul service démarré")
c("gabarit inactif" in lire(S, "resume.txt") or "GABARIT INACTIF" in lire(S, "resume.txt"), "le résumé le dit : " + lire(S, "resume.txt").strip().splitlines()[1][:150])
c(os.path.exists(os.path.join(M, "prefixe-copie-verifiee.json")) and "destruction SIMULÉE" in lire(M, "prefixe.log"),
  "copie finale vérifiée puis destruction, comme une fin normale")
print("RÉSULTAT :", "réussi" if all(ok) else "ÉCHEC", "·", base)
sys.exit(0 if all(ok) else 1)
EOF
