"""B1 : traits des messages de l'agent qui peuvent faire diverger le gabarit (conversations-texte.jsonl)."""
import json, sys, collections
c = collections.Counter(); ex = {}
for l in open(sys.argv[1]):
    d = json.loads(l)
    ms = d['messages']
    c['conversations'] += 1
    for i, m in enumerate(ms):
        if m['role'] != 'assistant': continue
        c['assistant'] += 1
        t = m.get('content'); tc = m.get('tool_calls') or []
        if t and tc: c['texte ET appel outil'] += 1; ex.setdefault('texte ET appel outil', t[:200])
        if t and t != t.strip(): c['texte avec espaces en bord'] += 1; ex.setdefault('espaces', repr(t[-40:]))
        if t and ('<|channel>' in t or '<channel|>' in t): c['texte avec balise de réflexion'] += 1
        if tc: c['messages avec outils'] += 1
        if len(tc) > 1: c['plusieurs appels parallèles'] += 1
        for x in tc:
            c['appels outil'] += 1
            a = x['function']['arguments']
            o = json.loads(a)
            if list(o) != sorted(o): c['clés non triées'] += 1; ex.setdefault('clés non triées', a)
            if any(isinstance(v, (int, float)) and not isinstance(v, bool) for v in o.values()): c['argument nombre'] += 1; ex.setdefault('nombre', a)
            if any(isinstance(v, (list, dict)) for v in o.values()): c['argument liste/objet'] += 1; ex.setdefault('liste', a)
            if json.dumps(o, ensure_ascii=False) != a and json.dumps(o, ensure_ascii=False, separators=(',', ':')) != a: c['json non canonique'] += 1
    for m in ms:
        if m['role'] == 'tool':
            c['résultats outil'] += 1
print(dict(c)); 
for k, v in ex.items(): print(k, '::', v)
