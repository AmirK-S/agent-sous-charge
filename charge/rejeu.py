"""Le rejeu sans robots (banc/plan-optimisation.md § 1.2 et § 1.4) : les conversations enregistrées (format d'E3,
`rejeu/conversations.jsonl` : chaque appel complet en tokens) rejouées en tokens par `/v1/completions`, au calendrier
de Poisson des robots, avec le même journal que les paliers robots, donc la même analyse (`charge/analyse.py`).

Une conversation rejouée (une par arrivée du calendrier) :
1. la conversation enregistrée de la même tâche (tour à tour parmi celles de la tâche), à défaut une du scénario ;
2. chaque appel : le prompt enregistré en tokens, avec le **sel** du client (sept chiffres, un token chacun, insérés
   juste après le préfixe commun à tous les premiers appels : le partage du préfixe reste celui des vrais clients,
   deux clients de la même conversation ne se servent jamais du cache l'un de l'autre). Le sel vaut (base + numéro du
   client) modulo 10⁷, la base tirée une fois par passage : deux passages sur le même service (deux paliers de suite)
   ne partagent pas leurs sels (répétition à sec de R1, 10/11 : avec le seul numéro, le palier suivant reprenait le
   cache du précédent) ; plan § 1.2 : cinq chiffres, portés à sept pour cela (deux tokens de plus par conversation) ; `max_tokens = min_tokens =`
   la longueur enregistrée, `ignore_eos`, température 0, en flux ; le modèle génère librement dans cette longueur ;
3. appel suivant du tour : à la fin de l'appel, plus le délai d'outil (300 ms) ; tour suivant : à la fin du tour, plus
   la latence du robot tirée de sa loi mesurée (les latences du journal de la séance enregistrée), plus la pause G4
   sur les mots enregistrés (`reflexion.temps_mots`) ; tout est tiré de la graine du client ;
4. `priority` (facultatif, pour `--scheduling-policy priority`) : l'échéance du tour, heure prévue + 10 s, en ms ;
5. mélange (plan § 7.4, sensibilité aux clients imprévisibles) : une part p des arrivées tirée d'un second réservoir
   (les conversations du robot « hors scénario »), le tirage par la graine du client.
"""
from __future__ import annotations

import collections
import hashlib
import json
import os
import random
import statistics

PREFIXE_SEL = 7           # chiffres du sel
DELAI_OUTIL_S = 0.3       # protocole : délai d'outil
ECHEANCE_S = 10.0         # le seuil du tour : l'échéance d'un tour pour l'ordonnanceur


class ErreurRejeu(Exception):
    pass


def tache_de(conv: str) -> str:
    return conv.split("#", 1)[0]


class Reservoir:
    """Les conversations enregistrées, leurs mots et la loi de latence des robots."""

    def __init__(self, enregistrement: str, journal: str | None = None):
        self.chemin = enregistrement
        self.entete, par_conv = None, collections.defaultdict(list)
        h = hashlib.sha256()
        with open(enregistrement, "rb") as f:
            for brut in f:
                h.update(brut)
                l = json.loads(brut)
                if l.get("type") == "entete":
                    self.entete = l
                elif l.get("type") == "appel":
                    par_conv[l["conv"]].append(l)
        self.empreinte = h.hexdigest()[:16]
        if not par_conv:
            raise ErreurRejeu(f"aucun appel dans {enregistrement}")
        self.convs = {}
        for c, appels in par_conv.items():
            appels.sort(key=lambda a: a["appel"])
            tours = collections.defaultdict(list)
            for a in appels:
                tours[a["tour"]].append(a)
            n = max(tours) + 1
            if sorted(tours) != list(range(n)):
                raise ErreurRejeu(f"{c} : tours manquants dans l'enregistrement ({sorted(tours)})")
            self.convs[c] = {"tache": tache_de(c), "scenario": appels[0].get("scenario") or c[:2],
                             "tours": [sorted(tours[k], key=lambda a: a["rang"]) for k in range(n)]}
        premiers = [v["tours"][0][0]["prompt_token_ids"] for v in self.convs.values()]
        p, court = 0, min(len(x) for x in premiers)
        while p < court and all(x[p] == premiers[0][p] for x in premiers):
            p += 1
        self.prefixe = p                  # le préfixe commun à tous les premiers appels (5 578 tokens le 10/11)
        self.par_tache, self.par_scenario = collections.defaultdict(list), collections.defaultdict(list)
        for c in sorted(self.convs):
            self.par_tache[self.convs[c]["tache"]].append(c)
            self.par_scenario[self.convs[c]["scenario"]].append(c)
        self._tour_de = collections.Counter()
        # les mots et les latences du journal de la séance enregistrée
        self.mots, self.latences, self.source_mots = {}, [], None
        if journal and os.path.exists(journal):
            self.source_mots = journal
            for brut in open(journal):
                l = json.loads(brut)
                if l.get("type") == "tour" and l.get("conv") in self.convs:
                    self.mots.setdefault(l["conv"], {})[l["tour"]] = (l.get("mots_client") or 0, l.get("mots_agent") or 0)
                elif l.get("type") == "robot" and l.get("fin") is not None and l.get("debut") is not None:
                    self.latences.append(l["fin"] - l["debut"])
        if not self.latences:
            self.latences = [1.6]         # médiane des robots du 10/11, faute de journal
        self.latences.sort()

    def taches_par_scenario(self) -> dict[str, list[str]]:
        """Pour le calendrier : les tâches de l'enregistrement (les 90 de développement le 10/11, comme le banc)."""
        d = collections.defaultdict(set)
        for v in self.convs.values():
            d[v["scenario"]].add(v["tache"])
        return {s: sorted(t) for s, t in d.items()}

    def choisir(self, tache: str, scenario: str) -> str:
        liste = self.par_tache.get(tache) or self.par_scenario.get(scenario) or sorted(self.convs)
        cle = tache if tache in self.par_tache else scenario
        k = self._tour_de[cle]
        self._tour_de[cle] += 1
        return liste[k % len(liste)]

    def mots_du_tour(self, conv: str, tour: int) -> tuple[int, int]:
        return self.mots.get(conv, {}).get(tour, (0, 0))

    def latence(self, rng: random.Random) -> float:
        return self.latences[rng.randrange(len(self.latences))]

    def resume(self) -> dict:
        appels = [a for v in self.convs.values() for t in v["tours"] for a in t]
        return {"enregistrement": self.chemin, "empreinte": self.empreinte, "conversations": len(self.convs),
                "appels": len(appels), "prefixe_commun": self.prefixe,
                "prompt_moyen": round(statistics.mean(len(a["prompt_token_ids"]) for a in appels), 1),
                "generes_moyen": round(statistics.mean(len(a["token_ids"]) for a in appels), 2),
                "gabarit_sha256": (self.entete or {}).get("gabarit_sha256"),
                "mots": self.source_mots, "latences_robot": len(self.latences),
                "latence_mediane_s": round(statistics.median(self.latences), 3)}


def sel(numero: int, chiffres: list[int], base: int = 0) -> list[int]:
    """Les sept chiffres du client, (base du passage + numéro) modulo 10⁷, en tokens, **les unités d'abord** : deux
    clients voisins diffèrent dès le premier token du sel, donc aucun bloc du cache (16 ou 32 tokens) ne leur est commun
    au-delà du préfixe (répétition à sec du 10/11 : les chiffres de tête, communs, prolongeaient le bloc partagé)."""
    return [chiffres[int(c)] for c in reversed(f"{(base + numero) % 10 ** PREFIXE_SEL:0{PREFIXE_SEL}d}")]


def tirer_base() -> int:
    """La base des sels d'un passage : tirée du hasard du système, écrite dans l'en-tête du journal."""
    import secrets
    return secrets.randbelow(10 ** PREFIXE_SEL)


def du_melange(graine_client: int, part: float) -> bool:
    """Le client tire-t-il sa conversation du second réservoir ? (graine du client : reproductible)"""
    return part > 0 and random.Random(f"melange/{graine_client}").random() < part


def saler(prompt: list[int], prefixe: int, s: list[int]) -> list[int]:
    return prompt[:prefixe] + s + prompt[prefixe:]


def corps_appel(modele: str, prompt: list[int], longueur: int, priorite: int | None = None) -> dict:
    corps = {"model": modele, "prompt": prompt, "max_tokens": longueur, "min_tokens": longueur, "ignore_eos": True,
             "temperature": 0.0}
    if priorite is not None:
        corps["priority"] = priorite
    return corps


def echeance_ms(prevu_tour: float) -> int:
    """L'échéance du tour pour l'ordonnanceur (plus petit = plus urgent, comme `priority` de vLLM)."""
    return int(round((prevu_tour + ECHEANCE_S) * 1000))
