# BROUILLON, NE PAS DÉPOSER : rapport de bug vLLM (MPS + V2 Model Runner)

> **Statut : brouillon écrit le 22/11/2026 pour relecture d'Amir. Rien n'est déposé, rien n'est envoyé.** Le dépôt chez vLLM demande un oui d'Amir.
> Le texte à déposer commence sous la ligne « ---- ISSUE ---- » ; il est en anglais, le reste est pour Amir (en français).
> Sources dans le dépôt : `mesures/debug-mps-18-11.md` (§ 1, 2, 5, 6), `mesures/mps-runner-19-11.md` (§ 1, 2), `mesures/plafond-mps-19-11.md`, `banc/analyse-mps-sol-18-11.md`, `banc/relecture-mps-runner-sol-18-11.md`. Journaux bruts, hors dépôt : `~/.cache/agent-sous-charge/seances/debug-mps-20261118-1608.finale/`, `mps-marlin-20261118-1827.finale/`, `mps-runner-20261118-2313.finale/`.

## Avant de déposer (pour Amir)
1. **Pas de reproduction avec un modèle public.** Nos essais ont tous servi un Gemma 4 26B-A4B affiné par nous (adaptateur LoRA fusionné dans les poids d'origine, même architecture). Le rapport le dit. Idéal : un essai sur `google/gemma-4-26B-A4B-it` avant le dépôt, environ 1 à 2 $ de H100 (nouvelle location, donc ton oui et une page de dépense).
2. **La version de PyTorch n'est pas écrite** dans les fichiers de mesure que j'ai lus (le journal de vLLM ne la donne pas). À relever dans l'image `ghcr.io/amirk-s/agent-sous-charge-gpu:vllm0.32.0-…` avant le dépôt.
3. Les deux tickets vLLM cités (#35288, #53520) viennent de nos notes (`mesures/debug-mps-18-11.md` § 6). Je n'ai pas pu les rouvrir depuis ici : à vérifier en ligne.
4. Les numéros de machine, de chemin et de commit du dépôt privé sont retirés du texte à déposer. Rien d'autre ne l'identifie.
5. « Pas de plantage en 50 min sous V1 » n'est pas une preuve de stabilité (écrit tel quel dans le rapport).

---- ISSUE ----

## [Bug] `illegal memory access` after ~1.5-8 min under CUDA MPS with two vLLM 0.32.0 instances on one H100 (V2 Model Runner); `VLLM_USE_V2_MODEL_RUNNER=0` avoids it

### Summary
Two vLLM 0.32.0 servers sharing one H100 through the CUDA MPS daemon crash with `CUDA error: an illegal memory access was encountered` between 1.5 and 8 minutes after load starts, whichever MoE backend, attention backend, async-scheduling setting or KV-offload connector we use. The same two servers without MPS never crash (about 170 server logs, same image and flags). With `VLLM_USE_V2_MODEL_RUNNER=0` (the previous runner), the same configuration ran about 50 minutes of heavy load under MPS without any crash. Just before each crash the detokenizer receives an absurd token id that decodes as two float32 activations, which suggests the sampled-token buffer is overwritten or reused too early before the fault.

### Environment
- GPU: 1 x NVIDIA H100 80GB HBM3 (SXM, 700 W), driver 615.71.09, CUDA 13.4 as reported by `nvidia-smi`
- vLLM 0.32.0 (log line: `Initializing a V1 LLM engine (v0.32.0)`, then `Using V2 Model Runner`), Python 3.12
- FlashAttention 4 backend (also tried FlashInfer, same crash); `flashinfer-python 0.7.0.post1` (warns that cubin/jit-cache packages are missing)
- PyTorch: *to be filled in before filing*
- MPS: daemon started with `nvidia-cuda-mps-control -d`, `CUDA_MPS_PIPE_DIRECTORY` and `CUDA_MPS_LOG_DIRECTORY` exported to both servers
- Model: Gemma 4 26B-A4B (MoE, 128 experts), fine-tuned with LoRA and merged back into the original weights, served with `--quantization fp8` (online FP8). **Not yet reproduced with the public `google/gemma-4-26B-A4B-it` checkpoint.**
- Speculative decoding: MTP drafter `google/gemma-4-26B-A4B-it-assistant`, 3 speculative tokens (acceptance about 74 %)

### Reproduction (what we ran)
Two servers on one GPU, ports 8001 and 8002, behind a small router that load-balances requests. Each server:

```
vllm serve <gemma-4-26B-A4B checkpoint> \
  --quantization fp8 --max-model-len 32768 \
  --gpu-memory-utilization 0.47 \
  --max-num-batched-tokens 4096 --max-num-seqs 64 \
  --enable-prefix-caching --prefix-caching-hash-algo xxhash \
  --prefix-cache-retention-interval 32 \
  --kv-offloading-size 200 --kv-offloading-backend native \
  --stream-interval 4 \
  --limit-mm-per-prompt '{"image":0,"audio":0,"video":0}' \
  --reasoning-parser gemma4 --tool-call-parser gemma4 --enable-auto-tool-choice \
  --speculative-config '{"method":"mtp","model":"google/gemma-4-26B-A4B-it-assistant","num_speculative_tokens":3,"disable_eagle_block_drop":true}' \
  --port 800{1,2}
```
(plus a custom chat template and `--enable-prompt-tokens-details`, `--enable-logging-iteration-details`, `--cudagraph-metrics`; none of these is related to the fault.) CUDA graph capture is left at its default.

Load: multi-turn tool-calling conversations (long shared prefix, streaming) replayed at about 465 conversation arrivals per minute, split across the two servers.

### Symptom
Both servers die within about 1.5 to 8 minutes. Representative asynchronous trace (async scheduling on, default):

```
File ".../vllm/v1/executor/uniproc_executor.py", line 44, in result
    output = self.async_output.get_output()
File ".../vllm/v1/worker/gpu/async_utils.py", line 174, in get_output
    self.copy_event.synchronize()
torch.AcceleratorError: CUDA error: an illegal memory access was encountered
```

With `CUDA_LAUNCH_BLOCKING=1` the fault is located synchronously in the FP8 activation quantization at the entry of the experts (compiled piecewise region):

```
gemma4.forward -> ... -> fused_moe/runner/moe_runner.py _moe_forward
 -> routed_experts.forward_modular -> quantization/online/moe_base.py apply
 -> fused_moe/modular_kernel.py _fused_experts
 -> fused_moe/experts/triton_moe.py apply -> fused_moe/utils.py moe_kernel_quantize_input -> _fp8_quantize
 -> _custom_ops.py scaled_fp8_quant -> torch.ops._C.dynamic_scaled_fp8_quant
RuntimeError: CUDA error: an illegal memory access was encountered
```

### What we ruled out (each of these still crashes under MPS with V2 runner)
| Change | Result |
|---|---|
| `--no-async-scheduling` | crashes (after 4.8 min; it was healthy before) |
| No KV-offload connector at all | crashes |
| FlashInfer attention instead of FlashAttention | crashes |
| `--moe-backend marlin` (W8A16, no `scaled_fp8_quant` any more; MARLIN verified in logs) | crashes after about 1.5 min (`unspecified launch failure`) |
| FP8 per-block experts (`{"moe":"fp8_per_block"}`, Triton) | crashes |
| `CUDA_LAUNCH_BLOCKING=1` | crashes in about 2 min and names `scaled_fp8_quant` (it is only the first reader of the bad data, see below) |

Not tested: `cudagraph_mode: NONE` with the V2 runner (our first attempt had a JSON quoting error, the second was cut for lack of time), a newer vLLM, a single large instance under MPS.

### Evidence that a token buffer is corrupted before the fault
In 3 of 3 crashes where the API server had time to log its last output, the detokenizer received an out-of-range token id just before the illegal access, e.g. `6906239149575302124`, `-4548001895839842367`, `4529704963642441284`. Read as two float32 each, the last two give (5.30, -7.07) and (0.73, 0.43): activation-like values. So memory meant to hold sampled token ids (int64) contained activations. None of the roughly 170 server logs from runs without MPS contains such a token id. Our reading (a hypothesis, not a proven mechanism): an output buffer is overwritten or reused too early, the bad id is fed back as the next input, and whichever kernel reads it first faults (which is why the "faulty" kernel changes with the MoE backend). `async_utils.py` of the V2 runner appears in 6 of 7 traces.

### Workaround and result
`VLLM_USE_V2_MODEL_RUNNER=0` in the environment of both servers, everything else unchanged (log then shows `gpu_model_runner.py` instead of `gpu/model_runner.py`). Same two-server MPS setup, same model and flags:
- 0 illegal accesses and 0 absurd token ids in about 50 minutes of load, at 465, 535 and 615 conversations per minute (the 707/min step was cut by our time budget and later saturated for load reasons, not by a crash);
- MTP acceptance unchanged (73.6 % vs 74 % on V2), so speculative decoding is not degraded;
- throughput under MPS: the same arrival rate that gave 6.5 s p95 per turn on two servers without MPS (default V2 runner) gives 4.31 s with MPS + V1 runner, and the setup keeps up at 615/min.
Caveat: about 50 minutes is not proof of stability over hours.

### Related reports we found (not verified by us for this draft)
- #35288: corrupted outputs then illegal memory access with MTP under concurrency, no merged fix; on the old runner.
- #53520: output buffer of CUDA graphs reused in the MTP draft, `prompt_logprobs` only; old runner as well.

### What we can provide
Full server logs from the crashing and the working runs, the `CUDA_LAUNCH_BLOCKING=1` trace, the MPS daemon logs, and a reduced reproduction on the public checkpoint if that is useful. Questions: is the V2 runner meant to be supported under MPS yet? Does the async copy of sampled tokens rely on stream ordering that MPS clients break?

---- FIN DE L'ISSUE ----

## Notes d'Amir (hors texte à déposer)
- Chiffres du rapport, un par un : « 1,5 à 8 min », « 4,8 min », « ≈ 170 journaux », « 3 sur 3 », les trois numéros de jeton, « 73,6 % », « 4,31 s contre 6,5 s » : tous dans `mesures/debug-mps-18-11.md` et `mesures/mps-runner-19-11.md`. « ≈ 465 conversations par minute » est le débit d'arrivée du palier d'endurance (`mesures/mps-runner-19-11.md` § 1) ; les fichiers de mesure ne donnent pas le nombre d'appels par seconde de la séance du plantage, il n'est donc pas écrit. Le « 6,5 s » est le témoin v9 sans MPS, sur le runner par défaut de 0.32 (le V2), à 465/min.
- La ligne de commande vient du journal de vLLM du 18/11 (« non-default args », service MPS à `CUDA_LAUNCH_BLOCKING=1`) ; le `{1,2}` est à écrire en deux commandes avant le dépôt.
