"""Coût des clients robots, mesuré sur de vraies conversations (ticket E2, livrable 5).

Le robot IA du banc (GPT-6 Luna, fournisseur OpenAI épinglé dans OpenRouter, température 0) parle à un vrai
agent bon marché servi par OpenRouter (Mistral Small 3.2, le modèle candidat, avec les outils du faux banc et son
règlement). Le coût de chaque appel du robot est celui que renvoie OpenRouter (`usage.cost`), recoupé par
tokens × prix du catalogue. Les conversations sont enregistrées : elles servent de **témoins de dérive**
(`derive.py`). Arrêt dur si la dépense passe `--plafond` dollars (0,50 par défaut).

  python -m charge.cout_robots [--n 10]
La clé est lue dans ~/.config/openrouter/env, jamais affichée.
"""
from __future__ import annotations

import argparse
import asyncio
import json
import os
import time

import httpx

from charge.agent import ContexteAgent, PanneTour, jouer_tour
from charge.faux_banc import FauxBanc
from charge.horloge import Horloge
from charge.journal import Journal
from charge.modele import ErreurAgent, Suivi
from charge.robots import ConfigRobotIA, RobotIA, charger_cle_openrouter

AGENT = "mistralai/mistral-small-3.2-24b-instruct"
ORDRE = ["S1", "S2", "S3", "W1", "W2", "W3", "S1", "S2", "W1", "W3", "S3", "W2"]
DOSSIER = os.path.expanduser("~/.cache/agent-sous-charge/cout-robots")


async def prix(http: httpx.AsyncClient, modele: str) -> dict:
    d = (await http.get("https://openrouter.ai/api/v1/models")).json()["data"]
    m = next(x for x in d if x["id"] == modele)["pricing"]
    return {"entree_par_mtok": float(m["prompt"]) * 1e6, "sortie_par_mtok": float(m["completion"]) * 1e6,
            "cache_par_mtok": float(m.get("input_cache_read") or 0) * 1e6}


async def une_conversation(k, scenario, banc, ctx, http, cle, rcfg, depense, plafond) -> dict:
    tache = next(t for t in banc.taches("dev") if t.scenario == scenario and t.id.endswith(f"{k % 10:02d}"))
    conv = await banc.ouvrir(tache, 900_000 + k)
    robot = RobotIA(conv, http, cle, rcfg)
    messages = banc.messages_initiaux(conv)
    trans, metas = [], []
    msg = await robot.premier_message()
    metas.append(msg.meta)
    raison = "fin"
    for tour in range(20):
        trans.append({"robot": msg.texte})
        if depense["usd"] > plafond:
            raison = "plafond"
            break
        messages.append({"role": "user", "content": msg.texte})
        try:
            reponse, appels = await asyncio.wait_for(jouer_tour(ctx, conv, messages, tour, ctx.maintenant()), 120)
        except (PanneTour, ErreurAgent, asyncio.TimeoutError) as e:
            raison = f"agent : {e!r}"[:200]
            break
        trans[-1]["agent"] = reponse
        msg = await robot.repondre(reponse)
        metas.append(msg.meta)
        depense["usd"] += msg.meta.get("cout_usd") or 0
        if msg.fin:
            trans.append({"robot": msg.texte, "fin": True})
            break
    note = await banc.fermer(conv)
    return {"numero": k, "scenario": scenario, "tache": tache.id, "graine": conv.graine, "raison": raison,
            "reussie": note.reussie, "tours": len([t for t in trans if "agent" in t]), "transcription": trans,
            "systeme_robot": robot.systeme, "robot": {
                "appels": len(metas), "tokens_entree": sum(m.get("tokens_entree") or 0 for m in metas),
                "tokens_sortie": sum(m.get("tokens_sortie") or 0 for m in metas),
                "tokens_cache": sum(m.get("tokens_cache") or 0 for m in metas),
                "cout_usd": sum(m.get("cout_usd") or 0 for m in metas),
                "latence_moy_s": round(sum(m.get("latence_s") or 0 for m in metas) / max(1, len(metas)), 3),
                "modeles_servis": sorted({str(m.get("modele_servi")) for m in metas}),
                "fournisseurs_servis": sorted({str(m.get("fournisseur_servi")) for m in metas})}}


async def principal(a) -> None:
    cle = charger_cle_openrouter()
    if not cle:
        raise SystemExit("clé OpenRouter absente : Amir la saisit lui-même (pod/saisir-cle-openrouter.sh)")
    os.makedirs(DOSSIER, exist_ok=True)
    date = time.strftime("%Y%m%d-%H%M%S")
    h = Horloge()
    j = Journal(os.path.join(DOSSIER, f"appels-{date}.jsonl"))
    banc = FauxBanc(delai_outil_s=0.0)
    rcfg = ConfigRobotIA()
    async with httpx.AsyncClient(timeout=httpx.Timeout(120, connect=10)) as http:
        p_robot, p_agent = await prix(http, rcfg.modele), await prix(http, AGENT)
        ctx = ContexteAgent(http, "https://openrouter.ai/api/v1/chat/completions", AGENT, banc, j, h.maintenant, Suivi(),
                            temperature=0.0, max_tokens=400, entetes={"Authorization": f"Bearer {cle}"},
                            extra={"usage": {"include": True}},
                            controle_envoi=os.environ.get("AGENT_CONTROLE_ENVOI", "0") == "1",
                                 controle_actions=os.environ.get("AGENT_CONTROLE_ACTIONS", "0") == "1")
        depense = {"usd": 0.0}
        sem = asyncio.Semaphore(4)

        async def borne(k, s):
            async with sem:
                return await une_conversation(k, s, banc, ctx, http, cle, rcfg, depense, a.plafond)

        convs = await asyncio.gather(*(borne(k, ORDRE[k % len(ORDRE)]) for k in range(a.n)))
    j.fermer()
    with open(os.path.join(DOSSIER, f"conversations-{date}.json"), "w") as f:  # d'abord : rien ne se perd
        json.dump(convs, f, ensure_ascii=False, indent=1)
    appels = [x for x in (json.loads(l) for l in open(j.chemin)) if x["type"] == "appel"]
    agent_in = sum(x["tokens_entree"] or 0 for x in appels)
    agent_out = sum(x["generes"] or 0 for x in appels)
    rb = [c["robot"] for c in convs]
    n = len(convs)
    cout_moy = sum(r["cout_usd"] for r in rb) / n
    recoupe = sum((r["tokens_entree"] - r["tokens_cache"]) * p_robot["entree_par_mtok"] / 1e6
                  + r["tokens_cache"] * p_robot["cache_par_mtok"] / 1e6
                  + r["tokens_sortie"] * p_robot["sortie_par_mtok"] / 1e6 for r in rb) / n
    resume = {
        "date": date, "conversations": n, "robot": rcfg.empreinte(), "prix_robot": p_robot, "agent": AGENT, "prix_agent": p_agent,
        "robot_cout_par_conversation_usd": round(cout_moy, 6), "robot_cout_recoupe_par_tokens_usd": round(recoupe, 6),
        "robot_tokens_entree_moy": round(sum(r["tokens_entree"] for r in rb) / n), "robot_tokens_sortie_moy": round(sum(r["tokens_sortie"] for r in rb) / n),
        "robot_appels_moy": round(sum(r["appels"] for r in rb) / n, 1), "tours_moy": round(sum(c["tours"] for c in convs) / n, 1),
        "robot_latence_moy_s": round(sum(r["latence_moy_s"] for r in rb) / n, 2),
        "agent_tokens_entree_moy": round(agent_in / n), "agent_tokens_sortie_moy": round(agent_out / n),
        "agent_cout_estime_par_conversation_usd": round((agent_in * p_agent["entree_par_mtok"] + agent_out * p_agent["sortie_par_mtok"]) / 1e6 / n, 6),
        "fins": [c["raison"] for c in convs], "reussies_faux_banc": sum(1 for c in convs if c["reussie"]),
        "fournisseurs_servis": sorted({f for r in rb for f in r["fournisseurs_servis"]}),
        "modeles_servis": sorted({f for r in rb for f in r["modeles_servis"]}),
        "depense_totale_usd": round(sum(r["cout_usd"] for r in rb) + (agent_in * p_agent["entree_par_mtok"] + agent_out * p_agent["sortie_par_mtok"]) / 1e6, 4),
    }
    # Face au GPU : H100 SXM Runpod Community 2,69 $/h (arbitrage-cloud.md, 08/11), à plusieurs débits.
    resume["gpu_par_conversation_usd"] = {f"{d}_clients_h": round(2.69 / d, 5) for d in (200, 400, 600, 1000, 2000)}
    resume["robot_sur_gpu"] = {k: round(cout_moy / v, 3) for k, v in resume["gpu_par_conversation_usd"].items()}
    with open(os.path.join(DOSSIER, f"temoins-{date}.json"), "w") as f:
        json.dump({"resume": resume, "conversations": convs}, f, ensure_ascii=False, indent=1)
    with open(os.path.join(DOSSIER, "dernier.json"), "w") as f:
        json.dump({"temoins": f"temoins-{date}.json"}, f)
    print(json.dumps(resume, ensure_ascii=False, indent=1))


def main() -> None:
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("--n", type=int, default=10)
    p.add_argument("--plafond", type=float, default=0.50)
    asyncio.run(principal(p.parse_args()))


if __name__ == "__main__":
    main()
