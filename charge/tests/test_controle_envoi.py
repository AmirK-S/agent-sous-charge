"""Vérification hors ligne du contrôle avant envoi."""
import copy
import json
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

from charge.agent import ContexteAgent, PHRASE_SURE, jouer_tour
from outils.audit_semantique_lfm2 import GRAVES, auditer


class JournalFaux:
    def __init__(self):
        self.lignes = []

    def ecrire(self, type_, **champs):
        self.lignes.append((type_, champs))


class BancFaux:
    def outils(self):
        return []


class TestControle(unittest.IsolatedAsyncioTestCase):
    async def jouer(self, reponses, actif=True, erreur=False):
        journal = JournalFaux()
        ctx = ContexteAgent(None, '', '', BancFaux(), journal, lambda: 0, None, controle_envoi=actif)
        conv = SimpleNamespace(id='conv')
        messages = [{'role': 'system', 'content': 'Règlement.'}, {'role': 'user', 'content': 'Le montant est 120,45 €.'}]
        vus = []

        async def modele(http, url, corps, mesure, maintenant, suivi, entetes):
            vus.append(copy.deepcopy(corps['messages']))
            return {'role': 'assistant', 'content': reponses.pop(0)}

        with patch('charge.agent.appeler', modele), patch('outils.audit_semantique_lfm2.auditer',
                side_effect=RuntimeError('audit') if erreur else auditer):
            resultat = await jouer_tour(ctx, conv, messages, 1, 0)
        return resultat, messages, journal.lignes, vus

    async def test_inactif(self):
        resultat, messages, journal, vus = await self.jouer(['120,54 €'], False)
        self.assertEqual(resultat, ('120,54 €', 1))
        self.assertFalse(any(t == 'controle_envoi' for t, _ in journal))

    async def test_regeneration(self):
        resultat, messages, journal, vus = await self.jouer(['120,54 €', '120,45 €'])
        self.assertEqual(resultat, ('120,45 €', 2))
        self.assertTrue(vus[1][0]['role'] == 'system' and 'faute_de_copie' in vus[1][0]['content'])
        self.assertEqual(sum(m['role'] == 'system' for m in vus[1]), 1)       # jamais un second message système
        self.assertEqual(messages[0], {'role': 'system', 'content': 'Règlement.'})   # note retirée
        evenement = next(c for t, c in journal if t == 'controle_envoi')
        self.assertEqual((evenement['issue'], evenement['texte_initial'], evenement['texte_envoye']),
                         ('regenere_ok', '120,54 €', '120,45 €'))

    async def test_persistant(self):
        resultat, messages, journal, _ = await self.jouer(['120,54 €', '120,54 €'])
        self.assertEqual(resultat, (PHRASE_SURE, 2))
        self.assertEqual(messages[-1]['content'], PHRASE_SURE)
        self.assertEqual(journal[-1][1]['issue'], 'phrase_sure')

    async def test_erreur(self):
        resultat, messages, journal, _ = await self.jouer(['120,54 €'], erreur=True)
        self.assertEqual(resultat, ('120,54 €', 1))
        self.assertEqual(journal[-1][1]['issue'], 'erreur')


class TestCorpus(unittest.TestCase):
    def test_rejeu(self):
        chemin = Path.home() / '.cache/agent-sous-charge/seances/reparation-26b-v2-20261123-0506.finale/seance/atelier/reparation/repare/calme/textes.jsonl'
        if not chemin.is_file():
            self.skipTest('corpus local absent')
        try:
            with chemin.open(encoding='utf-8') as f:
                conversations = [json.loads(ligne) for ligne in f if ligne.strip()]
        except OSError:
            self.skipTest('corpus local illisible')
        from outils import qualite_semantique as q
        try:
            systeme, _ = q.systeme_depuis(q.SYSTEME_DEFAUT)
        except OSError:
            self.skipTest('message système local absent')
        connus = {'W3-montant-03#419362224', 'S3-anciennete-02#739977569'}
        touches, messages_touches, finaux = set(), 0, 0
        for conv in conversations:
            # (23/11) le message système (règlement et session) comme dans le vrai banc : sans lui, le détecteur ne
            # retrouve pas la source des chiffres et se déclenche dans un tiers des conversations
            c = q.convertir(conv, systeme)
            fin = {i for i, m in enumerate(c['messages']) if m['role'] == 'assistant' and not m.get('tool_calls')}
            finaux += len(fin)
            indices = {s['message'] for s in auditer(c) if s['type'] in GRAVES and s['message'] in fin}
            messages_touches += len(indices)
            if indices:
                touches.add(conv['conv'])
        print(f'\nContrôle hors ligne : {messages_touches} messages finaux sur {finaux}, {len(touches)} conversations touchées')
        self.assertEqual(len(conversations), 360)
        self.assertEqual(touches, connus)            # exactement les deux fautes connues
        self.assertLess(messages_touches / finaux, 0.01)   # moins de 1 % des messages régénérés
