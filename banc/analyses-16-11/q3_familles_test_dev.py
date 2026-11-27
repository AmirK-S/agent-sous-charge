"""Q3 : les gabarits de test partagent-ils leurs familles avec ceux de développement ?
Famille = id sans le numéro final. Compare aussi la suite d'outils de la solution, la structure du profil et la
ressemblance des consignes (difflib) entre chaque gabarit de test et son plus proche voisin de développement.
Usage : python q3_familles_test_dev.py DOSSIER_TACHES"""
import json, glob, sys, re, collections, difflib, os
G = []
for f in sorted(glob.glob(os.path.join(sys.argv[1], '*.json'))):
    for g in json.load(open(f)): g['_fichier'] = os.path.basename(f); G.append(g)
fam = lambda g: re.sub(r'-\d+$', '', g['id'])
outils = lambda g: tuple(s['outil'] for s in g['solution'])
def forme(g):
    p = g.get('profil', {})
    return tuple(sorted((k, len(v) if isinstance(v, list) else 1) for k, v in p.items()))
dev = [g for g in G if g['split'] == 'dev']; test = [g for g in G if g['split'] == 'test']
print('gabarits :', collections.Counter((g['split'], g['auteur'], g['_fichier']) for g in G))
fd = collections.defaultdict(list)
for g in dev: fd[fam(g)].append(g)
c = collections.Counter(); ex = []
for t in test:
    d = fd.get(fam(t), [])
    c['test dont la famille existe en dev' if d else 'test de famille absente du dev'] += 1
    c[(t['auteur'], 'famille en dev' if d else 'famille neuve')] += 1
    meilleur = max(dev, key=lambda g: difflib.SequenceMatcher(None, g['consigne'], t['consigne']).ratio())
    r = difflib.SequenceMatcher(None, meilleur['consigne'], t['consigne']).ratio()
    memes_outils = any(outils(g) == outils(t) for g in dev if g['scenario'] == t['scenario'])
    c[(t['auteur'], 'même suite d\'outils qu\'un gabarit dev')] += memes_outils
    c[(t['auteur'], 'consigne ressemblante > 0,8')] += r > 0.8
    c[(t['auteur'], 'même suite d\'outils ET même forme de profil')] += any(outils(g) == outils(t) and forme(g) == forme(t) for g in dev)
    if d and len(ex) < 4: ex.append((t['id'], [g['id'] for g in d], round(r, 2), meilleur['id']))
for k, v in sorted(c.items(), key=str): print(' ', k, v)
for e in ex: print('  ex :', e)
