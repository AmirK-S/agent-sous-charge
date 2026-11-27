#!/usr/bin/env bash
# Gemma 4 26B-A4B avec le gabarit des outils figés (comme pod/servir-gemma-outils-figes.sh pour le 31B : même
# tokenizer, même gabarit, donc même préfixe partagé de 5 568 tokens et même enregistrement rejouable).
# GABARIT_OUTILS=<fichier> : un autre gabarit à la place (mise au point v9 : le gabarit corrigé,
# pod/tool_chat_template_gemma4_outils_figes_corrige.jinja ; campagne v9 : GABARIT_26 du protocole).
set -euo pipefail
ICI="$(cd "$(dirname "$0")" && pwd)"
exec bash "$ICI/servir-gemma26.sh" --chat-template "${GABARIT_OUTILS:-$ICI/tool_chat_template_gemma4_outils_figes.jinja}" \
  --chat-template-content-format string "$@"
