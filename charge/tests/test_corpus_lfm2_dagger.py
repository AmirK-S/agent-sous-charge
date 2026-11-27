"""Contrôles du découpage des cibles DAgger."""
import unittest

from outils import corpus_lfm2 as corpus
from outils import corpus_lfm2_cibles as cibles


class TestDebutCibles(unittest.TestCase):
    def test_contexte_non_supervise(self):
        messages = [{"role": "system", "content": "s"},
                    {"role": "assistant", "content": "accueil"},
                    {"role": "user", "content": "premier"},
                    {"role": "assistant", "content": "élève"},
                    {"role": "user", "content": "second"},
                    {"role": "assistant", "content": "professeur"}]
        origines = [[] for _ in messages]
        self.assertEqual(corpus.sequences(messages, origines), cibles.sequences(messages, origines, None))
        s = cibles.sequences(messages, origines, debut_cibles=5)
        self.assertEqual(s[0]["cibles"], [5])
        self.assertEqual(s[0]["messages"], messages)


class TestReprisesReelles(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        import json
        from charge import dagger_lfm2
        from outils import corpus_lfm2_dagger as d
        from outils import distillation_donnees as dd
        if not corpus.EXPORT.joinpath('donnees.jsonl').exists() or not corpus.TEXTES.exists():
            raise unittest.SkipTest('export ou textes du 31B absents')
        try:
            from mcp_banque.banque.taches import charger_gabarits
            dev = {x['id']: x['scenario'] for x in charger_gabarits(split='dev')}
        except ImportError as e:
            raise unittest.SkipTest(f'banc absent : {e}')
        reserve = dd.reservees(dev, 3)
        exports = {r['id']: r for r in corpus.lire_jsonl(corpus.EXPORT / 'donnees.jsonl')
                   if r['tache'] in dagger_lfm2.TACHES_CIBLEES and r['tache'] not in reserve}
        cls.reprises = []
        for r in corpus.lire_jsonl(corpus.TEXTES):
            if r['conv'] not in exports:
                continue
            us = [i for i, m in enumerate(r['messages']) if m['role'] == 'user']
            if len(us) < 2:
                continue
            u = us[1]
            r.update(reprise=f"{r['conv']}@{u}", source=r['conv'], coupure=u, rejeu='identique',
                     systeme=exports[r['conv']]['messages'][0]['content'], nature='tirage')
            cls.reprises.append(r)
            if len(cls.reprises) == 10:
                break
        if len(cls.reprises) != 10:
            raise AssertionError('dix conversations réelles attendues')
        cls.d = d

    def test_dix_reprises_et_contexte(self):
        for r in self.reprises:
            ms = [{'role': 'system', 'content': r['systeme']}] + r['messages']
            org = corpus.origines(ms)
            prep, org, _ = corpus.messages_lfm2(ms, org)
            debut = r['coupure'] + 2 + len(prep) - len(ms)
            seq = cibles.sequences(prep, org, debut)
            self.assertTrue(seq)
            self.assertTrue(all(i >= debut for s in seq for i in s['cibles']))
            self.assertEqual(seq[0]['messages'][:debut], prep[:debut])
            self.assertEqual(corpus.sequences(prep, org), cibles.sequences(prep, org, None))

    def test_nombre_controles(self):
        from charge import sft_lfm2
        self.assertEqual(self.d.N_CONTROLES, 17)
        self.assertEqual(sft_lfm2.CORPUS['v4d']['controles'], self.d.N_CONTROLES)

    def test_rendu_reel(self):
        import json
        try:
            o = corpus.Outillage(outils=json.loads((corpus.EXPORT / 'outils.json').read_text()))
        except (ImportError, OSError, SystemExit) as e:
            raise unittest.SkipTest(f'tokenizer ou source vLLM absents : {e}')
        for r in self.reprises:
            ms = [{'role': 'system', 'content': r['systeme']}] + r['messages']
            org = corpus.origines(ms)
            prep, _, _ = corpus.messages_lfm2(ms, org)
            debut = r['coupure'] + 2 + len(prep) - len(ms)
            rec = dict(id=r['reprise'], tache=r['tache'], scenario=r['scenario'], graine=r['graine'], messages=ms)
            c = corpus.Constats()
            ss, _ = cibles.construire_conversation(rec, org, o, c, debut_cibles=debut)
            contexte = o.encoder(o.servi(prep[:debut], False))[0]
            self.assertEqual(ss[0]['input_ids'][:len(contexte)], contexte)
            self.assertTrue(all(x == -100 for x in corpus.etiquettes(ss[0])[:len(contexte)]))
            for s in ss:
                corpus.relire_sequence(json.loads(json.dumps(s)), o, c)
                self.assertTrue(all(i >= debut for i in s['messages_cibles']))
            self.assertFalse(c.ecarts, c.resume())
            a, _ = corpus.construire_conversation(rec, org, o, corpus.Constats())
            b, _ = cibles.construire_conversation(rec, org, o, corpus.Constats(), debut_cibles=None)
            self.assertEqual(a, b)

    def test_refus_tache_reservee_et_systeme_different(self):
        from unittest.mock import patch
        from outils import distillation_donnees as dd
        r = dict(self.reprises[0])
        ident = r['reprise']
        lot = {'ok': False, 'lots': {r['tache']: {'lot_ok': True, 'acceptees': [ident]}}}
        class Banc:
            dev = {r['tache']: r['scenario']}
            politique = ''
        def construire(rec, org, o, c, debut_cibles):
            return [{'messages_cibles': [debut_cibles]}], {}
        patches = [patch.object(self.d, 'porte_mac', return_value=lot),
                   patch.object(dd, 'BancLocal', return_value=Banc()),
                   patch.object(dd, 'reservees', return_value={r['tache']}),
                   patch.object(dd, 'graines_de_conversation', return_value=[]),
                   patch.object(self.d.lfm2_gardee, 'passages', return_value=[]),
                   patch.object(corpus, 'graines_qualite_sur_disque', return_value=set()),
                   patch.object(self.d, 'systeme', return_value='système différent'),
                   patch.object(cibles, 'construire_conversation', side_effect=construire),
                   patch.object(corpus, 'relire_sequence')]
        from contextlib import ExitStack
        with ExitStack() as pile:
            for p in patches:
                pile.enter_context(p)
            _, _, _, controles = self.d.produire([r], [], 'ignoré', object())
        self.assertGreater(controles['tache_non_reservee']['ecarts'], 0)
        self.assertGreater(controles['systeme_servi']['ecarts'], 0)

    def test_porte_compte_les_controles(self):
        import json
        import tempfile
        from pathlib import Path
        from unittest.mock import patch
        from outils import distillation_donnees as dd
        with tempfile.TemporaryDirectory() as t:
            p = Path(t)
            base = p / 'base'; base.mkdir()
            (base / 'corpus.jsonl').write_bytes(b'v3\n')
            for nom, contenu in [('textes', ''), ('reprises', '[]'), ('reglement', 'r'), ('journal', ''), ('eleve', '')]:
                (p / nom).write_text(contenu)
            (p / 'dagger.jsonl').write_bytes(b'')
            (p / 'corpus.jsonl').write_bytes(b'v3\n')
            mac = {'ok': True, 'lots': {str(i): {'lot_ok': True, 'acceptees': []} for i in range(12)},
                   'provenance_verifiee': True, 'reprises_recalculees': True}
            recs = [{'tache': 'a'}] * 150
            h = corpus.empreinte_fichier
            r = {'base': str(base), 'textes': str(p / 'textes'), 'reprises': str(p / 'reprises'),
                 'reglement': str(p / 'reglement'), 'textes_sha256': h(p / 'textes'),
                 'journal': str(p / 'journal'), 'journal_sha256': h(p / 'journal'), 'eleve': str(p / 'eleve'), 'eleve_sha256': h(p / 'eleve'),
                 'reprises_sha256': h(p / 'reprises'), 'reglement_sha256': h(p / 'reglement'),
                 'dagger_sha256': h(p / 'dagger.jsonl'), 'corpus_sha256': h(p / 'corpus.jsonl'),
                 'porte_mac': mac, 'par_tache': {'a': 150}, 'par_lot': {str(i): 0 for i in range(12)}, 'conversations': 150, 'sequences': 0, 'cibles': 0, 'jetons': 0, 'controles': {}}
            (p / 'construction.json').write_text(json.dumps(r))
            with patch.object(self.d, 'verifier_base'), patch.object(self.d, 'produire', return_value=(mac, recs, [], {})), \
                 patch.object(dd, 'BancLocal', return_value=object()), \
                 patch.object(self.d.dagger, 'REGLEMENT_SHA256', h(p / 'reglement')):
                resultat = self.d.porte(p, o=object())
            self.assertTrue(resultat['ok'])
            self.assertEqual(len(resultat['controles']), self.d.N_CONTROLES)
            # une porte du professeur sans provenance ni reprises recalculées ne passe jamais
            mac2 = dict(mac, provenance_verifiee=False)
            r['porte_mac'] = mac2
            (p / 'construction.json').write_text(json.dumps(r))
            with patch.object(self.d, 'verifier_base'), patch.object(self.d, 'produire', return_value=(mac2, recs, [], {})), \
                 patch.object(dd, 'BancLocal', return_value=object()), \
                 patch.object(self.d.dagger, 'REGLEMENT_SHA256', h(p / 'reglement')):
                self.assertFalse(self.d.porte(p, o=object())['ok'])

    def test_porte_mac_exige_journal_et_eleve(self):
        with self.assertRaises(self.d.Refus):
            self.d.porte_mac([], [], journal=None, eleve=[])
        with self.assertRaises(self.d.Refus):
            self.d.porte_mac([], [], journal=[], eleve=None)
