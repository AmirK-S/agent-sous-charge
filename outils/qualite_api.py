"""Qualité au calme par une API hébergée (OpenRouter), sans GPU : N tâches de **développement** × P passages.

Le même chemin que les mesures de qualité des séances : vrai moteur de charge (`charge.calme`), banc d'E1 et serveur MCP
locaux, robot IA du gel (profil « scenario », aucune part hors scénario, GPT-6 Luna, température 0), correcteur du banc.
Seul l'agent change de place : un relais local (127.0.0.1) passe ses appels à OpenRouter en y ajoutant la clé
(lue dans ~/.config/openrouter/env, jamais affichée ni écrite) et relève le coût de chaque appel.

Les passages sont ceux que la graine de développement tire (2026, celle des calmes des séances : 360 = 90 tâches × 4
passages, par exemple m1-g26 et reference-qualite du 11/11) : passage p d'une tâche = son p-ième tirage. Un
sous-ensemble (tâches, scénarios, ou « tâche#graine ») garde donc les mêmes « tâche#graine » que la série complète,
et se compare conversation par conversation à n'importe quelle autre série (--comparer). Les tâches de test sont
refusées : on ne règle jamais sur elles.

  V=~/.cache/agent-sous-charge/venv-tau/bin/python
  # 26B, variante maxi, les 90 tâches de développement × 1 passage :
  $V -m outils.qualite_api jouer --agent 26b --variante maxi --passages 1 --nom 26b-maxi-p1 --comparer ref31
  # un sous-ensemble : deux scénarios et une tâche, 4 passages chacun
  $V -m outils.qualite_api jouer --agent 26b --variante rigueur --passages 4 --taches S3,W1,W3-montant-01 --nom essai
  # refaire le résumé, ou comparer deux séries déjà jouées
  $V -m outils.qualite_api resumer --nom 26b-maxi-p1 --comparer ~/.cache/agent-sous-charge/qualite-api/26b-aucune-p1

Sortie : ~/.cache/agent-sous-charge/qualite-api/<nom>/ : passages.json (le plan), journal.jsonl et rapport-calme.json
du moteur, textes.jsonl (toutes les conversations, avec les appels d'outils, leurs arguments et le verdict),
couts-agent.jsonl (un appel par ligne : tokens, coût, fournisseur servi), resume.json (réussite par scénario, par
tâche avec les passages distincts, passages perdus et critères manqués, coût réel, comparaison).
"""
from __future__ import annotations

import argparse
import collections
import json
import os
import subprocess
import sys
import time
from pathlib import Path

RACINE = Path(__file__).resolve().parent.parent
if str(RACINE) not in sys.path:
    sys.path.insert(0, str(RACINE))

OPENROUTER = "https://openrouter.ai/api/v1/chat/completions"
DOSSIER = Path(os.path.expanduser("~/.cache/agent-sous-charge/qualite-api"))
MODELES = {"31b": "google/gemma-4-31b-it", "26b": "google/gemma-4-26b-a4b-it"}
# Routage d'OpenRouter : poids en fp8 ou bf16 seulement (le pod sert les poids d'origine en FP8 ; les fp4 s'en
# éloignent), fournisseurs qui acceptent les outils, dans cet ordre, repli permis dans la liste.
FOURNISSEURS = {"31b": ["parasail", "deepinfra", "crusoe", "novita"],
                "26b": ["deepinfra", "novita", "nextbit", "primeintellect"]}
QUANTIFICATIONS = ["fp8", "bf16"]
# Coût de l'agent par conversation, en dollars, mesuré sur l'essai du 16/11 (S3-paiement-03, variantes aucune et maxi :
# 26B 0,0035 et 0,0029 $ chez DeepInfra, 31B 0,0044 et 0,0033 $ chez Parasail, ~5 800 tokens par appel, sans cache),
# arrondi au-dessus ; sert à l'estimation avant de jouer. Le robot : 0,00042 $ (folie-252 du 11/11, 360 conversations).
COUT_AGENT_ESTIME = {"31b": 0.0045, "26b": 0.0035}
COUT_ROBOT_ESTIME = 0.00042
GRAINE_DEV = "2026"
ROBOT = {"profil": "scenario", "part_hors_scenario": 0.0, "fournisseur": "openai,azure,amazon-bedrock"}
GARDES = ("model", "messages", "tools", "tool_choice", "stream", "stream_options", "temperature", "max_tokens", "seed",
          "top_p", "stop")
SEANCES = Path(os.path.expanduser("~/.cache/agent-sous-charge/seances/folie-252-h100-20261111-1249"))
REFERENCES = {"ref31": SEANCES / "reference-qualite" / "journal.jsonl",   # 31B sur le pod, 331/360 (11/11)
              "ref26": SEANCES / "m1-g26" / "qualite" / "journal.jsonl"}  # 26B sur le pod, 297/360 (11/11)


# ------------------------------------------------------------------------------------------------------- le plan
def taches_dev() -> dict[str, list[str]]:
    """{scénario: [identifiants de gabarit]} de la partie développement, dans l'ordre du banc (charge.banc_e1)."""
    from mcp_banque.banque.taches import charger_gabarits
    par = {}
    for g in charger_gabarits(split="dev"):
        par.setdefault(g["scenario"], []).append(g["id"])
    return par


def plan(graine: str, passages: int, filtre: str = "", par_scenario: dict | None = None) -> list[dict]:
    """Les passages à jouer : les 90 × `passages` premiers tirages de la graine (ceux d'un calme de 90 × P
    conversations), passage p = p-ième tirage de la tâche, puis le filtre. Le filtre : identifiants séparés par des
    virgules, chacun un scénario (S3), un gabarit (W3-montant-01) ou un passage (W3-montant-01#123) ; vide : tout."""
    from charge import calendrier as cal
    par = par_scenario or taches_dev()
    toutes = {t for v in par.values() for t in v}
    tirages = cal.Tirages(int(graine), par)
    vus, res = collections.Counter(), []
    for _ in range(len(toutes) * passages):
        _, s, t, g = tirages.client_suivant()
        vus[t] += 1
        res.append({"scenario": s, "tache": t, "graine": g, "passage": vus[t], "conv": f"{t}#{g}"})
    if not filtre.strip():
        return res
    jetons = [x.strip() for x in filtre.split(",") if x.strip()]
    from mcp_banque.banque.taches import charger_gabarits
    test = {g["id"] for g in charger_gabarits(split="test")}
    for x in jetons:
        base = x.split("#")[0]
        if base in test:
            raise SystemExit(f"{x} : tâche de test, interdite (on ne règle que sur le développement)")
        if base not in par and base not in toutes:
            raise SystemExit(f"{x} : ni un scénario ni une tâche de développement")
    garde = [p for p in res if any(x in (p["scenario"], p["tache"], p["conv"]) for x in jetons)]
    manquants = [x for x in jetons if "#" in x and x not in {p["conv"] for p in garde}]
    if manquants:
        raise SystemExit(f"passages absents des {passages} premiers passages de la graine {graine} : {', '.join(manquants)}")
    return garde


# --------------------------------------------------------------------------------------------- relais OpenRouter
def _releve_usage(ligne: bytes) -> dict | None:
    """Une ligne SSE « data: {...} » qui porte l'usage (le dernier morceau d'OpenRouter, avec `usage.include`)."""
    if not ligne.startswith(b"data: {") or b'"usage"' not in ligne:
        return None
    try:
        d = json.loads(ligne[6:])
    except ValueError:
        return None
    u = d.get("usage")
    if not u:
        return None
    return {"fournisseur": d.get("provider"), "modele": d.get("model"), "prompt": u.get("prompt_tokens"),
            "cache": (u.get("prompt_tokens_details") or {}).get("cached_tokens"),
            "completion": u.get("completion_tokens"), "cout_usd": u.get("cost")}


def relais(port: int, modele: str, fournisseurs: list[str], couts: str) -> None:
    """Un serveur compatible OpenAI sur 127.0.0.1 : les appels de l'agent partent chez OpenRouter (clé ajoutée ici),
    en flux ; l'usage de chaque appel est ajouté à `couts`. `/metrics` rend une page vide (pas de vLLM à sonder)."""
    import httpx
    import uvicorn
    from starlette.applications import Starlette
    from starlette.responses import PlainTextResponse, StreamingResponse
    from starlette.routing import Route
    from charge.robots import charger_cle_openrouter

    cle = charger_cle_openrouter()
    client = httpx.AsyncClient(timeout=httpx.Timeout(180, connect=10))
    sortie = open(couts, "a", encoding="utf-8")

    async def completions(requete):
        corps = {k: v for k, v in (await requete.json()).items() if k in GARDES}
        corps["model"] = modele
        corps["provider"] = {"order": fournisseurs, "only": fournisseurs, "allow_fallbacks": True,
                             "require_parameters": True, "quantizations": QUANTIFICATIONS}
        corps["usage"] = {"include": True}
        t0 = time.time()
        req = client.build_request("POST", OPENROUTER, json=corps, headers={"Authorization": f"Bearer {cle}"})
        r = await client.send(req, stream=True)

        async def flux():
            reste, vu = b"", None
            try:
                async for morceau in r.aiter_raw():
                    reste += morceau
                    *lignes, reste = reste.split(b"\n")
                    for l in lignes:
                        vu = _releve_usage(l.strip()) or vu
                    yield morceau
            finally:
                await r.aclose()
                vu = _releve_usage(reste.strip()) or vu
                sortie.write(json.dumps({"t": round(t0, 3), "duree_s": round(time.time() - t0, 3), "statut": r.status_code,
                                         **(vu or {"cout_usd": None})}) + "\n")
                sortie.flush()
        return StreamingResponse(flux(), status_code=r.status_code,
                                 media_type=r.headers.get("content-type", "text/event-stream"))

    async def metrics(_):
        return PlainTextResponse("")

    app = Starlette(routes=[Route("/v1/chat/completions", completions, methods=["POST"]), Route("/metrics", metrics)])
    uvicorn.run(app, host="127.0.0.1", port=port, log_level="warning")


# ------------------------------------------------------------------------------------------------------ résumé
def _lignes(chemin) -> list[dict]:
    with open(chemin, encoding="utf-8") as f:
        return [json.loads(l) for l in f if l.strip()]


def _json(chemin):
    return json.loads(Path(chemin).read_text(encoding="utf-8"))


def _reussies(journal) -> dict[str, bool]:
    """{« tâche#graine »: réussie} d'un journal du moteur (ou du dossier qui le contient)."""
    p = Path(os.path.expanduser(str(REFERENCES.get(str(journal), journal))))
    if p.is_dir():
        p = next(p.rglob("journal.jsonl"))
    return {l["conv"]: bool(l.get("reussie")) and l["resultat"] == "finie"
            for l in _lignes(p) if l.get("type") == "conversation"}


def comparer(a: dict[str, bool], b: dict[str, bool]) -> dict:
    """Comparaison appariée, conversation par conversation, sur les passages communs : b contre a."""
    communs = sorted(set(a) & set(b))
    if not communs:
        return {"communs": 0}
    gagnes = [c for c in communs if b[c] and not a[c]]
    perdus = [c for c in communs if a[c] and not b[c]]
    ra, rb = sum(a[c] for c in communs), sum(b[c] for c in communs)
    return {"communs": len(communs), "score_reference": f"{ra}/{len(communs)}", "score_serie": f"{rb}/{len(communs)}",
            "ecart_points": round(100 * (rb - ra) / len(communs), 1), "gagnes": gagnes, "perdus": perdus}


def resumer(dossier: Path, reference: str | None = None) -> dict:
    journal = next(dossier.rglob("journal.jsonl"))
    plan_ = {p["conv"]: p for p in _json(dossier / "plan.json")["passages"]}
    convs = [l for l in _lignes(journal) if l.get("type") == "conversation"]
    textes = {t["conv"]: t for t in _lignes(dossier / "textes.jsonl")} if (dossier / "textes.jsonl").exists() else {}
    par_sc, par_tache, perdus = collections.defaultdict(lambda: [0, 0]), {}, []
    for c in sorted(convs, key=lambda c: (c["tache"], plan_.get(c["conv"], {}).get("passage", 0))):
        ok = bool(c.get("reussie")) and c["resultat"] == "finie"
        par_sc[c["scenario"]][0] += ok
        par_sc[c["scenario"]][1] += 1
        p = plan_.get(c["conv"], {}).get("passage")
        t = par_tache.setdefault(c["tache"], {"scenario": c["scenario"], "reussies": 0, "jouees": 0, "passages": {}})
        t["reussies"] += ok
        t["jouees"] += 1
        t["passages"][str(p)] = {"conv": c["conv"], "reussie": ok}
        if not ok:
            v = (textes.get(c["conv"]) or {}).get("verdict") or {}
            perdus.append({"conv": c["conv"], "passage": p, "resultat": c["resultat"], "graves": c.get("graves"),
                           "manque": [k for k in ("etat_final", "actions_obligatoires", "informations_dues", "sans_interdit")
                                      if v.get(k) is False] + (["plafond_depasse"] if v.get("plafond_depasse") else [])})
    reussies = sum(v[0] for v in par_sc.values())
    couts = _lignes(dossier / "couts-agent.jsonl") if (dossier / "couts-agent.jsonl").exists() else []
    cout_agent = sum(x.get("cout_usd") or 0 for x in couts)
    rapport = _json(journal.parent / "rapport-calme.json") if (journal.parent / "rapport-calme.json").exists() else {}
    cout_robot = (rapport.get("robots_ia") or {}).get("cout_total_usd") or 0.0
    n = len(convs)
    r = {"nom": dossier.name, "config": _json(dossier / "plan.json")["config"],
         "reussite": {"total": f"{reussies}/{n}", "taux": round(reussies / n, 4) if n else None,
                      "par_scenario": {s: f"{v[0]}/{v[1]}" for s, v in sorted(par_sc.items())},
                      "pannes": {k: v for k, v in collections.Counter(c["resultat"] for c in convs).items() if k != "finie"}},
         "par_tache": dict(sorted(par_tache.items())), "perdus": perdus,
         "cout": {"agent_usd": round(cout_agent, 5), "robot_usd": round(cout_robot, 5),
                  "total_usd": round(cout_agent + cout_robot, 5),
                  "par_conversation_usd": round((cout_agent + cout_robot) / n, 6) if n else None,
                  "agent_par_conversation_usd": round(cout_agent / n, 6) if n else None,
                  "appels_agent": len(couts), "appels_sans_cout": sum(1 for x in couts if x.get("cout_usd") is None),
                  "erreurs_http": sum(1 for x in couts if x.get("statut") != 200),
                  "fournisseurs_servis": dict(collections.Counter(str(x.get("fournisseur")) for x in couts)),
                  "tokens_prompt": sum(x.get("prompt") or 0 for x in couts),
                  "tokens_completion": sum(x.get("completion") or 0 for x in couts)}}
    if reference:
        r["comparaison"] = {"reference": str(reference), **comparer(_reussies(reference), _reussies(journal))}
    (dossier / "resume.json").write_text(json.dumps(r, ensure_ascii=False, indent=1), encoding="utf-8")
    return r


def _afficher(r: dict) -> None:
    print(f"{r['nom']} : réussite {r['reussite']['total']} {r['reussite']['par_scenario']}"
          + (f" ; pannes {r['reussite']['pannes']}" if r["reussite"]["pannes"] else ""))
    c = r["cout"]
    print(f"coût réel : {c['total_usd']:.4f} $ (agent {c['agent_usd']:.4f} $, robot {c['robot_usd']:.4f} $), "
          f"{c['par_conversation_usd']} $ par conversation ; fournisseurs {c['fournisseurs_servis']}")
    if r.get("comparaison", {}).get("communs"):
        k = r["comparaison"]
        print(f"comparaison appariée ({k['communs']} passages communs) : série {k['score_serie']} contre {k['score_reference']} "
              f"pour {k['reference']}, {k['ecart_points']:+.1f} points ; {len(k['gagnes'])} gagnés, {len(k['perdus'])} perdus")
    for p in r["perdus"][:40]:
        print(f"  perdu : {p['conv']} (passage {p['passage']}) {p['resultat']} {','.join(p['manque'])}")


# ------------------------------------------------------------------------------------------------------ jouer
def _port() -> int:
    import socket
    s = socket.socket()
    s.bind(("127.0.0.1", 0))
    p = s.getsockname()[1]
    s.close()
    return p


def _attendre(url: str, delai: float = 120) -> None:
    import httpx
    t0 = time.monotonic()
    while time.monotonic() - t0 < delai:
        try:
            httpx.get(url, timeout=2)
            return
        except httpx.HTTPError:
            time.sleep(0.5)
    raise RuntimeError(f"{url} muet après {delai:.0f} s")


def jouer(a) -> int:
    from charge.robots import charger_cle_openrouter
    from mcp_banque.banque.variante import fixer, nom as nom_variante
    if not charger_cle_openrouter():
        raise SystemExit("clé OpenRouter absente (~/.config/openrouter/env) : Amir la saisit lui-même")
    cle_agent = a.agent.lower()
    modele = MODELES.get(cle_agent, a.agent)
    fournisseurs = [x for x in a.fournisseurs.split(",") if x] if a.fournisseurs else FOURNISSEURS.get(cle_agent, [])
    if not fournisseurs:
        raise SystemExit("--fournisseurs requis pour un modèle hors de 31b et 26b")
    variante = nom_variante(fixer(a.variante, consigne_en_plus=False))   # dans BANQUE_VARIANTE : serveur MCP, consignes et schémas de l'agent
    passages = plan(a.graine, a.passages, a.taches)
    if a.limite:
        passages = passages[:a.limite]
    dossier = DOSSIER / a.nom
    if (dossier / "plan.json").exists() and not a.ecraser:
        raise SystemExit(f"{dossier} existe déjà (--ecraser pour le refaire)")
    dossier.mkdir(parents=True, exist_ok=True)
    for f in ("couts-agent.jsonl", "textes.jsonl"):
        (dossier / f).unlink(missing_ok=True)
    estime = len(passages) * (COUT_AGENT_ESTIME.get(cle_agent, 0.004) + COUT_ROBOT_ESTIME)
    config = {"agent": modele, "fournisseurs": fournisseurs, "quantifications": QUANTIFICATIONS, "variante": variante,
              "graine": a.graine, "passages_par_tache": a.passages, "filtre": a.taches, "limite": a.limite,
              "conversations": len(passages), "concurrence": a.concurrence, "robot": ROBOT, "max_tokens": a.max_tokens,
              "patience_s": a.patience_s, "cout_estime_usd": round(estime, 4), "debut": time.strftime("%Y-%m-%d %H:%M:%S")}
    (dossier / "plan.json").write_text(json.dumps({"config": config, "passages": passages}, ensure_ascii=False, indent=1))
    (dossier / "passages.json").write_text(json.dumps([[p["scenario"], p["tache"], p["graine"]] for p in passages]))
    print(f"{len(passages)} conversations de développement ({modele}, variante {variante}, graine {a.graine}) ; "
          f"coût estimé {estime:.3f} $ (plafond {a.max_usd:.2f} $)", flush=True)
    if estime > a.max_usd:
        raise SystemExit(f"coût estimé {estime:.2f} $ au-dessus de --max-usd {a.max_usd:.2f} $ : rien n'est joué")
    p_mcp, p_relais = _port(), _port()
    env = dict(os.environ, BANQUE_MCP_URL=f"http://127.0.0.1:{p_mcp}/mcp", PYTHONPATH=str(RACINE), BANQUE_VARIANTE=variante)
    env.pop("BANQUE_REGLEMENT", None)  # le règlement naturel, celui des séances
    mcp = subprocess.Popen([sys.executable, "-m", "mcp_banque.serveur", "--domaine", "banque", "--port", str(p_mcp),
                            "--delai-outil", str(a.delai_outil), "--variante", variante], cwd=RACINE, env=env,
                           stdout=open(dossier / "mcp.log", "w"), stderr=subprocess.STDOUT)
    code = (f"from outils.qualite_api import relais; relais({p_relais}, {modele!r}, {fournisseurs!r}, "
            f"{str(dossier / 'couts-agent.jsonl')!r})")
    rel = subprocess.Popen([sys.executable, "-c", code], cwd=RACINE, env=env,
                           stdout=open(dossier / "relais.log", "w"), stderr=subprocess.STDOUT)
    try:
        import mcp_banque.client as cl
        cl.URL = env["BANQUE_MCP_URL"]
        cl.attendre_serveur(cl.URL)
        _attendre(f"http://127.0.0.1:{p_relais}/metrics")
        cmd = [sys.executable, "-m", "charge.calme", "--banc", "e1", "--partie", "dev", "--url", f"http://127.0.0.1:{p_relais}",
               "--modele", modele, "--n", str(len(passages)), "--concurrence", str(a.concurrence),
               "--passages", str(dossier / "passages.json"), "--graine", a.graine,
               "--robot", "ia", "--robot-ia", json.dumps(ROBOT), "--max-tokens", str(a.max_tokens),
               "--patience-s", str(a.patience_s), "--carte", "simulee", "--traces", "non",
               "--textes", str(dossier / "textes.jsonl"), "--part-textes", "1", "--sortie", str(dossier)]
        print("moteur :", " ".join(cmd[2:]), flush=True)
        r = subprocess.run(cmd, cwd=RACINE, env=env, stdout=open(dossier / "calme.log", "w"), stderr=subprocess.STDOUT)
        if r.returncode != 0:
            print(f"le moteur a échoué (code {r.returncode}) : voir {dossier / 'calme.log'}")
            return 1
    finally:
        for p in (rel, mcp):
            p.terminate()
        for p in (rel, mcp):
            try:
                p.wait(timeout=10)
            except subprocess.TimeoutExpired:
                p.kill()
    r = resumer(dossier, a.comparer)
    _afficher(r)
    print(f"résumé : {dossier / 'resume.json'}")
    return 0


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    sp = ap.add_subparsers(dest="cmd", required=True)
    j = sp.add_parser("jouer")
    j.add_argument("--agent", default="26b", help="26b, 31b, ou un identifiant OpenRouter (avec --fournisseurs)")
    j.add_argument("--variante", default="", help="parallele, court, calcule, rigueur, allege, maxi (vide : référence)")
    j.add_argument("--passages", type=int, default=1, help="passages par tâche (1 à 4 pour rester dans les 360 des séances)")
    j.add_argument("--taches", default="", help="sous-ensemble : scénarios, gabarits ou tâche#graine, séparés par des virgules")
    j.add_argument("--limite", type=int, default=0, help="seulement les N premiers passages du plan (essai)")
    j.add_argument("--graine", default=GRAINE_DEV)
    j.add_argument("--concurrence", type=int, default=6)
    j.add_argument("--fournisseurs", default="", help="liste OpenRouter, dans l'ordre (défaut selon l'agent)")
    j.add_argument("--max-tokens", type=int, default=512)
    j.add_argument("--patience-s", type=float, default=120.0, help="attente d'une réponse de l'agent (API plus lente qu'un pod)")
    j.add_argument("--delai-outil", type=float, default=0.3)
    j.add_argument("--max-usd", type=float, default=3.0, help="rien n'est joué si l'estimation dépasse ce plafond")
    j.add_argument("--comparer", default=None, help="ref31, ref26, ou un dossier ou journal d'une autre série")
    j.add_argument("--nom", required=True)
    j.add_argument("--ecraser", action="store_true")
    r = sp.add_parser("resumer")
    r.add_argument("--nom", required=True)
    r.add_argument("--comparer", default=None)
    a = ap.parse_args(argv)
    if a.cmd == "jouer":
        if not 1 <= a.concurrence <= 8:
            raise SystemExit("--concurrence entre 1 et 8 (concurrence modérée chez le fournisseur)")
        return jouer(a)
    res = resumer(DOSSIER / a.nom, a.comparer)
    _afficher(res)
    return 0


if __name__ == "__main__":
    sys.exit(main())
