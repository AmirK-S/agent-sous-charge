"""Faux `vllm bench serve` : envoie des requêtes au faux agent (débit ou concurrence demandés) et écrit un résultat JSON
avec les champs que lit le repérage (request_throughput, output_throughput, p99_ttft_ms, median_tpot_ms, p95_e2el_ms)."""
import argparse
import json
import math
import os
import threading
import time
import urllib.request

p = argparse.ArgumentParser()
p.add_argument("--base-url"); p.add_argument("--endpoint", default="/v1/chat/completions"); p.add_argument("--model")
p.add_argument("--request-rate", default="2"); p.add_argument("--num-prompts", type=int, default=20)
p.add_argument("--max-concurrency", type=int, default=0)
p.add_argument("--random-prefix-len", type=int, default=0); p.add_argument("--random-input-len", type=int, default=3000)
p.add_argument("--random-output-len", type=int, default=200)
p.add_argument("--result-dir"); p.add_argument("--result-filename"); p.add_argument("--save-result", action="store_true")
a, _ = p.parse_known_args()
fins, debut, verrou = [], time.time(), threading.Lock()
places = threading.Semaphore(a.max_concurrency or a.num_prompts)
prefixe = "règle " * (a.random_prefix_len // 2)


def une(i):
    with places:
        texte = prefixe + f" requête {i} " + "x " * (a.random_input_len // 2)
        corps = json.dumps({"model": a.model, "messages": [{"role": "user", "content": texte}],
                            "max_tokens": a.random_output_len}).encode()
        t = time.time()
        urllib.request.urlopen(urllib.request.Request(a.base_url + a.endpoint, corps, {"Content-Type": "application/json"}),
                               timeout=300).read()
        with verrou:
            fins.append(time.time() - t)


fils = []
rate = float("inf") if a.request_rate == "inf" else float(a.request_rate)
for i in range(a.num_prompts):
    f = threading.Thread(target=une, args=(i,)); f.start(); fils.append(f)
    if not math.isinf(rate):
        time.sleep(1 / rate)
for f in fils:
    f.join()
duree = time.time() - debut
s = sorted(fins)
q = lambda x: s[max(0, math.ceil(x * len(s)) - 1)] * 1000
r = {"faux": True, "completed": len(s), "duration": round(duree, 2), "request_throughput": round(len(s) / duree, 3),
     "output_throughput": round(len(s) * a.random_output_len / duree, 1),
     "p99_ttft_ms": round(q(0.99), 1), "median_tpot_ms": round(q(0.5) / max(1, a.random_output_len), 2),
     "p95_e2el_ms": round(q(0.95), 1), "mean_e2el_ms": round(1000 * sum(s) / len(s), 1)}
os.makedirs(a.result_dir, exist_ok=True)
json.dump(r, open(os.path.join(a.result_dir, a.result_filename), "w"))
print(json.dumps(r))
