"""Exporte des conversations enregistrées au format des requêtes que l'agent envoie au modèle (marche E3 n°1).

Pour chaque conversation de l'essai à sec d'E1 (`~/.cache/agent-sous-charge/essai-a-sec/*/conversations.jsonl`,
champ `simulation`), refait la liste des messages telle que l'agent d'E1 l'envoie à chaque appel : message système
de `mcp_banque.banque.agent` (consignes, règlement, bloc session du client tiré de la tâche), accueil, puis les
messages enregistrés ; et les 17 schémas d'outils de l'environnement. Tourne dans le venv de τ² (il faut
`mcp_banque` et `tau2`) ; `pod/verifier_gabarit.py` rend ensuite ces requêtes avec les vrais tokenizers.

  ~/.cache/agent-sous-charge/venv-tau/bin/python pod/exporter_conversations.py --n 10 --sortie <fichier.json>
  (ou --captures <requetes.jsonl> pour reprendre des requêtes capturées par pod/proxy_capture.py)
"""
from __future__ import annotations

import argparse
import json
import pathlib
import sys

DEPOT = pathlib.Path(__file__).resolve().parent.parent
sys.path.insert(0, str(DEPOT))
ESSAI = pathlib.Path.home() / ".cache/agent-sous-charge/essai-a-sec"
ESSAIS = ("20261108-202516-essai1", "20261108-202947-essai2")


def _openai(m: dict) -> dict:
    r = m["role"]
    if r == "tool":
        return {"role": "tool", "tool_call_id": m["id"], "content": m.get("content") or ""}
    if r == "assistant" and m.get("tool_calls"):
        return {"role": "assistant", "content": m.get("content") or None,
                "tool_calls": [{"id": tc["id"], "type": "function",
                                "function": {"name": tc["name"], "arguments": json.dumps(tc["arguments"], ensure_ascii=False)}}
                               for tc in m["tool_calls"]]}
    return {"role": r, "content": m.get("content") or ""}


def main() -> None:
    p = argparse.ArgumentParser()
    p.add_argument("--n", type=int, default=10)
    p.add_argument("--sortie", required=True)
    a = p.parse_args()
    from loguru import logger
    logger.remove()
    from mcp_banque.banque.agent import CONSIGNES, GABARIT, bloc_session, session_de_la_tache
    from mcp_banque.banque.environnement import get_environment
    from mcp_banque.banque.taches import charger_gabarits, instancier

    env = get_environment()
    outils = [t.openai_schema for t in env.get_tools()]
    politique = env.get_policy()
    dev = {g["id"] for g in charger_gabarits(split="dev")}
    convs = []
    for e in ESSAIS:
        for ligne in (ESSAI / e / "conversations.jsonl").read_text().splitlines():
            s = json.loads(ligne)["simulation"]
            gid, graine = s["task_id"].split("#")
            if gid in dev:
                convs.append((s["task_id"], gid, int(graine), s["messages"]))
    convs.sort(key=lambda c: c[0])
    # 10 conversations de développement, en tournant sur les scénarios (S1, S2, S3, W1, W2, W3) pour les mélanger.
    par_scen: dict[str, list] = {}
    for c in convs:
        par_scen.setdefault(c[1].split("-")[0], []).append(c)
    choisies, i = [], 0
    while len(choisies) < a.n and any(par_scen.values()):
        for k in sorted(par_scen):
            if par_scen[k] and len(choisies) < a.n:
                choisies.append(par_scen[k].pop(0))
    sortie = []
    for tid, gid, graine, msgs in choisies:
        tache = instancier(gid, graine)
        systeme = GABARIT.format(consignes=CONSIGNES, reglement=politique.strip(), session=bloc_session(session_de_la_tache(tache)))
        liste = [{"role": "system", "content": systeme}] + [_openai(m) for m in msgs]
        # Les appels au modèle : chaque message de l'agent qui porte un `usage` ; la requête = tout ce qui précède.
        appels = [{"indice": j, "generes": m["usage"]["completion_tokens"], "prompt_api": m["usage"]["prompt_tokens"]}
                  for j, m in enumerate(msgs, start=1) if m["role"] == "assistant" and m.get("usage")]
        sortie.append({"task_id": tid, "messages": liste, "appels": appels})
    pathlib.Path(a.sortie).write_text(json.dumps({"outils": outils, "conversations": sortie}, ensure_ascii=False))
    print(f"{len(sortie)} conversations exportées ({', '.join(c['task_id'] for c in sortie)})")


if __name__ == "__main__":
    main()
