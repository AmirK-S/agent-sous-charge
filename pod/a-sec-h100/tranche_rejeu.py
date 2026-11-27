"""À sec (porte 0) : une tranche d'un VRAI enregistrement de développement (les N premières conversations entières, au format
de Gemma : le convertisseur a besoin de vrais jetons de Gemma), avec son journal, pour la répétition sur le Mac. Rien
n'est écrit dans le dépôt : la sortie est un dossier de la répétition.

  python pod/a-sec-h100/tranche_rejeu.py <dossier de rejeu> <sortie> [--conversations 40]
"""
from __future__ import annotations

import argparse
import json
import os


def main() -> int:
    p = argparse.ArgumentParser()
    p.add_argument("entree")
    p.add_argument("sortie")
    p.add_argument("--conversations", type=int, default=40)
    a = p.parse_args()
    os.makedirs(a.sortie, exist_ok=True)
    gardees: list[str] = []
    with open(os.path.join(a.entree, "conversations.jsonl")) as f, open(os.path.join(a.sortie, "conversations.jsonl"), "w") as g:
        g.write(f.readline())
        appels = [json.loads(l) for l in f if l.strip()]
        for x in appels:
            if x.get("type") == "appel" and x["conv"] not in gardees and len(gardees) < a.conversations:
                gardees.append(x["conv"])
        for x in appels:
            if x.get("type") == "appel" and x["conv"] in gardees:
                g.write(json.dumps(x) + "\n")
    with open(os.path.join(a.entree, "journal-enregistrement.jsonl")) as f, open(os.path.join(a.sortie, "journal-enregistrement.jsonl"), "w") as g:
        for l in f:
            try:
                x = json.loads(l)
            except ValueError:
                continue
            if x.get("conv") in gardees or x.get("type") not in ("tour", "appel", "conversation"):
                g.write(l)
    print(f"{len(gardees)} conversations")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
