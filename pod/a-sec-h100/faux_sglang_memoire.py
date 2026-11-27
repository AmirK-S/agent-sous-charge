"""La mémoire de la fausse carte vue par le faux SGLang (pod/a-sec-h100/sglang-python), comme SGLang v0.5.23 :
la part statique = mem_fraction_static × mémoire LIBRE au démarrage (kv_cache_configurator.py) ; le FP8 en ligne
charge d'abord les poids en BF16 (layers/quantization/fp8.py) : 48,25 Gio transitoires, sinon l'OOM.
  python faux_sglang_memoire.py <fraction> <quantification> <faux-carte.txt> <mtp>
Écrit les lignes du journal, puis « OCCUPE <Gio> » ou « OOM »."""
import os
import sys

frac, quant, carte, mtp = float(sys.argv[1]), sys.argv[2], sys.argv[3], int(sys.argv[4])
pris = 0.0
if os.path.exists(carte):
    for l in open(carte):
        try:
            pid, g = l.split()
            os.kill(int(pid), 0)
            pris += float(g)
        except (ValueError, OSError):
            pass
libre = round(78.71 - pris, 2)
poids = 26.34 if quant == "fp8" else 48.25
print(f"[2026-11-19 10:00:00] server_args=ServerArgs(mem_fraction_static={frac}, quantization={quant or None}) (faux)")
if mtp:
    print("[2026-11-19 10:00:00] Detected Gemma4AssistantForCausalLM draft; promoting --speculative-algorithm NEXTN to FROZEN_KV_MTP. (faux)")
if quant == "fp8" and libre < 48.25:
    print(f"[2026-11-19 10:00:01] Scheduler hit an exception: torch.OutOfMemoryError: CUDA out of memory (faux : poids BF16 "
          f"transitoires du FP8 en ligne, 48.25 GiB voulus, {libre} GiB libres)")
    print("OOM")
    sys.exit()
statique = frac * libre
kv = round(statique - poids, 2)
if kv <= 0:
    print(f"[2026-11-19 10:00:02] Scheduler hit an exception: RuntimeError: Not enough memory. Please try to increase "
          f"--mem-fraction-static. (faux, {kv} GB)")
    print("OOM")
    sys.exit()
print(f"[2026-11-19 10:00:02] Load weight end. elapsed=1.00 s, type=Gemma4ForConditionalGeneration, quant={quant}, "
      f"avail mem={libre - poids:.2f} GB, mem usage={poids:.2f} GB.")
print(f"[2026-11-19 10:00:03] KV Cache is allocated. #tokens: {int(kv * 2**30 / 106_496)}, K size: {kv / 2:.2f} GB, V size: {kv / 2:.2f} GB")
print(f"OCCUPE {statique + 3.5:.2f}")
