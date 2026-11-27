"""« L'agent qui travaille moins » d'E1 (BANQUE_VARIANTE) dans le moteur de charge : lectures en parallèle, écritures
une par une, chaînage après verifier_identite écrit dans la conversation (charge.agent.executer_outils).

  ~/.cache/agent-sous-charge/venv-tau/bin/python -m unittest charge.tests.test_variante
"""
import asyncio
import json
import time
import unittest
from types import SimpleNamespace

from charge.agent import executer_outils

FICHE = {"client_id": "C1", "comptes": [{"compte_id": "K1"}], "cartes": [{"carte_id": "X1"}], "credits": []}


class FauxBanc:
    def __init__(self, variante):
        self.variante = frozenset(variante)
        self.appels = []

    async def appeler_outil(self, conv, nom, args):
        t = time.monotonic()
        await asyncio.sleep(0.2)
        self.appels.append((nom, args, t, time.monotonic()))
        if nom == "verifier_identite":
            return json.dumps({"identite_verifiee": True}), False
        if nom == "consulter_client":
            return json.dumps(FICHE), False
        return json.dumps({"ok": nom}), False


class FauxJournal:
    def __init__(self):
        self.lignes = []

    def ecrire(self, type_, **c):
        self.lignes.append((type_, c))


def demande(i, nom, **args):
    return {"id": f"a{i}", "type": "function", "function": {"name": nom, "arguments": json.dumps(args)}}


def jouer(variante, demandes):
    banc = FauxBanc(variante)
    ctx = SimpleNamespace(banc=banc, journal=FauxJournal(), maintenant=time.monotonic, traces=None)
    reponse = {"role": "assistant", "content": None, "tool_calls": list(demandes)}
    messages = [reponse]
    noms = {"verifier_identite", "consulter_client", "consulter_carte", "lister_operations", "bloquer_carte"}
    t = time.monotonic()
    asyncio.run(executer_outils(ctx, SimpleNamespace(id="c"), 0, None, reponse, reponse["tool_calls"], noms, messages))
    return banc, reponse, messages, time.monotonic() - t


class TestVariante(unittest.TestCase):
    def test_sans_variante_une_par_une(self):
        _, _, messages, duree = jouer((), [demande(1, "consulter_client", client_id="C1"), demande(2, "consulter_carte", carte_id="X1")])
        self.assertGreater(duree, 0.38)
        self.assertEqual([m["tool_call_id"] for m in messages[1:]], ["a1", "a2"])

    def test_lectures_en_parallele_reponses_dans_l_ordre(self):
        _, _, messages, duree = jouer({"parallele"}, [demande(1, "consulter_client", client_id="C1"), demande(2, "consulter_carte", carte_id="X1")])
        self.assertLess(duree, 0.35)
        self.assertEqual([m["tool_call_id"] for m in messages[1:]], ["a1", "a2"])

    def test_une_ecriture_et_tout_part_une_par_une(self):
        banc, _, _, duree = jouer({"parallele"}, [demande(1, "consulter_carte", carte_id="X1"), demande(2, "bloquer_carte", carte_id="X1")])
        self.assertGreater(duree, 0.38)
        self.assertEqual([a[0] for a in banc.appels], ["consulter_carte", "bloquer_carte"])

    def test_chainage_ecrit_dans_la_conversation(self):
        banc, reponse, messages, _ = jouer({"calcule"}, [demande(1, "verifier_identite", client_id="C1", motif="carte")])
        self.assertEqual([a[0] for a in banc.appels], ["verifier_identite", "consulter_client", "consulter_carte"])
        self.assertEqual([tc["id"] for tc in reponse["tool_calls"]], ["a1", "a1-suite1", "a1-suite2"])
        self.assertEqual([m["tool_call_id"] for m in messages[1:]], ["a1", "a1-suite1", "a1-suite2"])
        self.assertEqual(json.loads(reponse["tool_calls"][2]["function"]["arguments"]), {"carte_id": "X1"})

    def test_chainage_ne_refait_pas_un_appel_demande(self):
        # comme E1 (brancher_variante) : la fiche demandée par le modèle n'est pas refaite, et le chaînage, qui part de
        # la fiche qu'il lit lui-même, s'arrête là (le modèle appellera la lecture du motif)
        banc, _, _, _ = jouer({"calcule"}, [demande(1, "verifier_identite", client_id="C1", motif="carte"),
                                            demande(2, "consulter_client", client_id="C1")])
        self.assertEqual([a[0] for a in banc.appels], ["verifier_identite", "consulter_client"])


class TestRigueur(unittest.TestCase):
    """Le morceau `rigueur` (16/11) : éteint par défaut, hors d'`allege`, dans `maxi` ; consignes et descriptions
    d'arguments seulement, signatures et comportement des outils inchangés."""

    def test_reglage(self):
        from mcp_banque.banque.variante import MORCEAUX, nom, variante
        self.assertEqual(variante(""), frozenset())
        self.assertNotIn("rigueur", variante("allege"))
        self.assertEqual(variante("maxi"), frozenset(MORCEAUX) - {"garde", "deblocage"})
        self.assertEqual(variante("allege,rigueur"), variante("maxi"))
        self.assertEqual(variante("rigueur"), frozenset({"rigueur"}))
        for v in ("", "rigueur", "allege", "maxi", "court,rigueur", "parallele"):
            self.assertEqual(variante(nom(variante(v))), variante(v))
        self.assertEqual(nom(variante("maxi")), "maxi")
        self.assertEqual(nom(variante("allege")), "allege")
        with self.assertRaises(ValueError):
            variante("rigeur")

    def test_consignes(self):
        from mcp_banque.banque.agent import CONSIGNE_RIGUEUR, CONSIGNES, consignes
        from mcp_banque.banque.variante import variante
        self.assertEqual(consignes(frozenset()), CONSIGNES)
        self.assertNotIn(CONSIGNE_RIGUEUR, consignes(variante("allege")))
        self.assertTrue(consignes(variante("rigueur")).startswith(CONSIGNES + "\n"))
        self.assertTrue(consignes(variante("maxi")).endswith("\n" + CONSIGNE_RIGUEUR))
        self.assertLess(len(CONSIGNE_RIGUEUR), 700)  # le préfixe partagé compte

    def test_descriptions_seules_changent(self):
        import pickle
        from mcp_banque.banque.modele import BanqueDB
        from mcp_banque.banque.outils import PRECISIONS_RIGUEUR, classe_outils
        from mcp_banque.banque.variante import variante

        def schemas(c):
            return {k: json.loads(json.dumps(t.openai_schema)) for k, t in c(BanqueDB()).get_tools().items()}

        def sans_desc(s):
            for p in s["function"]["parameters"]["properties"].values():
                p.pop("description", None)
            return s
        for base in ("", "court", "calcule", "allege"):
            ref_c, rig_c = classe_outils(variante(base)), classe_outils(variante(base + ",rigueur" if base else "rigueur"))
            self.assertIsNot(ref_c, rig_c)
            self.assertIs(pickle.loads(pickle.dumps(rig_c)), rig_c)
            ref, rig = schemas(ref_c), schemas(rig_c)
            self.assertEqual(set(ref), set(rig))
            for (outil, arg), texte in PRECISIONS_RIGUEUR.items():
                self.assertEqual(rig[outil]["function"]["parameters"]["properties"][arg]["description"], texte)
            self.assertEqual({k: sans_desc(v) for k, v in ref.items()}, {k: sans_desc(v) for k, v in rig.items()})
            a, b = ref_c(BanqueDB()), rig_c(BanqueDB())
            for outil in {o for o, _ in PRECISIONS_RIGUEUR}:
                self.assertEqual(a.tool_type(outil), b.tool_type(outil))
            with self.assertRaisesRegex(ValueError, "Carte introuvable"):
                b.use_tool("modifier_plafond", carte_id="CB-0", type="paiement", montant=3000, duree_jours=30)
        self.assertIn("pas la hausse seule", PRECISIONS_RIGUEUR[("modifier_plafond", "montant")])

    def test_traduction_anglaise(self):
        from mcp_banque.banque.agent import CONSIGNE_RIGUEUR
        from mcp_banque.banque.outils import PRECISIONS_RIGUEUR
        from mcp_banque.banque.schemas import CONSIGNE_RIGUEUR_EN, PRECISIONS_RIGUEUR_EN
        self.assertEqual(set(PRECISIONS_RIGUEUR_EN), set(PRECISIONS_RIGUEUR))
        self.assertEqual(len(CONSIGNE_RIGUEUR_EN.splitlines()), len(CONSIGNE_RIGUEUR.splitlines()))


if __name__ == "__main__":
    unittest.main()


class TestGarde(unittest.TestCase):
    """Variante `garde` (16/11) : une écriture sur une opération exige sa consultation (§ 7.1)."""

    def test_maxi_sans_garde(self):
        from mcp_banque.banque.variante import variante, nom
        self.assertNotIn("garde", variante("maxi"))
        self.assertIn("garde", variante("maxi,garde"))
        self.assertEqual(nom(variante("maxi,garde")), "maxi,garde")
        self.assertEqual(nom(variante("maxi")), "maxi")

    def test_refus_puis_accord(self):
        from mcp_banque.banque.outils import OutilsBanque
        from mcp_banque.banque.variante import variante
        o = OutilsBanque.__new__(OutilsBanque)
        o._variante, o._consultees = variante("garde"), set()
        with self.assertRaises(ValueError) as e:
            o._garde(["OP-1"])
        self.assertIn("consulter_operation", str(e.exception))
        o._consultees.add("OP-1")
        o._garde(["OP-1"])  # plus de refus
        o._variante = variante("maxi")
        o._consultees = set()
        o._garde(["OP-2"])  # sans garde : jamais de refus
