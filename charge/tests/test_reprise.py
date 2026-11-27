"""Rejeu d'outils et reconstruction du robot sans réseau."""
import types
import unittest
from unittest.mock import AsyncMock

from charge.reprise import rejouer_prefixe, Divergence
from charge.robots import RobotScripte, RobotIA


class Rejeu(unittest.IsolatedAsyncioTestCase):
    async def test_rejeu_et_divergence(self):
        banc = types.SimpleNamespace(appeler_outil=AsyncMock(return_value=('résultat', False)))
        ctx = types.SimpleNamespace(banc=banc, maintenant=lambda: 0, traces=None, journal=types.SimpleNamespace(ecrire=lambda *a, **k: None))
        conv = types.SimpleNamespace(id='c')
        robot = object.__new__(RobotScripte)
        prefixe = [{'role': 'assistant', 'content': 'bonjour'}, {'role': 'user', 'content': 'a'},
                   {'role': 'assistant', 'tool_calls': [{'id': '1', 'function': {'name': 'lecture', 'arguments': '{}'}}]},
                   {'role': 'tool', 'tool_call_id': '1', 'content': 'résultat'},
                   {'role': 'assistant', 'content': 'réponse'}, {'role': 'user', 'content': 'suite'}]
        messages = [{'role': 'system', 'content': 's'}, prefixe[0]]
        self.assertEqual(await rejouer_prefixe(ctx, conv, robot, messages, prefixe), 2)
        self.assertEqual(robot.i, 2)
        self.assertEqual(messages[1:], prefixe)
        prefixe[3]['content'] = 'modifié'
        with self.assertRaises(Divergence):
            await rejouer_prefixe(ctx, conv, robot, [{'role': 'system'}, prefixe[0]], prefixe)

    async def test_historique_ia(self):
        ctx = types.SimpleNamespace()
        robot = object.__new__(RobotIA)
        prefixe = [{'role': 'assistant', 'content': 'bonjour'}, {'role': 'user', 'content': 'a'},
                   {'role': 'assistant', 'content': 'réponse'}, {'role': 'user', 'content': 'b'}]
        await rejouer_prefixe(ctx, None, robot, [{'role': 'system'}, prefixe[0]], prefixe)
        self.assertEqual(robot.tours, 2)
        self.assertEqual(robot.historique, [{'role': 'user', 'content': 'bonjour'}, {'role': 'assistant', 'content': 'a'},
                                             {'role': 'user', 'content': 'réponse'}, {'role': 'assistant', 'content': 'b'}])

    async def test_seance_faux_banc(self):
        import json
        import os
        import tempfile
        from unittest.mock import patch
        from charge import calendrier, moteur
        from charge.reprise import SeanceReprise

        with tempfile.TemporaryDirectory() as dossier:
            cfg = moteur.Config(sortie=dossier, textes=os.path.join(dossier, 'textes.jsonl'), traces='non',
                                banc_options={'delai_outil_s': 0}, reflexion='aucun')
            prefixe = [{'role': 'assistant', 'content': 'bonjour'}, {'role': 'user', 'content': 'premier'},
                       {'role': 'assistant', 'content': 'réponse'}, {'role': 'user', 'content': 'suite'}]
            spec = {'id': 'id@3', 'source': 'id', 'scenario': 'S1', 'tache': 'S1-dev-00', 'graine': 17,
                    'coupure': 3, 'prefixe': prefixe, 'nature': 'tirage'}
            s = SeanceReprise(cfg, [spec], 1)
            s.taches = {t.id: t for t in s.banc.taches('dev')}
            initial = s.banc.messages_initiaux
            s.banc.messages_initiaux = lambda c: [initial(c)[0], prefixe[0]]
            s.fabrique_robot = lambda c: RobotScripte(c)
            s.ctx = types.SimpleNamespace()
            async def jouer(ctx, conv, messages, tour, prevu):
                messages.append({'role': 'assistant', 'content': 'terminé'})
                return 'terminé', 1
            arrivee = calendrier.Arrivee(0, 0, 0, 'S1', 'S1-dev-00', 17)
            with patch('charge.reprise.jouer_tour', jouer):
                await s._reprendre(arrivee, spec)
            s.j.fermer()
            with open(cfg.textes) as f:
                rec = json.loads(f.readline())
            self.assertEqual(rec['resultat'], 'finie')
            self.assertEqual(rec['rejeu'], 'identique')
            self.assertIsNotNone(rec['verdict'])
            self.assertEqual(rec['messages'][:4], prefixe)
