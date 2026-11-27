"""Faux sglang.srt.server_args (répétitions à sec) : l'analyseur des options de servir_sglang.sh, avec les valeurs
permises que la v0.5.23 déclare (server_args.py : gemma4 pour --reasoning-parser et --tool-call-parser ; NEXTN pour
--speculative-algorithm ; fp8 pour --quantization ; write_back, write_through, write_through_selective)."""
import argparse

DRAPEAUX = ("--enable-metrics", "--enable-cache-report", "--enable-hierarchical-cache", "--skip-server-warmup")
CHOIX = {"--reasoning-parser": ["auto", "gemma4", "qwen3"], "--tool-call-parser": ["auto", "gemma4", "qwen25"],
         "--speculative-algorithm": ["EAGLE", "EAGLE3", "NEXTN", "STANDALONE", "NGRAM"], "--quantization": ["fp8", "awq", "gptq"],
         "--hicache-write-policy": ["write_back", "write_through", "write_through_selective"]}
ENTIERS = ("--port", "--context-length", "--max-running-requests", "--chunked-prefill-size", "--stream-interval", "--hicache-size",
           "--speculative-num-steps", "--speculative-eagle-topk", "--speculative-num-draft-tokens")
VALEURS = ("--model-path", "--served-model-name", "--chat-template", "--host", "--speculative-draft-model-path",
           "--speculative-draft-model-revision", "--mem-fraction-static")


class ServerArgs:
    @staticmethod
    def add_cli_args(p: argparse.ArgumentParser) -> None:
        for o in DRAPEAUX:
            p.add_argument(o, action="store_true")
        for o, c in CHOIX.items():
            p.add_argument(o, choices=c)
        for o in ENTIERS:
            p.add_argument(o, type=int)
        for o in VALEURS:
            p.add_argument(o, type=float if o == "--mem-fraction-static" else str)
