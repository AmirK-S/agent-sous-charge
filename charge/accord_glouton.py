"""Accord glouton token par token entre deux services (marche MTP : le rejeu forcé refuse le décodage spéculatif).

Rejoue les prompts enregistrés à la base (`tokens.jsonl` de `charge.moteur --tokens`, format dans
side-session-notes/…/format-rejeu.md) sur le service en cours, par `/v1/completions` avec le prompt en identifiants de
tokens (vLLM 0.32.0 : `prompt: list[int]`), en glouton (température 0), autant de tokens que la base en a générés,
`return_token_ids`, à `--concurrence` requêtes à la fois (le même lot pour les deux services comparés).

  python -m charge.accord_glouton jouer --enregistrement tokens.jsonl --url http://127.0.0.1:8000 --modele <id> \\
      --sortie DOSSIER/accord.jsonl [--max-appels 400] [--concurrence 32]
  python -m charge.accord_glouton comparer A.jsonl B.jsonl [--sortie comparaison.json]

`comparer` donne, sur les appels communs : part identique de bout en bout, rang du premier désaccord (médiane, p10),
part des tokens d'accord avant le premier désaccord.
"""
from __future__ import annotations

import argparse
import asyncio
import json
import sys
import time

from charge.stats import quantile


def lire_appels(chemin: str, n: int) -> list[dict]:
    appels = []
    with open(chemin) as f:
        for l in f:
            d = json.loads(l)
            if d.get("type") == "appel" and d.get("token_ids"):
                appels.append(d)
                if len(appels) >= n:
                    break
    return appels


async def jouer(a) -> None:
    import httpx
    appels = lire_appels(a.enregistrement, a.max_appels)
    ordre = list(range(len(appels)))
    if a.melanger:   # témoin d'E3 : les mêmes appels, envoyés dans un autre ordre (autres lots), sur le même service
        import random
        random.Random(a.melanger).shuffle(ordre)
    sem = asyncio.Semaphore(a.concurrence)
    res = []

    async def un(i, d, http):
        async with sem:
            corps = {"model": a.modele, "prompt": d["prompt_token_ids"], "max_tokens": len(d["token_ids"]),
                     "temperature": 0.0, "return_token_ids": True, "ignore_eos": False}
            t = time.monotonic()
            try:
                r = await http.post(a.url.rstrip("/") + "/v1/completions", json=corps, timeout=600)
                c = r.json()["choices"][0]
                res.append({"i": i, "conv": d["conv"], "tour": d["tour"], "rang": d["rang"], "token_ids": c.get("token_ids"),
                            "duree_s": round(time.monotonic() - t, 3)})
            except Exception as e:  # noqa: BLE001
                res.append({"i": i, "conv": d["conv"], "erreur": repr(e)[:200]})

    async with httpx.AsyncClient(limits=httpx.Limits(max_connections=a.concurrence * 2)) as http:
        await asyncio.gather(*(un(i, appels[i], http) for i in ordre))
    with open(a.sortie, "w") as f:
        for r in sorted(res, key=lambda r: r["i"]):
            f.write(json.dumps(r) + "\n")
    ok = sum(1 for r in res if r.get("token_ids"))
    print(f"{ok}/{len(appels)} appels rejoués")


def premier_desaccord(x: list, y: list) -> int | None:
    for k, (u, v) in enumerate(zip(x, y)):
        if u != v:
            return k
    return None if len(x) == len(y) else min(len(x), len(y))


def comparer(fa: str, fb: str) -> dict:
    A = {r["i"]: r["token_ids"] for r in map(json.loads, open(fa)) if r.get("token_ids")}
    B = {r["i"]: r["token_ids"] for r in map(json.loads, open(fb)) if r.get("token_ids")}
    communs = sorted(set(A) & set(B))
    rangs, accord, total, identiques = [], 0, 0, 0
    for i in communs:
        k = premier_desaccord(A[i], B[i])
        n = len(A[i])
        total += n
        if k is None:
            identiques += 1
            accord += n
        else:
            rangs.append(k)
            accord += k
    return {"appels": len(communs), "identiques": round(identiques / len(communs), 4) if communs else None,
            "premier_desaccord_median": quantile(rangs, .5), "premier_desaccord_p10": quantile(rangs, .1),
            "tokens_avant_desaccord": round(accord / total, 4) if total else None}


def main() -> None:
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    s = p.add_subparsers(dest="cmd", required=True)
    j = s.add_parser("jouer")
    j.add_argument("--enregistrement", required=True)
    j.add_argument("--url", required=True)
    j.add_argument("--modele", required=True)
    j.add_argument("--sortie", required=True)
    j.add_argument("--max-appels", type=int, default=400)
    j.add_argument("--concurrence", type=int, default=32)
    j.add_argument("--melanger", type=int, default=0, help="graine : envoyer les appels dans un ordre mélangé (témoin)")
    c = s.add_parser("comparer")
    c.add_argument("a")
    c.add_argument("b")
    c.add_argument("--sortie")
    a = p.parse_args()
    if a.cmd == "jouer":
        asyncio.run(jouer(a))
    else:
        r = comparer(a.a, a.b)
        if a.sortie:
            json.dump(r, open(a.sortie, "w"), indent=1)
        print(json.dumps(r, ensure_ascii=False))
        sys.exit(0)


if __name__ == "__main__":
    main()
