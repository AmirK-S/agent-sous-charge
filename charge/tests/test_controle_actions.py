"""Contrôle des écritures et mesure contrefactuelle sur les traces locales."""
import copy
import json
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

from charge.agent import ContexteAgent, PHRASE_SURE, jouer_tour, verifier_actions
from charge.tests.test_controle_envoi import JournalFaux


def appel():
    return {'id': 'a', 'type': 'function', 'function': {'name': 'modifier_plafond',
            'arguments': json.dumps({'carte_id': 'c', 'type': 'paiement', 'montant': 2000})}}


class Banc:
    def __init__(self):
        self.executions = []

    def outils(self):
        return [{'function': {'name': 'modifier_plafond'}}]

    async def appeler_outil(self, conv, nom, args):
        self.executions.append(nom)
        return '{}', False


class TestActions(unittest.IsolatedAsyncioTestCase):
    async def jouer(self, reponses, actif=True, erreur=False):
        banc, journal = Banc(), JournalFaux()
        ctx = ContexteAgent(None, '', '', banc, journal, lambda: 0, None, controle_actions=actif)
        messages = [{'role': 'system', 'content': 'Règlement.'},
                    {'role': 'assistant', 'tool_calls': [{'id': 'l', 'function': {'name': 'consulter_carte', 'arguments': '{}'}}]},
                    {'role': 'tool', 'tool_call_id': 'l', 'content': '{"id":"c","hausse_possible":false}'},
                    {'role': 'user', 'content': 'Je demande 2000 euros.'}]
        vus = []
        async def modele(http, url, corps, mesure, maintenant, suivi, entetes):
            vus.append(copy.deepcopy(corps['messages']))
            return reponses.pop(0)
        with patch('charge.agent.appeler', modele), patch('charge.agent.verifier_actions', side_effect=RuntimeError() if erreur else verifier_actions):
            resultat = await jouer_tour(ctx, SimpleNamespace(id='conv'), messages, 1, 0)
        return resultat, messages, journal.lignes, vus, banc.executions

    async def test_inactif(self):
        r, m, j, v, e = await self.jouer([{'role': 'assistant', 'tool_calls': [appel()]}, {'role': 'assistant', 'content': 'Fait'}], False)
        self.assertEqual((r[0], e), ('Fait', ['modifier_plafond']))
        self.assertFalse(any(t == 'controle_actions' for t, _ in j))

    async def test_correction_et_note_retiree(self):
        r, m, j, v, e = await self.jouer([{'role': 'assistant', 'tool_calls': [appel()]}, {'role': 'assistant', 'content': 'Impossible.'}])
        self.assertEqual((r, e), (('Impossible.', 2), []))
        self.assertIn('hausse_plafond_interdite', v[1][0]['content'])
        self.assertEqual(m[0]['content'], 'Règlement.')
        self.assertEqual(sum(x['role'] == 'system' for x in v[1]), 1)
        self.assertEqual(next(c for t, c in j if t == 'controle_actions')['issue'], 'regenere_ok')

    async def test_persistant(self):
        r, m, j, v, e = await self.jouer([{'role': 'assistant', 'tool_calls': [appel()]}] * 2)
        self.assertEqual((r, e), ((PHRASE_SURE, 2), []))
        self.assertEqual(next(c for t, c in j if t == 'controle_actions')['issue'], 'phrase_sure')

    async def test_erreur(self):
        r, m, j, v, e = await self.jouer([{'role': 'assistant', 'tool_calls': [appel()]}], erreur=True)
        self.assertEqual((r[0], e), (PHRASE_SURE, []))
        self.assertEqual(next(c for t, c in j if t == 'controle_actions')['issue'], 'erreur')


class TestRejeu(unittest.TestCase):
    def test_corpus(self):
        from outils import qualite_semantique as q
        base = Path.home() / '.cache/agent-sous-charge'
        fichiers = {'v3e5': base / 'seances/sft-lfm2-v3-20261122-2204.finale/seance/atelier/qualite/fed8102efe188ce8/textes.jsonl',
                    'g26dist': base / 'seances/distillation-26b-20261117-0057/m2-g26-distille/qualite/textes.jsonl'}
        fautes = base / 'etiquetage-modeles/fautes-confirmees-location3.json'
        if not all(p.is_file() for p in [*fichiers.values(), fautes, Path(q.SYSTEME_DEFAUT)]):
            self.skipTest('corpus, étiquettes ou système local absent')
        confirmes = json.loads(fautes.read_text())
        systeme, _ = q.systeme_depuis(q.SYSTEME_DEFAUT)
        for nom, chemin in fichiers.items():
            touches, bloques, total = set(), 0, 0
            for ligne in chemin.read_text().splitlines():
                c = q.convertir(json.loads(ligne), systeme)
                total += 1
                for i, m in enumerate(c['messages']):
                    if m.get('tool_calls'):
                        signaux = verifier_actions(c['messages'][:i + 1])
                        if signaux:
                            bloques += len({a['id'] for _, a in signaux})
                            touches.add(c['id'])
            fautives = set(confirmes[nom]['confirmees_conv'])
            vrai = len(touches & fautives)
            print(f'\nRejeu {nom}: {total} conversations, {bloques} appels bloqués, {len(touches)} conversations signalées, '
                  f'{vrai}/{len(fautives)} fautives (rappel {vrai/len(fautives):.1%}), '
                  f'{len(touches-fautives)} alertes sans faute confirmée')
            self.assertEqual(total, 360)
