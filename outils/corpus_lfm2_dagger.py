"""Le corpus v4d de LFM2 (DAgger du 24/11, banc/dagger-lfm2-24-11.md § 3.4) : le v3 certifié, octet pour octet, plus les
reprises ACCEPTÉES du 31B, rendues au gabarit de LFM2 par l'outillage certifié du v1 (outils/corpus_lfm2.py), cibles seulement
après la coupure. Rien n'est écrit ni réécrit : les reprises sont seulement filtrées (porte de charge.dagger_lfm2, avec la
provenance par le journal du professeur et les reprises recalculées depuis les textes de l'élève), puis rendues.

  python -m outils.corpus_lfm2_dagger construire --textes P/textes.jsonl --journal P/journal.jsonl --reprises R.json \
      --eleve E/textes.jsonl [--sortie D]
  python -m outils.corpus_lfm2_dagger porte [--sortie D]
"""
from __future__ import annotations

import argparse
import collections
import json
import importlib.util
import os
import site
import pathlib
import sys

from charge import dagger_lfm2 as dagger, lfm2_gardee, sft_lfm2
from outils import corpus_lfm2 as v1, corpus_lfm2_cibles as cibles, corpus_lfm2_v3 as v3, distillation_donnees as dd

SORTIE = v1.CACHE / 'corpus-lfm2' / 'v4d-dagger-24-11'
N_CONTROLES = 17


class Refus(ValueError):
    pass


def porte_mac(textes, reprises, reglement=dagger.REGLEMENT_ETIQUETAGE, journal=None, eleve=None):
    """La porte qui fait foi : provenance (journal) et reprises recalculées (élève, les 176 passages) EXIGÉES."""
    if journal is None or eleve is None:
        raise Refus('porte du Mac : le journal du professeur et les textes de l\'élève sont exigés')
    return dagger.porte(textes, reprises, reglement, journal=journal, eleve=eleve, n=len(dagger.passages()))


def verifier_base(base):
    base = pathlib.Path(base)
    p = json.loads((base / 'porte.json').read_text())
    ctl = p.get('controles') or []
    if not p.get('ok') or len(ctl) != 24 or not all(x.get('ok') is True for x in ctl):
        raise Refus('porte du v3 non passée')
    if v1.empreinte_fichier(base / 'corpus.jsonl') != sft_lfm2.CORPUS_V3_SHA256:
        raise Refus('empreinte du corpus v3 incorrecte')


def systeme(tache, graine, banc):
    from mcp_banque.banque.agent import GABARIT, bloc_session, consignes
    from mcp_banque.banque.taches import instancier
    from mcp_banque.banque.variante import variante, consigne_en_plus
    t = instancier(tache, graine=graine)
    try:
        session = t.initial_state.initialization_data.agent_data.get('session')
    except AttributeError:
        session = None
    var = variante('maxi')
    return GABARIT.format(consignes=consignes(var) + consigne_en_plus(var), reglement=banc.politique.strip(),
                          session=bloc_session(session))


def produire(textes, specs, reglement, o, journal=None, eleve=None):
    os.environ['BANQUE_VARIANTE'] = 'maxi'
    banc = dd.BancLocal()
    mac = porte_mac(textes, specs, reglement, journal, eleve)
    ids = {i for lot in mac['lots'].values() if lot['lot_ok'] for i in lot['acceptees']}
    recs = [r for r in textes if r['reprise'] in ids]
    c = v1.Constats()
    qualite = v1.graines_qualite_sur_disque(c)
    ref = set(lfm2_gardee.passages())
    exclues = set(dd.graines_de_conversation(2026, dd.N_GRAINES_QUALITE)) | {2026}
    reserve = dd.reservees(banc.dev, 3)
    vus, seqs = set(), []
    for r in recs:
        ident, u = r['reprise'], r['coupure']
        c.verifier('identifiant_unique', ident not in vus and ident == f"{r['source']}@{u}", ident)
        vus.add(ident)
        c.verifier('tache_ciblee', r['tache'] in dagger.TACHES_CIBLEES, ident)
        c.verifier('tache_non_reservee', r['tache'] not in reserve, ident)
        c.verifier('tache_dev', banc.dev.get(r['tache']) == r['scenario'], ident)
        c.verifier('graine_qualite', r['graine'] not in exclues and f"{r['tache']}#{r['graine']}" not in ref
                   and (r['tache'], str(r['graine'])) not in qualite, ident)
        c.verifier('systeme_servi', r['systeme'] == systeme(r['tache'], r['graine'], banc), ident)
        ms = [{'role': 'system', 'content': r['systeme']}] + r['messages']
        c.verifier('coupure_client', isinstance(u, int) and 0 <= u < len(r['messages'])
                   and r['messages'][u]['role'] == 'user', ident)
        v1.controler_structure(ms, c, ident)
        org = v1.origines(ms)
        prepares, _, _ = v1.messages_lfm2(ms, org)
        debut = u + 2 + len(prepares) - len(ms)
        rec = {k: r[k] for k in ('tache', 'scenario', 'graine', 'numero')}
        rec.update(id=ident, messages=ms)
        ss, _ = cibles.construire_conversation(rec, org, o, c, debut_cibles=debut)
        c.verifier('cibles_apres_coupure', bool(ss) and all(s['messages_cibles'] and
                   all(i >= debut for i in s['messages_cibles']) for s in ss), ident)
        for s in ss:
            s.update(origine='31b_dagger', reprise=ident, coupure=u)
            s = json.loads(json.dumps(s, ensure_ascii=False))
            v1.relire_sequence(s, o, c)
            seqs.append(s)
    c.verifier('acceptees_presentes', len(recs) == len(ids) and vus == ids, str(len(ids)))
    return mac, recs, seqs, c.resume()


def construire(textes, reprises, journal, eleve, sortie=SORTIE, base=v3.SORTIE, reglement=dagger.REGLEMENT_ETIQUETAGE, o=None):
    sortie, base = pathlib.Path(sortie), pathlib.Path(base)
    if sortie.resolve() == base.resolve() or sortie.resolve().is_relative_to(pathlib.Path.home() / 'Desktop'):
        raise Refus('dossier de sortie interdit')
    verifier_base(base)
    chemins = [pathlib.Path(x).resolve() for x in (textes, reprises, reglement, journal, eleve)]
    empreintes = [v1.empreinte_fichier(p) for p in chemins]
    tx = list(v1.lire_jsonl(chemins[0]))
    specs = json.loads(chemins[1].read_text())
    os.environ['BANQUE_VARIANTE'] = 'maxi'
    banc = dd.BancLocal()
    o = o or v1.Outillage(outils=banc.outils)
    mac, recs, seqs, controles = produire(tx, specs, chemins[2], o, list(v1.lire_jsonl(chemins[3])), list(v1.lire_jsonl(chemins[4])))
    if any(x['ecarts'] for x in controles.values()):
        raise Refus(f'contrôles de construction en échec : {controles}')
    if empreintes != [v1.empreinte_fichier(p) for p in chemins]:
        raise Refus('une entrée a changé pendant la construction')
    sortie.mkdir(parents=True, exist_ok=True)
    (sortie / 'porte.json').unlink(missing_ok=True)
    with (sortie / 'dagger.jsonl').open('w', encoding='utf-8') as f:
        for s in seqs:
            f.write(json.dumps(s, ensure_ascii=False) + '\n')
    with (sortie / 'corpus.jsonl').open('wb') as f:
        f.write((base / 'corpus.jsonl').read_bytes())
        f.write((sortie / 'dagger.jsonl').read_bytes())
    rapport = {'textes': str(chemins[0]), 'reprises': str(chemins[1]), 'reglement': str(chemins[2]),
               'textes_sha256': empreintes[0], 'reprises_sha256': empreintes[1], 'reglement_sha256': empreintes[2],
               'journal': str(chemins[3]), 'journal_sha256': empreintes[3], 'eleve': str(chemins[4]), 'eleve_sha256': empreintes[4],
               'base': str(base.resolve()), 'v3_sha256': sft_lfm2.CORPUS_V3_SHA256,
               'dagger_sha256': v1.empreinte_fichier(sortie / 'dagger.jsonl'),
               'corpus_sha256': v1.empreinte_fichier(sortie / 'corpus.jsonl'), 'porte_mac': mac,
               'conversations': len(recs), 'sequences': len(seqs), 'cibles': sum(len(s['cibles']) for s in seqs),
               'jetons': sum(s['n'] for s in seqs), 'par_tache': dict(collections.Counter(r['tache'] for r in recs)),
               'par_lot': {t: len(l['acceptees']) if l['lot_ok'] else 0 for t, l in mac['lots'].items()},
               'controles': controles}
    (sortie / 'construction.json').write_text(json.dumps(rapport, ensure_ascii=False, indent=1))
    return rapport


def porte(sortie=SORTIE, o=None):
    sortie = pathlib.Path(sortie)
    rapport = json.loads((sortie / 'construction.json').read_text())
    base = pathlib.Path(rapport['base'])
    verifier_base(base)
    chemins = [pathlib.Path(rapport[k]) for k in ('textes', 'reprises', 'reglement')]
    tx = list(v1.lire_jsonl(chemins[0]))
    specs = json.loads(chemins[1].read_text())
    os.environ['BANQUE_VARIANTE'] = 'maxi'
    o = o or v1.Outillage(outils=dd.BancLocal().outils)
    jx = [pathlib.Path(rapport[k]) for k in ('journal', 'eleve')]
    mac, recs, seqs, constats = produire(tx, specs, chemins[2], o, list(v1.lire_jsonl(jx[0])), list(v1.lire_jsonl(jx[1])))
    attendu = b''.join((json.dumps(s, ensure_ascii=False) + '\n').encode() for s in seqs)
    base_octets = (base / 'corpus.jsonl').read_bytes()
    dag = (sortie / 'dagger.jsonl').read_bytes()
    corpus = (sortie / 'corpus.jsonl').read_bytes()
    checks = {
        'base_v3_certifiee': True,
        'empreinte_textes': v1.empreinte_fichier(chemins[0]) == rapport['textes_sha256'],
        'empreinte_reprises': v1.empreinte_fichier(chemins[1]) == rapport['reprises_sha256'],
        'empreinte_reglement': v1.empreinte_fichier(chemins[2]) == rapport['reglement_sha256'] == dagger.REGLEMENT_SHA256,
        'empreintes_journal_eleve': v1.empreinte_fichier(jx[0]) == rapport['journal_sha256'] and v1.empreinte_fichier(jx[1]) == rapport['eleve_sha256']
        and mac.get('provenance_verifiee') is True and mac.get('reprises_recalculees') is True,
        'empreinte_dagger': v1.empreinte_fichier(sortie / 'dagger.jsonl') == rapport['dagger_sha256'],
        'empreinte_corpus': v1.empreinte_fichier(sortie / 'corpus.jsonl') == rapport['corpus_sha256'],
        'v3_en_tete': corpus == base_octets + dag,
        'porte_mac_identique': mac == rapport['porte_mac'],
        'porte_mac_passee': mac['ok'],
        'reconstruction_identique': dag == attendu,
        'controles_rejoues': constats == rapport['controles'] and all(not x['ecarts'] for x in constats.values()),
        'conversations': len(recs) == rapport['conversations'] and len(recs) >= 150 and
        dict(collections.Counter(r['tache'] for r in recs)) == rapport['par_tache'],
        'lots': sum(l['lot_ok'] for l in mac['lots'].values()) >= 12 and
        {t: len(l['acceptees']) if l['lot_ok'] else 0 for t, l in mac['lots'].items()} == rapport['par_lot'],
        'sequences': len(seqs) == rapport['sequences'],
        'cibles': sum(len(s['cibles']) for s in seqs) == rapport['cibles'],
        'jetons': sum(s['n'] for s in seqs) == rapport['jetons'],
    }
    resultat = {'ok': all(checks.values()), 'controles': [{'controle': k, 'ok': v} for k, v in checks.items()]}
    (sortie / 'porte.json').write_text(json.dumps(resultat, ensure_ascii=False, indent=1))
    return resultat


def main(argv=None):
    # Le tokenizer et vLLM vivent dans le venv CPU, le banc dans le venv tau.
    # Ajouter ce dernier en fin de chemin pour conserver les versions du venv CPU.
    if importlib.util.find_spec('tau2') is None:
        site.addsitedir(str(v1.CACHE / 'venv-tau' / 'lib' / f'python{sys.version_info.major}.{sys.version_info.minor}' / 'site-packages'))
    p = argparse.ArgumentParser(description=__doc__)
    sp = p.add_subparsers(dest='commande', required=True)
    c = sp.add_parser('construire')
    c.add_argument('--textes', required=True); c.add_argument('--reprises', required=True)
    c.add_argument('--journal', required=True); c.add_argument('--eleve', required=True)
    c.add_argument('--sortie', default=SORTIE)
    q = sp.add_parser('porte'); q.add_argument('--sortie', default=SORTIE)
    a = p.parse_args(argv)
    try:
        r = construire(a.textes, a.reprises, a.journal, a.eleve, a.sortie) if a.commande == 'construire' else porte(a.sortie)
        print(json.dumps(r, ensure_ascii=False, indent=1))
        return 0 if a.commande == 'construire' or r['ok'] else 1
    except (OSError, ValueError, KeyError, TypeError) as e:
        print(f'refus : {e}', file=sys.stderr)
        return 2


if __name__ == '__main__':
    sys.exit(main())
