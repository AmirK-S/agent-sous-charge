#!/usr/bin/env bash
# Ouvre une fenêtre macOS où Amir colle sa nouvelle clé API Vast.ai (saisie masquée),
# l'enregistre là où SkyPilot et vastai la lisent, puis vérifie qu'elle lit le solde.
# La clé n'est jamais affichée. L'ancienne est gardée en .ancienne.
set -euo pipefail
K=$(osascript -e 'text returned of (display dialog "Colle ta nouvelle clé API Vast.ai :" default answer "" with hidden answer with title "Vast.ai")') || { echo "Annulé."; exit 1; }
[ -n "$K" ] || { echo "Clé vide, rien n'est changé."; exit 1; }
F="$HOME/.config/vastai/vast_api_key"
mkdir -p "$(dirname "$F")"
[ -f "$F" ] && cp "$F" "$F.ancienne"
umask 077
printf '%s' "$K" > "$F"
unset K
python3 - "$F" <<'EOF'
import json, os, sys, urllib.request
key = open(sys.argv[1]).read().strip()
# (troisième passe de Sol du 23/11) l'hôte vient de VAST_RACINE (https://cloud.vast.ai quand console.vast.ai répond 403)
racine = os.environ.get("VAST_RACINE", "https://console.vast.ai").rstrip("/")
req = urllib.request.Request(racine + "/api/v0/users/current/",
      headers={"Authorization": f"Bearer {key}", "User-Agent": "agent-sous-charge/1"})
try:
    r = json.load(urllib.request.urlopen(req, timeout=30))
    print(f"Clé acceptée. Crédit Vast : {r.get('credit')} $")
except Exception as e:
    print("Clé enregistrée mais refusée par Vast :", getattr(e, "code", ""), e.read()[:200] if hasattr(e, "read") else e)
EOF
