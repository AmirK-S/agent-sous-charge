#!/usr/bin/env bash
# Banc hors ligne, services HTTP arrêtés par marche(). Même contexte, lots et sel pour tous les candidats.
set -uo pipefail
mode="${1:?verification ou fp8}"; d="$SEANCE/pas-$mode"; mkdir -p "$d"
export HF_HUB_OFFLINE=1
export PATH="$W/venv/bin:$PATH"
command -v ninja >/dev/null || { echo "ninja absent du PATH" >&2; exit 1; }
# Le délai englobe tokenizer, chargements et mesures, et tue aussi les processus enfants.
limite=3600; [ "$mode" = verification ] && limite=900
exec timeout "$limite" bash -s -- "$mode" "$d" <<'BOUCLE'
set -uo pipefail
mode="$1"; d="$2"
vocab=$("$W/venv/bin/python" -c "from huggingface_hub import hf_hub_download; print(hf_hub_download('google/gemma-4-31B-it', 'tokenizer.json', revision='842da3794eaa0b77d5f08bae87a17459d91ff475'))") || exit 1
quant=$("$W/venv/bin/python" -c 'import importlib.util, pathlib; p=pathlib.Path(next(iter(importlib.util.find_spec("vllm").submodule_search_locations)))/"model_executor/layers/quantization/fp8.py"; print("fp8_per_tensor" if "no longer supports online" in p.read_text() else "fp8")' 2>/dev/null) || quant=fp8
printf '%s\n' "$quant" > "$d/quantification.txt"
if [ "$mode" = fp8 ]; then
  cat > "$d/tete-sortie.txt" <<'NOTE'
Non jouée : vLLM 0.32.0, Fp8Config.get_quant_method et OnlineQuantizationConfig.resolve_quant_method_cls
ne quantifient que LinearBase, RoutedExperts et Attention. ParallelLMHead hérite de VocabParallelEmbedding.
Aucune option FP8 pour la tête de sortie de cette pile ; il faut un greffon ou un autre checkpoint.
DeepGEMM requiert des poids par blocs ; aucune conversion de poids improvisée pendant cette séance.
Les noms de noyaux réellement choisis doivent être relus dans les journaux, une option ne prouve pas son emploi.
NOTE
fi
if [ "$mode" = verification ]; then candidats="3 8"; else candidats="${CANDIDATS_FP8:-cutlass triton torch}"; fi
echecs=0
for candidat in $candidats; do
  python3 - "$d/$candidat.config.json" "$mode" "$candidat" "$SPEC_FINALE" "$quant" <<'PY'
import json, sys
p, mode, c, spec, quant = sys.argv[1:]
s = json.loads(spec)
if mode == 'verification': s['num_speculative_tokens'] = int(c)
r = dict(model='google/gemma-4-31B-it', revision='842da3794eaa0b77d5f08bae87a17459d91ff475',
         quantization=quant, max_model_len=32768, gpu_memory_utilization=0.97,
         enable_prefix_caching=True, prefix_cache_retention_interval=32, max_num_seqs=64,
         max_num_batched_tokens=4096, speculative_config=s,
         limit_mm_per_prompt={'image':0, 'audio':0, 'video':0})
if mode == 'fp8':
    if c == 'bf16': r.pop('quantization')
    else: r['kernel_config'] = {'linear_backend':c}
json.dump(r, open(p, 'w'), indent=2)
PY
  # Un processus distinct libère entièrement la carte entre les configurations.
  delai="${DELAI_PAS_S:-1100}"; [ "$mode" = verification ] && delai="${DELAI_PAS_S:-420}"
  [ "$mode" = fp8 ] && [ "${CANDIDATS_FP8:-}" = "bf16 cutlass triton torch" ] && delai=800
  timeout "$delai" "$W/venv/bin/python" "$DEPOT/outils/banc_des_pas.py" mesurer --conversations "$ENREG" \
    --config "$d/$candidat.config.json" --vocab "$vocab" --sortie "$d/$candidat.json" \
    --court > "$d/$candidat.log" 2>&1 && echo mesure > "$d/$candidat.etat" || { echo echec > "$d/$candidat.etat"; echecs=1; }
done
if [ "$mode" = verification ]; then
  [ "$(cat "$d/3.etat")" = mesure ] && [ "$(cat "$d/8.etat")" = mesure ] || exit 1
fi
exit "$echecs"
BOUCLE
