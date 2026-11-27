#!/usr/bin/env bash
# Répétition à sec : la séance survit à un Mac hors ligne (09/11 : Mac pendant le repérage).
# Le Mac perd le réseau en plein palier de l'escalier, plus longtemps que la durée maximale de la minuterie :
#   1. la minuterie atteint sa durée maximale : elle arrête la séance, écrit FIN, attend la copie (1 min ici), ne la voit
#      pas, et ARRÊTE la machine (simulé) au lieu de la détruire ;
#   2. le réseau revient : le suivi voit la machine arrêtée, la redémarre sans relancer la séance, pose une minuterie de
#      protection, fait la copie finale vérifiée, puis la détruit (simulé) ;
#   3. 0 perte : le journal de l'escalier copié est identique, octet pour octet, à celui de la machine.
# Temps comprimé : minuterie à 4 min, coupure de COUPURE_S secondes (600 par défaut ; COUPURE_S=7200 pour 2 h réelles).
#   bash pod/hors-ligne-a-sec.sh          # environ 15 minutes ; code 0 = tout passe
set -uo pipefail
DEPOT="$(cd "$(dirname "$0")/.." && pwd)"
# shellcheck source=verrou-a-sec.sh
source "$DEPOT/pod/verrou-a-sec.sh"; prendre_verrou_a_sec hors-ligne-a-sec   # une seule répétition à la fois (mêmes ports)
BASE="$HOME/.cache/agent-sous-charge/a-sec-hors-ligne/$(date +%Y%m%d-%H%M%S)"
W="$BASE/machine"
mkdir -p "$W/venv/bin"
for o in vllm hf nsys; do ln -sf "$DEPOT/pod/a-sec-h100/$o" "$W/venv/bin/$o"; done
printf 'export PATH="%s/venv/bin:$PATH"\n' "$W" > "$W/venv/bin/activate"
export PATH="$W/venv/bin:$PATH"
export A_SEC=1 W VTAU="$HOME/.cache/agent-sous-charge/venv-tau" ROBOT=scripte ROBOTS_IA=0 CARTE=simulee
export FAUX_DEPOT="$W/agent-sous-charge" FAUX_ARGS="$BASE/faux-args.log" DEST="$BASE/mac" PY_MAC=python3
export BALAYAGE_MBT="4096" BALAYAGE_MNS="8" BENCH_PROMPTS=8 BENCH_CONCURRENCE=4 TRACE_NSYS=0
export DEBITS="20,40" CHAUFFE_MIN_S=20 CHAUFFE_MAX_S=30 STABILITE_S=20 FENETRE_S=300 VIDAGE_MAX_S=150 FACTEUR_REFLEXION=0.12
export DUREE_MAX_MIN=4 ATTENTE_COPIE_MAX_S=60 ECHECS_MAX=5 LENTEUR_S=1
export COUPURE="$BASE/coupure"
COUPURE_S="${COUPURE_S:-600}"
echo "Répétition à sec, Mac hors ligne · sortie $BASE"

bash "$DEPOT/pod/reperage-h100-mac.sh" --a-sec "$W" --nom hors-ligne --periode 5 &
principal=$!
(
  until [ -f "$W/seance/escalier/journal.jsonl" ]; do sleep 2; done
  sleep 30; touch "$COUPURE"; date +%s > "$BASE/coupure-debut"; echo "== le Mac perd le réseau ($COUPURE_S s)"
  sleep "$COUPURE_S"; rm -f "$COUPURE"; date +%s > "$BASE/coupure-fin"; echo "== le réseau revient"
) &
wait
tuer_arbre_a_sec() { local p; for p in $(pgrep -P "$1" 2>/dev/null); do tuer_arbre_a_sec "$p"; done; kill "$1" 2>/dev/null; }
for f in minuterie.pid mcp.pid; do [ -f "$W/$f" ] && tuer_arbre_a_sec "$(cat "$W/$f")"; done   # l'arbre : le serveur MCP est un enfant
pkill -f "charge.faux_agent" 2>/dev/null

python3 - "$BASE" <<'PY'
import os, sys
base = sys.argv[1]; W = os.path.join(base, "machine"); S = os.path.join(W, "seance"); M = os.path.join(base, "mac")
lire = lambda *p: open(os.path.join(*p)).read() if os.path.exists(os.path.join(*p)) else ""
ok = []
def c(v, t): ok.append(bool(v)); print(("  OK    " if v else "  ÉCHEC ") + t)
print("\nCONTRÔLE : LA SÉANCE SURVIT À UN MAC HORS LIGNE")
debut, fin = int(lire(base, "coupure-debut") or 0), int(lire(base, "coupure-fin") or 0)
raison = lire(S, "minuterie-raison.txt")
mac = lire(M, "hors-ligne.log")
minut = lire(S, "minuterie.log")
c(fin - debut > 0, f"coupure du réseau du Mac : {fin - debut} s, plus longue que la durée maximale de la minuterie (4 min)")
c("arrêt de la séance" in minut and "FIN écrite" in minut, "minuterie à sa durée maximale : séance arrêtée, FIN écrite, attente de la copie")
c("ARRÊT de" in raison and "disque gardé" in raison, "copie non confirmée : la machine est ARRÊTÉE (disque gardé), pas détruite")
c("arrêtée par sa minuterie" in mac and "machine redémarrée" in mac, "retour du réseau : le suivi voit la machine arrêtée et la redémarre, sans relancer la séance")
c(lire(S, "seance.log").count("début de reperage") == 1, "la séance n'a pas été relancée")
c(os.path.exists(os.path.join(M, "hors-ligne-copie-verifiee.json")), "copie finale vérifiée après le redémarrage")
c("destruction SIMULÉE" in mac, "destruction après la copie vérifiée")
machine = open(os.path.join(S, "escalier", "journal.jsonl"), "rb").read()
copie = open(os.path.join(M, "hors-ligne", "escalier", "journal.jsonl"), "rb").read()
flux_ = open(os.path.join(M, "hors-ligne.flux", "seance", "escalier", "journal.jsonl"), "rb").read()
c(len(machine) > 0 and copie == machine, f"0 perte : journal de l'escalier copié identique à celui de la machine ({len(copie)} octets)")
c(flux_ == machine[:len(flux_)] and len(flux_) > 0, f"le flux continu est un début exact du journal ({len(flux_)} octets reçus avant la coupure ou après)")
print("RÉSULTAT :", "réussi" if all(ok) else "ÉCHEC", "·", base)
sys.exit(0 if all(ok) else 1)
PY
