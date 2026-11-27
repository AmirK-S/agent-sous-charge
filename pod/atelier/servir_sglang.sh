#!/usr/bin/env bash
# Une instance SGLang de l'atelier (MOTEUR=sglang), lancée par servir.sh à la place de pod/servir-gemma26-outils-figes.sh :
#   bash pod/atelier/servir_sglang.sh <arguments de charge.x30 args_sglang> --host 127.0.0.1 --port <p>
# Le même modèle fusionné ($MODELE_26), le même nom servi ($NOM_SERVI_26), le même gabarit ($GABARIT_OUTILS), la tête MTP
# épinglée (dans les arguments), hors ligne ($HF_HOME). La part de la carte : SGLang réserve (1 − mem_fraction_static)
# de la mémoire LIBRE mesurée avant son chargement (kv_cache_configurator.py, _profile_available_bytes) ; la fraction
# est donc calculée ICI, juste avant le démarrage, sur la mémoire libre de ce moment, pour une part statique fixée en
# Gio ($SGLANG_STATIQUE_GIO, charge.x30 place_sglang) : deux instances démarrées l'une après l'autre ont la même part.
# Le journal : $VLLM_LOG (le même nom que pour vLLM : servir.sh, place_reelle et extrait_plantage le relisent).
set -euo pipefail
W="${W:-/workspace}"
export HF_HOME="${HF_HOME:-$W/hf}" HF_HUB_OFFLINE=1
if [ -z "${CUDA_HOME:-}" ] && [ -d /usr/local/cuda ]; then export CUDA_HOME=/usr/local/cuda; fi   # les noyaux compilés à la volée
ICI="$(cd "$(dirname "$0")" && pwd)"; DEPOT="$(cd "$ICI/../.." && pwd)"
PY_SGLANG="${PY_SGLANG:-$W/venv-sglang/bin/python}"
VTAU="${VTAU:-$W/venv-tau}"
LOG="${VLLM_LOG:-$W/sglang.log}"
: "${MODELE_26:?MODELE_26 manquant}" "${SGLANG_STATIQUE_GIO:?SGLANG_STATIQUE_GIO manquant (servir.sh, place.json)}"
if [ "${CARTE:-nvidia-smi}" = nvidia-smi ]; then
  mio=$(nvidia-smi --query-gpu=memory.free --format=csv,noheader,nounits 2>/dev/null | head -1 | tr -d '[:space:]')
  case "$mio" in ''|*[!0-9]*) echo "servir_sglang : mémoire libre illisible ($mio)" | tee -a "$LOG"; exit 2 ;; esac
  fr=$(PYTHONPATH="$DEPOT" "$VTAU/bin/python" -m charge.x30 fraction_sglang --statique-gio "$SGLANG_STATIQUE_GIO" --libre-gio "$(awk "BEGIN {print $mio / 1024}")") \
    || { echo "servir_sglang : fraction refusée" | tee -a "$LOG"; exit 2; }
else
  fr=$(PYTHONPATH="$DEPOT" "$VTAU/bin/python" -m charge.x30 fraction_sglang --statique-gio "$SGLANG_STATIQUE_GIO" --faux-carte "$W/faux-carte.txt") \
    || { echo "servir_sglang : fraction refusée" | tee -a "$LOG"; exit 2; }
fi
f=$(printf '%s' "$fr" | "$VTAU/bin/python" -c "import json, sys; print(json.load(sys.stdin)['fraction'])")
echo "servir_sglang : part statique $SGLANG_STATIQUE_GIO Gio sur $(printf '%s' "$fr" | "$VTAU/bin/python" -c "import json, sys; print(json.load(sys.stdin)['libre_gio'])") Gio libres : mem_fraction_static=$f" >> "$LOG"
# (jamais les crochets de vLLM dans un autre moteur) le PYTHONPATH de l'instance vidé ; le venv de SGLang seul
unset PYTHONPATH VLLM_SERVER_DEV_MODE VLLM_USE_SIMPLE_KV_OFFLOAD
"$PY_SGLANG" -m sglang.launch_server --model-path "$MODELE_26" --served-model-name "${NOM_SERVI_26:-gemma-4-26B-A4B-distille}" \
  --chat-template "${GABARIT_OUTILS:?GABARIT_OUTILS manquant}" --mem-fraction-static "$f" "$@" 2>&1 | tee -a "$LOG"
