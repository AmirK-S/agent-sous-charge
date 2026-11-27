#!/usr/bin/env bash
# Sert Gemma 4 26B-A4B (instruction, MoE : 128 experts, 8 actifs, 3,8 milliards de paramètres actifs) comme
# pod/servir-gemma.sh sert le 31B : mêmes analyseurs gemma4, même gabarit d'origine (tokenizer, tokenizer_config et
# chat_template identiques au 31B sur Hugging Face, vérifiés le 11/11), FP8 en ligne, 32 768 tokens, port 8000.
# QUANTIFICATION_26=aucune : sans --quantization fp8 (repli si le FP8 en ligne ne prend pas sur le MoE ; 52 Go en BF16).
set -euo pipefail
W="${W:-/workspace}"
export HF_HOME="${HF_HOME:-$W/hf}"
export HF_HUB_OFFLINE=1
source "$W/venv/bin/activate"
ICI="$(cd "$(dirname "$0")" && pwd)"
QUANT=(--quantization fp8); [ "${QUANTIFICATION_26:-fp8}" = aucune ] && QUANT=()
# MODELE_26=<dossier> : un 26B réglé et fusionné (pod/distiller-26b.sh, mêmes fichiers que l'original, poids modifiés) à
# la place de l'instantané d'origine ; servi sous son propre nom. La ligne de la révision reste : seance-commune.sh la lit.
SOURCE=(google/gemma-4-26B-A4B-it
  --revision 4d7ae4984b7db7de8f8457170b3f1a419ee76d52)
[ -n "${MODELE_26:-}" ] && SOURCE=("$MODELE_26" --served-model-name "${NOM_SERVI_26:-gemma-4-26B-A4B-distille}")

vllm serve "${SOURCE[@]}" \
  ${QUANT[@]+"${QUANT[@]}"} \
  --enable-auto-tool-choice --tool-call-parser gemma4 --reasoning-parser gemma4 \
  --chat-template "$ICI/tool_chat_template_gemma4.jinja" \
  --limit-mm-per-prompt '{"image":0,"audio":0}' \
  --max-model-len 32768 \
  --gpu-memory-utilization 0.92 \
  --enable-prefix-caching \
  --port 8000 \
  "$@" \
  2>&1 | tee "${VLLM_LOG:-$W/vllm-gemma26.log}"
