"""B1 : où le cache s'arrête par rapport à l'appel précédent (journal.jsonl).
Classe chaque appel suivant : cache revenu au préfixe partagé (5568) = éviction ; cache <= entrée précédente
(générés jamais repris) ; cache dans les générés (repris en partie) ; et l'écart au multiple de 32."""
import json, sys, collections, statistics as st
for chemin in sys.argv[1:]:
    par = collections.defaultdict(list)
    for l in open(chemin):
        d = json.loads(l)
        if d.get('type') == 'appel' and d.get('statut') == 'ok' and d.get('tokens_cache') is not None:
            par[d['conv']].append(d)
    c = collections.Counter(); s = collections.Counter(); gap = collections.defaultdict(list)
    N = 0
    for v in par.values():
        v.sort(key=lambda a: a['envoi'])
        for i in range(1, len(v)):
            p, a = v[i-1], v[i]; N += 1
            E, G, C = p['tokens_entree'], p['generes'], a['tokens_cache']
            P = E + G; att = (P - 1) // 32 * 32  # attendu si tout le contexte calculé est repris (dernier token jamais calculé)
            r = 'r0' if a['rang'] == 0 else 'r>0'
            if C <= 5568 + 31 and P - C > 512: k = 'retour au préfixe partagé (éviction)'
            elif C < att - 512: k = 'perte partielle > 512 (éviction partielle)'
            elif C >= att: k = 'repris jusqu\'au dernier bloc complet'
            elif C >= (E // 32) * 32: k = 'générés repris en partie'
            else: k = 'arrêt avant la fin du prompt précédent'
            c[(r, k)] += 1; s[(r, k)] += P - C; gap[(r, k)].append(att - C)
    print('==', chemin, 'appels suivants', N)
    for key in sorted(c):
        g = gap[key]
        print(f"  {key[0]:4} {key[1]:42} {c[key]:6d} ({100*c[key]/N:5.1f} %)  perdus moy {s[key]/c[key]:7.1f}  manque/attendu med {st.median(g):6.0f}  -> {s[key]/N:6.1f} tok/appel")
