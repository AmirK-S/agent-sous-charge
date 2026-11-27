"""Faux sglang.launch_server : seulement --help (les options vérifiées par pod/atelier/verifier_sglang.py) ; le service
lui-même est intercepté par pod/a-sec-h100/sglang-python."""
import sys

OPTIONS = ["--model-path", "--served-model-name", "--chat-template", "--mem-fraction-static", "--context-length",
           "--max-running-requests", "--chunked-prefill-size", "--stream-interval", "--enable-metrics", "--enable-cache-report",
           "--quantization", "--speculative-algorithm", "--speculative-draft-model-path", "--speculative-draft-model-revision",
           "--speculative-num-steps", "--speculative-eagle-topk", "--speculative-num-draft-tokens",
           "--enable-hierarchical-cache", "--hicache-size", "--hicache-write-policy", "--reasoning-parser",
           "--tool-call-parser", "--host", "--port"]
if "--help" in sys.argv:
    print("usage: launch_server.py [-h] " + " ".join(f"[{o} X]" for o in OPTIONS) + "\n(faux, répétition à sec)")
    sys.exit(0)
print("faux sglang.launch_server : le service passe par pod/a-sec-h100/sglang-python", file=sys.stderr)
sys.exit(2)
