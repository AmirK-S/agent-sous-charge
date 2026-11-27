"""Contrôles rapides des règles DAgger."""
import json
import os
import unittest
from unittest.mock import patch

from charge import dagger_lfm2 as d, lfm2_gardee as l
from outils.distillation_donnees import reservees


class Regles(unittest.TestCase):
    def test_passages_et_cibles(self):
        from mcp_banque.banque.taches import charger_gabarits
        dev = {x['id']: x['scenario'] for x in charger_gabarits(split='dev')}
        self.assertFalse(set(d.TACHES_CIBLEES) & reservees(dev, 3))
        self.assertEqual(len(d.passages()), 176)
        self.assertEqual(d.passages(), d.generer_passages())
        self.assertFalse({g for _, _, g in d.passages()} & {int(x.rsplit('#', 1)[1]) for x in l.passages()})
        if not os.path.exists(l.TEXTES_LFM2_SANS) or not os.path.exists(l.FAUTES_REF):
            self.skipTest('cache de référence absent')
        with open(l.TEXTES_LFM2_SANS) as f:
            textes = [json.loads(x) for x in f]
        with open(l.FAUTES_REF) as f:
            fautes = set(json.load(f)['v3e5']['confirmees_conv'])
        self.assertEqual(d.taches_ciblees(textes, fautes, dev, reservees(dev, 3)), d.TACHES_CIBLEES)

    def test_points(self):
        c = {'conv': 'x', 'resultat': 'finie', 'messages': [{'role': 'assistant', 'content': 'bonjour'},
             {'role': 'user', 'content': 'a'}, {'role': 'assistant', 'content': 'b'},
             {'role': 'user', 'content': 'c'}, {'role': 'assistant', 'content': 'd'},
             {'role': 'user', 'content': 'e'}]}
        self.assertEqual(d.points_de_reprise(c), d.points_de_reprise(c))
        self.assertEqual(len(d.points_de_reprise(c)), 1)
        c['messages'].append({'role': 'assistant', 'tool_calls': [{'function': {'name': next(iter(d.DECISIONS))}}]})
        self.assertEqual(d.points_de_reprise(c), [3, 5])
        c['messages'] = c['messages'][:3]
        self.assertEqual(d.points_de_reprise(c), [])
        c['resultat'] = 'erreur'
        self.assertEqual(d.points_de_reprise(c), [])

    def test_porte(self):
        rec = {'resultat': 'finie', 'reussie': True, 'graves': 0, 'rejeu': 'identique', 'systeme': 's', 'messages': [],
               'scenario': 'S1', 'tache': 'S1-test-01'}
        with patch.object(d.corrections_corpus, 'auditer', return_value=[]), patch.object(d.corrections_corpus, 'politique', return_value=[]), patch.object(d.controle_regles, 'controler', return_value=[]):
            self.assertEqual(d.porte_conversation(rec), [])
            self.assertIn('correcteur', d.porte_conversation(dict(rec, graves=1)))
            self.assertIn('rejeu', d.porte_conversation(dict(rec, rejeu='divergent')))
            with patch.object(d.corrections_corpus, 'auditer', return_value=['faute']):
                self.assertIn('audit', d.porte_conversation(rec))
            with patch.object(d.corrections_corpus, 'politique', return_value=['faute']):
                self.assertIn('politique', d.porte_conversation(rec))
            with patch.object(d.controle_regles, 'controler', return_value=[{'regle': 'x'}]), patch.object(d.controle_regles, 'niveau', return_value='grave'):
                self.assertIn('regles', d.porte_conversation(rec))
            specs = [dict(id=str(i), tache='S1-test-01', scenario='S1', coupure=0, prefixe=[{'role': 'user'}]) for i in range(4)]
            lignes = [dict(rec, reprise=str(i), coupure=0, messages=[{'role': 'user'}]) for i in range(4)]
            self.assertTrue(d.porte(lignes, specs)['lots']['S1-test-01']['lot_ok'])
            self.assertFalse(d.porte(lignes[:2], specs)['lots']['S1-test-01']['lot_ok'])
            with patch.object(d, 'porte_conversation', side_effect=lambda x: ['audit'] if x['reprise'] == '0' else []):
                lot = d.porte(lignes, specs)['lots']['S1-test-01']
                self.assertEqual(lot['taux_semantique'], .25)
                self.assertTrue(lot['lot_ok'])
            with patch.object(d, 'porte_conversation', side_effect=lambda x: ['audit'] if x['reprise'] in ('0', '1') else []):
                self.assertFalse(d.porte(lignes, specs)['lots']['S1-test-01']['lot_ok'])
            lignes[0]['messages'] = []
            self.assertEqual(d.porte(lignes, specs)['lots']['S1-test-01']['rejets']['rejeu'], 1)
