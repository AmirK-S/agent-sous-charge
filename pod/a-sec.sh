#!/usr/bin/env bash
# Mode à sec : tout ce qui se vérifie sans GPU, sans clé et sans un centime, en une commande.
#   bash pod/a-sec.sh
# Vérifie : l'environnement τ³ local, les imports du projet, les 97 tâches et le partage 40/57,
# le générateur de charge (aide seulement), le test de fidélité P1.5 (serveur MCP local, 1 246 appels),
# puis les identifiants des fournisseurs vus par SkyPilot (lecture d'identité, gratuite).
# Écrit le 01/11/2026 (séance « prêt à lancer »). Code de sortie 0 = tout passe.
set -uo pipefail
P="$(cd "$(dirname "$0")/.." && pwd)"
C="$HOME/.cache/agent-sous-charge"
V="$C/venv-tau/bin/python"
PORT="${BANQUE_MCP_PORT:-8771}"   # port à part : ne jamais tuer le serveur 8765 d'une autre séance
echec=0
ok()   { printf '  OK    %s\n' "$*"; }
ko()   { printf '  ECHEC %s\n' "$*"; echec=1; }

echo "== 1. Environnement local (hors Bureau) =="
[ -x "$V" ] && ok "venv τ³ : $V ($("$V" --version 2>&1))" || ko "venv τ³ absent : $V (installer : voir pod/installer-pod.sh, partie τ³)"
[ -d "$C/tau2-bench" ] && ok "τ³ au commit $(git -C "$C/tau2-bench" rev-parse --short HEAD) (attendu 96a3ef9)" || ko "τ³ absent : $C/tau2-bench"
[ -f "$P/donnees/partage-taches.json" ] && ok "partage 40/57 présent" || ko "donnees/partage-taches.json absent"

echo "== 2. Imports du projet et jeu de données =="
cd "$C/tau2-bench" || exit 1
PYTHONPATH="$P" "$V" - 2>/dev/null <<EOF
if [ $? -eq 0 ]; then ok "imports et tâches"; else ko "imports ou tâches (relancer sans 2>/dev/null pour voir)"; fi
import json, sys
import mcp_banque.serveur, mcp_banque.client, mcp_banque.fidelite, mcp_banque.abandon, mcp_banque.traces
import mcp_banque.tau2_mcp, mcp_banque.tau2_direct
from tau2.domains.banking_knowledge.environment import get_tasks
t = get_tasks(); assert len(t) == 97, len(t)
p = json.load(open("$P/donnees/partage-taches.json"))
assert len(p["developpement"]) == 40 and len(p["confirmation"]) == 57
ids = {x.id for x in t}; assert set(p["developpement"]) | set(p["confirmation"]) <= ids
print(f"  97 tâches banking_knowledge, 40 développement / 57 confirmation, tous les identifiants existent")
EOF
env -u OPENROUTER_API_KEY PYTHONPATH="$P" "$V" -m mcp_banque.charge --help > /dev/null 2>&1 \
  && ok "générateur de charge : importable sans clé" || ko "mcp_banque.charge ne s'importe pas"

echo "== 3. Fidélité MCP (P1.5) : 97 tâches, direct contre MCP, sans modèle =="
if curl -s -o /dev/null "http://127.0.0.1:$PORT/mcp"; then
  ko "le port $PORT est déjà pris : relancer avec BANQUE_MCP_PORT=<autre port>"
else
  PYTHONPATH="$P" "$V" -m mcp_banque.serveur --port "$PORT" > "$C/a-sec-serveur.log" 2>&1 &
  pid=$!
  for _ in $(seq 1 30); do curl -s -o /dev/null "http://127.0.0.1:$PORT/mcp" && break; sleep 1; done
  if BANQUE_MCP_URL="http://127.0.0.1:$PORT/mcp" PYTHONPATH="$P" "$V" -m mcp_banque.fidelite --paralleles 8 2>/dev/null \
       | grep -E "écart|ouvertes" | tee "$C/a-sec-fidelite.txt" | grep -q " 0 écart"; then
    ok "0 écart (détail : ~/.cache/agent-sous-charge/a-sec-fidelite.txt)"
  else
    ko "écarts ou panne du test de fidélité (~/.cache/agent-sous-charge/a-sec-*.{txt,log})"
  fi
  kill "$pid" 2> /dev/null; wait "$pid" 2> /dev/null
fi

echo "== 4. Suivi du dépôt (règle 9) =="
python3 "$P/outils/verifier_suivi.py" && ok "suivi complet" || echo "  INFO  suivi incomplet (voir ci-dessus) : bloque le commit, pas le lancement"

echo "== 5. Identifiants vus par SkyPilot (lecture gratuite, rien n'est loué) =="
if command -v sky > /dev/null; then
  sortie=$(sky check runpod nebius 2>&1)
  echo "$sortie" | grep -q "RunPod: enabled" && ok "Runpod : clé acceptée (~/.runpod/config.toml)" || ko "Runpod : clé absente ou rejetée. Amir : coller la clé dans ~/.runpod/config.toml ([default] api_key = \"rpa_...\")"
  echo "$sortie" | grep -q "Nebius: enabled" && ok "Nebius : jeton valide" || echo "  INFO  Nebius : jeton expiré (facultatif ; nebius iam get-access-token > ~/.nebius/NEBIUS_IAM_TOKEN.txt)"
else
  ko "sky absent (uv tool install skypilot[runpod,nebius])"
fi
[ -s "$HOME/.config/openrouter/env" ] && grep -q '^OPENROUTER_API_KEY=.\{20,\}' "$HOME/.config/openrouter/env" \
  && ok "OpenRouter : fichier ~/.config/openrouter/env présent (validité non testée à sec)" \
  || ko "OpenRouter : ~/.config/openrouter/env absent ou vide. Amir : printf 'OPENROUTER_API_KEY=%s\n' <clé> > ~/.config/openrouter/env ; chmod 600"

echo
[ $echec -eq 0 ] && echo "À sec : tout passe." || echo "À sec : au moins un point en échec (voir ECHEC ci-dessus)."
exit $echec
