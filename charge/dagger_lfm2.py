"""Les règles du DAgger ciblé de LFM2 (24/11), écrites avant tout résultat (recette : banc/dagger-lfm2-24-11.md ; page :
pod/page-depense-dagger-lfm2.md). Sans réseau ni carte.

  python -m charge.dagger_lfm2 passages                                   # (fait) banc/passages-dagger-lfm2-24-11.json
  python -m charge.dagger_lfm2 reprises --textes T --sortie R [--n 176]   # les points de reprise (≤ 2 par conversation)
  python -m charge.dagger_lfm2 porte --textes P --reprises R [--journal J --eleve E --n 176] [--reglement F] [--json S]
        # la porte de chaque conversation et de chaque lot du 31B ; avec --journal et --eleve (sur le Mac : exigés), la
        # provenance (chaque continuation acceptée vient des appels du 31B au journal) et le recalcul des reprises
"""
from __future__ import annotations

import argparse
import collections
import hashlib
import json
import os
import random
import sys

from charge import lfm2_gardee
from outils import controle_regles, corrections_corpus
from outils.distillation_donnees import reservees as taches_reservees

TACHES_CIBLEES = sorted('''W1-codepartage-02 W1-plusieurs-04 W3-doublon-01 W3-doublon-03 W2-vulnerable-04 W3-horsdelai-01 W3-horsdelai-02 W1-partielle-02 W1-partielle-04 W3-attendre-01 S3-maxrefuse-02 S1-vol-01 S1-vol-03 S1-demenage-01 S2-endelai-01 S2-endelai-03 W2-report-01 W2-report-03 W3-montant-01 W3-montant-03 W1-alerte-03 W1-alerte-05'''.split())
PASSAGES_PAR_TACHE = 8
GRAINE_TEXTE = "dagger-lfm2-24-11"
PASSAGES = os.path.join(lfm2_gardee.RACINE, "banc", "passages-dagger-lfm2-24-11.json")
PASSAGES_SHA256 = "68e50a8f2f9b56b3ccc106178fc5fec4c64cb6bff125842118b4bc1419390b3e"
REGLEMENT_ETIQUETAGE = os.path.expanduser("~/.cache/agent-sous-charge/etiquetage-v2/reglement.txt")
REGLEMENT_SHA256 = "8e4d09cb0db92df2cf734a235316fa733f7c31791ff0ff3b816be13a854e4ccf"
DECISIONS = corrections_corpus.ECRITURES


def taches_ciblees(textes, fautives, dev, reservees):
    """Étend les échecs aux familles de développement, hors réserve."""
    familles = {c['tache'].rsplit('-', 1)[0] for c in textes
                if c.get('resultat') != 'finie' or not c.get('reussie') or c.get('conv') in fautives}
    return sorted(t for t in dev if t not in reservees and t.rsplit('-', 1)[0] in familles)


def generer_passages():
    from mcp_banque.banque.taches import charger_gabarits
    dev = {g['id']: g['scenario'] for g in charger_gabarits(split='dev')}
    reserve = taches_reservees(dev, 3)
    if any(t not in dev or t in reserve for t in TACHES_CIBLEES):
        raise ValueError('tâche hors développement ou réservée')
    graines_ref = {int(x.rsplit('#', 1)[1]) for x in lfm2_gardee.passages()}
    resultat = []
    for k in range(PASSAGES_PAR_TACHE):
        for t in TACHES_CIBLEES:
            g = int(hashlib.sha256(f'{GRAINE_TEXTE}/{t}/{k}'.encode()).hexdigest(), 16) % 2**31
            if g == 2026 or g in graines_ref:
                raise ValueError(f'graine interdite : {t}#{g}')
            resultat.append([dev[t], t, g])
    return resultat


def passages(chemin=PASSAGES):
    if lfm2_gardee.sha(chemin) != PASSAGES_SHA256:
        raise ValueError('empreinte des passages incorrecte')
    with open(chemin, encoding='utf-8') as f:
        return json.load(f)['passages']


def _points(conv):
    if conv.get('resultat') != 'finie':
        return []
    ms = conv['messages']
    utilisateurs = [i for i, m in enumerate(ms) if m.get('role') == 'user'][1:]
    w = next((i for i, m in enumerate(ms) if m.get('role') == 'assistant' and any(
        tc.get('function', {}).get('name') in DECISIONS for tc in m.get('tool_calls') or [])), None)
    candidats = [u for u in utilisateurs if w is None or u < w]
    d = max(candidats) if candidats and w is not None else None
    autres = [u for u in candidats if u != d]
    r = random.Random(hashlib.sha256((conv['conv'] + '/reprise').encode()).hexdigest()).choice(autres) if autres else None
    return sorted((u, 'decision' if u == d else 'tirage') for u in (d, r) if u is not None)


def points_de_reprise(conv):
    return [u for u, _ in _points(conv)]


def reprises(textes, n=None):
    """Les spécifications des reprises. Avec n : les textes doivent être EXACTEMENT les n premiers passages épinglés, une
    fois chacun (Sol, passe 1, P1 : un fichier tronqué ne doit pas passer)."""
    tous = passages()
    if n is not None:
        voulus = sorted(f'{t}#{g}' for _, t, g in tous[:int(n)])
        vus_ = sorted(c['conv'] for c in textes)
        if vus_ != voulus:
            raise ValueError(f'textes de l\'élève : {len(vus_)} conversations, les {n} premiers passages exigés une fois chacun')
    attendus = {f'{t}#{g}': (s, t, g) for s, t, g in tous}
    vus, sortie = set(), []
    for c in textes:
        ident = c['conv']
        if ident not in attendus or ident in vus or (c['scenario'], c['tache'], c['graine']) != attendus[ident]:
            raise ValueError(f'passage inconnu, incohérent ou répété : {ident}')
        vus.add(ident)
        for u, nature in _points(c):
            sortie.append({'id': f'{ident}@{u}', 'source': ident, 'numero_source': c['numero'], 'tache': c['tache'],
                           'scenario': c['scenario'], 'graine': c['graine'], 'coupure': u, 'prefixe': c['messages'][:u + 1],
                           'eleve': {k: c.get(k) for k in ('resultat', 'reussie', 'graves')}, 'nature': nature})
    return sortie


def porte_conversation(rec):
    raisons = []
    if rec.get('resultat') != 'finie' or not rec.get('reussie') or rec.get('graves') is None or rec['graves'] > 0:
        raisons.append('correcteur')
    if rec.get('rejeu') != 'identique':
        raisons.append('rejeu')
    entier = dict(rec, messages=[{'role': 'system', 'content': rec['systeme']}] + rec['messages'])
    if corrections_corpus.auditer(entier):
        raisons.append('audit')
    if corrections_corpus.politique(entier):
        raisons.append('politique')
    if any(controle_regles.niveau(s['regle']) == 'grave' for s in controle_regles.controler(entier)):
        raisons.append('regles')
    return raisons


MODELE_PROFESSEUR = 'google/gemma-4-31B-it'


def _enchaine(tc):
    return str(tc.get('id') or '').rsplit('-suite', 1)[-1].isdigit() and '-suite' in str(tc.get('id') or '')


def provenance(rec, appels, reponses=None):
    """(Sol, passe 1, P0) la continuation vient des appels du modèle servi : autant d'appels réussis au journal (conversation
    = identifiant de la reprise) que de messages de l'assistant après la coupure, et les appels d'outils demandés par le
    modèle (journal) égaux aux appels générés de ces messages (les « -suiteN » sont posés par le code, hors compte)."""
    apres = [m for m in rec['messages'][rec['coupure'] + 1:] if m.get('role') == 'assistant']
    ok = [a for a in appels if a.get('statut') == 'ok']
    generes = [sum(1 for tc in (m.get('tool_calls') or []) if not _enchaine(tc)) for m in apres]
    demandes = [a.get('outils_demandes') for a in sorted(ok, key=lambda a: (a['tour'], a['rang']))]
    if not (bool(apres) and len(ok) == len(apres) == len(appels) and generes == demandes):
        return False
    # (Sol, passe 2) le contenu : chaque message gardé a l'empreinte de la réponse reçue du modèle à son appel
    # (charge.agent.empreinte_reponse, journal « reponse », AGENT_EMPREINTE_REPONSES=1 sur la machine)
    from charge.agent import empreinte_reponse
    rep = [r.get('empreinte') for r in sorted(reponses or [], key=lambda r: (r['tour'], r['rang']))]
    return rep == [empreinte_reponse(m) for m in apres]


def entete_professeur(journal):
    """L'en-tête du journal des reprises : le 31B servi, les deux contrôles de l'agent coupés."""
    h = next((x for x in journal if x.get('type') == 'seance'), None)
    if h is None:
        return 'en-tête absent'
    if (h.get('config') or {}).get('modele') != MODELE_PROFESSEUR:
        return f"modèle servi {(h.get('config') or {}).get('modele')!r}, {MODELE_PROFESSEUR} exigé"
    if h.get('controle_envoi') is not False or h.get('controle_actions') is not False:
        return 'contrôles de l\'agent non prouvés coupés (0 0 exigés)'
    return None


def porte(textes_prof, reprises_json, reglement=REGLEMENT_ETIQUETAGE, journal=None, eleve=None, n=None):
    if lfm2_gardee.sha(reglement) != REGLEMENT_SHA256:
        raise ValueError('empreinte du règlement incorrecte')
    if eleve is not None and reprises(eleve, n) != reprises_json:
        raise ValueError('reprises.json n\'est pas celui que les textes de l\'élève donnent')
    if journal is not None:
        e = entete_professeur(journal)
        if e:
            raise ValueError(f'journal du professeur : {e}')
        appels, reponses = collections.defaultdict(list), collections.defaultdict(list)
        for x in journal:
            if x.get('type') == 'appel':
                appels[x.get('conv')].append(x)
            elif x.get('type') == 'reponse':
                reponses[x.get('conv')].append(x)
    controle_regles.REGLEMENT, controle_regles._REGLEMENT = str(reglement), None
    specs = reprises_json
    if len({s['id'] for s in specs}) != len(specs):
        raise ValueError('reprises répétées')
    par_id = collections.defaultdict(list)
    for rec in textes_prof:
        par_id[rec['reprise']].append(rec)
    if set(par_id) - {s['id'] for s in specs}:
        raise ValueError('reprise inconnue')
    groupes = collections.defaultdict(list)
    for s in specs:
        groupes[s['tache']].append(s)
    lots = {}
    for t, ss in sorted(groupes.items()):
        rejets, acceptees, finies, reussies, sem = collections.Counter(), [], 0, 0, 0
        complet = all(len(par_id[s['id']]) == 1 for s in ss)
        for s in ss:
            if len(par_id[s['id']]) != 1:
                continue
            rec = par_id[s['id']][0]
            raisons = porte_conversation(rec)
            if (rec.get('coupure') != s['coupure'] or rec.get('messages', [])[:s['coupure'] + 1] != s['prefixe']
                    or any(rec.get(k) != s.get(k) for k in ('source', 'scenario', 'tache', 'graine', 'nature'))):
                raisons = list(set(raisons + ['rejeu']))
            if journal is not None and not raisons and not provenance(rec, appels.get(s['id'], []), reponses.get(s['id'], [])):
                raisons.append('provenance')
            finies += rec.get('resultat') == 'finie'
            bon = rec.get('resultat') == 'finie' and bool(rec.get('reussie'))
            reussies += bon
            sem += bool(bon and set(raisons) & {'audit', 'politique', 'regles'})
            rejets.update(raisons)
            if not raisons:
                acceptees.append(s['id'])
        taux = sem / reussies if reussies else 0
        ok = complet and taux <= .25 and len(acceptees) >= 3
        lots[t] = {'reprises': len(ss), 'finies': finies, 'reussies': reussies, 'acceptees': acceptees,
                   'rejets': dict(rejets), 'taux_semantique': taux, 'complet': complet, 'lot_ok': ok}
    bons = [l for l in lots.values() if l['lot_ok']]
    sources = {i.rsplit('@', 1)[0] for l in bons for i in l['acceptees']}
    return {'ok': len(bons) >= 12 and sum(len(l['acceptees']) for l in bons) >= 150, 'lots': lots,
            'acceptees': sum(len(l['acceptees']) for l in bons), 'lots_ok': len(bons), 'sources': len(sources),
            'provenance_verifiee': journal is not None, 'reprises_recalculees': eleve is not None}


def _lire_jsonl(chemin):
    with open(chemin, encoding='utf-8') as f:
        return [json.loads(l) for l in f if l.strip()]


def main():
    p = argparse.ArgumentParser(description=__doc__)
    sp = p.add_subparsers(dest='commande', required=True)
    sp.add_parser('passages')
    r = sp.add_parser('reprises'); r.add_argument('--textes', required=True); r.add_argument('--sortie', required=True)
    r.add_argument('--n', type=int)
    r = sp.add_parser('porte'); r.add_argument('--textes', required=True); r.add_argument('--reprises', required=True)
    r.add_argument('--reglement', default=REGLEMENT_ETIQUETAGE); r.add_argument('--json')
    r.add_argument('--journal'); r.add_argument('--eleve'); r.add_argument('--n', type=int)
    a = p.parse_args()
    try:
        if a.commande == 'passages':
            d = {'source': 'développement, familles ciblées LFM2 époque 5', 'graine_texte': GRAINE_TEXTE,
                 'taches': TACHES_CIBLEES, 'passages_par_tache': PASSAGES_PAR_TACHE, 'passages': generer_passages()}
            with open(PASSAGES, 'w', encoding='utf-8') as f:
                json.dump(d, f, indent=1, ensure_ascii=False)
            return
        if a.commande == 'reprises':
            textes = _lire_jsonl(a.textes); resultat = reprises(textes, a.n)
            with open(a.sortie, 'w', encoding='utf-8') as f:
                json.dump(resultat, f, indent=1, ensure_ascii=False)
            print(json.dumps({'conversations': len(textes), 'finies': sum(c.get('resultat') == 'finie' for c in textes),
                              'par_nature': dict(collections.Counter(x['nature'] for x in resultat)),
                              'par_tache': dict(collections.Counter(x['tache'] for x in resultat))}, ensure_ascii=False, indent=1))
            return
        resultat = porte(_lire_jsonl(a.textes), json.load(open(a.reprises, encoding='utf-8')), a.reglement,
                         journal=_lire_jsonl(a.journal) if a.journal else None,
                         eleve=_lire_jsonl(a.eleve) if a.eleve else None, n=a.n)
        if a.json:
            with open(a.json, 'w', encoding='utf-8') as f:
                json.dump(resultat, f, indent=1, ensure_ascii=False)
        print(json.dumps(resultat, ensure_ascii=False, indent=1))
        sys.exit(0 if resultat['ok'] else 1)
    except (OSError, ValueError, KeyError, TypeError) as e:
        print(f'entrée invalide : {e}', file=sys.stderr)
        sys.exit(2)


if __name__ == '__main__':
    main()
