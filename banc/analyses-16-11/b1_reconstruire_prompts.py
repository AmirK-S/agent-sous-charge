"""B1 : reconstitue, au token près, le prompt de chaque appel (gabarit des outils figés + tokenizer Gemma 4 31B) pour
les conversations de conversations-texte.jsonl, et le compare à ce que le modèle a écrit.

Pour l'appel k : T_k = prompt rendu ; brut_k = la sortie telle que le modèle l'a émise (texte non rogné, appels
d'outil dans l'ordre des clés du JSON, jeton d'arrêt) ; T_{k+1} = prompt suivant. On mesure :
  - le contrôle : longueur(T_k) − longueur(T_0) == entrée_k − entrée_0 (journal) et longueur(brut_k) == générés_k ;
  - div = premier token où T_k + brut_k et T_{k+1} diffèrent (position relative au début de brut_k) ;
  - le cache idéal (au bloc de 32) avec le gabarit actuel, et si le gabarit recopiait la sortie exacte ;
  - le cache mesuré (journal), pour séparer la divergence du gabarit, l'arrondi et l'éviction.
Usage : python b1_reconstruire_prompts.py SEANCE [--montrer N]"""
import json, sys, glob, os, collections, statistics as st
import jinja2
from tokenizers import Tokenizer

SEANCE = sys.argv[1]
MONTRER = int(sys.argv[sys.argv.index('--montrer') + 1]) if '--montrer' in sys.argv else 3
DEPOT = '<DEPOT>'
TOK = Tokenizer.from_file(os.path.expanduser('~/.cache/agent-sous-charge/tokenizers/gemma-4-31b-842da37/tokenizer.json'))
env = jinja2.Environment(extensions=['jinja2.ext.loopcontrols'])
def _raise(m): raise RuntimeError(m)
env.globals['raise_exception'] = _raise
GAB = env.from_string(open(f'{DEPOT}/pod/tool_chat_template_gemma4_outils_figes.jinja').read())
SYSTEME = {'role': 'system', 'content': 'Consignes.\n<session>\nClient connecté : X, numéro client 1\n</session>'}
OUTIL = [{'type': 'function', 'function': {'name': 'f', 'description': 'd', 'parameters': {'type': 'object', 'properties': {}}}}]
BLOC = 32

def enc(s): return TOK.encode(s, add_special_tokens=False).ids

def pour_gabarit(msgs):
    out = []
    for m in msgs:
        m = dict(m)
        if m.get('tool_calls'):
            m['tool_calls'] = [{**tc, 'function': {**tc['function'], 'arguments': json.loads(tc['function']['arguments'])}} for tc in m['tool_calls']]
        out.append(m)
    return out

def rendre(msgs):
    return enc(GAB.render(messages=[SYSTEME] + pour_gabarit(msgs), tools=OUTIL, add_generation_prompt=True, bos_token='<bos>'))

def fmt(v):  # format_argument(escape_keys=False) du gabarit, mais dans l'ordre donné
    if v is None: return 'null'
    if isinstance(v, bool): return 'true' if v else 'false'
    if isinstance(v, str): return '<|"|>' + v + '<|"|>'
    if isinstance(v, dict): return '{' + ','.join(f'{k}:{fmt(x)}' for k, x in v.items()) + '}'
    if isinstance(v, list): return '[' + ','.join(fmt(x) for x in v) + ']'
    return str(v)

def brut(m):
    """Sortie telle qu'émise : texte non rogné puis <turn|> (106), ou appels d'outil puis <|tool_response> (50)."""
    if m.get('tool_calls'):
        s = (m.get('content') or '')
        for tc in m['tool_calls']:
            a = json.loads(tc['function']['arguments'])
            s += '<|tool_call>call:' + tc['function']['name'] + fmt(a) + '<tool_call|>'
        return enc(s) + [50]
    return enc(m.get('content') or '') + [106]

def lcp(a, b):
    n = min(len(a), len(b)); i = 0
    while i < n and a[i] == b[i]: i += 1
    return i

# appels du journal par conversation (seulement les séances 31B finales)
journaux = sorted(glob.glob(f'{SEANCE}/m2-finale/*/journal.jsonl'))
appels = collections.defaultdict(list)
for j in journaux:
    for l in open(j):
        if '"type":"appel"' in l:
            d = json.loads(l)
            if d['statut'] == 'ok' and d['tokens_cache'] is not None:
                appels[(j, d['conv'])].append(d)
for v in appels.values(): v.sort(key=lambda a: a['envoi'])
par_conv = collections.defaultdict(list)
for (j, c), v in appels.items(): par_conv[c].append((j, v))

stats = collections.Counter(); somme = collections.Counter(); ex = []
pertes = collections.defaultdict(list)
for l in open(f'{SEANCE}/conversations-texte.jsonl'):
    d = json.loads(l); ms = d['messages']
    idx = [i for i, m in enumerate(ms) if m['role'] == 'assistant'][1:]   # le premier est l'accueil, écrit par le code
    T = [rendre(ms[:i]) for i in idx]
    B = [brut(ms[i]) for i in idx]
    # choisir le journal dont les entrées et les générés collent à la reconstitution
    choix = None
    for j, v in par_conv.get(d['conv'], []):
        if len(v) != len(idx): continue
        off = v[0]['tokens_entree'] - len(T[0])
        if all(v[k]['tokens_entree'] - off == len(T[k]) for k in range(len(v))):
            choix = (j, v, off); break
    stats['conversations'] += 1
    if not choix: stats['sans journal concordant'] += 1; continue
    j, v, off = choix
    stats['concordantes'] += 1
    for k in range(len(idx)):
        g = v[k]['generes']; stats['appels'] += 1
        stats['brut == générés' if len(B[k]) == g else 'brut != générés'] += 1
    for k in range(len(idx) - 1):
        a = T[k] + B[k][:-1]           # ce que le moteur a calculé (le jeton d'arrêt ne l'est jamais)
        nxt = T[k + 1]
        L = len(T[k]); p = lcp(a, nxt)
        div = p - L                    # nombre de tokens générés repris tels quels par le gabarit
        ideal_actuel = p // BLOC * BLOC
        ideal_exact = len(a) // BLOC * BLOC   # gabarit qui recopierait la sortie exacte
        mesure = v[k + 1]['tokens_cache'] - off
        m = ms[idx[k]]
        typ = 'outil' if m.get('tool_calls') else ('texte \\n en tête' if (m.get('content') or '').startswith('\n') else 'texte')
        apres = ms[idx[k] - 1]['role']
        cle = f'{typ} (après {apres})'
        stats['suivants'] += 1
        somme['perdu_gabarit'] += ideal_exact - ideal_actuel
        somme['perdu_mesure_vs_actuel'] += ideal_actuel - mesure
        somme['arrondi'] += len(a) - ideal_exact + 1   # +1 : le jeton d'arrêt jamais calculé
        somme['neuf'] += len(nxt) - len(a) - 1
        somme['nc_mesure'] += len(nxt) - mesure
        pertes[cle].append((ideal_exact - ideal_actuel, div, len(B[k]) - 1, ideal_actuel - mesure))
        if div < len(B[k]) - 1 and len(ex) < MONTRER and typ != 'outil':
            ex.append((d['conv'], k, TOK.decode(a[L + max(0, div - 3): L + div + 8], skip_special_tokens=False),
                       TOK.decode(nxt[L + max(0, div - 3): L + div + 8], skip_special_tokens=False)))
        if div < len(B[k]) - 1 and typ == 'outil' and stats['ex_outil'] < MONTRER:
            stats['ex_outil'] += 1
            ex.append((d['conv'], k, TOK.decode(a[L + max(0, div - 5): L + div + 10], skip_special_tokens=False),
                       TOK.decode(nxt[L + max(0, div - 5): L + div + 10], skip_special_tokens=False)))

print(dict(stats))
N = stats['suivants']
print(f"par appel suivant (n={N}) : non cachés mesurés {somme['nc_mesure']/N:.1f} = neufs au token près {somme['neuf']/N:.1f}"
      f" + arrondi au bloc et jeton d'arrêt {somme['arrondi']/N:.1f} + perdu par le gabarit {somme['perdu_gabarit']/N:.1f}"
      f" + perdu côté moteur (éviction, MTP…) {somme['perdu_mesure_vs_actuel']/N:.1f}")
print('par type de sortie précédente : n, part de sorties réécrites, tokens perdus par le gabarit (moy), perte moteur (moy)')
for cle, v in sorted(pertes.items()):
    reecr = sum(1 for x in v if x[1] < x[2])
    print(f"  {cle:32} n={len(v):5d}  réécrites {100*reecr/len(v):5.1f} %  perdu gabarit {st.mean(x[0] for x in v):6.1f}  moteur {st.mean(x[3] for x in v):7.1f}")
for e in ex:
    print('--', e[0], 'appel', e[1]); print('   modèle  :', repr(e[2])); print('   gabarit :', repr(e[3]))
