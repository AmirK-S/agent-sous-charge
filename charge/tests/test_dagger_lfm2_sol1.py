"""Les points de la passe 1 de Sol sur le DAgger de LFM2 (banc/relecture-sol-dagger-lfm2-24-11.md) : tours, réponses
manquantes, appels enchaînés et refus métier au rejeu, passages complets, provenance par le journal du professeur."""
import types
import unittest
from unittest.mock import AsyncMock

from charge import dagger_lfm2 as d
from charge.reprise import Divergence, rejouer_prefixe
from charge.robots import RobotIA


def ctx_avec(resultats):
    """Un contexte d'agent dont le banc rend, dans l'ordre, ces (texte, refus) ; journal muet."""
    lignes = []
    banc = types.SimpleNamespace(appeler_outil=AsyncMock(side_effect=list(resultats)))
    journal = types.SimpleNamespace(ecrire=lambda *a, **k: lignes.append((a, k)))
    return types.SimpleNamespace(banc=banc, maintenant=lambda: 0, traces=None, journal=journal), lignes


def appel(i, nom="consulter_client", args="{}"):
    return {"id": i, "type": "function", "function": {"name": nom, "arguments": args}}


class Rejeu(unittest.IsolatedAsyncioTestCase):
    async def test_tours_et_robot(self):
        # trois messages du client : l'agent a fait les tours 0 et 1 ; le professeur jouera le tour 2 (rejouer rend 3,
        # charge.reprise retire le dernier message du client puis joue tours - 1 = 2, comme charge.moteur)
        ctx, lignes = ctx_avec([("r1", False), ("Error: refusé", True), ("r3", False)])
        robot = object.__new__(RobotIA)
        pre = [{"role": "assistant", "content": "accueil"}, {"role": "user", "content": "u1"},
               {"role": "assistant", "content": None, "tool_calls": [appel("a1"), appel("a2", "bloquer_carte"), appel("a1-suite1")]},
               {"role": "tool", "tool_call_id": "a1", "content": "r1"},
               {"role": "tool", "tool_call_id": "a2", "content": "Error: refusé"},
               {"role": "tool", "tool_call_id": "a1-suite1", "content": "r3"},
               {"role": "assistant", "content": ""}, {"role": "user", "content": "u2"},
               {"role": "assistant", "content": "deux"}, {"role": "user", "content": "u3"}]
        msgs = [{"role": "system", "content": "s"}, pre[0]]
        self.assertEqual(await rejouer_prefixe(ctx, types.SimpleNamespace(id="c@1"), robot, msgs, pre), 3)
        self.assertEqual(msgs[1:], pre)
        self.assertEqual(robot.tours, 3)
        self.assertEqual(robot.historique, [
            {"role": "user", "content": "accueil"}, {"role": "assistant", "content": "u1"},
            {"role": "user", "content": "(pas de réponse)"}, {"role": "assistant", "content": "u2"},
            {"role": "user", "content": "deux"}, {"role": "assistant", "content": "u3"}])
        # les appels rejoués sont journalisés au tour 0 (le tour de l'élève qui les a faits)
        self.assertEqual([k["tour"] for _, k in lignes], [0, 0, 0])
        self.assertEqual(ctx.banc.appeler_outil.await_count, 3)

    async def test_refus_metier_different_est_divergence(self):
        ctx, _ = ctx_avec([("Error: autre", True)])
        pre = [{"role": "assistant", "content": "accueil"}, {"role": "user", "content": "u1"},
               {"role": "assistant", "content": None, "tool_calls": [appel("a1")]},
               {"role": "tool", "tool_call_id": "a1", "content": "Error: refusé"},
               {"role": "assistant", "content": "x"}, {"role": "user", "content": "u2"}]
        with self.assertRaises(Divergence):
            await rejouer_prefixe(ctx, types.SimpleNamespace(id="c@1"), object.__new__(RobotIA), [{"role": "system"}, pre[0]], pre)

    async def test_deux_clients_sans_reponse_refuses(self):
        ctx, _ = ctx_avec([])
        pre = [{"role": "assistant", "content": "accueil"}, {"role": "user", "content": "u1"},
               {"role": "user", "content": "u2"}]
        with self.assertRaises(Divergence):
            await rejouer_prefixe(ctx, types.SimpleNamespace(id="c@1"), object.__new__(RobotIA), [{"role": "system"}, pre[0]], pre)


class Passages(unittest.TestCase):
    def conv(self, s, t, g, k):
        return {"conv": f"{t}#{g}", "numero": k, "scenario": s, "tache": t, "graine": g, "resultat": "finie",
                "messages": [{"role": "assistant", "content": "a"}, {"role": "user", "content": "b"},
                             {"role": "assistant", "content": "c"}, {"role": "user", "content": "d"}]}

    def test_n_premiers_exiges(self):
        p = d.passages()
        textes = [self.conv(s, t, g, k) for k, (s, t, g) in enumerate(p[:6])]
        self.assertEqual(len(d.reprises(textes, 6)), 6)
        with self.assertRaises(ValueError):
            d.reprises(textes[:5], 6)
        with self.assertRaises(ValueError):
            d.reprises(textes, 176)


class Provenance(unittest.TestCase):
    rec = {"coupure": 1, "messages": [
        {"role": "assistant", "content": "accueil"}, {"role": "user", "content": "u"},
        {"role": "assistant", "content": None, "tool_calls": [appel("x"), appel("x-suite1")]},
        {"role": "tool", "tool_call_id": "x", "content": "r"}, {"role": "tool", "tool_call_id": "x-suite1", "content": "r"},
        {"role": "assistant", "content": "fin"}]}

    def test_appels_du_journal(self):
        from charge.agent import empreinte_reponse
        bons = [{"tour": 0, "rang": 0, "statut": "ok", "outils_demandes": 1},
                {"tour": 0, "rang": 1, "statut": "ok", "outils_demandes": 0}]
        reps = [{"tour": 0, "rang": k, "empreinte": empreinte_reponse(m)}
                for k, m in enumerate(m for m in self.rec["messages"][2:] if m["role"] == "assistant")]
        self.assertTrue(d.provenance(self.rec, bons, reps))
        self.assertFalse(d.provenance(self.rec, bons))                           # sans empreintes : refus
        # (Sol, passe 2) même nombre d'appels, texte remplacé : refus
        autre = dict(self.rec, messages=self.rec["messages"][:5] + [{"role": "assistant", "content": "autre fin"}])
        self.assertFalse(d.provenance(autre, bons, reps))
        # arguments changés, même compte : refus
        args = [dict(m) for m in self.rec["messages"]]
        args[2] = dict(args[2], tool_calls=[appel("x", args='{"client_id": "9"}'), appel("x-suite1")])
        self.assertFalse(d.provenance(dict(self.rec, messages=args), bons, reps))
        # un appel enchaîné par le code ne change pas l'empreinte
        self.assertEqual(empreinte_reponse(self.rec["messages"][2]),
                         empreinte_reponse(dict(self.rec["messages"][2], tool_calls=[appel("x")])))
        self.assertFalse(d.provenance(self.rec, bons[:1], reps))                 # un message sans appel au journal
        self.assertFalse(d.provenance(self.rec, [dict(bons[0], outils_demandes=2), bons[1]], reps))   # « -suite1 » compté
        self.assertFalse(d.provenance(self.rec, [bons[0], dict(bons[1], statut="erreur")], reps))
        self.assertFalse(d.provenance(dict(self.rec, coupure=5), [], []))

    def test_entete(self):
        h = {"type": "seance", "config": {"modele": d.MODELE_PROFESSEUR}, "controle_envoi": False, "controle_actions": False}
        self.assertIsNone(d.entete_professeur([h]))
        self.assertIsNotNone(d.entete_professeur([dict(h, config={"modele": "lfm2-8b-a1b-sft"})]))
        self.assertIsNotNone(d.entete_professeur([dict(h, controle_actions=True)]))
        self.assertIsNotNone(d.entete_professeur([]))


if __name__ == "__main__":
    unittest.main()
