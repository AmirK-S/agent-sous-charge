#!/usr/bin/env bash
# Lance le générateur de charge sur le pod, avec ses cœurs réservés et la limite de fichiers ouverts (I14).
#   bash charge/pod/lancer-generateur.sh --paliers 4,6,8 --sortie /workspace/seance/reperage [autres options de charge.moteur]
# COEURS_GENERATEUR : cœurs réservés au générateur (par défaut les 4 derniers) ; vLLM et le serveur MCP
# se lancent avec `taskset -c` sur les autres.
set -euo pipefail
cd "$(dirname "$0")/../.."
n=$(nproc)
COEURS_GENERATEUR="${COEURS_GENERATEUR:-$((n - 4))-$((n - 1))}"
ulimit -n 65535
echo "générateur sur les cœurs $COEURS_GENERATEUR ($n vCPU vus), fichiers ouverts : $(ulimit -n)"
touch "${FICHIER_ACTIVITE:-/workspace/activite}"
exec taskset -c "$COEURS_GENERATEUR" python -m charge.moteur --url "${VLLM_URL:-http://127.0.0.1:8000}" \
  --carte nvidia-smi "$@"
