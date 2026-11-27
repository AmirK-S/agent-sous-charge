"""Le plafond des robots tenu AVANT chaque appel (atelier ×30, relecture de Sol du 18/11, P0-2).

Un registre partagé (un fichier JSON sous verrou fcntl) : chaque appel de robot RÉSERVE son coût maximal avant de partir
(tokens d'entrée majorés × tarif d'entrée majoré + max_tokens × tarif de sortie majoré) ; il est refusé si
dépensé + réservé + ce maximum dépasse le plafond. À la réponse, la réservation devient le coût relevé (champ cost
d'OpenRouter, ou le maximum s'il manque) ; un appel sans réponse (erreur, délai) est compté DÉPENSÉ AU MAXIMUM. Une
réservation laissée par un processus mort est comptée dépensée au maximum (`assainir`). Actif seulement si la variable
ROBOTS_BUDGET_FICHIER est posée (pod/atelier/qualite_calme.sh) : sinon rien ne change.

Tarifs majorés (par million de tokens), écrits avant : entrée 0,50 $, sortie 2,00 $ (mesuré le 17/11 sur nos journaux :
≈ 0,10 $ et ≈ 0,50 $ pour openai/gpt-6-luna) ; tokens d'entrée majorés : un token pour deux caractères.
"""
from __future__ import annotations

import contextlib
import fcntl
import json
import os
import time
import uuid

PRIX_ENTREE_MTOK = float(os.environ.get("ROBOTS_PRIX_ENTREE_MTOK", "0.50"))
PRIX_SORTIE_MTOK = float(os.environ.get("ROBOTS_PRIX_SORTIE_MTOK", "2.00"))


class PlafondRobots(Exception):
    pass


class RegistreIllisible(PlafondRobots):
    """Le registre existe mais ne se lit pas (JSON tronqué, disque plein) : les appels sont REFUSÉS. Repartir de zéro
    effacerait les dollars déjà dépensés et rendrait tout le plafond (relecture du 22/11)."""


def cout_max(caracteres_entree: int, max_tokens: int) -> float:
    return round((caracteres_entree / 2) * PRIX_ENTREE_MTOK / 1e6 + max_tokens * PRIX_SORTIE_MTOK / 1e6, 8)


@contextlib.contextmanager
def _registre(chemin: str):
    os.makedirs(os.path.dirname(os.path.abspath(chemin)), exist_ok=True)
    with open(chemin + ".verrou", "a+") as v:
        fcntl.flock(v, fcntl.LOCK_EX)
        try:
            if not os.path.exists(chemin):
                d = {"depense_usd": 0.0, "reserve": {}, "refus": 0, "appels": 0}   # un registre neuf, et lui seul
            else:
                try:
                    with open(chemin) as f:
                        d = json.load(f)
                    if not isinstance(d, dict) or not {"depense_usd", "reserve"} <= set(d):
                        raise ValueError("champs absents")
                    d.setdefault("refus", 0); d.setdefault("appels", 0)
                except (OSError, ValueError) as e:
                    raise RegistreIllisible(f"registre des robots illisible ({chemin} : {e!r}) : appels refusés") from None
            yield d
            t = chemin + ".tmp"
            with open(t, "w") as f:     # fermé et vidé AVANT le remplacement : un disque plein lève ici, jamais un fichier tronqué
                json.dump(d, f)
                f.flush(); os.fsync(f.fileno())
            os.replace(t, chemin)
        finally:
            fcntl.flock(v, fcntl.LOCK_UN)


def plafond() -> float:
    return float(os.environ.get("ROBOTS_PLAFOND_USD", "1.50"))


def etat(chemin: str) -> dict:
    with _registre(chemin) as d:
        r = sum(x["usd"] for x in d["reserve"].values())
        return {"depense_usd": round(d["depense_usd"], 6), "reserve_usd": round(r, 6), "plafond_usd": plafond(),
                "refus": d["refus"], "appels": d["appels"], "en_vol": len(d["reserve"])}


def reserver(chemin: str, montant: float) -> str:
    refus = None
    with _registre(chemin) as d:
        r = sum(x["usd"] for x in d["reserve"].values())
        if d["depense_usd"] + r + montant > plafond():
            d["refus"] += 1   # écrit au registre (le refus est levé après l'écriture)
            refus = f"plafond des robots : {d['depense_usd']:.4f} $ dépensés + {r:.4f} $ réservés + {montant:.4f} $ > {plafond():.2f} $"
        else:
            j = uuid.uuid4().hex[:12]
            d["reserve"][j] = {"usd": montant, "pid": os.getpid(), "t": time.time()}
            d["appels"] += 1
    if refus:
        raise PlafondRobots(refus)
    return j


def regler(chemin: str, jeton: str, cout_reel: float | None) -> None:
    """La réservation devient une dépense : le coût relevé s'il est connu, sinon le maximum réservé."""
    with _registre(chemin) as d:
        x = d["reserve"].pop(jeton, None)
        if x is None:
            return
        d["depense_usd"] += float(cout_reel) if cout_reel is not None else x["usd"]


def assainir(chemin: str) -> int:
    """Les réservations d'un processus mort : dépensées au maximum (un appel parti a peut-être été facturé)."""
    n = 0
    with _registre(chemin) as d:
        for j, x in list(d["reserve"].items()):
            try:
                os.kill(int(x["pid"]), 0)
            except OSError:
                d["depense_usd"] += x["usd"]
                d["reserve"].pop(j)
                n += 1
    return n


def main() -> None:
    import sys
    c, chemin = sys.argv[1], sys.argv[2]
    if c == "etat":
        print(json.dumps(etat(chemin)))
    elif c == "assainir":
        print(assainir(chemin))
    elif c == "initialiser":   # le registre commencé avec ce qui est déjà dépensé (nos journaux)
        with _registre(chemin) as d:
            d["depense_usd"] = max(d["depense_usd"], float(sys.argv[3]))
        print(json.dumps(etat(chemin)))


if __name__ == "__main__":
    main()
