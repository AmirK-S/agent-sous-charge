#!/usr/bin/env bash
# Marche E3 n°1 : sert Gemma 4 31B exactement comme pod/servir-gemma.sh, mais avec le gabarit qui range les schémas
# d'outils entre le règlement et le bloc client (pod/tool_chat_template_gemma4_outils_figes.jinja). Le dernier
# --chat-template de la ligne de commande l'emporte sur celui de servir-gemma.sh.
set -euo pipefail
ICI="$(cd "$(dirname "$0")" && pwd)"
# --chat-template-content-format string : sans lui, vLLM 0.32.0 voit dans le gabarit une boucle sur les morceaux du
# contenu (vllm/renderers/hf.py, _detect_content_format), passe en format « openai » et envoie le message système en
# liste de morceaux ; la coupe au marqueur <session> n'est alors jamais faite et le préfixe reste à 3 545 tokens
# (séance des marches du 09/11, contrôle /tokenize de la marche « gabarit »). Nos messages sont du texte.
exec bash "$ICI/servir-gemma.sh" --chat-template "$ICI/tool_chat_template_gemma4_outils_figes.jinja" \
  --chat-template-content-format string "$@"
