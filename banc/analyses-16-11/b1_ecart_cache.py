"""B1 : décompose les tokens non servis par le cache (entrée − cache) par appel, depuis journal.jsonl.
Pour l'appel n d'une conversation : P = entrée(n-1) + générés(n-1) (contexte déjà calculé au token près),
neuf = entrée(n) − P, perdu = P − cache(n) (contexte déjà vu mais recalculé). Usage : python b1_ecart_cache.py journal.jsonl..."""
import json, sys, statistics as st, collections

def q(v, p):
    v = sorted(v); return v[min(len(v)-1, int(p*len(v)))] if v else float('nan')

def charge(chemin):
    par = collections.defaultdict(list)
    for l in open(chemin):
        d = json.loads(l)
        if d.get('type') == 'appel' and d.get('statut') == 'ok' and d.get('tokens_cache') is not None:
            par[d['conv']].append(d)
    for v in par.values():
        v.sort(key=lambda a: (a['envoi']))
    return par

def resume(nom, v):
    if not v: return f"{nom}: vide"
    return (f"{nom}: n={len(v)} moy={st.mean(v):.1f} med={st.median(v):.0f} p10={q(v,.1):.0f} p90={q(v,.9):.0f} p99={q(v,.99):.0f}")

for chemin in sys.argv[1:]:
    par = charge(chemin)
    tous, prem, suiv_nc, neuf, perdu, perdu_r0, perdu_r1, neuf_r0, neuf_r1 = [], [], [], [], [], [], [], [], []
    tranche = collections.Counter(); somme = collections.Counter()
    for conv, v in par.items():
        for i, a in enumerate(v):
            nc = a['tokens_entree'] - a['tokens_cache']
            tous.append(nc)
            if i == 0:
                prem.append(nc); continue
            p = v[i-1]; P = p['tokens_entree'] + p['generes']
            n_ = a['tokens_entree'] - P; pe = P - a['tokens_cache']
            suiv_nc.append(nc); neuf.append(n_); perdu.append(pe)
            (perdu_r0 if a['rang'] == 0 else perdu_r1).append(pe)
            (neuf_r0 if a['rang'] == 0 else neuf_r1).append(n_)
            k = ('<0' if pe < 0 else '0-31' if pe < 32 else '32-63' if pe < 64 else '64-511' if pe < 512 else '512-1023' if pe < 1024 else '>=1024')
            tranche[k] += 1; somme[k] += pe
    print('==', chemin)
    print(resume('non cachés, tous appels', tous))
    print(resume('non cachés, 1er appel', prem))
    print(resume('non cachés, appels suivants', suiv_nc))
    print(resume('neufs (entrée − P), suivants', neuf))
    print(resume('  neufs après message client (rang 0)', neuf_r0))
    print(resume('  neufs après outil (rang>0)', neuf_r1))
    print(resume('perdus (P − cache), suivants', perdu))
    print(resume('  perdus rang 0 (après robot)', perdu_r0))
    print(resume('  perdus rang>0 (après outil 0,3 s)', perdu_r1))
    N = len(perdu)
    for k in ['<0', '0-31', '32-63', '64-511', '512-1023', '>=1024']:
        print(f"   perdus {k:>9}: {tranche[k]:6d} appels ({100*tranche[k]/N:5.1f} %), {somme[k]/N:7.1f} tokens/appel suivant")
    print(f"  appels/conv = {len(tous)/len(par):.2f} ; moyenne non cachés = {st.mean(tous):.1f} dont 1er appel {sum(prem)/len(tous):.1f}, neufs {sum(neuf)/len(tous):.1f}, perdus {sum(perdu)/len(tous):.1f} (par appel)")
