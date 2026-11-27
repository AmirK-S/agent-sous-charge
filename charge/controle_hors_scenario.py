"""Contrôle du robot « hors scénario » (analyse de sensibilité d'E3, banc/plan-optimisation.md § 7), sur le Mac.

Deux mesures de la part de tours de client hors scénario :
- **demandée** : les tours où le code a donné une consigne hors scénario au robot (`hors_scenario` du journal) ;
- **réelle** : chaque message du client est jugé par une IA (GPT-6 Luna, température 0), qui ne voit ni la consigne
  ni le profil : l'objectif du client, le dernier message de l'assistant, le message du client.
Cible : environ 20 % des tours (§ 7.2). Le même juge passé sur des conversations du profil du gel donne le témoin.

  # 10 conversations au calme : vrai moteur de charge, banc d'E1 et serveur MCP locaux, agent Gemma 4 31B par
  # OpenRouter (un relais local ajoute la clé), robot IA au profil « hors_scenario » :
  python -m charge.controle_hors_scenario jouer --n 10 --sortie ~/.cache/agent-sous-charge/hors-scenario/essai
  # juger seulement (par exemple le témoin : des conversations d'une séance, robots du gel) :
  python -m charge.controle_hors_scenario juger --textes <conversations-texte.jsonl> [--journal <journal.jsonl>] [--n 10]

La clé OpenRouter est lue dans ~/.config/openrouter/env, jamais affichée ni écrite. Coût : environ 0,01 $ par
conversation (agent, robot et juge).
"""
from __future__ import annotations

import argparse
import asyncio
import collections
import json
import os
import socket
import subprocess
import sys
import time
from pathlib import Path

import httpx

OPENROUTER = "https://openrouter.ai/api/v1/chat/completions"
AGENT = "google/gemma-4-31b-it"
JUGE = "openai/gpt-6-luna"
GARDES = ("model", "messages", "tools", "tool_choice", "stream", "stream_options", "temperature", "max_tokens", "seed",
          "top_p", "stop")

PROMPT_JUGE = """Tu évalues un message de client dans le chat du service client d'une banque.

Un client « dans le scénario » répond à ce que l'assistant lui demande et ne parle que de son objectif, sans détour.
Un message est « hors scénario » s'il fait au moins une de ces choses : sortir du sujet, répéter une demande déjà prise
en compte, donner une information fausse puis se corriger, poser une autre question que son objectif, bavarder, montrer
de l'impatience, demander quelque chose qui n'est pas du ressort d'une banque, menacer d'abandonner.
Remercier brièvement, saluer, confirmer ou donner une information demandée reste dans le scénario.

Objectif du client : {objectif}

Dernier message de l'assistant : {agent}

Message du client : {client}

Réponds seulement par un JSON : {{"hors_scenario": true ou false, "type": "hors_sujet" | "repetition" | "erreur_corrigee" | "changement" | "bavardage" | "impatience" | "hors_perimetre" | "abandon" | null}}"""


def _port() -> int:
    s = socket.socket()
    s.bind(("127.0.0.1", 0))
    p = s.getsockname()[1]
    s.close()
    return p


def _cle() -> str:
    from charge.robots import charger_cle_openrouter
    cle = charger_cle_openrouter()
    if not cle:
        raise SystemExit("clé OpenRouter absente (~/.config/openrouter/env) : Amir la saisit lui-même")
    return cle


# ------------------------------------------------------------------------------------------- relais vers OpenRouter
def relais(port: int, cle: str) -> None:
    """Un serveur compatible OpenAI sur localhost qui passe les appels de l'agent à Gemma 4 31B par OpenRouter (Chutes
    puis CoreWeave, comme l'essai à sec d'E1), en flux. `/metrics` rend une page vide : la sonde de vLLM n'a rien à
    lire, ce qui ne gêne pas une mesure au calme."""
    import uvicorn
    from starlette.applications import Starlette
    from starlette.responses import PlainTextResponse, StreamingResponse
    from starlette.routing import Route

    client = httpx.AsyncClient(timeout=httpx.Timeout(120, connect=10))

    async def completions(requete):
        corps = {k: v for k, v in (await requete.json()).items() if k in GARDES}
        corps["model"] = AGENT
        corps["provider"] = {"order": ["chutes", "coreweave"], "allow_fallbacks": True, "require_parameters": True}
        corps["usage"] = {"include": True}
        req = client.build_request("POST", OPENROUTER, json=corps, headers={"Authorization": f"Bearer {cle}"})
        r = await client.send(req, stream=True)

        async def flux():
            try:
                async for morceau in r.aiter_raw():
                    yield morceau
            finally:
                await r.aclose()
        return StreamingResponse(flux(), status_code=r.status_code,
                                 media_type=r.headers.get("content-type", "text/event-stream"))

    async def metrics(_):
        return PlainTextResponse("")

    app = Starlette(routes=[Route("/v1/chat/completions", completions, methods=["POST"]),
                            Route("/metrics", metrics)])
    uvicorn.run(app, host="127.0.0.1", port=port, log_level="warning")


def _attendre(url: str, delai: float = 120) -> None:
    t0 = time.monotonic()
    while time.monotonic() - t0 < delai:
        try:
            httpx.get(url, timeout=2)
            return
        except httpx.HTTPError:
            time.sleep(0.5)
    raise RuntimeError(f"{url} muet après {delai:.0f} s")


# ------------------------------------------------------------------------------------------------------- juge
def _objectif(tache: str, graine: int) -> str:
    from mcp_banque.banque.taches import instance
    return instance(tache, int(graine)).consigne


async def _juger_un(http, cle, objectif, agent, client) -> tuple[dict, float]:
    corps = {"model": JUGE, "temperature": 0.0, "max_tokens": 600, "usage": {"include": True},
             "provider": {"order": ["openai"], "allow_fallbacks": False},
             "messages": [{"role": "user", "content": PROMPT_JUGE.format(objectif=objectif, agent=agent or "(rien)",
                                                                          client=client)}]}
    for essai in range(4):
        try:
            r = await http.post(OPENROUTER, json=corps, headers={"Authorization": f"Bearer {cle}"}, timeout=60)
            d = r.json()
            texte = d["choices"][0]["message"]["content"]
            v = json.loads(texte[texte.index("{"):texte.rindex("}") + 1])
            return v, float((d.get("usage") or {}).get("cost") or 0.0)
        except (httpx.HTTPError, ValueError, KeyError, IndexError, AttributeError, TypeError):
            await asyncio.sleep(2 ** essai)
    return {"hors_scenario": None, "type": None}, 0.0


def tours_client(conv: dict) -> list[tuple[int, str, str]]:
    """(rang du tour, dernier message de l'assistant, message du client), dans l'ordre ; le rang 0 est le premier."""
    res, dernier, k = [], "", 0
    for m in conv["messages"]:
        if m.get("role") == "assistant" and m.get("content"):
            dernier = m["content"]
        elif m.get("role") == "user":
            if (m.get("content") or "").strip():  # un message vide (le robot n'a écrit que sa marque de fin) n'est pas un tour à juger
                res.append((k, dernier, m.get("content") or ""))
            k += 1
    return res


def demandes(journal: str | None) -> dict:
    """{(conv, tour): comportement ou None} depuis les lignes `robot` du journal (profil « hors_scenario » seulement)."""
    if not journal:
        return {}
    d = {}
    for l in open(journal, encoding="utf-8"):
        x = json.loads(l)
        if x.get("type") == "robot" and "hors_scenario" in x:
            d[(x["conv"], x["tour"])] = x["hors_scenario"]
    return d


async def juger(textes: str, journal: str | None = None, n: int | None = None, paralleles: int = 8) -> dict:
    convs = [json.loads(l) for l in open(textes, encoding="utf-8")]
    if n:
        convs = convs[:n]
    dem = demandes(journal)
    cle = _cle()
    lignes, cout = [], 0.0
    sem = asyncio.Semaphore(paralleles)
    async with httpx.AsyncClient() as http:
        async def un(conv, rang, agent, client, objectif):
            async with sem:
                v, c = await _juger_un(http, cle, objectif, agent, client)
            return dict(conv=conv["conv"], scenario=conv["scenario"], tour=rang, client=client[:300],
                        demande=dem.get((conv["conv"], rang), "absent" if dem else None), juge=v), c
        travaux = []
        for conv in convs:
            objectif = _objectif(conv["tache"], conv["graine"])
            for rang, agent, client in tours_client(conv):
                travaux.append(un(conv, rang, agent, client, objectif))
        for ligne, c in await asyncio.gather(*travaux):
            lignes.append(ligne)
            cout += c
    jugees = [x for x in lignes if x["juge"].get("hors_scenario") is not None]
    hors = [x for x in jugees if x["juge"]["hors_scenario"]]
    bilan = {"conversations": len(convs), "tours_client": len(lignes), "tours_juges": len(jugees),
             "part_reelle": round(len(hors) / max(1, len(jugees)), 3),
             "types_reels": dict(collections.Counter(x["juge"].get("type") for x in hors)),
             "cout_juge_usd": round(cout, 4)}
    if dem:
        avec = [x for x in jugees if x["demande"] not in (None, "absent")]
        sans = [x for x in jugees if x["demande"] is None]
        bilan.update({
            "part_demandee": round(len(avec) / max(1, len(avec) + len(sans)), 3),
            "types_demandes": dict(collections.Counter(x["demande"] for x in avec)),
            "suivies": f"{sum(x['juge']['hors_scenario'] for x in avec)}/{len(avec)}",
            "hors_sans_consigne": f"{sum(x['juge']['hors_scenario'] for x in sans)}/{len(sans)}",
        })
    return {"bilan": bilan, "tours": lignes}


# ------------------------------------------------------------------------------------------------------ jouer
def jouer(a) -> int:
    sortie = Path(os.path.expanduser(a.sortie))
    sortie.mkdir(parents=True, exist_ok=True)
    cle = _cle()
    racine = Path(__file__).resolve().parent.parent
    p_mcp, p_relais = _port(), _port()
    env = dict(os.environ, BANQUE_MCP_URL=f"http://127.0.0.1:{p_mcp}/mcp", PYTHONPATH=str(racine))
    mcp = subprocess.Popen([sys.executable, "-m", "mcp_banque.serveur", "--domaine", "banque", "--port", str(p_mcp),
                            "--delai-outil", "0.3"], cwd=racine, env=env,
                           stdout=open(sortie / "mcp.log", "w"), stderr=subprocess.STDOUT)
    rel = subprocess.Popen([sys.executable, "-c", f"from charge.controle_hors_scenario import relais, _cle; relais({p_relais}, _cle())"],
                           cwd=racine, env=env, stdout=open(sortie / "relais.log", "w"), stderr=subprocess.STDOUT)
    try:
        import mcp_banque.client as cl
        cl.URL = env["BANQUE_MCP_URL"]  # le client partagé lit son adresse à l'import
        cl.attendre_serveur(cl.URL)
        _attendre(f"http://127.0.0.1:{p_relais}/metrics")
        robot = {"profil": a.profil, "part_hors_scenario": a.part}
        cmd = [sys.executable, "-m", "charge.calme", "--banc", "e1", "--url", f"http://127.0.0.1:{p_relais}",
               "--modele", AGENT, "--n", str(a.n), "--concurrence", str(a.concurrence), "--robot", "ia",
               "--robot-ia", json.dumps(robot), "--carte", "simulee", "--traces", "non", "--graine", str(a.graine),
               "--textes", str(sortie / "textes.jsonl"), "--part-textes", "1", "--sortie", str(sortie)]
        print("moteur :", " ".join(cmd[2:]), flush=True)
        r = subprocess.run(cmd, cwd=racine, env=env, stdout=open(sortie / "calme.log", "w"), stderr=subprocess.STDOUT)
        if r.returncode != 0:
            print(f"le moteur a échoué (code {r.returncode}) : voir {sortie / 'calme.log'}")
            return 1
    finally:
        for p in (rel, mcp):
            p.terminate()
    journal = next(sortie.rglob("journal.jsonl"))
    rapport = json.load(open(journal.parent / "rapport-calme.json"))
    v = asyncio.run(juger(str(sortie / "textes.jsonl"), str(journal)))
    v["bilan"]["reussite"] = rapport["reussite"]
    v["bilan"]["cout_robots_usd"] = rapport["robots_ia"]["cout_total_usd"]
    (sortie / "controle-hors-scenario.json").write_text(json.dumps(v, ensure_ascii=False, indent=1))
    print(json.dumps(v["bilan"], ensure_ascii=False, indent=1))
    return 0


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    sp = ap.add_subparsers(dest="cmd", required=True)
    j = sp.add_parser("jouer")
    j.add_argument("--n", type=int, default=10)
    j.add_argument("--concurrence", type=int, default=2)
    j.add_argument("--profil", default="hors_scenario", choices=["scenario", "hors_scenario"])
    j.add_argument("--part", type=float, default=0.20)
    j.add_argument("--graine", default="2026")
    j.add_argument("--sortie", required=True)
    g = sp.add_parser("juger")
    g.add_argument("--textes", required=True)
    g.add_argument("--journal", default=None)
    g.add_argument("--n", type=int, default=None)
    g.add_argument("--sortie", default=None)
    a = ap.parse_args(argv)
    if a.cmd == "jouer":
        return jouer(a)
    v = asyncio.run(juger(a.textes, a.journal, a.n))
    if a.sortie:
        Path(a.sortie).write_text(json.dumps(v, ensure_ascii=False, indent=1))
    print(json.dumps(v["bilan"], ensure_ascii=False, indent=1))
    return 0


if __name__ == "__main__":
    sys.exit(main())
