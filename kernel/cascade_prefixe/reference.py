"""La référence mathématique de la cascade, en Python pur (sans torch ni numpy), pour les tests du Mac.

Cache par pages : `cache[bloc][position dans le bloc][tête kv]` = (k, v), deux listes de `d` flottants.
Requête r : `tables[r]` (blocs), `longueurs[r]` (tokens en cache, requête comprise), `q[r][j][tête]` (vecteurs).
"""
import math


def _attention(qv, cles, valeurs, echelle):
    """Une requête contre une liste de clés : (sortie, LSE). Sans clé : sortie nulle, LSE = -inf (aucun poids)."""
    if not cles:
        return [0.0] * len(qv), -math.inf
    s = [echelle * sum(a * b for a, b in zip(qv, k)) for k in cles]
    m = max(s)
    e = [math.exp(x - m) for x in s]
    z = sum(e)
    d = len(valeurs[0])
    o = [sum(e[i] * valeurs[i][c] for i in range(len(e))) / z for c in range(d)]
    return o, m + math.log(z)


def fusionner(o1, l1, o2, l2):
    if l1 == -math.inf:
        return list(o2), l2
    if l2 == -math.inf:
        return list(o1), l1
    m = max(l1, l2)
    a, b = math.exp(l1 - m), math.exp(l2 - m)
    return [(a * x + b * y) / (a + b) for x, y in zip(o1, o2)], m + math.log(a + b)


def _kv(cache, table, taille_bloc, debut, fin, tete_kv):
    ks, vs = [], []
    for pos in range(debut, fin):
        k, v = cache[table[pos // taille_bloc]][pos % taille_bloc][tete_kv]
        ks.append(k); vs.append(v)
    return ks, vs


def attention_complete(q, cache, tables, longueurs, taille_bloc, echelle, tetes_par_kv):
    """L'attention habituelle, causale : le token j de la requête r est à la position longueurs[r] - len(q[r]) + j."""
    out = []
    for r, qr in enumerate(q):
        base = longueurs[r] - len(qr)
        out_r = []
        for j, qj in enumerate(qr):
            pos = base + j
            out_r.append([_attention(qh, *_kv(cache, tables[r], taille_bloc, 0, pos + 1, h // tetes_par_kv), echelle)[0]
                          for h, qh in enumerate(qj)])
        out.append(out_r)
    return out


def attention_cascade(q, cache, tables, longueurs, taille_bloc, echelle, tetes_par_kv, plan):
    """La même attention, en cascade : le préfixe (blocs communs, table de la requête 0) puis la partie propre."""
    p = plan.tokens
    out = []
    for r, qr in enumerate(q):
        base = longueurs[r] - len(qr)
        out_r = []
        for j, qj in enumerate(qr):
            pos = base + j
            tetes = []
            for h, qh in enumerate(qj):
                kvh = h // tetes_par_kv
                o1, l1 = _attention(qh, *_kv(cache, tables[0], taille_bloc, 0, p, kvh), echelle)       # préfixe, sans masque
                o2, l2 = _attention(qh, *_kv(cache, tables[r], taille_bloc, p, pos + 1, kvh), echelle)  # partie propre
                tetes.append(fusionner(o1, l1, o2, l2)[0])
            out_r.append(tetes)
        out.append(out_r)
    return out
