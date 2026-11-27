#!/usr/bin/env bash
# Répétition à sec des marches sur H100, de bout en bout, sur le Mac : les commandes exactes de la séance
# (pod/marches-h100-mac.sh → pod/essai-h100-mac.sh, pod/marches-h100.sh, pod/seance-commune.sh, pod/servir-gemma.sh,
# pod/servir-gemma-outils-figes.sh) avec un faux `vllm` qui accepte --kv-offloading-size, --kv-offloading-backend,
# VLLM_USE_SIMPLE_KV_OFFLOAD et le gabarit qui fige les outils (son faux /tokenize range les outils avant le message
# système), une fausse nvidia-smi, des relevés de carte simulés, le vrai banc d'E1, des robots scriptés sauf 1
# conversation de robot IA par calme et par marche (moins de 0,05 $ en tout), la minuterie en simulation (4 h), la
# copie en local, la destruction simulée.
# La place de l'hôte est simulée : /dev/shm de 64 Gio (< 420 : connecteur simple), mémoire de 684 Gio.
# La marche « hôte + gabarit » passe par un palier qui sature (240/min sur le faux agent) : le moteur doit sauter le
# palier suivant. En plein palier, une coupure SSH de COUPURE_S secondes (120 par défaut) : 0 perte.
#   bash pod/marches-h100-a-sec.sh          # environ 35 minutes ; code 0 = tout passe
set -uo pipefail
DEPOT="$(cd "$(dirname "$0")/.." && pwd)"
# shellcheck source=verrou-a-sec.sh
source "$DEPOT/pod/verrou-a-sec.sh"; prendre_verrou_a_sec marches-h100-a-sec   # une seule répétition à la fois (mêmes ports)
BASE="$HOME/.cache/agent-sous-charge/a-sec-marches/$(date +%Y%m%d-%H%M%S)"
W="$BASE/machine"
mkdir -p "$W/venv/bin"
for o in vllm hf nsys; do ln -sf "$DEPOT/pod/a-sec-h100/$o" "$W/venv/bin/$o"; done
printf 'export PATH="%s/venv/bin:$PATH"\n' "$W" > "$W/venv/bin/activate"

GIO=1073741824
export A_SEC=1 W VTAU="$HOME/.cache/agent-sous-charge/venv-tau" ROBOT=scripte ROBOTS_IA=1 CARTE=simulee BENCH_S=10
export FAUX_DEPOT="$W/agent-sous-charge" FAUX_ARGS="$BASE/faux-args.log" DEST="$BASE/mac" PY_MAC=python3
export SHM_LIBRE_OCTETS=$((64 * GIO)) MEMOIRE_OCTETS=$((684 * GIO))
export DEBITS_REFERENCE="20,40" DEBITS_HOTE="30,60" DEBITS_GABARIT="30,60" DEBITS_CUMUL="40,240,300"
export CHAUFFE_MIN_S=20 CHAUFFE_MAX_S=30 STABILITE_S=20 FENETRE_S="${FENETRE_S:-90}" VIDAGE_MAX_S=120
export FACTEUR_REFLEXION=0.12 N_CALME=20
export COUPURE="$BASE/coupure" LENTEUR_S="${LENTEUR_S:-1}"
COUPURE_S="${COUPURE_S:-120}"
echo "Répétition à sec des marches · sortie $BASE"

bash "$DEPOT/pod/marches-h100-mac.sh" --a-sec "$W" --nom marches --periode 5 &
principal=$!
(   # la coupure : 30 s après le début du journal de la marche « hôte », pendant COUPURE_S secondes
  until [ -f "$W/seance/m2-hote/journal.jsonl" ]; do sleep 2; done
  sleep 30; date +%s > "$BASE/coupure-debut"; touch "$COUPURE"; echo "== coupure SSH simulée ($COUPURE_S s)"
  sleep "$COUPURE_S"; rm -f "$COUPURE"; date +%s > "$BASE/coupure-fin"; echo "== fin de la coupure"
) &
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
r = json.load(open(os.path.join(M, "marches", "resume.json")))
ok = []
def c(v, t): ok.append(bool(v)); print(("  OK    " if v else "  ÉCHEC ") + t)
print("\nCONTRÔLE DE LA RÉPÉTITION À SEC DES MARCHES")
c(r["manifeste"]["conforme"], "manifeste : machine conforme")
c("minuterie lancée (240 min)" in journal, "minuterie lancée pour 4 h")
c("réglages écrits dans" in journal and "DEBITS_CUMUL=40,240,300" in journal and os.path.exists(os.path.join(S, "reglages.env")),
  "réglages de la séance écrits dans reglages.env et dans l'en-tête du journal")
c(journal.count("début de marches") == 1, "une seule séance lancée")
serve = [l for l in args.splitlines() if l.startswith("vllm serve google/gemma-4-31B-it")]
c(len(serve) == 4 and all("--enable-prompt-tokens-details" in l and "842da3794eaa0b77d5f08bae87a17459d91ff475" in l
                          and "--max-num-batched-tokens 4096 --max-num-seqs 32" in l for l in serve),
  f"{len(serve)} services Gemma, tous épinglés, --enable-prompt-tokens-details, réglage 4096 × 32")
hote = [l for l in serve if "--kv-offloading-size 400 --kv-offloading-backend native" in l]
figes = [l for l in serve if l.rstrip().split("--chat-template ")[-1].split()[0].endswith("tool_chat_template_gemma4_outils_figes.jinja")]
c(len(hote) == 2 and serve.index(hote[0]) == 1 and serve.index(hote[1]) == 3, "cache sur l'hôte aux marches 2 et 4 seulement")
c(len(figes) == 2 and serve.index(figes[0]) == 2 and serve.index(figes[1]) == 3, "gabarit (dernier --chat-template) aux marches 3 et 4 seulement")
h = r["hote"]
c(h["mode"] == "simple" and "VLLM_USE_SIMPLE_KV_OFFLOAD=1" in journal and "/dev/shm 64 Gio" in journal,
  f"place de l'hôte mesurée et choix journalisé : {h['raison']}")
c(args.count("VLLM_USE_SIMPLE_KV_OFFLOAD=1") == 2, "VLLM_USE_SIMPLE_KV_OFFLOAD=1 passé aux deux services avec l'hôte, et à eux seuls")
c("SimpleCPUOffloadConnector" in (r["marches"]["m2-hote"]["connecteur"] or ""), "lignes du connecteur relevées dans vllm.log")
c(r["sante"] is not None, "santé de la référence mesurée")
attendus = {"m1-reference": [20, 40], "m2-hote": [30, 60], "m3-gabarit": [30, 60], "m4-cumul": [40, 240]}
for cle, debits in attendus.items():
    m = r["marches"][cle]
    c(m and [p["debit_par_min"] for p in m["paliers"]] == debits and m["limite_tour_p95_10s"] is not None
      and all(p["tours_suivants_servis_au_dela_du_prefixe"] is not None and p["tokens_neufs_par_s"] for p in m["paliers"]),
      f"{cle} : paliers {[(p['debit_par_min'], p['tour_p95_s']) for p in (m or {}).get('paliers', [])]} analysés, "
      f"limite {(m or {}).get('limite_tour_p95_10s')}")
c("arrêt anticipé après le palier à 240/min" in r["marches"]["m4-cumul"]["arret"] and "300" in r["marches"]["m4-cumul"]["arret"],
  f"arrêt anticipé : {r['marches']['m4-cumul']['arret']}")
c(all(m["arret"] == "pas d'arrêt anticipé" for k, m in r["marches"].items() if k != "m4-cumul"), "pas d'arrêt anticipé ailleurs")
p = r["prefixe"]
c(p.get("m3-gabarit", {}).get("tenu") and not p.get("m1-reference", {}).get("tenu"),
  f"contrôle du préfixe par /tokenize : référence {p.get('m1-reference', {}).get('commun_min')}, gabarit {p.get('m3-gabarit', {}).get('commun_min')} (attendu ≥ 5568)")
a = r["asterisque_gabarit"]
c(a and a["taches_communes"] == 20 and r["calme"]["m3-gabarit"]["reussite"]["total"].endswith("/20"),
  f"astérisque du gabarit : réussite au calme {a and a['gabarit']} contre {a and a['reference']} sur {a and a['taches_communes']} tâches communes")
c(os.path.exists(os.path.join(M, "marches-copie-verifiee.json")), "copie finale vérifiée avant la destruction")
c("destruction SIMULÉE" in lire(M, "marches.log"), "destruction demandée après la copie vérifiée")
debut, fin = int(lire(base, "coupure-debut")), int(lire(base, "coupure-fin"))
c(fin - debut >= 0 and "a disparu" not in lire(M, "marches.log"), f"coupure SSH de {fin - debut} s : le suivi a continué")
for cle in attendus:
    machine = open(os.path.join(S, cle, "journal.jsonl"), "rb").read()
    flux = open(os.path.join(M, "marches.flux", "seance", cle, "journal.jsonl"), "rb").read()
    copie = open(os.path.join(M, "marches", cle, "journal.jsonl"), "rb").read()
    c(flux == machine and copie == machine, f"{cle} : flux continu et copie finale identiques au journal de la machine ({len(machine)} octets)")
cout = 0.0
for cle in attendus:
    for f in (os.path.join(S, cle, "journal.jsonl"), os.path.join(S, cle, "calme", "journal.jsonl")):
        if os.path.exists(f):
            for l in open(f):
                d = json.loads(l)
                if d.get("type") == "robot" and d.get("cout_usd"):
                    cout += d["cout_usd"]
c(cout < 0.05, f"dépense OpenRouter de la répétition : {cout:.4f} $")
print(open(os.path.join(M, "marches", "resume.txt")).read())
print("RÉSULTAT :", "réussi" if all(ok) else "ÉCHEC", "·", base)
sys.exit(0 if all(ok) else 1)
EOF
