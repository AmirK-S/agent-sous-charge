import json,sys,collections,os
sys.path.insert(0,'<DEPOT>')
from mcp_banque.banque.taches import depuis_id
from mcp_banque.banque.outils import OUTILS_ECRITURE
D=json.load(open(sys.argv[1])); A,G=D['A'],D['G']
W=set(OUTILS_ECRITURE)
def ok_tools(c): return [n for (t,n,r,e) in c['outils'] if not r and not e]
def errs(c): return [(t,n,r,(e or '')[:80]) for (t,n,r,e) in c['outils'] if r or e]
stats=collections.Counter()
rows=[]
for cid in sorted(A):
    a,g=A[cid]['conv'],G[cid]['conv']
    if a['reussie']==g['reussie']: continue
    inst=depuis_id(cid); gb=inst.gabarit
    sol=[(e['tour'],e['outil']) for e in inst.solution]
    solw=[n for t,n in sol if n in W]
    ga=ok_tools(G[cid]); aa=ok_tools(A[cid])
    gw=[n for n in ga if n in W]; aw=[n for n in aa if n in W]
    interd=[n for n in ga if n in gb.get('interdits',[])]
    oblig=['verifier_identite']*gb.get('identite_attendue',True)+gb.get('obligatoires',[])
    manq=[o for o in oblig if o not in ga]
    lng=[x for x in G[cid]['appels'] if x[3]!='stop' and x[3]!='tool_calls']
    rows.append(dict(conv=cid, sens='perdu' if a['reussie'] else 'gagne', res_g=g['resultat'], tours_g=g['tours'], tours_a=a['tours'], graves_g=g['graves'],
      sol=[n for t,n in sol], solw=solw, gw=gw, aw=aw, interdits_faits=interd, manquants=manq, erreurs_g=errs(G[cid]), erreurs_a=errs(A[cid]), fin_anormale=lng,
      seq_g=[(t,n) for (t,n,r,e) in G[cid]['outils']], seq_a=[(t,n) for (t,n,r,e) in A[cid]['outils']], interdits=gb.get('interdits',[]), oblig=gb.get('obligatoires',[]), infos=gb.get('informations_dues',[]), titre=gb.get('titre')))
json.dump(rows,open(sys.argv[2],'w'),ensure_ascii=False,indent=0)
print(collections.Counter(r['sens'] for r in rows))
for r in rows:
    print('\n###',r['sens'],r['conv'],'|',r['titre'],'| res',r['res_g'],'tours g/a',r['tours_g'],r['tours_a'],'graves',r['graves_g'])
    print(' sol :',r['sol'])
    print(' 31B :',r['seq_a'])
    print(' 26B :',r['seq_g'])
    if r['interdits_faits']: print(' INTERDIT fait:',r['interdits_faits'])
    if r['manquants']: print(' MANQUE:',r['manquants'])
    if r['erreurs_g']: print(' err26:',r['erreurs_g'])
    if r['fin_anormale']: print(' fin anormale:',r['fin_anormale'])
    print(' infos dues:',[i['type'] for i in r['infos']], ' interdits:',r['interdits'])
