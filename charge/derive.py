"""Dérive du robot : 10 conversations témoins rejouées au début de chaque séance (protocole v5 §4, I6).

On rejoue le robot sur les **réponses enregistrées de l'agent** (l'agent n'intervient pas : seule la dérive du
robot est mesurée) et l'on compare chaque message du robot à sa version de référence : ressemblance du texte
(rapport de `difflib`, de 0 à 1), même tour de fin, même modèle et même fournisseur servis.

Alerte (proposition, à figer avec le robot) : modèle ou fournisseur servi différent, ou ressemblance moyenne
sous le bruit du robot lui-même moins 0,15. Le bruit se mesure en rejouant les témoins juste après leur
enregistrement (`--reference` sur le même fichier) : à température 0, une API ne rend pas toujours le même texte.

  python -m charge.derive [--temoins FICHIER]          # par défaut, les derniers témoins de cout_robots.py
"""
from __future__ import annotations

import argparse
import asyncio
import difflib
import json
import os
import time

import httpx

from charge.robots import FIN, ConfigRobotIA, charger_cle_openrouter

DOSSIER = os.path.expanduser("~/.cache/agent-sous-charge/cout-robots")


def ressemblance(a: str, b: str) -> float:
    return difflib.SequenceMatcher(None, " ".join(a.lower().split()), " ".join(b.lower().split())).ratio()


async def rejouer(conv: dict, http: httpx.AsyncClient, cle: str, cfg: ConfigRobotIA) -> dict:
    trans = conv["transcription"]
    historique, scores, servis = [], [], set()
    fin_ref = next((i for i, t in enumerate(trans) if t.get("fin")), len(trans))
    fin_rejeu = None
    for i, t in enumerate(trans):
        corps = {"model": cfg.modele, "temperature": cfg.temperature, "max_tokens": cfg.max_tokens,
                 "seed": conv["graine"] % (1 << 31), "provider": {"order": [cfg.fournisseur], "allow_fallbacks": False},
                 "usage": {"include": True},
                 "messages": [{"role": "system", "content": conv["systeme_robot"]}] + historique
                 + ([] if historique else [{"role": "user", "content": "(L'assistant attend votre premier message.)"}])}
        r = (await http.post(cfg.url, json=corps, headers={"Authorization": f"Bearer {cle}"}, timeout=60)).json()
        texte = (r["choices"][0]["message"].get("content") or "")
        servis.add((r.get("model"), r.get("provider")))
        if FIN in texte and fin_rejeu is None:
            fin_rejeu = i
        scores.append(ressemblance(texte.replace(FIN, "").strip(), t["robot"]))
        historique.append({"role": "assistant", "content": t["robot"] + (f" {FIN}" if t.get("fin") else "")})
        if "agent" not in t:
            break
        historique.append({"role": "user", "content": t["agent"]})
    return {"numero": conv["numero"], "ressemblance_moy": round(sum(scores) / len(scores), 3), "messages": len(scores),
            "meme_fin": fin_rejeu == fin_ref, "servis": sorted([str(m), str(f)] for m, f in servis)}


async def principal(a) -> None:
    chemin = a.temoins or os.path.join(DOSSIER, json.load(open(os.path.join(DOSSIER, "dernier.json")))["temoins"])
    d = json.load(open(chemin))
    cle = charger_cle_openrouter()
    cfg = ConfigRobotIA()
    ref_servis = set(d["resume"]["fournisseurs_servis"]) | set(d["resume"]["modeles_servis"])
    async with httpx.AsyncClient() as http:
        res = await asyncio.gather(*(rejouer(c, http, cle, cfg) for c in d["conversations"][:10]))
    moy = round(sum(r["ressemblance_moy"] for r in res) / len(res), 3)
    servis = {x for r in res for paire in r["servis"] for x in paire}
    sortie = {"date": time.strftime("%Y%m%d-%H%M%S"), "temoins": chemin, "ressemblance_moyenne": moy,
              "meme_fin": sum(r["meme_fin"] for r in res), "conversations": len(res),
              "servis": sorted(servis), "servis_identiques": servis <= ref_servis, "detail": res}
    with open(os.path.join(DOSSIER, f"derive-{sortie['date']}.json"), "w") as f:
        json.dump(sortie, f, ensure_ascii=False, indent=1)
    print(json.dumps({k: v for k, v in sortie.items() if k != "detail"}, ensure_ascii=False, indent=1))


def main() -> None:
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("--temoins", default=None)
    asyncio.run(principal(p.parse_args()))


if __name__ == "__main__":
    main()
