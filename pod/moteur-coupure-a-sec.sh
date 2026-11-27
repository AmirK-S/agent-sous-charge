#!/usr/bin/env bash
# Reproduction à sec du plantage du 09/11 (marche 4, début du palier à 75/min) : le moteur en charge forte, avec le vrai
# banc d'E1 (serveur MCP) et un faux agent rapide, sur plusieurs paliers enchaînés ; au milieu du deuxième palier, un
# relais TCP réinitialise d'un coup les connexions ouvertes vers le serveur MCP (le ReadError du 09/11). Le moteur doit
# finir tous ses paliers ; les conversations touchées comptent en panne d'outil.
#   bash pod/moteur-coupure-a-sec.sh       # environ 6 minutes ; code 0 = le moteur survit
set -uo pipefail
DEPOT="$(cd "$(dirname "$0")/.." && pwd)"
# (ports à part : 8775 à 8777 ; peut tourner à côté des autres répétitions)
VTAU="$HOME/.cache/agent-sous-charge/venv-tau"; PY="$VTAU/bin/python"
BASE="$HOME/.cache/agent-sous-charge/a-sec-coupure-mcp/$(date +%Y%m%d-%H%M%S)"; mkdir -p "$BASE"
PORT_MCP=8775; PORT_RELAIS=8776; PORT_AGENT=8777
cd "$DEPOT"
PYTHONPATH="$DEPOT" "$PY" -m mcp_banque.serveur --domaine banque --port $PORT_MCP --delai-outil 0.3 > "$BASE/mcp.log" 2>&1 & mcp=$!
"$PY" pod/a-sec-h100/relais_coupe.py $PORT_RELAIS $PORT_MCP "$BASE/coupe" > "$BASE/relais.log" 2>&1 & relais=$!
PYTHONPATH="$DEPOT" "$PY" -m charge.faux_agent --port $PORT_AGENT --vitesse 20 --max-seqs 256 --nom faux > "$BASE/agent.log" 2>&1 & agent=$!
for _ in $(seq 60); do curl -s -o /dev/null "http://127.0.0.1:$PORT_MCP/mcp" && curl -sf -o /dev/null "http://127.0.0.1:$PORT_AGENT/health" && break; sleep 1; done
echo "Reproduction · sortie $BASE"
BANQUE_MCP_URL="http://127.0.0.1:$PORT_RELAIS/mcp" PYTHONPATH="$DEPOT" "$PY" -m charge.moteur --banc e1 --url "http://127.0.0.1:$PORT_AGENT" \
  --modele faux --partie dev --paliers "${PALIERS:-80,120,150}" --robot scripte --carte simulee --chauffe-min-s 20 --chauffe-max-s 30 \
  --stabilite-s 20 --fenetre-s 45 --vidage-max-s 60 --facteur-reflexion 0.12 --traces non --sortie "$BASE/charge" > "$BASE/moteur.log" 2>&1 &
moteur=$!
( until grep -q '"palier": 1, "evenement": "fenetre"\|"palier":1,"evenement":"fenetre"' "$BASE/charge/journal.jsonl" 2>/dev/null; do sleep 1; done
  sleep 15; touch "$BASE/coupe"; echo "== coupure des connexions MCP" ) &
wait "$moteur"; code=$?
kill $mcp $relais $agent 2>/dev/null
cat "$BASE/relais.log"
"$PY" - "$BASE" "$code" <<'PYEOF'
import json, os, sys, collections
base, code = sys.argv[1], int(sys.argv[2])
L = [json.loads(l) for l in open(os.path.join(base, "charge", "journal.jsonl"))]
fins = [l for l in L if l["type"] == "palier" and l["evenement"] == "fin_fenetre"]
res = collections.Counter(l["resultat"] for l in L if l["type"] == "conversation")
fin = any(l["type"] == "fin" for l in L)
log = open(os.path.join(base, "moteur.log")).read()
ok = []
def c(v, t): ok.append(bool(v)); print(("  OK    " if v else "  ÉCHEC ") + t)
c("coupure" in open(os.path.join(base, "relais.log")).read(), "les connexions MCP ont été coupées en plein palier")
c(code == 0 and fin, f"le moteur finit normalement (code {code})" + ("" if code == 0 else " : " + log.strip().splitlines()[-1][:160]))
c(len(fins) == 3, f"les 3 paliers ont leur fenêtre complète ({len(fins)})")
c("CancelledError" not in log, "aucune annulation qui fuit vers la boucle principale")
c(res.get("erreur_outil", 0) < sum(res.values()) * 0.1 and not res.get("erreur_agent"),
  f"seules les conversations touchées par la coupure tombent, en panne d'outil : {dict(res)}")
print("RÉSULTAT :", "réussi" if all(ok) else "ÉCHEC", "·", base)
sys.exit(0 if all(ok) else 1)
PYEOF
