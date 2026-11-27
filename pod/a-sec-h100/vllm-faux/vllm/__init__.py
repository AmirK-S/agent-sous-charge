"""Faux module `vllm` (répétitions à sec) : juste ce que outils/rejeu_force.py appelle (LLM, SamplingParams,
inputs.TokensPrompt), pour faire tourner le **vrai** outil de rejeu jusqu'au bout sur le Mac.
LLM refuse tout paramètre qui n'est pas un champ d'EngineArgs de vLLM 0.32.0 (liste lue à la source :
champs-engine-args-0.32.0.txt) ; SamplingParams refuse ce qui n'est pas un paramètre d'échantillonnage connu.
generate rend la trace forcée et des log-probabilités déterministes (un écart propre au cache FP8)."""
import hashlib
import math
import os
import random

_ICI = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
CHAMPS = set(open(os.path.join(_ICI, "champs-engine-args-0.32.0.txt")).read().split())
PARAMS = {"temperature", "max_tokens", "logprobs", "ignore_eos", "detokenize", "skip_special_tokens",
          "trace_decode_token_ids", "seed", "top_p", "top_k", "n"}
APPELS = os.environ.get("FAUX_VLLM_JOURNAL")


class SamplingParams:
    def __init__(self, **kw):
        inconnus = set(kw) - PARAMS
        if inconnus:
            raise TypeError(f"SamplingParams : paramètres inconnus {sorted(inconnus)}")
        self.__dict__.update(kw)


class _Lp:
    def __init__(self, v):
        self.logprob = v


class _Sortie:
    def __init__(self, token_ids, logprobs):
        self.token_ids, self.logprobs = token_ids, logprobs


class _Resultat:
    def __init__(self, o):
        self.outputs = [o]


class LLM:
    def __init__(self, model, **kw):
        inconnus = set(kw) - CHAMPS
        if inconnus:
            raise TypeError(f"EngineArgs de vLLM 0.32.0 : champs inconnus {sorted(inconnus)}")
        if not kw.get("enable_trace_replay"):
            raise ValueError("trace replay requires enable_trace_replay=True (input_processor.py)")
        # Comme vLLM 0.32.0 hors ligne : « JIT kernel warmup », qui appelle ninja par le PATH (10/11 : rejeu mort ici)
        import shutil
        if shutil.which("ninja") is None:
            raise FileNotFoundError(2, "No such file or directory", "ninja")
        self.model, self.kw = model, kw
        if APPELS:
            with open(APPELS, "a") as f:
                f.write(f"LLM {model} {sorted(kw.items())!r}\n")

    def generate(self, prompts, params, use_tqdm=False):
        ecart = 0.3 if self.kw.get("kv_cache_dtype") == "fp8" else 0.0
        res = []
        for p, s in zip(prompts, params):
            trace = s.trace_decode_token_ids
            lps = []
            for k, t in enumerate(trace):
                r = random.Random(int(hashlib.sha256(f"{len(p['prompt_token_ids'])}/{k}".encode()).hexdigest()[:12], 16))
                z = {t: 0.0, **{(t + j) % 50000: -abs(r.gauss(2, 1)) - ecart * j for j in range(1, s.logprobs)}}
                m = math.log(sum(math.exp(v) for v in z.values()))
                lps.append({i: _Lp(v - m) for i, v in z.items()})
            res.append(_Resultat(_Sortie(list(trace), lps)))
        return res
