"""La vérification du venv de SGLang de l'atelier (installer.sh, étape venv-sglang), lancée PAR son interpréteur :
  $W/venv-sglang/bin/python pod/atelier/verifier_sglang.py --version 0.5.23
Écrit un JSON sur la sortie (version, torch et CUDA, modèles Gemma 4 et assistant MTP présents, options du serveur) ;
code 1 et la raison sur la sortie d'erreur si un point manque : les configurations MOTEUR=sglang sont alors refusées.
Rien n'est chargé sur la carte (torch.cuda.is_available ne crée pas de contexte)."""
from __future__ import annotations

import argparse
import importlib.util
import json
import os
import subprocess
import sys

ICI = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.dirname(os.path.dirname(ICI)))
from charge.x30 import SGLANG_OPTIONS, commandes_sglang_a_verifier  # noqa: E402   (charge.x30 : bibliothèque standard seule)


def main() -> int:
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("--version", required=True)
    a = p.parse_args()
    out, raisons = {"python": sys.version.split()[0]}, []
    try:
        import sglang
        out["sglang"] = getattr(sglang, "__version__", "?")
    except Exception as e:  # noqa: BLE001
        print(f"import sglang : {e!r}", file=sys.stderr)
        return 1
    if out["sglang"] != a.version:
        raisons.append(f"version {out['sglang']} ≠ {a.version}")
    # les modèles du Gemma 4 (cible multimodale et assistant MTP « gelé ») dans CETTE version
    for m in ("sglang.srt.models.gemma4_mm", "sglang.srt.models.gemma4_causal", "sglang.srt.models.gemma4_mtp",
              "sglang.srt.speculative.frozen_kv_mtp_worker_v2"):
        try:
            ok = importlib.util.find_spec(m) is not None
        except (ImportError, ValueError):
            ok = False
        out[m] = ok
        if not ok:
            raisons.append(f"module {m} absent")
    try:
        import torch
        out.update(torch=torch.__version__, cuda=torch.version.cuda, cuda_disponible=bool(torch.cuda.is_available()))
        if not out["cuda_disponible"] and os.environ.get("A_SEC") != "1":
            raisons.append("torch ne voit pas la carte (pilote trop ancien pour ce CUDA ?)")
    except Exception as e:  # noqa: BLE001
        raisons.append(f"torch : {e!r}"[:200])
    try:
        import transformers
        out["transformers"] = transformers.__version__
    except Exception as e:  # noqa: BLE001
        raisons.append(f"transformers : {e!r}"[:200])
    try:
        r = subprocess.run([sys.executable, "-m", "sglang.launch_server", "--help"], capture_output=True, text=True, timeout=300)
        aide = r.stdout + r.stderr
        manque = [o for o in SGLANG_OPTIONS if o not in aide]
        out["options_manquantes"] = manque
        if r.returncode != 0 or manque:
            raisons.append(f"launch_server --help : code {r.returncode}, options absentes {manque}")
    except (OSError, subprocess.TimeoutExpired) as e:
        raisons.append(f"launch_server --help : {e!r}"[:200])
    # (relecture de Sol, P2) les commandes COMPLÈTES de servir_sglang.sh analysées par l'analyseur de SGLang lui-même :
    # chaque option connue, chaque valeur permise (gemma4 pour les deux analyseurs, NEXTN, fp8, write_through…), sans lancer
    analyse = []
    try:
        from sglang.srt.server_args import ServerArgs
        for cmd in commandes_sglang_a_verifier():
            p = argparse.ArgumentParser(prog="sglang serve", exit_on_error=False)
            ServerArgs.add_cli_args(p)
            try:
                ns, inconnus = p.parse_known_args(cmd)
                ok_ = not inconnus
                analyse.append({"ok": ok_, "inconnus": inconnus, "mtp": "--speculative-algorithm" in cmd,
                                "hicache": "--enable-hierarchical-cache" in cmd})
                if not ok_:
                    raisons.append(f"options refusées par l'analyseur de SGLang : {inconnus}")
            except (argparse.ArgumentError, SystemExit) as e:
                analyse.append({"ok": False, "erreur": str(e)[:200]})
                raisons.append(f"commande refusée par l'analyseur de SGLang : {e}"[:240])
    except Exception as e:  # noqa: BLE001
        raisons.append(f"analyseur de SGLang (server_args.ServerArgs.add_cli_args) : {e!r}"[:200])
    out["analyse_commandes"] = analyse
    out["raisons"] = raisons
    print(json.dumps(out, ensure_ascii=False))
    if raisons:
        print("; ".join(raisons)[:400], file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
