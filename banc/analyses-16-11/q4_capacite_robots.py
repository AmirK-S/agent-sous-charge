"""Q4 : appels de robot (client simulé) par conversation, coût, latence, débit observé ; capacité en clients/h pour
une capacité de robots donnée (30 appels/s mesurés) et besoin à 600 clients/min.
Usage : python q4_capacite_robots.py journal.jsonl [capacité_appels_s]"""
import json, sys, collections, statistics as st
def q(v, p): v = sorted(v); return v[min(len(v)-1, int(p*len(v)))]
cap = float(sys.argv[2]) if len(sys.argv) > 2 else 30.0
rob = collections.defaultdict(list); fin = {}; debit = None
for l in open(sys.argv[1]):
    d = json.loads(l)
    if d['type'] == 'robot': rob[d['conv']].append(d)
    elif d['type'] == 'conversation': fin[d['conv']] = d['resultat']
    elif d['type'] == 'palier' and d.get('debit'): debit = d['debit']
fini = [c for c in rob if fin.get(c) == 'finie']
n = [len(rob[c]) for c in fini]; ess = [sum(r.get('essais', 1) for r in rob[c]) for c in fini]
lat = [r['latence_s'] for c in fini for r in rob[c]]
cout = [sum(r.get('cout_usd') or 0 for r in rob[c]) for c in fini]
tin = [r['tokens_entree'] for c in fini for r in rob[c]]; tout = [r['tokens_sortie'] for c in fini for r in rob[c]]
# débit instantané d'appels robots (par minute, au cœur du palier)
t = sorted(r['debut'] for v in rob.values() for r in v)
pm = collections.Counter(int(x // 60) for x in t); coeur = sorted(pm.values())[len(pm)//4: -len(pm)//4 or None]
m = st.mean(n); me = st.mean(ess)
print(f"palier {debit}/min : {len(fini)} conversations finies ; appels robot/conv moy {m:.2f} (med {st.median(n)}, p90 {q(n,.9)}), "
      f"essais/conv {me:.2f} ; latence med {st.median(lat):.2f} s p99 {q(lat,.99):.2f} s ; tokens entrée {st.mean(tin):.0f} sortie {st.mean(tout):.0f} ; coût/conv {st.mean(cout)*1000:.3f} m$")
print(f"  débit robot observé, cœur du palier : {st.mean(coeur)/60:.1f} appels/s (attendu {debit*m/60:.1f})")
print(f"  capacité à {cap:.0f} appels/s : {cap/me*60:.0f} clients/min = {cap/me*3600:,.0f} clients/h (essais comptés) ; {cap/m*3600:,.0f}/h sans les reprises")
for d in (600,):
    print(f"  à {d}/min : {d*me/60:.1f} appels robot/s en moyenne ; avec 30 % de marge pour les pointes {d*me/60*1.3:.0f}/s ; "
          f"concurrence ≈ {d*me/60*st.mean(lat):.0f} appels en vol (loi de Little, latence moyenne {st.mean(lat):.2f} s) ; "
          f"coût robots {d*60*st.mean(cout):.2f} $/h")
