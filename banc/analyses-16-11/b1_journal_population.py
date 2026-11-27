"""B1 sur toute la population du journal : (1) les générés d'un appel qui suit un résultat d'outil sont-ils repris ?
(2) l'éviction : délai entre la fin de l'appel précédent et l'envoi, et charge du cache (sonde vllm kv) au moment."""
import json, sys, collections, statistics as st, bisect
def q(v, p): v = sorted(v); return v[min(len(v)-1, int(p*len(v)))] if v else float('nan')
for chemin in sys.argv[1:]:
    par = collections.defaultdict(list); kv_t, kv_v = [], []
    for l in open(chemin):
        d = json.loads(l)
        if d.get('type') == 'appel' and d.get('statut') == 'ok' and d.get('tokens_cache') is not None: par[d['conv']].append(d)
        elif d.get('type') == 'sonde' and d.get('src') == 'vllm': kv_t.append(d['t']); kv_v.append(d.get('kv', 0))
    reprise = collections.Counter(); perdu = collections.Counter(); n = collections.Counter()
    ev_delai, ok_delai, ev_kv, ok_kv = [], [], [], []
    for v in par.values():
        v.sort(key=lambda a: a['envoi'])
        for i in range(1, len(v)):
            p, a = v[i-1], v[i]; E, G, C = p['tokens_entree'], p['generes'], a['tokens_cache']
            cle = 'précédent après outil' if p['rang'] > 0 else 'précédent après client/1er'
            n[cle] += 1
            plein = (E + G - 1) // 32 * 32
            if C >= plein: reprise[(cle, 'générés repris')] += 1
            elif C >= E // 32 * 32: reprise[(cle, 'générés NON repris')] += 1; perdu[cle] += plein - C
            else: reprise[(cle, 'arrêt avant fin du prompt / éviction')] += 1
            if a['rang'] == 0:
                delai = a['envoi'] - p['fin']
                k = bisect.bisect(kv_t, a['envoi']) - 1; kv = kv_v[k] if k >= 0 else 0
                if C < E // 32 * 32 - 480: ev_delai.append(delai); ev_kv.append(kv)
                else: ok_delai.append(delai); ok_kv.append(kv)
    print('==', chemin)
    for (cle, r), x in sorted(reprise.items()):
        print(f'  {cle:28} {r:40} {x:6d} ({100*x/n[cle]:5.1f} %)')
    for cle in n: print(f'  tokens générés non repris, {cle}: {perdu[cle]/n[cle]:.1f} par appel suivant de ce type')
    print(f'  rang 0 avec perte > 480 : n={len(ev_delai)}, délai depuis la fin de l\'appel précédent med {st.median(ev_delai) if ev_delai else 0:.1f} s p90 {q(ev_delai,.9):.1f} ; kv med {st.median(ev_kv) if ev_kv else 0:.2f}')
    print(f'  rang 0 sans perte      : n={len(ok_delai)}, délai med {st.median(ok_delai):.1f} s p90 {q(ok_delai,.9):.1f} ; kv med {st.median(ok_kv):.2f}')
