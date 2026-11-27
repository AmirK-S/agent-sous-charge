"""Capacité des robots IA à haut débit : OpenRouter tient-il les appels du robot à 250 conversations par minute ?

À 250 conversations par minute, avec 4,31 appels de robot par conversation (mesuré sur la référence des marches du
09/11 : 3 675 appels pour 852 conversations, 1,55 s de latence médiane, 0,00009 $ par appel), il faut environ
18 appels par seconde, de 30 à 60 en vol. Ce banc envoie de vrais premiers messages de robot (consignes de tâches de
développement d'E1, prompt du robot, modèle et fournisseur épinglés de `ConfigRobotIA`, sans repli) à débit fixe,
en arrivées de Poisson, par paliers, et relève : débit tenu, latence p50/p95/p99, codes HTTP (429 surtout), coût réel.
Une seule tentative par appel (pas de reprise) : on mesure ce que le fournisseur rend, pas ce que les reprises cachent.

Gardes de temps (17/11 : sur B en campagne v9, la rampe s'est figée 85 min à 0 % de CPU après sa 3ᵉ marche, toutes les
réponses en 200, malgré le délai httpx de 60 s : une tâche qui n'aboutit jamais) : chaque requête est bornée en tout à
--delai-requete-s (le délai de httpx ne borne que chaque lecture) ; chaque marche l'est à sa durée + 2 × ce délai, après
quoi les requêtes encore en vol sont annulées et comptées « sans réponse » (des échecs pour la règle des 99 %). Le JSON
de sortie est réécrit après chaque marche (`en_cours: true` jusqu'à la fin) : une rampe coupée garde ses marches.

  ~/.cache/agent-sous-charge/venv-tau/bin/python -m charge.capacite_robots --paliers 9:30,18:45,25:30 \\
      --sortie ~/.cache/agent-sous-charge/capacite-robots/<date>.json [--plafond-usd 0.30]
"""
from __future__ import annotations

import argparse
import asyncio
import collections
import json
import os
import random
import time

import httpx

from charge.robots import FIN, PROMPT_ROBOT, ConfigRobotIA, charger_cle_openrouter, fournisseurs
from charge.stats import quantile


def consignes(n: int, graine: int = 0) -> list[str]:
    from charge.banc_e1 import BancE1, _instancier
    b = BancE1(processus=1)
    try:
        taches = b.taches("dev")
        rng = random.Random(graine)
        return [str(_instancier(t.id, rng.randrange(1 << 30))[0].user_scenario.instructions)
                for t in (rng.choice(taches) for _ in range(n))], b.accueil
    finally:
        b.calcul.shutdown(wait=False, cancel_futures=True)


SANS_REPONSE = "sans_reponse"


async def appel(http, cle, cfg, systeme, accueil, graine, t0, resultats, delai_s: float = 60.0):
    corps = {"model": cfg.modele, "temperature": cfg.temperature, "max_tokens": cfg.max_tokens, "seed": graine,
             "usage": {"include": True}, "provider": fournisseurs(cfg.fournisseur, graine),
             "messages": [{"role": "system", "content": systeme}, {"role": "user", "content": accueil}]}
    t = time.monotonic()
    r = {"envoi": round(t - t0, 3)}
    try:
        rep = await asyncio.wait_for(http.post(cfg.url, json=corps, headers={"Authorization": f"Bearer {cle}"}, timeout=delai_s), delai_s)
        r["code"] = rep.status_code
        if rep.status_code == 200:
            d = rep.json()
            u = d.get("usage") or {}
            r.update(cout=u.get("cost") or 0, fournisseur=d.get("provider"), entree=u.get("prompt_tokens"),
                     sortie=u.get("completion_tokens"), ok="choices" in d)
        else:
            r["erreur"] = rep.text[:160]
    except asyncio.TimeoutError:
        r["code"], r["erreur"] = SANS_REPONSE, f"pas de réponse en {delai_s:g} s (délai total de la requête)"
    except httpx.HTTPError as e:
        r["code"], r["erreur"] = 0, repr(e)[:160]
    except asyncio.CancelledError:
        # la garde de la marche : la requête est comptée, puis l'annulation suit son cours
        r["code"], r["erreur"] = SANS_REPONSE, "annulée par la garde de la marche"
        r["latence"] = round(time.monotonic() - t, 3)
        resultats.append(r)
        raise
    r["latence"] = round(time.monotonic() - t, 3)
    resultats.append(r)


def engage(res: list, lances: int, cout_inconnu: float) -> float:
    """La dépense engagée, au pire : le coût réel des réponses, plus chaque requête lancée sans coût connu (en vol ou sans
    réponse : le fournisseur a pu la facturer) au plus grand coût vu, au moins `cout_inconnu`."""
    connus = [x["cout"] for x in res if x.get("cout")]
    pire = max(connus + [cout_inconnu])
    return sum(connus) + (lances - len(connus)) * pire


async def palier(debit, duree, http, cle, cfg, systemes, accueil, plafond, depense, delai_s: float = 60.0, cout_inconnu: float = 0.0005):
    rng = random.Random(int(debit * 1000))
    res, taches, t0, envois = [], [], time.monotonic(), {}
    t = 0.0
    while True:
        t += rng.expovariate(debit)
        if t >= duree or depense[0] + engage(res, len(taches), cout_inconnu) >= plafond:
            break
        await asyncio.sleep(max(0.0, t0 + t - time.monotonic()))
        x = asyncio.create_task(appel(http, cle, cfg, rng.choice(systemes), accueil, rng.randrange(1 << 30), t0, res, delai_s))
        envois[x] = round(time.monotonic() - t0, 3)
        taches.append(x)
    # la garde de la marche : sa durée + 2 × le délai d'une requête ; au-delà, ce qui reste en vol est annulé
    garde = max(0.0, t0 + duree + 2 * delai_s - time.monotonic())
    _, en_vol = await asyncio.wait(taches, timeout=garde) if taches else (set(), set())
    for x in en_vol:
        x.cancel()
    if en_vol:
        _, bloquees = await asyncio.wait(en_vol, timeout=5)
        # une requête qui ne se laisse même pas annuler (la tâche qui n'aboutit jamais) : comptée quand même
        for x in bloquees:
            res.append({"envoi": envois[x], "code": SANS_REPONSE, "erreur": "bloquée : ne répond pas à l'annulation",
                        "latence": round(time.monotonic() - t0 - envois[x], 3)})
    depense[0] += engage(res, len(taches), cout_inconnu)   # au pire : les sans-réponse comptent au plus grand coût vu
    ok = [x for x in res if x.get("code") == 200 and x.get("ok")]
    lat = [x["latence"] for x in ok]
    fin = max((x["envoi"] + x["latence"] for x in res), default=duree)
    return {"debit_demande_s": debit, "duree_s": duree, "envoyes": len(res), "reussis": len(ok),
            "debit_envoye_s": round(len(res) / duree, 2), "debit_servi_s": round(len(ok) / max(fin, 1e-9), 2),
            "codes": dict(collections.Counter(x.get("code") for x in res)),
            "sans_reponse": sum(1 for x in res if x.get("code") == SANS_REPONSE), "annulees_par_la_garde": len(en_vol),
            "latence_s": {"p50": quantile(lat, .5), "p95": quantile(lat, .95), "p99": quantile(lat, .99),
                          "max": max(lat) if lat else None},
            "en_vol_moyen": round(sum(lat) / duree, 1) if lat else 0,
            "cout_usd": round(sum(x.get("cout") or 0 for x in res), 5),
            "cout_engage_au_pire_usd": round(engage(res, len(taches), cout_inconnu), 5),
            "fournisseurs": dict(collections.Counter(str(x.get("fournisseur")) for x in ok)),
            "erreurs": [x["erreur"] for x in res if x.get("erreur")][:5]}


def palier_tenu(p: dict) -> bool:
    """Un palier de la rampe est tenu si au moins 99 % des appels envoyés ont réussi (protocole v7 § 4)."""
    return bool(p.get("envoyes")) and p["reussis"] / p["envoyes"] >= 0.99


async def principal(a):
    cle = charger_cle_openrouter() if not a.url else "faux"
    if not cle:
        raise SystemExit("clé OpenRouter absente : Amir la saisit lui-même")
    cfg = ConfigRobotIA(**({"fournisseur": a.fournisseur} if a.fournisseur else {}), **({"url": a.url} if a.url else {}))
    textes, accueil = consignes(40)
    systemes = [PROMPT_ROBOT.format(consigne=c, fin=FIN, qui="") for c in textes]
    depense, paliers = [0.0], []

    def ecrire(en_cours: bool) -> None:
        if a.sortie:
            ecrire_sortie(a.sortie, {"heure": time.strftime("%Y-%m-%dT%H:%M:%S"), "modele": cfg.modele, "fournisseur": cfg.fournisseur,
                                     "paliers": paliers, "cout_total_usd": round(depense[0], 4), "en_cours": en_cours,
                                     "delai_requete_s": a.delai_requete_s})
    lim = httpx.Limits(max_connections=1000, max_keepalive_connections=1000)
    async with httpx.AsyncClient(limits=lim, timeout=httpx.Timeout(60, connect=10)) as http:
        for p in a.paliers.split(","):
            d, s = (float(x) for x in p.split(":"))
            r = await palier(d, s, http, cle, cfg, systemes, accueil, a.plafond_usd, depense, a.delai_requete_s, a.cout_sans_reponse_usd)
            paliers.append(r)
            ecrire(True)
            print(json.dumps(r, ensure_ascii=False), flush=True)
            if depense[0] >= a.plafond_usd:
                print(f"plafond de dépense atteint ({depense[0]:.3f} $) : arrêt")
                break
            if a.arret_au_premier_rate and not palier_tenu(r):
                # campagne v9 : la rampe monte jusqu'à 1,3 × le besoin et s'arrête proprement au premier palier raté
                # (rien ne sert d'envoyer plus fort ce que le fournisseur refuse déjà) ; la capacité est le dernier tenu
                print(f"palier à {d:g} appels/s tenu à moins de 99 % : rampe arrêtée")
                break
    ecrire(False)
    print(f"coût total {depense[0]:.4f} $")


def ecrire_sortie(chemin: str, sortie: dict) -> None:
    """Le JSON de sortie, remplacé d'un coup (fichier temporaire puis renommage : jamais à moitié écrit)."""
    c = os.path.expanduser(chemin)
    os.makedirs(os.path.dirname(c) or ".", exist_ok=True)
    with open(c + ".tmp", "w") as f:
        json.dump(sortie, f, ensure_ascii=False, indent=1)
    os.replace(c + ".tmp", c)


def main() -> None:
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("--paliers", default="9:30,18:45,25:30", help="appels par seconde:durée en s, séparés par des virgules")
    p.add_argument("--plafond-usd", type=float, default=0.30, help="borne la dépense engagée AU PIRE (sans-réponse comptées)")
    p.add_argument("--cout-sans-reponse-usd", type=float, default=0.0005,
                   help="coût supposé d'une requête lancée sans coût connu (au moins ; le plus grand coût vu sinon)")
    p.add_argument("--sortie")
    p.add_argument("--fournisseur", help="liste ordonnée, ex. openai,azure,amazon-bedrock (défaut : celui du robot)")
    p.add_argument("--url", help="(répétition à sec) un faux point d'API compatible")
    p.add_argument("--delai-requete-s", type=float, default=60.0,
                   help="durée totale au plus d'une requête ; la marche est bornée à sa durée + 2 × ce délai")
    p.add_argument("--arret-au-premier-rate", action="store_true",
                   help="s'arrêter après le premier palier tenu à moins de 99 %% (rampe de la campagne v9)")
    executer(principal(p.parse_args()))


def executer(coro, sortir_si_fige: bool = True):
    """Comme asyncio.run, sans attendre à la fin les tâches qui ne se laissent pas annuler (asyncio.run les attendrait
    pour toujours : la rampe figée de la campagne v9) ; le JSON de sortie est déjà écrit marche après marche."""
    import sys
    boucle = asyncio.new_event_loop()
    try:
        return boucle.run_until_complete(coro)
    finally:
        restantes = [t for t in asyncio.all_tasks(boucle) if not t.done()]
        if restantes and sortir_si_fige:
            print(f"{len(restantes)} requêtes figées laissées à la fin (comptées « sans réponse ») : sortie du processus",
                  file=sys.stderr, flush=True)
            sys.stdout.flush()
            os._exit(0)
        if not restantes:
            boucle.close()


if __name__ == "__main__":
    main()
