#!/usr/bin/env bash
# Répétition à sec du repérage sur H100, de bout en bout, sur le Mac : les commandes exactes de la séance
# (pod/reperage-h100-mac.sh → pod/essai-h100-mac.sh, pod/reperage-h100.sh, pod/seance-commune.sh, pod/servir-gemma.sh)
# avec un faux `vllm` (qui applique max-num-seqs et max-num-batched-tokens au faux agent), un faux `nsys`, une fausse
# nvidia-smi pour le manifeste, des relevés de carte simulés, le vrai banc d'E1, des robots scriptés sauf 1 conversation
# de robot IA (moins de 0,01 $), la minuterie en simulation, la copie en local, la destruction simulée.
# Pendant la séance, un second lancement depuis le Mac doit trouver seance.pid et ne rien relancer. En plein escalier,
# une coupure SSH simulée de COUPURE_S secondes (600 par défaut), sur une machine lente (LENTEUR_S de plus à chaque
# appel SSH) : le suivi ne doit pas lâcher, et le journal de l'escalier doit arriver entier (0 perte).
#   bash pod/reperage-h100-a-sec.sh          # environ 25 minutes ; COUPURE_S=60 pour une version courte
set -uo pipefail
DEPOT="$(cd "$(dirname "$0")/.." && pwd)"
# shellcheck source=verrou-a-sec.sh
source "$DEPOT/pod/verrou-a-sec.sh"; prendre_verrou_a_sec reperage-h100-a-sec   # une seule répétition à la fois (mêmes ports)
BASE="$HOME/.cache/agent-sous-charge/a-sec-reperage/$(date +%Y%m%d-%H%M%S)"
W="$BASE/machine"
mkdir -p "$W/venv/bin"
for o in vllm hf nsys; do ln -sf "$DEPOT/pod/a-sec-h100/$o" "$W/venv/bin/$o"; done
printf 'export PATH="%s/venv/bin:$PATH"\n' "$W" > "$W/venv/bin/activate"
export PATH="$W/venv/bin:$PATH"   # le faux nsys pour le script de la machine

export A_SEC=1 W VTAU="$HOME/.cache/agent-sous-charge/venv-tau" ROBOT=scripte ROBOTS_IA=1 CARTE=simulee
export FAUX_DEPOT="$W/agent-sous-charge" FAUX_ARGS="$BASE/faux-args.log" DEST="$BASE/mac" PY_MAC=python3
export BALAYAGE_MBT="2048 4096 8192" BALAYAGE_MNS="2 8 32" BENCH_PROMPTS=24 BENCH_CONCURRENCE=8
export DEBITS="20,60,240" CHAUFFE_MIN_S=20 CHAUFFE_MAX_S=30 STABILITE_S=20 FENETRE_S=${FENETRE_S:-240} VIDAGE_MAX_S=150
export COUPURE="$BASE/coupure" LENTEUR_S="${LENTEUR_S:-2}"
COUPURE_S="${COUPURE_S:-600}"
export FACTEUR_REFLEXION=0.12 NSYS_ATTENTE_S=10 NSYS_DUREE_S=5
echo "Répétition à sec du repérage · sortie $BASE"

bash "$DEPOT/pod/reperage-h100-mac.sh" --a-sec "$W" --nom reperage --periode 5 &
principal=$!
(   # la coupure : 90 s après le début du journal de l'escalier, pendant COUPURE_S secondes
  until [ -f "$W/seance/escalier/journal.jsonl" ]; do sleep 2; done
  sleep 90; date +%s > "$BASE/coupure-debut"; touch "$COUPURE"; echo "== coupure SSH simulée ($COUPURE_S s)"
  sleep "$COUPURE_S"; rm -f "$COUPURE"; date +%s > "$BASE/coupure-fin"; echo "== fin de la coupure"
) &
sleep 25
echo "== second lancement pendant la séance (doit trouver seance.pid)"
bash "$DEPOT/pod/reperage-h100-mac.sh" --a-sec "$W" --nom reperage-bis --periode 5
wait "$principal"

wait
tuer_arbre_a_sec() { local p; for p in $(pgrep -P "$1" 2>/dev/null); do tuer_arbre_a_sec "$p"; done; kill "$1" 2>/dev/null; }
for f in minuterie.pid mcp.pid; do [ -f "$W/$f" ] && tuer_arbre_a_sec "$(cat "$W/$f")"; done   # l'arbre : le serveur MCP est un enfant
pkill -f "charge.faux_agent" 2>/dev/null

python3 - "$BASE" <<'EOF'
import json, os, sys
base = sys.argv[1]; W = os.path.join(base, "machine"); S = os.path.join(W, "seance"); M = os.path.join(base, "mac")
lire = lambda *p: open(os.path.join(*p)).read()
args = lire(base, "faux-args.log")
journal = lire(S, "seance.log")
r = json.load(open(os.path.join(M, "reperage", "resume.json")))
ok = []
def c(v, t): ok.append(bool(v)); print(("  OK    " if v else "  ÉCHEC ") + t)
print("\nCONTRÔLE DE LA RÉPÉTITION À SEC DU REPÉRAGE")
c(r["manifeste"]["conforme"], "manifeste : machine conforme")
c("minuterie lancée (150 min)" in journal, "minuterie lancée pour 2 h 30")
c(journal.count("début de reperage") == 1, f"une seule séance lancée ({journal.count('début de reperage')} début)")
c("une séance tourne déjà" in lire(M, "reperage-bis.log"), "second lancement : seance.pid trouvé, rien n'est relancé, suivi seulement")
serve = [l for l in args.splitlines() if l.startswith("vllm serve google/gemma-4-31B-it")]
c(all("--enable-prompt-tokens-details" in l and "842da3794eaa0b77d5f08bae87a17459d91ff475" in l for l in serve) and len(serve) >= 11,
  f"{len(serve)} services Gemma, tous avec la révision épinglée et --enable-prompt-tokens-details")
b = r["balayage"]
c(len(b["reglages"]) == 9, f"balayage 3 × 3 mesuré : {len(b['reglages'])} réglages")
c(all(f"--max-num-batched-tokens {l['max_num_batched_tokens']} --max-num-seqs {l['max_num_seqs']}" in args for l in b["reglages"]),
  "chaque réglage servi avec ses max-num-batched-tokens et max-num-seqs")
bench = [l for l in args.splitlines() if l.startswith("vllm bench serve")]
c(all("--random-prefix-len 5750" in l and "--random-input-len 550" in l and "--random-output-len 57" in l for l in bench),
  "banc de vitesse sur le profil réel (5 750 en cache, 550 neufs, 57 générés)")
ch = b["choix"]
c(ch is not None, f"réglage retenu : {ch and ch['reglage']} ({b['regle']})")
e = r["escalier"]
c(e is not None and len(e["paliers"]) == 3, f"escalier de 3 paliers analysés : {[(p['debit_h'], p['clients'], 'validé' if p['valide'] else 'rejeté') for p in (e or {}).get('paliers', [])]}")
c(e is not None and "limite" in e["limite_tour_p95_10s"], f"limite interpolée : {e and e['limite_tour_p95_10s']}")
c(any(l.startswith("vllm serve") and f"--max-num-seqs {ch['max_num_seqs']}" in l for l in serve[-2:]), "escalier servi avec le réglage retenu")
c(r["nsys"] == "pris" and os.path.exists(os.path.join(M, "reperage", "nsys", "palier-haut.nsys-rep")), f"trace Nsight Systems : {r['nsys']}")
c(os.path.exists(os.path.join(M, "reperage-copie-verifiee.json")), "copie finale vérifiée avant la destruction")
c("destruction SIMULÉE" in lire(M, "reperage.log"), "destruction demandée après la copie vérifiée")
c(os.path.exists(os.path.join(M, "reperage.direct", "seance.log")), "journaux de la machine recopiés en direct")
cout = 0.0
for l in open(os.path.join(S, "escalier", "journal.jsonl")):
    d = json.loads(l)
    if d.get("type") == "robot" and d.get("cout_usd"):
        cout += d["cout_usd"]
c(cout < 0.05, f"dépense OpenRouter de la répétition : {cout:.4f} $")
debut, fin = int(lire(base, "coupure-debut")), int(lire(base, "coupure-fin"))
mac_log = lire(M, "reperage.log")
c(fin - debut >= 0 and "injoignable" in mac_log and "a disparu" not in mac_log,
  f"coupure SSH de {fin - debut} s en plein escalier : le suivi a continué sans lâcher")
machine = open(os.path.join(S, "escalier", "journal.jsonl"), "rb").read()
flux = open(os.path.join(M, "reperage.flux", "seance", "escalier", "journal.jsonl"), "rb").read()
copie = open(os.path.join(M, "reperage", "escalier", "journal.jsonl"), "rb").read()
c(flux == machine, f"flux continu de l'escalier identique au journal de la machine ({len(flux)} octets sur {len(machine)}) : 0 perte")
c(copie == machine, "copie finale de l'escalier identique au journal de la machine")
flux_log = open(os.path.join(M, "reperage.flux", "seance", "seance.log"), "rb").read()
c(flux_log == open(os.path.join(S, "seance.log"), "rb").read()[:len(flux_log)] and len(flux_log) > 0,
  "flux continu de seance.log fidèle")
print("RÉSULTAT :", "réussi" if all(ok) else "ÉCHEC", "·", base)
sys.exit(0 if all(ok) else 1)
EOF
