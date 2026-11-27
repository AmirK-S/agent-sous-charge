"""Le plan d'une attention en cascade (E3 v25) : bibliothèque standard seulement, testé sur le Mac.

Une étape du service sert un lot de requêtes. Toutes commencent par le même préfixe (5 568 tokens des outils figés),
rangé **dans les mêmes blocs physiques** du cache, puisque le cache du préfixe les partage. L'attention en cascade :
  1. lit ce préfixe **une fois** pour tout le lot : tous les tokens de requête du lot, mis bout à bout comme une seule
     séquence, contre les blocs communs, sans masque causal (le préfixe précède toutes les requêtes) ;
  2. lit la partie propre de chaque requête, comme d'habitude, avec le masque causal ;
  3. fusionne les deux résultats par leur log-somme-exp (LSE), exactement :
       o = (e^{l1} o1 + e^{l2} o2) / (e^{l1} + e^{l2}),  l = log(e^{l1} + e^{l2}).
C'est la cascade de l'ancien vLLM (retirée en 0.32) et l'idée de Hydragen (arXiv 2402.05099).
"""
from __future__ import annotations

from dataclasses import dataclass

PREFIXE_MIN = 1_024      # en dessous, la cascade ne vaut pas ses deux appels de plus
REQUETES_MIN = 2


@dataclass(frozen=True)
class Plan:
    blocs: int                 # blocs communs en tête de toutes les tables
    tokens: int                # blocs × taille de bloc
    seqused_suffixe: tuple     # longueur de la partie propre de chaque requête


def blocs_communs(tables, longueurs, longueurs_requete, taille_bloc):
    """Le plus grand n tel que les n premiers blocs soient les mêmes pour toutes les requêtes, et que le préfixe
    finisse avant le premier token de requête de chacune (il doit être tout entier du contexte)."""
    if not tables:
        return 0
    n = min(len(t) for t in tables)
    t0 = tables[0]
    for t in tables[1:]:
        k = 0
        while k < n and t[k] == t0[k]:
            k += 1
        n = k
        if n == 0:
            return 0
    contexte_min = min(l - q for l, q in zip(longueurs, longueurs_requete))
    return min(n, max(0, contexte_min) // taille_bloc)


def planifier(tables, longueurs, longueurs_requete, taille_bloc, prefixe_min=PREFIXE_MIN, requetes_min=REQUETES_MIN):
    """Le plan, ou None si la cascade ne s'applique pas (et l'attention habituelle sert)."""
    if len(tables) < requetes_min:
        return None
    n = blocs_communs(tables, longueurs, longueurs_requete, taille_bloc)
    if n * taille_bloc < prefixe_min:
        return None
    p = n * taille_bloc
    return Plan(n, p, tuple(l - p for l in longueurs))
