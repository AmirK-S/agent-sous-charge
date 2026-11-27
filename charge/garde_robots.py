"""Les robots refusés en continu : la règle commune à la garde en cours de palier et au classement après coup.

Pourquoi (v10 du 23/11, `mesures/v10-23-11.md`) : la clé OpenRouter des robots a atteint sa limite propre (HTTP 403
« Key limit exceeded ») pendant p615, puis pendant les vingt premières minutes de p615-2 ; le générateur a continué
d'envoyer des clients que les robots ne pouvaient plus jouer, le registre a compté chaque refus au maximum, et le palier
rejoué a été classé « rejete » alors que l'instrument était en panne.

Un **refus** est une réponse qui dit que l'appel ne sera pas servi tant qu'un humain n'agit pas, ou une limite :
- HTTP 401 (clé refusée), 402 (crédit insuffisant), 403 (limite de la clé, accès refusé), 429 (limite de débit, après les
  reprises du robot) ;
- le registre des robots (`charge/budget_robots.py`) qui refuse l'appel : plafond atteint, registre illisible.
Le robot le porte en donnée (`ErreurRobot.refus`, écrit au journal dans l'incident : champ `refus`), même quand le message
final parle d'autre chose (un appel qui dépasse sa durée après des 429) ; à défaut, on le lit au début du message. Une
panne passagère (5xx, délai, réseau, réponse sans choix) n'est pas un refus : elle reste une panne de l'instrument.

Une **série** de refus : les refus arrivés après le dernier message de robot réussi. Elle est **persistante**, jugée sur
les seuls événements dont on est sûr d'avoir tout reçu (jusqu'à l'heure `jusqua`, voir plus bas), quand :
- elle dure au moins `GARDE_REFUS_S` (60 s, du premier au dernier refus) ;
- elle compte au moins `GARDE_MIN_REFUS` (5) refus ;
- deux refus consécutifs ne sont jamais à plus de `GARDE_TROU_MAX_S` (15 s) l'un de l'autre (des refus continus, pas une
  poignée de refus isolés au vidage ou à faible débit) ;
- aucun message de robot n'a réussi entre son premier refus et `jusqua`, ni après (une réussite connue, même reçue en
  retard, annule la série).
Un refus isolé (une entrée signalée par la modération, un 429 passager suivi d'une réussite) n'en fait jamais une.

`jusqua` : avec un seul processus, l'heure présente. Avec plusieurs travailleurs (`charge/moteur_multi.py`), chacun envoie
ses refus et sa dernière réussite avec son état, toutes les 0,2 s, avec l'heure de cet état ; le pilote ne juge que
jusqu'à la plus ancienne de ces heures (sur les travailleurs vivants et qui parlent) : avant elle, il a tout reçu, et une
réussite d'un travailleur en retard ne peut plus arriver plus tôt.

Pourquoi 60 s : à 615/min, les robots font environ 44 appels par seconde (4,31 appels par conversation) ; 60 s sans une
seule réussite, c'est plus de 2 000 refus d'affilée. En v10, avant la limite de la clé, il n'y a eu aucun refus : ni
pendant la rampe (9 606 appels, tous réussis, `capacite-robots.json`), ni pendant les 25 premières minutes de p615 (aucun
incident de robot avant t = 1 510 s). Le seuil laisse donc passer toute panne passagère et arrête un refus durable en une
minute, au lieu des 20 minutes de p615-2.
"""
from __future__ import annotations

import re

GARDE_REFUS_S = 60.0
GARDE_MIN_REFUS = 5
GARDE_TROU_MAX_S = 15.0
_HTTP = re.compile(r"^HTTP (401|402|403|429)\b")
_REGISTRE = ("plafond des robots", "registre des robots illisible")
CODES_REFUS = ("401", "402", "403", "429", "registre")


def code_refus(detail: str | None) -> str | None:
    """Le code du refus (« 401 », « 402 », « 403 », « 429 », « registre ») lu au début d'un message, ou None."""
    d = (detail or "").strip()
    m = _HTTP.match(d)
    if m:
        return m.group(1)
    if d.startswith(_REGISTRE):
        return "registre"
    return None


def code_de(erreur) -> str | None:
    """Le code du refus porté par une ErreurRobot (attribut `refus`), sinon lu dans son message."""
    c = getattr(erreur, "refus", None)
    if c in CODES_REFUS:
        return c
    return code_refus(str(erreur))


class Garde:
    """Suit les réussites et les refus des robots, dans n'importe quel ordre d'arrivée ; `verifier(jusqua)` juge la série
    sur les événements jusqu'à `jusqua` et fige la première série persistante (`declenchee()`)."""

    def __init__(self, duree_s: float = GARDE_REFUS_S, min_refus: int = GARDE_MIN_REFUS,
                 trou_max_s: float = GARDE_TROU_MAX_S):
        self.duree_s, self.min_refus, self.trou_max_s = float(duree_s), int(min_refus), float(trou_max_s)
        self.dernier_ok: float | None = None
        self.serie: list[tuple[float, str]] = []      # les refus postérieurs à dernier_ok
        self.refus_total = 0
        self.par_code: dict[str, int] = {}
        self.max_serie_s = 0.0
        self._declenchee: dict | None = None

    def succes(self, t: float | None) -> None:
        if t is None:
            return
        if self.dernier_ok is None or t > self.dernier_ok:
            self.dernier_ok = t
            if self.serie:
                self.serie = [x for x in self.serie if x[0] > t]

    def refus(self, t: float, code: str) -> None:
        self.refus_total += 1
        self.par_code[code] = self.par_code.get(code, 0) + 1
        if self.dernier_ok is not None and t <= self.dernier_ok:
            return
        self.serie.append((t, code))

    def etat_serie(self, jusqua: float | None = None) -> dict | None:
        """La série en cours, restreinte aux refus jusqu'à `jusqua` : les refus continus (sans trou de plus de
        trou_max_s) qui finissent au dernier refus connu ; None s'il n'y en a pas."""
        ts = sorted((t, c) for t, c in self.serie if jusqua is None or t <= jusqua)
        if not ts:
            return None
        # le dernier bloc continu : on remonte depuis le dernier refus tant que les trous restent sous trou_max_s
        i = len(ts) - 1
        while i > 0 and ts[i][0] - ts[i - 1][0] <= self.trou_max_s:
            i -= 1
        bloc = ts[i:]
        codes: dict[str, int] = {}
        for _, c in bloc:
            codes[c] = codes.get(c, 0) + 1
        d = bloc[-1][0] - bloc[0][0]
        if d > self.max_serie_s:
            self.max_serie_s = d
        return {"debut": round(bloc[0][0], 3), "dernier": round(bloc[-1][0], 3), "duree_s": round(d, 3),
                "refus": len(bloc), "codes": dict(sorted(codes.items())),
                "dernier_ok": None if self.dernier_ok is None else round(self.dernier_ok, 3),
                "jusqua": None if jusqua is None else round(jusqua, 3)}

    def verifier(self, jusqua: float | None) -> dict | None:
        """La série persistante (figée à la première fois), ou None. `jusqua` None : on ne sait pas jusqu'où tout est reçu,
        rien n'est jugé (sauf une série déjà figée)."""
        if self._declenchee is not None:
            return self._declenchee
        if jusqua is None:
            return None
        s = self.etat_serie(jusqua)
        if s and s["duree_s"] >= self.duree_s and s["refus"] >= self.min_refus:
            self._declenchee = s
        return self._declenchee

    def declenchee(self) -> dict | None:
        return self._declenchee

    def regle(self) -> str:
        return (f"{self.duree_s:g} s de refus continus (401, 402, 403, 429, registre ; trous de {self.trou_max_s:g} s au plus) "
                f"sans un message de robot réussi, au moins {self.min_refus} refus")

    def bilan(self) -> dict:
        d = self._declenchee
        return {"refus": self.refus_total, "par_code": dict(sorted(self.par_code.items())),
                "serie_max_s": round(self.max_serie_s, 3), "persistant": d is not None, "serie": d, "regle": self.regle()}


def bilan_journal(lignes, debut: float | None = None, fin: float | None = None, duree_s: float = GARDE_REFUS_S,
                  min_refus: int = GARDE_MIN_REFUS, trou_max_s: float = GARDE_TROU_MAX_S) -> dict:
    """La même règle, après coup, sur les lignes d'un journal de `charge.moteur` (tout est reçu) : les réussites (« robot »,
    heure de fin) et les refus (« incident », origine « robot », champ `refus` ou début du message) dont l'heure tombe
    dans [debut, fin] (bornes facultatives), rejoués dans l'ordre du temps, jugés après chaque événement."""
    ev = []
    for l in lignes:
        if l.get("type") == "robot":
            t = l.get("fin")
            if t is not None:
                ev.append((float(t), 1, None))
        elif l.get("type") == "incident" and l.get("origine") == "robot":
            c = l.get("refus") if l.get("refus") in CODES_REFUS else code_refus(l.get("detail"))
            if c is not None and l.get("t") is not None:
                ev.append((float(l["t"]), 0, c))
    g = Garde(duree_s, min_refus, trou_max_s)
    # (Sol, passe 6) la plus longue série publiée est suivie pas à pas (les événements sont dans l'ordre du temps), aussi
    # après le déclenchement : un bloc continu de refus, remis à zéro par une réussite ou un trou de plus de trou_max_s
    bloc_debut = bloc_dernier = None
    plus_longue = 0.0
    for t, ok, c in sorted(ev, key=lambda x: (x[0], x[1])):
        if (debut is not None and t < debut) or (fin is not None and t > fin):
            continue
        if ok:
            g.succes(t)
            bloc_debut = bloc_dernier = None
        else:
            g.refus(t, c)
            if bloc_dernier is None or t - bloc_dernier > trou_max_s:
                bloc_debut = t
            bloc_dernier = t
            plus_longue = max(plus_longue, t - bloc_debut)
            if g.declenchee() is None:
                g.verifier(t)
    g.max_serie_s = plus_longue
    return g.bilan()
