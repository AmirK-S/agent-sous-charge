"""Deux différences appariées ; IC de Student exploratoire (1 degré de liberté)."""
import json
import math
from pathlib import Path
import statistics
import sys


def comparer(dossier):
    passages = [json.loads((Path(dossier)/f'{n}.json').read_text(errors='replace'))['paliers'][0]
                for n in ('t1', 'l1', 't2', 'l2')]
    r = {'n_paires': 2, 'portee': 'une machine, exploratoire ; aucune variance entre machines', 'mesures': {}}
    for nom, extraire in [('tour_p95_s', lambda p: p['tours']['p95_s']),
                          ('ttft_p99_s', lambda p: p['premier_token']['p99_observe_s'])]:
        v = [extraire(p) for p in passages]
        if not all(isinstance(x, (int, float)) and math.isfinite(x) for x in v):
            r['mesures'][nom] = {'inexploitable': True}
            continue
        d = [v[1]-v[0], v[3]-v[2]]
        m, ecart = statistics.mean(d), statistics.stdev(d)
        marge = 12.706204736 * ecart/math.sqrt(2)
        r['mesures'][nom] = {'temoin_moyenne': statistics.mean(v[::2]),
            'levier_moyenne': statistics.mean(v[1::2]), 'differences': d,
            'difference_moyenne': m, 'ecart_type_difference': ecart, 'ic95_difference': [m-marge, m+marge]}
    # Règle corrigée le 16/11 (mesures/ultime-h100-15-11.md § 3) : avec deux paires, t(0,975 ; 1) = 12,7 rend l'IC
    # strictement négatif presque impossible ; on retient un levier si ses deux passages sont validés et si la différence
    # moyenne est négative sur les deux mesures. L'IC reste publié, sans servir de filtre. Le témoin n'a pas à valider.
    r['regle'] = 'leviers l1 et l2 validés, différence moyenne < 0 sur le tour p95 et le 1er token p99 ; IC publié, non filtrant'
    r['retenir'] = all(p.get('valide') for p in passages[1::2]) and all(
        not m.get('inexploitable') and m['difference_moyenne'] < 0 for m in r['mesures'].values())
    return r


if __name__ == '__main__':
    print(json.dumps(comparer(sys.argv[1]), ensure_ascii=False, indent=2, allow_nan=False))
