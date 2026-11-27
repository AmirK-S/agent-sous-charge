#!/usr/bin/env bash
# Répétition à sec de l'essai rapide sur H100, de bout en bout, sur le Mac : les commandes exactes de la séance
# (pod/essai-h100-mac.sh, pod/essai-h100.sh, pod/servir-modele.sh, pod/servir-gemma.sh), avec :
#   - un faux `vllm` (pod/a-sec-h100/vllm) qui garde ses arguments et sert le faux agent ; un faux `hf` ;
#   - une fausse nvidia-smi pour le manifeste (H100 SXM 700 W, CUDA 13) et des relevés de carte simulés ;
#   - le vrai banc d'E1 (serveur MCP, gabarits, correcteur) du dépôt courant ;
#   - des robots scriptés, sauf 1 conversation par modèle avec le robot IA (moins de 0,01 $ en tout) ;
#   - la minuterie en simulation, la copie en local, la destruction simulée.
# Deux passages : le premier fait échouer le démarrage de Gemma ; le second doit reprendre sans refaire Mistral.
#
#   bash pod/essai-h100-a-sec.sh          # environ 10 minutes ; code 0 = tout passe
set -uo pipefail
DEPOT="$(cd "$(dirname "$0")/.." && pwd)"
# shellcheck source=verrou-a-sec.sh
source "$DEPOT/pod/verrou-a-sec.sh"; prendre_verrou_a_sec essai-h100-a-sec   # une seule répétition à la fois (mêmes ports)
BASE="$HOME/.cache/agent-sous-charge/a-sec-h100/$(date +%Y%m%d-%H%M%S)"
W="$BASE/machine"
mkdir -p "$W/venv/bin"
ln -sf "$DEPOT/pod/a-sec-h100/vllm" "$W/venv/bin/vllm"
ln -sf "$DEPOT/pod/a-sec-h100/hf" "$W/venv/bin/hf"
printf 'export PATH="%s/venv/bin:$PATH"\n' "$W" > "$W/venv/bin/activate"

export A_SEC=1 W VTAU="$HOME/.cache/agent-sous-charge/venv-tau" ROBOT=scripte ROBOTS_IA=1 CARTE=simulee BENCH_S=10
export FAUX_DEPOT="$W/agent-sous-charge" N_CALME="${N_CALME:-20}" FAUX_ARGS="$BASE/faux-args.log" DUREE_MAX_MIN=120 DEST="$BASE/mac" PY_MAC=python3
echo "Répétition à sec de l'essai H100 · sortie $BASE"

echo "== Passage 1 : le démarrage de Gemma échoue (simulé)"
FAUX_ECHEC=gemma bash "$DEPOT/pod/essai-h100-mac.sh" --a-sec "$W" --nom passage1 --periode 5
# Le script du passage 1 finit quelques secondes après COPIE_OK : on attend que seance.pid se libère.
for _ in $(seq 60); do { [ -f "$W/seance.pid" ] && kill -0 "$(cat "$W/seance.pid")" 2>/dev/null; } || break; sleep 1; done
echo "== Passage 2 : reprise sur la même machine"
bash "$DEPOT/pod/essai-h100-mac.sh" --a-sec "$W" --nom passage2 --periode 5

# Ménage : la minuterie simulée et le serveur MCP tournent encore (sur une vraie machine, la destruction les arrête).
tuer_arbre_a_sec() { local p; for p in $(pgrep -P "$1" 2>/dev/null); do tuer_arbre_a_sec "$p"; done; kill "$1" 2>/dev/null; }
for f in minuterie.pid mcp.pid; do [ -f "$W/$f" ] && tuer_arbre_a_sec "$(cat "$W/$f")"; done   # l'arbre : le serveur MCP est un enfant

python3 - "$BASE" <<'EOF'
import json, os, sys
base = sys.argv[1]; W = os.path.join(base, "machine"); S = os.path.join(W, "seance"); M = os.path.join(base, "mac")
et = lambda n: os.path.exists(os.path.join(S, "etapes", n))
lire = lambda *p: open(os.path.join(*p)).read()
args = lire(base, "faux-args.log")
journal1, journal2 = lire(M, "passage1.log"), lire(M, "passage2.log")
seance_log = lire(S, "seance.log")
r = json.load(open(os.path.join(M, "passage2", "resume.json")))
ok = []
def c(v, t): ok.append(v); print(("  OK    " if v else "  ÉCHEC ") + t)
print("\nCONTRÔLE DE LA RÉPÉTITION À SEC DE L'ESSAI H100")
c(r["manifeste"]["conforme"], f"manifeste : machine conforme ({r['manifeste']['cartes'][0]['name']}, {r['manifeste']['cuda']}, {r['manifeste']['vcpu']} vCPU)")
c("minuterie lancée (120 min)" in seance_log and os.path.exists(os.path.join(W, "minuterie.etat")), "minuterie lancée, détachée, état écrit chaque période")
c("passage1-copie-verifiee.json" in os.listdir(M) and "passage2-copie-verifiee.json" in os.listdir(M), "copie finale vérifiée à la fin de chaque passage, avant la destruction")
c("destruction SIMULÉE" in journal1 and "destruction SIMULÉE" in journal2, "destruction demandée seulement après la copie vérifiée")
c("ÉCHEC gemma" in seance_log and "mistral : déjà fait" in seance_log, "reprise : Gemma échoue au passage 1, Mistral n'est pas refait au passage 2")
for m, depot, rev in (("mistral", "mistralai/Mistral-Small-3.2-24B-Instruct-2506", "95a6d26c4bfb886c58daf9d3f7332c857cb27b43"),
                      ("gemma", "google/gemma-4-31B-it", "842da3794eaa0b77d5f08bae87a17459d91ff475")):
    serve = [l for l in args.splitlines() if l.startswith(f"vllm serve {depot}")]
    c(bool(serve) and all("--enable-prompt-tokens-details" in l and rev in l and "--enable-prefix-caching" in l for l in serve),
      f"{m} : vllm serve avec les arguments épinglés, la révision et --enable-prompt-tokens-details")
    c(f"hf download {depot} --revision {rev}" in args, f"{m} : poids demandés à la révision épinglée")
    v = r.get(m) or {}
    cal = v.get("calme") or {}
    c(v.get("fait") and cal.get("conversations") == 20, f"{m} : 20 conversations au calme ({cal.get('conversations')})")
    pz = cal.get("palier_zero", {})
    c(pz.get("tour_p95_s") is not None, f"{m} : palier zéro mesuré, tour p95 {pz.get('tour_p95_s')} s à 2 conversations ({'tenu' if pz.get('tenu') else 'raté'})")
    c(bool(cal.get("reussite", {}).get("par_scenario")), f"{m} : réussite par scénario {cal.get('reussite', {}).get('par_scenario')} (faux agent : la note ne veut rien dire)")
    rb = cal.get("robots_ia", {})
    c(rb.get("conversations") == 1 and (rb.get("cout_total_usd") or 0) > 0, f"{m} : coût réel du robot IA relevé : {rb.get('cout_total_usd')} $ ({rb.get('fournisseurs_servis')})")
    c(bool(v.get("attention")), f"{m} : moteur d'attention relevé : {(v.get('attention') or '')[:70]}")
    c(bool(v.get("sante")), f"{m} : santé de la machine (vllm bench serve) écrite : {v.get('sante')}")
cout = sum(((r.get(m) or {}).get("calme") or {}).get("robots_ia", {}).get("cout_total_usd") or 0 for m in ("mistral", "gemma"))
c(cout < 0.05, f"dépense OpenRouter de la répétition : {cout:.4f} $ (< 0,05 $)")
print("RÉSULTAT :", "réussi" if all(ok) else "ÉCHEC", "·", base)
sys.exit(0 if all(ok) else 1)
EOF
