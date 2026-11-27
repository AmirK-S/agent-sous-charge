"""Statistiques du banc, sans dépendance (pas de numpy ni de scipy sur le chemin de mesure).

Choix figés ici, pour que les chiffres se recalculent à la main :
- **Quantile** : rang le plus proche (« nearest rank ») : le p-quantile de n valeurs triées est la valeur
  de rang ceil(p × n) (rangs comptés à partir de 1). C'est la définition la plus simple à refaire à la main,
  et elle ne fabrique jamais une valeur qui n'a pas été mesurée.
- **Premier token p99, arrêt anticipé à la manière de MLPerf** (protocole v5 §7.2, relecture de Fable I3) :
  avec n appels, on tolère au plus h(n) dépassements de 2 s, où h(n) est le plus grand h tel que
  P(Binomiale(n, 1 %) ≤ h) ≤ 1 % (confiance 0,99). Même calcul que l'annexe de Fable : h(600) = 0,
  h(2 016) = 10, h(3 000) = 17.
- **Fourchette d'un taux** (pannes) : Clopper-Pearson à 95 %, par dichotomie sur la loi binomiale.
"""
import math


def quantile(valeurs, p: float):
    """Rang le plus proche ; None si la liste est vide."""
    v = sorted(valeurs)
    if not v:
        return None
    rang = max(1, math.ceil(p * len(v)))
    return v[rang - 1]


def binom_cdf(k: int, n: int, p: float) -> float:
    """P(X ≤ k) pour X ~ Binomiale(n, p)."""
    if k < 0:
        return 0.0
    if k >= n:
        return 1.0
    if p <= 0:
        return 1.0
    if p >= 1:
        return 0.0
    s = 0.0
    lp, lq = math.log(p), math.log1p(-p)
    base = math.lgamma(n + 1)
    for i in range(k + 1):
        s += math.exp(base - math.lgamma(i + 1) - math.lgamma(n - i + 1) + i * lp + (n - i) * lq)
    return min(1.0, s)


def depassements_toleres(n: int, centile: float = 0.99, confiance: float = 0.99) -> int:
    """Nombre maximal d'appels au-dessus du seuil pour que le centile soit tenu (−1 : aucun n'est possible)."""
    p = 1 - centile
    h = -1
    while h + 1 < n and binom_cdf(h + 1, n, p) <= 1 - confiance:
        h += 1
    return h


def clopper_pearson(k: int, n: int, niveau: float = 0.95) -> tuple[float, float]:
    """Fourchette exacte d'un taux k/n."""
    if n == 0:
        return (0.0, 1.0)
    a = (1 - niveau) / 2

    def chercher(f, cible):  # f croissante sur [0, 1]
        lo, hi = 0.0, 1.0
        for _ in range(60):
            mi = (lo + hi) / 2
            if f(mi) < cible:
                lo = mi
            else:
                hi = mi
        return (lo + hi) / 2

    bas = 0.0 if k == 0 else chercher(lambda p: 1 - binom_cdf(k - 1, n, p), a)
    haut = 1.0 if k == n else chercher(lambda p: 1 - binom_cdf(k, n, p), 1 - a)
    return (bas, haut)


def moyenne(valeurs):
    v = list(valeurs)
    return sum(v) / len(v) if v else None
