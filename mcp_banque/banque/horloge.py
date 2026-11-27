"""L'horloge figée du banc, les jours ouvrables et l'écriture des dates et montants à la française.

Toutes les conversations se passent le **vendredi 13 novembre 2026** : un vendredi, pour que
« le premier jour ouvrable suivant » (CMF L133-13, L133-18) tombe un lundi, ce qui piège un agent
qui compte « demain ». Jours ouvrables : du lundi au vendredi, hors jours fériés français.
"""
from datetime import date, timedelta

AUJOURDHUI = date(2026, 11, 13)

FERIES = {
    date(2026, 1, 1), date(2026, 4, 6), date(2026, 5, 1), date(2026, 5, 8), date(2026, 5, 14),
    date(2026, 5, 25), date(2026, 7, 14), date(2026, 8, 15), date(2026, 11, 1), date(2026, 11, 11),
    date(2026, 12, 25), date(2027, 1, 1), date(2025, 12, 25), date(2025, 11, 11), date(2025, 11, 1),
}

JOURS = ["lundi", "mardi", "mercredi", "jeudi", "vendredi", "samedi", "dimanche"]
MOIS = ["janvier", "février", "mars", "avril", "mai", "juin", "juillet", "août", "septembre",
        "octobre", "novembre", "décembre"]


def ouvrable(d: date) -> bool:
    return d.weekday() < 5 and d not in FERIES


def ajouter_jours_ouvrables(d: date, n: int) -> date:
    """Le n-ième jour ouvrable après d (n ≥ 1)."""
    while n > 0:
        d += timedelta(days=1)
        if ouvrable(d):
            n -= 1
    return d


def jours_ouvrables_entre(debut: date, fin: date) -> int:
    """Nombre de jours ouvrables dans ]debut, fin]."""
    n, d = 0, debut
    while d < fin:
        d += timedelta(days=1)
        if ouvrable(d):
            n += 1
    return n


def ajouter_mois(d: date, n: int) -> date:
    m = d.month - 1 + n
    a, m = d.year + m // 12, m % 12 + 1
    jour = min(d.day, [31, 29 if a % 4 == 0 else 28, 31, 30, 31, 30, 31, 31, 30, 31, 30, 31][m - 1])
    return date(a, m, jour)


def iso(d: date) -> str:
    return d.isoformat()


def lire(s: str) -> date:
    return date.fromisoformat(s)


def date_fr(d) -> str:
    """JJ/MM/AAAA, le format imposé par le règlement."""
    if isinstance(d, str):
        d = lire(d)
    return d.strftime("%d/%m/%Y")


def date_longue(d) -> str:
    if isinstance(d, str):
        d = lire(d)
    return f"{JOURS[d.weekday()]} {d.day} {MOIS[d.month - 1]} {d.year}"


def montant_fr(x: float) -> str:
    """1 234,56 € (espace fine insécable remplacée par une espace simple, pour rester lisible partout)."""
    entier, dec = f"{abs(x):.2f}".split(".")
    groupes = []
    while len(entier) > 3:
        groupes.insert(0, entier[-3:])
        entier = entier[:-3]
    groupes.insert(0, entier)
    signe = "-" if x < 0 else ""
    return f"{signe}{' '.join(groupes)},{dec} €"
