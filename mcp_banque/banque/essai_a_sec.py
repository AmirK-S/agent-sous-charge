"""Essai à sec du banc (contrôle technique E1, point 2) : l'agent servi par une API bon marché, le client simulé
de τ², par le serveur MCP à délai fixe. Sert à repérer les tâches ambiguës, pas à mesurer.

  python -m mcp_banque.banque.essai_a_sec --par-scenario 10 --budget 0.90

- Agent : `agent_banque` (règlement, bloc session, température 0, max_tokens figé), Mistral Small 3.2 par OpenRouter
  par défaut, ou `--agent` (Gemma 4 31B : `openrouter/google/gemma-4-31b-it`) ; `--variante` (variante.py).
- Client : `user_simulator` de τ², GPT-6 Luna (G5), température 0.
- Tâches : `dev` seulement, tirées en tournant dans chaque scénario ; une graine neuve par conversation.
- Garde-fou : on s'arrête dès que le coût cumulé (rendu par LiteLLM) dépasse --budget.
- La clé OpenRouter est lue dans ~/.config/openrouter/env et n'est jamais affichée ni écrite.
Les conversations brutes vont dans ~/.cache/agent-sous-charge/essai-a-sec/ (hors du Bureau).
"""
import argparse
import json
import os
import socket
import subprocess
import sys
import threading
import time
from collections import Counter, defaultdict
from concurrent.futures import ThreadPoolExecutor, as_completed
from pathlib import Path

from loguru import logger

logger.remove()
logger.add(sys.stderr, level="ERROR")


def _cle() -> None:
    for ligne in (Path.home() / ".config" / "openrouter" / "env").read_text().splitlines():
        if ligne.strip().startswith(("OPENROUTER_API_KEY", "export OPENROUTER_API_KEY")):
            os.environ["OPENROUTER_API_KEY"] = ligne.split("=", 1)[1].strip().strip('"').strip("'")


_cle()
import litellm  # noqa: E402

litellm.openrouter_key = os.environ.get("OPENROUTER_API_KEY")

from mcp_banque import client as cl  # noqa: E402
from mcp_banque.banque.correcteur import corriger  # noqa: E402
from mcp_banque.banque.taches import charger_gabarits, instancier  # noqa: E402

AGENT = "openrouter/mistralai/mistral-small-3.2-24b-instruct"
CLIENT = "openrouter/openai/gpt-6-luna"
# Prix publics OpenRouter relevés le 08/11/2026, en $ par million de tokens (entrée, sortie). LiteLLM ne les
# connaît pas (il rend 0 $) : on calcule le coût depuis les tokens, sans remise de cache (borne haute).
PRIX = {"assistant": (0.075, 0.20), "user": (0.10, 0.50)}
# Gemma 4 31B (relevé le 10/11/2026) : Chutes (0,12 $/M, 0,012 $/M en cache de préfixe, vérifié : 3 461 tokens sur
# 3 462 relus du cache) puis CoreWeave (0,10 $/M, sans remise). Le coût compté est celui qu'OpenRouter rend pour
# chaque appel (`usage.cost`), cache compris ; la dépense de la clé est partagée avec d'autres sessions.
PRIX_AGENT = {"openrouter/google/gemma-4-31b-it": (0.12, 0.37)}
ARGS_AGENT = {"openrouter/google/gemma-4-31b-it": {"extra_body": {"provider": {
    "order": ["chutes", "coreweave"], "allow_fallbacks": True, "require_parameters": True}}}}


def depense_cle() -> float:
    """Dépense cumulée de la clé, lue chez OpenRouter (la clé n'est jamais affichée)."""
    import urllib.request
    req = urllib.request.Request("https://openrouter.ai/api/v1/key",
                                 headers={"Authorization": f"Bearer {os.environ['OPENROUTER_API_KEY']}"})
    with urllib.request.urlopen(req, timeout=20) as r:
        return float(json.load(r)["data"]["usage"])


def mesures_agent(messages) -> dict:
    """Ce que coûte l'agent : appels au modèle, outils demandés par appel, tokens d'entrée (préremplissage)."""
    appels = [m for m in messages if getattr(m, "role", None) == "assistant" and getattr(m, "usage", None)]
    caches = sum((((getattr(m, "raw_data", None) or {}).get("usage") or {}).get("prompt_tokens_details") or {})
                 .get("cached_tokens", 0) or 0 for m in appels)
    return {"appels_modele": len(appels), "tokens_entree_en_cache": caches,
            "outils_par_appel": [len(m.tool_calls or []) for m in appels],
            "tokens_entree": sum(m.usage.get("prompt_tokens", 0) for m in appels),
            "tokens_sortie": sum(m.usage.get("completion_tokens", 0) for m in appels)}


def cout_tokens(messages) -> dict:
    c = {"assistant": 0.0, "user": 0.0}
    for m in messages:
        u = getattr(m, "usage", None)
        if u and getattr(m, "role", None) in c:
            reel = ((getattr(m, "raw_data", None) or {}).get("usage") or {}).get("cost")
            if reel is not None:  # le coût facturé par OpenRouter pour cet appel, cache de préfixe compris
                c[m.role] += float(reel)
                continue
            pin, pout = PRIX[m.role]
            c[m.role] += (u.get("prompt_tokens", 0) * pin + u.get("completion_tokens", 0) * pout) / 1e6
    return c
SORTIE = Path.home() / ".cache" / "agent-sous-charge" / "essai-a-sec"


def main() -> None:
    p = argparse.ArgumentParser()
    p.add_argument("--par-scenario", type=int, default=10)
    p.add_argument("--budget", type=float, default=0.90)
    p.add_argument("--paralleles", type=int, default=8)
    p.add_argument("--delai-outil", type=float, default=0.3)
    p.add_argument("--graine", type=int, default=20261108)
    p.add_argument("--ids", default=None, help="liste d'identifiants de gabarits, séparés par des virgules (rejeu ciblé)")
    p.add_argument("--etiquette", default="essai")
    p.add_argument("--reglement", default="naturel", choices=["naturel", "x2", "x4", "36k"])
    p.add_argument("--agent", default=AGENT, help="modèle de l'agent, au format LiteLLM")
    p.add_argument("--scenarios", default="S1,S2,S3,W1,W2,W3", help="scénarios joués, séparés par des virgules")
    p.add_argument("--variante", default="", help="« l'agent qui travaille moins » : parallele, court, calcule, rigueur, allege, maxi")
    a = p.parse_args()
    from mcp_banque.banque.variante import fixer, nom as nom_variante
    variante = nom_variante(fixer(a.variante, consigne_en_plus=False))  # dans BANQUE_VARIANTE, pour l'agent, l'orchestrateur et le serveur
    if a.agent in PRIX_AGENT:
        PRIX["assistant"] = PRIX_AGENT[a.agent]

    from tau2.data_model.simulation import TextRunConfig
    from tau2.runner.batch import run_single_task

    s = socket.socket()
    s.bind(("127.0.0.1", 0))
    port = s.getsockname()[1]
    s.close()
    srv = subprocess.Popen([sys.executable, "-m", "mcp_banque.serveur", "--domaine", "banque", "--port", str(port),
                            "--delai-outil", str(a.delai_outil), "--reglement", a.reglement, "--variante", variante],
                           stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    cl.URL = f"http://127.0.0.1:{port}/mcp"
    cl.attendre_serveur(cl.URL)  # une vraie réponse MCP, pas seulement le port ouvert
    cl.brancher_banque(par_mcp=True, reglement=a.reglement)

    if a.ids:
        choix = [g for g in charger_gabarits() if g["id"] in a.ids.split(",")]
    else:
        # Les scénarios en alternance (S1, S2, ..., W3, puis S1...) : si le garde-fou coupe, tous perdent autant.
        choix = []
        par_scen = {scen: charger_gabarits(split="dev", scenario=scen) for scen in a.scenarios.split(",")}
        for k in range(a.par_scenario):
            choix += [gs[k % len(gs)] for gs in par_scen.values()]
    plan = [(g, a.graine + k) for k, g in enumerate(choix)]

    config = TextRunConfig(domain="banque", agent="agent_banque", llm_agent=a.agent, llm_args_agent=ARGS_AGENT.get(a.agent, {}),
                           user="user_simulator", llm_user=CLIENT, llm_args_user={"temperature": 0.0}, max_steps=80)
    dossier = SORTIE / f"{time.strftime('%Y%m%d-%H%M%S')}-{a.etiquette}"
    dossier.mkdir(parents=True, exist_ok=True)
    cout = {"agent": 0.0, "client": 0.0}
    verrou = threading.Lock()
    arret = threading.Event()
    resultats = []

    def jouer(g, graine):
        if arret.is_set():
            return None
        tache = instancier(g["id"], graine)
        t0 = time.time()
        try:
            sim = run_single_task(config, tache, seed=graine)
        except Exception as e:  # noqa: BLE001
            return {"tache": tache.id, "erreur": repr(e)[:300]}
        v = corriger(tache, sim.messages)
        c = cout_tokens(sim.messages)
        v.update({"titre": g["titre"], "duree_s": round(time.time() - t0, 1), "fin": str(sim.termination_reason),
                  "cout_agent": c["assistant"], "cout_client": c["user"],
                  "messages": len(sim.messages), **mesures_agent(sim.messages)})
        with verrou:
            cout["agent"] += v["cout_agent"]
            cout["client"] += v["cout_client"]
            if cout["agent"] + cout["client"] > a.budget:
                arret.set()
            with open(dossier / "conversations.jsonl", "a") as f:
                f.write(json.dumps({"verdict": v, "simulation": json.loads(sim.model_dump_json())}, ensure_ascii=False) + "\n")
        return v

    avant = depense_cle()
    with ThreadPoolExecutor(a.paralleles) as pool:
        futurs = [pool.submit(jouer, g, graine) for g, graine in plan]
        for f in as_completed(futurs):
            v = f.result()
            if v is None:
                continue
            resultats.append(v)
            if "erreur" in v:
                print(f"  ! {v['tache']} : {v['erreur']}")
            else:
                print(f"  {'✓' if v['reussite'] and not v['plafond_depasse'] else '✗'} {v['tache']:<28} graves={v['nb_graves']} "
                      f"tours={v['appels_par_tour']} {v['duree_s']} s  (cumul {cout['agent'] + cout['client']:.3f} $)", flush=True)
    srv.terminate()
    time.sleep(5)
    reel = depense_cle() - avant

    ok = [v for v in resultats if "erreur" not in v]
    par = defaultdict(list)
    for v in ok:
        par[v["scenario"]].append(v)
    bilan = {
        "conversations": len(ok), "erreurs": len(resultats) - len(ok),
        "cout_agent": round(cout["agent"], 4), "cout_client": round(cout["client"], 4),
        "cout_reel_openrouter": round(reel, 4),
        "reussite": round(sum(v["reussite"] and not v["plafond_depasse"] for v in ok) / max(1, len(ok)), 3),
        "par_scenario": {s: {"n": len(vs), "reussite": round(sum(v["reussite"] and not v["plafond_depasse"] for v in vs) / len(vs), 2),
                             "graves": sum(v["nb_graves"] for v in vs)} for s, vs in sorted(par.items())},
        "criteres_rates": dict(Counter(k for v in ok for k in ("etat_final", "actions_obligatoires", "informations_dues", "sans_interdit")
                                       if not v[k])),
        "graves": dict(Counter(x["type"] for v in ok for x in v["graves"])),
        "appels_par_tour_max": max((max(v["appels_par_tour"] or [0]) for v in ok), default=0),
        "appels_par_tour_moyen": round(sum(sum(v["appels_par_tour"]) for v in ok) / max(1, sum(len(v["appels_par_tour"]) for v in ok)), 3),
        "appels_modele_par_conversation": round(sum(v["appels_modele"] for v in ok) / max(1, len(ok)), 2),
        "tours_par_conversation": round(sum(len(v["appels_par_tour"]) for v in ok) / max(1, len(ok)), 2),
        "appels_avec_plusieurs_outils": sum(1 for v in ok for n in v["outils_par_appel"] if n > 1),
        "tokens_entree_par_conversation": round(sum(v["tokens_entree"] for v in ok) / max(1, len(ok))),
        "tokens_sortie_par_conversation": round(sum(v["tokens_sortie"] for v in ok) / max(1, len(ok))),
        "agent": a.agent, "variante": variante, "reglement": a.reglement,
        "plafond_depasse": sum(v["plafond_depasse"] for v in ok),
        "dossier": str(dossier),
    }
    (dossier / "bilan.json").write_text(json.dumps({"bilan": bilan, "verdicts": ok}, ensure_ascii=False, indent=1))
    print(json.dumps(bilan, ensure_ascii=False, indent=1))


if __name__ == "__main__":
    main()
