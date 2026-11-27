#!/usr/bin/env bash
# Marche E3 n°1 : sert Mistral Small 3.2 exactement comme pod/servir-modele.sh, mais avec les schémas d'outils
# figés dans le préfixe partagé (consignes + règlement + outils, puis le bloc client).
# Le greffon pod/gabarit_outils (point d'entrée vllm.general_plugins) corrige mistral_common au démarrage de vLLM,
# seulement si GABARIT_OUTILS_FIGES=1 ; vLLM refuse un gabarit Jinja pour les tokenizers Mistral.
# Les arguments en plus sont passés tels quels à vllm serve (comme pour servir-modele.sh).
set -euo pipefail
ICI="$(cd "$(dirname "$0")" && pwd)"
W="${W:-/workspace}"
export W GABARIT_OUTILS_FIGES=1
if [ -z "${A_SEC:-}" ]; then
  # Installé une fois dans le venv de vLLM ; idempotent.
  "$W/venv/bin/python" -c "import gabarit_outils" 2>/dev/null \
    || VIRTUAL_ENV="$W/venv" "${UV:-/opt/uv/bin/uv}" pip install -q --no-deps "$ICI/gabarit_outils"
fi
exec bash "$ICI/servir-modele.sh" "$@"
