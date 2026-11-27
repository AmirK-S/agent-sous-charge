# Chargé par ultime-h100-commun.sh. Environnement séparé : ne modifie pas vLLM.
eval "$(declare -f servir | sed '1s/servir/servir_vllm_ultime/')"
servir() {
  if [ "$U_MOTEUR" != sglang ]; then servir_vllm_ultime "$@"; return $?; fi
  local d="$1" k
  mkdir -p "$d"
  # Le rejeu est en tokens, sans retokenisation. Cache hôte comparable exigé par la porte CLI.
  detache nohup "$W/sglang/bin/python" -m sglang.launch_server \
    --model-path google/gemma-4-26B-A4B-it --revision 4d7ae4984b7db7de8f8457170b3f1a419ee76d52 --quantization fp8 --speculative-draft-model-path google/gemma-4-26B-A4B-it-assistant \
    --speculative-algorithm NEXTN --speculative-num-steps "$U_K" --speculative-eagle-topk 1 \
    --speculative-num-draft-tokens "$((U_K+1))" --mem-fraction-static 0.47 --port "$PORT_VLLM" \
    --enable-hierarchical-cache --hicache-size 200 --context-length 32768 \
    > "$d/vllm.log" 2>&1 < /dev/null &
  SERVICE=$!
  for k in $(seq 180); do
    curl -sf "http://127.0.0.1:$PORT_VLLM/health" >/dev/null && break
    kill -0 "$SERVICE" 2>/dev/null || return 1
    sleep 5
  done
  curl -sf "http://127.0.0.1:$PORT_VLLM/health" >/dev/null || return 1
  ID=google/gemma-4-26B-A4B-it
  echo 'SGLang : vérifier backend et NEXTN effectifs dans vllm.log' > "$d/attention.txt"
}
u_sglang() {
  local raison="installation ou options requises indisponibles"
  if [ "$A_SEC" = 1 ]; then
    journal "SGLang sauté à sec : aucune installation réseau"; return 0
  fi
  if timeout 300 bash -c '"$W/venv/bin/python" -m venv --system-site-packages "$W/sglang" && "$W/sglang/bin/python" -m pip install "sglang[all]"' > "$SEANCE/sglang-install.log" 2>&1 \
    && "$W/sglang/bin/python" -m sglang.launch_server --help > "$SEANCE/sglang-options.txt" 2>&1 \
    && grep -q -- '--hicache-size' "$SEANCE/sglang-options.txt" \
    && grep -q 'NEXTN' "$SEANCE/sglang-options.txt"; then
    "$W/sglang/bin/python" -m pip freeze > "$SEANCE/sglang-versions.txt"
    # Un échec de compatibilité ne condamne pas les essais vLLM suivants.
    if u_alternance sglang 4096 3 1 sglang; then return 0; fi
    raison="service, cache hybride, métriques ou rejeu incompatibles ; aucun gain retenu"
    arreter_deux || return 1
  fi
  U_MOTEUR=vllm
  journal "SGLang sauté : $raison ; voir sglang-install.log et alternances/sglang"
  echo "$raison" > "$SEANCE/sglang.saute"
}
