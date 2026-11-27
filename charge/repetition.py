"""Répétition à sec complète, sans GPU ni clé (protocole v5 §12.6 ; contrôle technique d'E2).

Une commande, depuis la racine du dépôt :
  ~/.cache/agent-sous-charge/venv-tau/bin/python -m charge.repetition            # environ 12 minutes
  ~/.cache/agent-sous-charge/venv-tau/bin/python -m charge.repetition --rapide   # environ 5 minutes

Ce qu'elle joue, avec le faux agent (`faux_agent.py`), le faux banc et des robots scriptés :
  A. un palier de bout en bout : chauffe (arrêtée par la règle de stabilité ou la durée maximale), fenêtre,
     vidage ; au moins 100 robots dans la fenêtre ; le tableau de bord en direct est interrogé pendant le palier ;
  B. les chiffres du palier recalculés par un code indépendant (`verif_main.py`) et comparés à l'outil ;
  C. le retard d'envoi p99 < 50 ms relevé pendant le palier ;
  D. une **surcharge volontaire** : la règle du régime stable doit la rejeter ;
  E. des robots qui **raccrochent en direct** (patience courte, serveur lent) : avec un bon serveur, les
     générations abandonnées s'arrêtent et la sonde ne voit rien ; avec un serveur volontairement défectueux
     (il ne coupe pas), la sonde des orphelines doit le voir.
Le temps de réflexion est comprimé (`facteur_reflexion`) pour tenir en quelques minutes ; la patience (30 s),
les seuils et le délai des outils (300 ms) restent ceux du protocole.
Sortie : ~/.cache/agent-sous-charge/repetition/<date>/ (journaux, rapports, tableau.html, controle.json).
Code de sortie 0 si tout passe.
"""
from __future__ import annotations

import argparse
import asyncio
import json
import os
import subprocess
import sys
import time

import httpx

from charge import analyse, tableau, verif_main
from charge.moteur import Config, Seance

RACINE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


def lancer_faux_agent(port: int, *args: str) -> subprocess.Popen:
    p = subprocess.Popen([sys.executable, "-m", "charge.faux_agent", "--port", str(port), *args], cwd=RACINE,
                         stdout=subprocess.DEVNULL, stderr=subprocess.PIPE, env={**os.environ, "PYTHONPATH": RACINE})
    for _ in range(100):
        try:
            if httpx.get(f"http://127.0.0.1:{port}/health", timeout=0.5).status_code == 200:
                return p
        except httpx.HTTPError:
            time.sleep(0.1)
    p.kill()
    raise SystemExit(f"le faux agent ne démarre pas sur le port {port} : {p.stderr.read().decode()[:500]}")


def lancer_tableau(dossier: str, port: int) -> subprocess.Popen:
    return subprocess.Popen([sys.executable, "-m", "charge.tableau", dossier, "--port", str(port)], cwd=RACINE,
                            stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, env={**os.environ, "PYTHONPATH": RACINE})


async def interroger_tableau(port: int, arret: asyncio.Event, vu: dict) -> None:
    async with httpx.AsyncClient(timeout=2) as c:
        while not arret.is_set():
            try:
                d = (await c.get(f"http://127.0.0.1:{port}/donnees.json")).json()
                if d:
                    vu["max_tours_60s"] = max(vu.get("max_tours_60s", 0), d.get("tours_60s", 0))
                    vu["max_ouvertes"] = max(vu.get("max_ouvertes", 0), max((v for _, v in d["series"].get("conversations_ouvertes", [])), default=0))
                    vu["lectures"] = vu.get("lectures", 0) + 1
                    vu["page"] = (await c.get(f"http://127.0.0.1:{port}/")).status_code
            except Exception:  # noqa: BLE001
                pass
            try:
                await asyncio.wait_for(arret.wait(), 5)
            except asyncio.TimeoutError:
                pass


async def jouer(cfg: Config, port_tableau: int | None = None) -> tuple[str, dict]:
    vu: dict = {}
    proc = lancer_tableau(cfg.sortie, port_tableau) if port_tableau else None
    arret = asyncio.Event()
    tache = asyncio.create_task(interroger_tableau(port_tableau, arret, vu)) if port_tableau else None
    try:
        chemin = await Seance(cfg).lancer()
    finally:
        arret.set()
        if tache:
            await tache
        if proc:
            proc.terminate()
    return chemin, vu


def ligne(ok: bool, texte: str) -> str:
    return f"  {'OK   ' if ok else 'ÉCHEC'} {texte}"


async def principal(a) -> int:
    date = time.strftime("%Y%m%d-%H%M%S")
    base = os.path.expanduser(os.path.join(a.sortie, date))
    os.makedirs(base, exist_ok=True)
    r = a.rapide
    controle, sorties = {}, []
    print(f"Répétition à sec E2 · sortie {base}", flush=True)

    # ---------------------------------------------------------------- A. palier de bout en bout
    agent = lancer_faux_agent(a.port, "--vitesse", "4")
    try:
        cfg = Config(banc="faux", paliers=[a.debit], chauffe_min_s=40 if r else 60, chauffe_max_s=90 if r else 150,
                     stabilite_s=30 if r else 40, fenetre_s=90 if r else 150, vidage_max_s=240 if r else 400,
                     facteur_reflexion=0.12 if r else 0.2, url=f"http://127.0.0.1:{a.port}", carte="simulee",
                     pids={"modele": agent.pid}, sortie=os.path.join(base, "A-palier"), traces="fichier")
        print("A. palier de bout en bout…", flush=True)
        chemin_a, vu = await jouer(cfg, a.port_tableau)
    finally:
        agent.terminate()
    rap_a = analyse.analyser(chemin_a)
    with open(os.path.join(cfg.sortie, "rapport.json"), "w") as f:
        json.dump(rap_a, f, ensure_ascii=False, indent=1)
    instant = tableau.instantane(cfg.sortie)
    pa = rap_a["paliers"][0]
    print(analyse.resume(rap_a), flush=True)
    L = [json.loads(x) for x in open(chemin_a)]
    n_prevues = sum(1 for x in L if x["type"] == "prevue")
    n_fins = sum(1 for x in L if x["type"] == "conversation")
    traces = os.path.join(cfg.sortie, "traces.jsonl")
    n_spans = sum(1 for _ in open(traces)) if os.path.exists(traces) else 0
    controle["A_palier"] = {
        "clients_fenetre": pa["clients"], "au_moins_100": pa["clients"] >= 100, "valide": pa["valide"],
        "conditions": pa["conditions"], "chauffe_s": pa["chauffe_s"], "une_ligne_par_conversation": n_prevues == n_fins,
        "conversations_prevues": n_prevues, "tableau_en_direct": vu, "tableau_fige": instant, "spans_traces": n_spans}
    sorties += [ligne(pa["clients"] >= 100, f"au moins 100 robots dans la fenêtre : {pa['clients']} "
                                            f"(jusqu'à {vu.get('max_ouvertes', '?')} conversations ouvertes)"),
                ligne(pa["valide"], "palier normal validé par toutes les règles de la section 7"),
                ligne(n_prevues == n_fins, f"une ligne de fin pour chaque conversation prévue ({n_fins}/{n_prevues})"),
                ligne(vu.get("lectures", 0) > 2 and vu.get("max_tours_60s", 0) > 0 and vu.get("page") == 200,
                      f"tableau de bord rempli en direct ({vu.get('lectures', 0)} lectures, page {vu.get('page')}) ; figé : {instant}"),
                ligne(n_spans > 0, f"traces complètes d'un échantillon de conversations : {n_spans} spans")]

    # ---------------------------------------------------------------- B. recalcul à la main
    m = verif_main.recalculer(chemin_a, 0)
    outil = {"clients": pa["clients"], "tours": pa["tours"]["nombre"], "tour_p95_s": pa["tours"]["p95_s"],
             "appels": pa["premier_token"]["appels"], "depassements_2s": pa["premier_token"]["depassements"],
             "pannes": pa["pannes"]["nombre"]}
    main_ = {k: (round(v, 3) if isinstance(v, float) else v) for k, v in m.items() if not k.startswith("_")}
    egal = all(outil[k] == main_[k] for k in outil)
    controle["B_recalcul"] = {"outil": outil, "a_la_main": main_, "egal": egal,
                              "echantillon": verif_main.echantillon(m, 5)}
    sorties.append(ligne(egal, f"chiffres recalculés par un code indépendant égaux à ceux de l'outil : {main_}"))

    # ---------------------------------------------------------------- C. le générateur n'est pas le goulot
    r99 = pa["generateur"]["retard_envoi_p99_s"]
    sorties.append(ligne(r99 is not None and r99 < 0.05, f"retard d'envoi p99 = {r99 * 1000:.1f} ms (max "
                                                          f"{pa['generateur']['retard_envoi_max_s'] * 1000:.1f} ms) sur "
                                                          f"{pa['generateur']['mesures']} envois ; CPU du générateur "
                                                          f"{pa['generateur']['cpu_generateur_moyen']} %"))
    controle["C_generateur"] = pa["generateur"]

    # ---------------------------------------------------------------- D. surcharge volontaire
    agent = lancer_faux_agent(a.port, "--vitesse", "4")
    try:
        cfg_d = Config(banc="faux", paliers=[a.debit * 5], chauffe_min_s=20, chauffe_max_s=30, stabilite_s=20,
                       fenetre_s=60 if r else 90, vidage_max_s=60, facteur_reflexion=0.12 if r else 0.2,
                       url=f"http://127.0.0.1:{a.port}", carte="simulee", pids={"modele": agent.pid},
                       sortie=os.path.join(base, "D-surcharge"), traces="non")
        print("D. surcharge volontaire…", flush=True)
        chemin_d, _ = await jouer(cfg_d)
    finally:
        agent.terminate()
    rap_d = analyse.analyser(chemin_d)
    with open(os.path.join(cfg_d.sortie, "rapport.json"), "w") as f:
        json.dump(rap_d, f, ensure_ascii=False, indent=1)
    tableau.instantane(cfg_d.sortie)
    pd = rap_d["paliers"][0]
    print(analyse.resume(rap_d), flush=True)
    mord = pd["conditions"]["regime_stable"] is False
    controle["D_surcharge"] = {"conditions": pd["conditions"], "derive": pd["derive"], "valide": pd["valide"],
                               "tour_p95_s": pd["tours"]["p95_s"], "generateur": pd["generateur"]}
    sorties += [ligne(mord, "la règle du régime stable rejette la surcharge volontaire : " + ", ".join(
                    f"{k} {v['moitie_1']}→{v['moitie_2']} ({'tenu' if v['tenu'] else 'MONTE'})" for k, v in pd["derive"].items())),
                ligne(not pd["valide"], f"palier de surcharge rejeté (tour p95 {pd['tours']['p95_s']} s, "
                                        f"{pd['pannes']['nombre']} pannes sur {pd['clients']} clients)")]

    # ---------------------------------------------------------------- E. le robot raccroche : la génération s'arrête-t-elle ?
    # Patience courte (3 s) et serveur lent : beaucoup de raccrochés en peu de temps. Deux serveurs : le bon (il coupe
    # ce qu'on abandonne) puis un défectueux (il continue) ; la sonde ne doit voir des orphelines que chez le second.
    res_e = {}
    for nom, options in (("E1-annulation", []), ("E2-orphelines", ["--orphelines"])):
        agent = lancer_faux_agent(a.port, "--vitesse", "0.5", *options)
        try:
            cfg_e = Config(banc="faux", paliers=[30], chauffe_min_s=5, chauffe_max_s=10, stabilite_s=5, fenetre_s=30,
                           vidage_max_s=20, patience_s=3, facteur_reflexion=0.1, url=f"http://127.0.0.1:{a.port}",
                           carte="simulee", sortie=os.path.join(base, nom), traces="non")
            print(f"E. raccrochés en direct, serveur {'défectueux' if options else 'correct'}…", flush=True)
            chemin_e, _ = await jouer(cfg_e)
            texte = httpx.get(f"http://127.0.0.1:{a.port}/metrics").text
            coupees = next((float(l.split()[-1]) for l in texte.splitlines() if l.startswith("faux:requetes_coupees_total")), 0)
        finally:
            agent.terminate()
        pe = analyse.analyser(chemin_e)["paliers"][0]
        res_e[nom] = {"raccroches": pe["tours"]["raccroches"], "orphelines": pe["orphelines"],
                      "conditions": pe["conditions"], "coupees_par_le_serveur": coupees}
    e1, e2 = res_e["E1-annulation"], res_e["E2-orphelines"]
    controle["E_raccroches"] = res_e
    sorties += [ligne(e1["raccroches"] > 0 and e1["coupees_par_le_serveur"] > 0 and e1["conditions"]["orphelines"],
                      f"le robot raccroche en direct ({e1['raccroches']} tours) : le serveur a coupé "
                      f"{e1['coupees_par_le_serveur']:.0f} générations, aucune orpheline vue"),
                ligne(e2["raccroches"] > 0 and e2["conditions"]["orphelines"] is False,
                      f"serveur défectueux : la sonde voit les générations orphelines "
                      f"(excès pendant {e2['orphelines']['secondes_avec_exces']} s, "
                      f"{e2['orphelines']['exces_consecutifs_max']} relevés de suite)")]

    ok = all(s.startswith("  OK") for s in sorties)
    controle["resultat"] = "réussi" if ok else "échec"
    with open(os.path.join(base, "controle.json"), "w") as f:
        json.dump(controle, f, ensure_ascii=False, indent=1, default=str)
    print("\nCONTRÔLE TECHNIQUE E2 (répétition à sec)")
    print("\n".join(sorties))
    print(f"RÉSULTAT : {'réussi' if ok else 'ÉCHEC'} · détail : {os.path.join(base, 'controle.json')}")
    return 0 if ok else 1


def main() -> None:
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("--rapide", action="store_true")
    p.add_argument("--debit", type=float, default=80.0, help="clients par minute du palier normal")
    p.add_argument("--port", type=int, default=8101)
    p.add_argument("--port-tableau", type=int, default=8201)
    p.add_argument("--sortie", default="~/.cache/agent-sous-charge/repetition")
    raise SystemExit(asyncio.run(principal(p.parse_args())))


if __name__ == "__main__":
    main()
