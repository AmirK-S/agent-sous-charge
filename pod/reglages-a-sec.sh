#!/usr/bin/env bash
# Test à sec des réglages persistants (pod/reglages-seance.sh), sur la panne du 09/11 : la séance des marches tourne
# avec HOTE_GIO=200 SHM_MIN_GIO=220 MEMOIRE_MIN_GIO=230 ; on l'arrête en pleine marche 2, puis on la relance comme ce
# jour-là, l'environnement vidé et les réglages passés en arguments (« xargs … env -i bash marches-h100.sh »). La marche 4
# doit servir avec --kv-offloading-size 200, hote.json garder 200 et le seuil de 220, le journal dire d'où viennent les
# réglages et signaler l'écart. Le script de la machine tourne seul (sans le suivi du Mac), sur le faux vLLM.
#   bash pod/reglages-a-sec.sh          # environ 6 minutes ; code 0 = tout passe
set -uo pipefail
DEPOT="$(cd "$(dirname "$0")/.." && pwd)"
# shellcheck source=verrou-a-sec.sh
source "$DEPOT/pod/verrou-a-sec.sh"; prendre_verrou_a_sec reglages-a-sec   # une seule répétition à la fois (mêmes ports)
BASE="$HOME/.cache/agent-sous-charge/a-sec-reglages/$(date +%Y%m%d-%H%M%S)"
W="$BASE/machine"; S="$W/seance"
mkdir -p "$W/venv/bin"
for o in vllm hf nsys; do ln -sf "$DEPOT/pod/a-sec-h100/$o" "$W/venv/bin/$o"; done
printf 'export PATH="%s/venv/bin:$PATH"\n' "$W" > "$W/venv/bin/activate"
GIO=1073741824
VTAU="$HOME/.cache/agent-sous-charge/venv-tau"
# l'infrastructure de la répétition (gardée à la relance, comme /workspace et les défauts sur une vraie machine)
INFRA=(HOME="$HOME" PATH="$PATH" A_SEC=1 A_SEC_VERROU="$A_SEC_VERROU" W="$W" VTAU="$VTAU" FAUX_DEPOT="$DEPOT" FAUX_ARGS="$BASE/faux-args.log"
       SHM_LIBRE_OCTETS=$((300 * GIO)) MEMOIRE_OCTETS=$((684 * GIO)) ATTENTE_COPIE_MIN=0)
# les réglages de la séance (perdus à la relance fautive)
REGL=(HOTE_GIO=200 SHM_MIN_GIO=220 MEMOIRE_MIN_GIO=230 ROBOT=scripte ROBOTS_IA=0 CARTE=simulee BENCH_S=5 N_CALME=4
      DEBITS_REFERENCE=20 DEBITS_HOTE=20 DEBITS_GABARIT=20 DEBITS_CUMUL=20 CHAUFFE_MIN_S=10 CHAUFFE_MAX_S=15
      STABILITE_S=10 FENETRE_S=30 VIDAGE_MAX_S=60 FACTEUR_REFLEXION=0.12)
echo "Test à sec des réglages persistants · sortie $BASE"
tuer() { local p; for p in $(pgrep -P "$1" 2>/dev/null); do tuer "$p"; done; kill "$1" 2>/dev/null; }

echo "== premier lancement, avec les réglages dans l'environnement"
env -i "${INFRA[@]}" "${REGL[@]}" bash "$DEPOT/pod/marches-h100.sh" > "$BASE/lancement1.log" 2>&1 &
p1=$!
until grep -q "marche 2 (hote) : servi" "$S/seance.log" 2>/dev/null; do sleep 2; kill -0 "$p1" 2>/dev/null || break; done
sleep 5
echo "== arrêt en pleine marche 2 (comme le 09/11 à 14:52Z)"
tuer "$p1"; wait "$p1" 2>/dev/null
[ -f "$W/vllm.pid" ] && tuer "$(cat "$W/vllm.pid")"
pkill -f "[c]harge.faux_agent --port 8000" 2>/dev/null; sleep 3
rm -f "$S/etapes/m2.fait"
cp "$S/hote.json" "$BASE/hote-avant.json"
echo "== relance fautive : environnement vidé, réglages passés en arguments du script"
printf '%s\0' "${REGL[@]}" > "$BASE/env-seance.bin"
xargs -0 env -i "${INFRA[@]}" bash "$DEPOT/pod/marches-h100.sh" < "$BASE/env-seance.bin" > "$BASE/lancement2.log" 2>&1
for f in minuterie.pid mcp.pid; do [ -f "$W/$f" ] && tuer "$(cat "$W/$f")"; done

python3 - "$BASE" <<'EOF'
import json, os, sys
base = sys.argv[1]; S = os.path.join(base, "machine", "seance")
j = open(os.path.join(S, "seance.log")).read()
args = open(os.path.join(base, "faux-args.log")).read()
serve = [l for l in args.splitlines() if l.startswith("vllm serve")]
ok = []
def c(v, t): ok.append(bool(v)); print(("  OK    " if v else "  ÉCHEC ") + t)
print("\nCONTRÔLE DES RÉGLAGES PERSISTANTS")
r = open(os.path.join(S, "reglages.env")).read()
c("HOTE_GIO=200" in r and "SHM_MIN_GIO=220" in r and "MEMOIRE_MIN_GIO=230" in r, "réglages écrits au premier lancement : HOTE_GIO=200, SHM_MIN_GIO=220, MEMOIRE_MIN_GIO=230")
c("réglages écrits dans" in j and "réglages relus dans" in j and "HOTE_GIO=200" in j.split("réglages relus")[1].split("\n")[0],
  "en-tête du journal : les réglages et leur origine, aux deux lancements")
c("HOTE_GIO (environnement : 400, séance : 200)" in j, "la relance signale l'écart de l'environnement, et garde la valeur de la séance")
h = json.load(open(os.path.join(S, "hote.json")))
c(h["hote_gio"] == 200 and "220 Gio" in h["raison"], f"hote.json après la relance : {h['hote_gio']} Gio, {h['raison']}")
hote = [l for l in serve if "--kv-offloading-size" in l]
c(hote and all("--kv-offloading-size 200 " in l for l in hote) and len(hote) >= 3,
  f"tous les services avec l'hôte à 200 Gio, marche 4 comprise ({len(hote)} services)")
c("marche 1 (reference) : déjà faite" in j and j.count("marche 4 (cumul) : service") == 1, "la relance reprend : marche 1 sautée, marche 4 jouée une fois")
print("RÉSULTAT :", "réussi" if all(ok) else "ÉCHEC", "·", base)
sys.exit(0 if all(ok) else 1)
EOF
