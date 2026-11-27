#!/usr/bin/env bash
# Répétition à sec de la marche E3 n°1, « le gabarit qui fige les outils dans le préfixe », sur le Mac, 0 $.
#   1. sert le faux agent par les vrais scripts de la marche (pod/servir-modele-outils-figes.sh et
#      pod/servir-gemma-outils-figes.sh), avec le faux `vllm` de la répétition H100 (pod/a-sec-h100/vllm) ;
#   2. y fait passer de vraies conversations du banc d'E1 (serveur MCP, robots scriptés, charge.calme), à travers
#      un proxy qui capture chaque requête de chat (pod/proxy_capture.py) ;
#   3. rend ces requêtes avec les vrais tokenizers, gabarit officiel puis outils figés, pour Mistral et Gemma
#      (pod/verifier_gabarit.py --captures), et vérifie le préfixe : partagé entre conversations, gardé entre
#      deux tours, plus aucun recalcul au-delà du neuf ;
#   4. refait la même preuve sur 10 conversations de développement enregistrées à l'essai à sec d'E1.
#
#   bash pod/a-sec-gabarit.sh          # environ 3 minutes ; code 0 = tout passe
set -uo pipefail
DEPOT="$(cd "$(dirname "$0")/.." && pwd)"
BASE="$HOME/.cache/agent-sous-charge/a-sec-gabarit/$(date +%Y%m%d-%H%M%S)"
VTAU="${VTAU:-$HOME/.cache/agent-sous-charge/venv-tau}"
VTOK="${VTOK:-$HOME/.cache/agent-sous-charge/venv-tokenizers}"
W="$BASE/machine"; mkdir -p "$W/venv/bin"
ln -sf "$DEPOT/pod/a-sec-h100/vllm" "$W/venv/bin/vllm"
printf 'export PATH="%s/venv/bin:$PATH"\n' "$W" > "$W/venv/bin/activate"
P_MCP=18765 P_FAUX=18101 P_PROXY=18102 P_GEMMA=18103
PIDS=()
finir() { for p in "${PIDS[@]}"; do pkill -P "$p" 2>/dev/null; kill "$p" 2>/dev/null; done; wait 2>/dev/null; }
trap finir EXIT
attendre() { for _ in $(seq 90); do curl -s -o /dev/null "$1" && return 0; sleep 1; done; return 1; }
echo "Répétition à sec de la marche « outils figés » · sortie $BASE"

# 1. serveur MCP du banc, faux agent servi par le script de la marche, proxy de capture
(cd "$DEPOT" && PYTHONPATH="$DEPOT" "$VTAU/bin/python" -m mcp_banque.serveur --domaine banque --port $P_MCP \
   --delai-outil 0.3 > "$BASE/mcp.log" 2>&1) & PIDS+=($!)
(A_SEC=1 W="$W" FAUX_DEPOT="$DEPOT" VTAU="$VTAU" FAUX_ARGS="$BASE/faux-args.log" VLLM_LOG="$BASE/vllm-mistral.log" \
   bash "$DEPOT/pod/servir-modele-outils-figes.sh" --port $P_FAUX --enable-prompt-tokens-details > /dev/null 2>&1) & PIDS+=($!)
"$VTAU/bin/python" "$DEPOT/pod/proxy_capture.py" --port $P_PROXY --cible "http://127.0.0.1:$P_FAUX" \
   --sortie "$BASE/requetes.jsonl" > "$BASE/proxy.log" 2>&1 & PIDS+=($!)
attendre "http://127.0.0.1:$P_MCP/mcp" && attendre "http://127.0.0.1:$P_FAUX/metrics" && attendre "http://127.0.0.1:$P_PROXY/metrics" \
  || { echo "ÉCHEC : un serveur ne démarre pas (voir $BASE)"; exit 1; }

# 2. six conversations de développement, deux à la fois, robots scriptés, sans temps de réflexion
(cd "$DEPOT" && BANQUE_MCP_URL="http://127.0.0.1:$P_MCP/mcp" PYTHONPATH="$DEPOT" "$VTAU/bin/python" -m charge.calme \
   --banc e1 --url "http://127.0.0.1:$P_PROXY" --modele mistralai/Mistral-Small-3.2-24B-Instruct-2506 --n 6 \
   --concurrence 2 --partie dev --robot scripte --robots-ia 0 --reflexion aucun --max-tokens 512 --carte simulee \
   --traces non --sortie "$BASE/calme" > "$BASE/calme.log" 2>&1) || echo "  (charge.calme a rendu une erreur : voir calme.log)"

# 2 bis. la mesure de k_pre à greffer sur la séance H100, répétée contre le faux agent (le chiffre n'a pas de sens ici)
(cd "$DEPOT" && "$VTAU/bin/python" "$DEPOT/pod/mesurer_k_pre.py" --url "http://127.0.0.1:$P_FAUX" \
   --modele mistralai/Mistral-Small-3.2-24B-Instruct-2506 --repetitions 1 --sortie "$BASE/k_pre.json" > "$BASE/k_pre.log" 2>&1)

# 3. Gemma : le script de la marche doit passer le gabarit « outils figés » en dernier --chat-template
(A_SEC=1 W="$W" FAUX_DEPOT="$DEPOT" VTAU="$VTAU" FAUX_ARGS="$BASE/faux-args.log" VLLM_LOG="$BASE/vllm-gemma.log" \
   bash "$DEPOT/pod/servir-gemma-outils-figes.sh" --port $P_GEMMA > /dev/null 2>&1) & PIDS+=($!)
attendre "http://127.0.0.1:$P_GEMMA/metrics" >/dev/null
finir; trap - EXIT

# 4. preuves avec les vrais tokenizers : requêtes capturées, puis 10 conversations enregistrées
"$VTOK/bin/python" -I "$DEPOT/pod/verifier_gabarit.py" --captures "$BASE/requetes.jsonl" --sortie "$BASE/captures.json" \
   > "$BASE/verif-captures.log" 2>&1; R1=$?
"$VTAU/bin/python" "$DEPOT/pod/exporter_conversations.py" --n 10 --sortie "$BASE/convs10.json" > "$BASE/export.log" 2>&1
"$VTOK/bin/python" -I "$DEPOT/pod/verifier_gabarit.py" "$BASE/convs10.json" --sortie "$BASE/enregistrees.json" \
   > "$BASE/verif-enregistrees.log" 2>&1; R2=$?

python3 - "$BASE" "$R1" "$R2" "$DEPOT" <<'PY'
import json, os, subprocess, sys
base, r1, r2, depot = sys.argv[1], int(sys.argv[2]), int(sys.argv[3]), sys.argv[4]
ok = []
def c(v, t): ok.append(bool(v)); print(("  OK    " if v else "  ÉCHEC ") + t)
lire = lambda n: open(os.path.join(base, n)).read() if os.path.exists(os.path.join(base, n)) else ""
args = lire("faux-args.log").splitlines()
print("\nCONTRÔLE DE LA RÉPÉTITION À SEC DE LA MARCHE « OUTILS FIGÉS »")
m = [l for l in args if "Mistral-Small-3.2" in l]
c(m and all(x in m[-1] for x in ("--tokenizer-mode mistral", "--tool-call-parser mistral", "--enable-prefix-caching",
                                  "95a6d26c4bfb886c58daf9d3f7332c857cb27b43")),
  "Mistral : servi par servir-modele-outils-figes.sh, mêmes arguments épinglés que la référence")
g = [l for l in args if "gemma-4-31B-it" in l]
c(g and g[-1].split("--chat-template")[-1].strip().split()[0].endswith("tool_chat_template_gemma4_outils_figes.jinja"),
  "Gemma : le dernier --chat-template est le gabarit « outils figés »")
env = dict(os.environ, GABARIT_OUTILS_FIGES="1", PYTHONPATH=os.path.join(depot, "pod", "gabarit_outils"))
vtok = os.path.expanduser("~/.cache/agent-sous-charge/venv-tokenizers/bin/python")
act = subprocess.run([vtok, "-c", "import gabarit_outils; print(gabarit_outils.activer())"], env=env, capture_output=True, text=True).stdout.strip()
inact = subprocess.run([vtok, "-c", "import gabarit_outils; print(gabarit_outils.activer())"],
                       env={k: v for k, v in env.items() if k != "GABARIT_OUTILS_FIGES"}, capture_output=True, text=True).stdout.strip()
c(act == "True" and inact == "False", "greffon : actif avec GABARIT_OUTILS_FIGES=1, inactif sans")
kp = json.loads(lire("k_pre.json") or "{}")
c(kp.get("k_pre") is not None and all(q["cache"] > 0 for q in kp.get("points", [])),
  f"mesure de k_pre : tourne, préfixe servi par le cache à chaque requête ({len(kp.get('points', []))} requêtes)")
req = [l for l in lire("requetes.jsonl").splitlines() if l.strip()]
calme = json.load(open(os.path.join(base, "calme", "rapport-calme.json"))) if os.path.exists(os.path.join(base, "calme", "rapport-calme.json")) else {}
c(len(req) >= 20, f"requêtes de l'agent capturées par le proxy : {len(req)} (charge.calme : {calme.get('conversations', '?')} conversations)")
for nom, r, fichier in (("requêtes capturées", r1, "captures.json"), ("10 conversations enregistrées", r2, "enregistrees.json")):
    d = json.loads(lire(fichier) or "{}")
    c(r == 0 and d, f"preuve sur les {nom} : {'réussie' if r == 0 else 'ÉCHEC (voir les journaux)'}")
    for mod in ("mistral", "gemma"):
        if not d:
            continue
        av, ap = d[f"{mod}_avant"], d[f"{mod}_apres"]
        print(f"      {mod:7s} préfixe partagé {av['commun_entre_conversations']['min']} → {ap['commun_entre_conversations']['min']} tokens ; "
              f"recalculés au tour suivant {av['tour_suivant']['recalcules_moyen']} → {ap['tour_suivant']['recalcules_moyen']} "
              f"(dont en plus du neuf {av['tour_suivant']['en_plus_moyen']} → {ap['tour_suivant']['en_plus_moyen']}) ; "
              f"préremplis par conversation {av['prefill_par_conversation_moyen']:.0f} → {ap['prefill_par_conversation_moyen']:.0f}")
print("RÉSULTAT :", "réussi" if all(ok) else "ÉCHEC", "·", base)
sys.exit(0 if all(ok) else 1)
PY
