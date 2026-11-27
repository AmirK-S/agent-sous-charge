"""B1 : sur un enregistrement avec identifiants de tokens (rejeu/conversations.jsonl du repérage du 10/11, même modèle,
même gabarit), montre ce que le modèle écrit juste après <tool_response|> et ce que le gabarit remet à sa place
dans le prompt suivant. Usage : python b1_ids_enregistres.py conversations.jsonl"""
import json, sys, os, collections
from tokenizers import Tokenizer
T = Tokenizer.from_file(os.path.expanduser('~/.cache/agent-sous-charge/tokenizers/gemma-4-31b-842da37/tokenizer.json'))
lignes = [json.loads(l) for l in open(sys.argv[1])]
appels = [l for l in lignes if l.get('type') == 'appel']
print('clés d\'un appel :', list(appels[0].keys()))
par = collections.defaultdict(list)
for a in appels: par[a.get('conv')].append(a)
for v in par.values(): v.sort(key=lambda a: a['appel'])
debut = collections.Counter(); reprise = collections.Counter(); ex = 0
for conv, v in par.items():
    for k in range(len(v) - 1):
        p, s = v[k]['prompt_token_ids'], v[k]['token_ids']
        n = v[k + 1]['prompt_token_ids']
        if n[:len(p)] != p: reprise['prompt suivant ne prolonge pas le prompt'] += 1; continue
        apres_outil = p[-1] == 51   # le prompt finit par <tool_response|>
        cle = 'après résultat d\'outil' if apres_outil else 'après message client'
        debut[(cle, T.decode(s[:4], skip_special_tokens=False))] += 1
        i = 0
        while i < len(s) - 1 and len(p) + i < len(n) and n[len(p) + i] == s[i]: i += 1
        reprise[(cle, 'sortie recopiée en entier' if i >= len(s) - 1 else ('divergence au 1er token' if i == 0 else 'divergence en cours'))] += 1
        if apres_outil and i == 0 and ex < 2:
            ex += 1
            print('  modèle a écrit :', repr(T.decode(s[:12], skip_special_tokens=False)))
            print('  gabarit remet  :', repr(T.decode(n[len(p):len(p) + 12], skip_special_tokens=False)))
for k, x in sorted(reprise.items(), key=str): print(' ', k, x)
print('quatre premiers tokens écrits, les plus fréquents :')
for k, x in debut.most_common(8): print(' ', k, x)

# Simulation du correctif du gabarit : après <tool_response|>, rendre « <|channel>thought\n<channel|> » au lieu de « \n ».
CANAL = T.encode('<|channel>thought\n<channel|>', add_special_tokens=False).ids
NL = T.encode('\n', add_special_tokens=False).ids
ok = tot = gagne = 0
for conv, v in par.items():
    for k in range(len(v) - 1):
        p, s, n = v[k]['prompt_token_ids'], v[k]['token_ids'], v[k + 1]['prompt_token_ids']
        if p[-1] != 51 or n[:len(p)] != p: continue
        tot += 1
        suite = n[len(p):]
        if suite[:len(NL)] == NL: suite = CANAL + suite[len(NL):]   # le gabarit corrigé
        i = 0
        while i < len(s) - 1 and i < len(suite) and suite[i] == s[i]: i += 1
        if i >= len(s) - 1: ok += 1
        gagne += i
print(f'correctif simulé : sorties après outil recopiées en entier {ok}/{tot} ({100*ok/tot:.0f} %), tokens repris en plus {gagne/tot:.1f} par appel concerné')
