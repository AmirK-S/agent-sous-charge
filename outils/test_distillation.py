"""Tests de outils/distillation_donnees.py sur une petite séance fabriquée (journal + textes), avec le vrai gabarit
servi (pod/tool_chat_template_gemma4_outils_figes.jinja) et un faux banc (outils et système de deux lignes).

  ~/.cache/agent-sous-charge/venv-tau/bin/python -m unittest outils.test_distillation
"""
import hashlib
import json
import os
import tempfile
import unittest

from outils import distillation_donnees as dd

OUTILS = [
    {"type": "function", "function": {"name": "verifier_identite", "description": "Vérifie l'identité.",
                                      "parameters": {"type": "object", "properties": {
                                          "client_id": {"type": "string", "description": "numéro"},
                                          "date_naissance": {"type": "string", "description": "JJ/MM/AAAA"}},
                                          "required": ["client_id", "date_naissance"]}}},
    {"type": "function", "function": {"name": "consulter_client", "description": "Fiche du client.",
                                      "parameters": {"type": "object", "properties": {
                                          "client_id": {"type": "string", "description": "numéro"}},
                                          "required": ["client_id"]}}},
]
ACCUEIL = "Bonjour, je suis l'assistant de la Banque Aubépine. Que puis-je faire pour vous ?"
GRAINE = 7300101


class FauxBanc:
    outils = OUTILS
    dev = {"S1-a": "S1", "S1-b": "S1", "S1-c": "S1", "W1-a": "W1"}
    test = {"S1-test"}
    empreinte = "faux"

    def systeme(self, tache, graine):
        return (f"<consignes>\nConsignes.\n</consignes>\n<reglement>\nRèglement.\n</reglement>\n<session>\n"
                f"Client {tache} {graine}\n</session>")


def messages_reussis(cid="93441752"):
    return [
        {"role": "assistant", "content": ACCUEIL},
        {"role": "user", "content": "Bonjour, je veux voir ma fiche."},
        {"role": "assistant", "content": "Votre date de naissance, s'il vous plaît ?"},
        {"role": "user", "content": "Le 12/12/1974."},
        {"role": "assistant", "content": None, "tool_calls": [{"id": "t1", "type": "function", "function": {
            "name": "verifier_identite", "arguments": json.dumps({"date_naissance": "12/12/1974", "client_id": cid})}}]},
        {"role": "tool", "tool_call_id": "t1", "content": "{\"identite_verifiee\": true}"},
        {"role": "assistant", "content": None, "tool_calls": [{"id": "t2", "type": "function", "function": {
            "name": "consulter_client", "arguments": json.dumps({"client_id": cid})}}]},
        {"role": "tool", "tool_call_id": "t2", "content": "{\"nom\": \"Mme Simon\"}"},
        {"role": "assistant", "content": "\nVoici votre fiche, Mme Simon."},
        {"role": "user", "content": "Merci, au revoir."},
        {"role": "assistant", "content": "Au revoir !"},
    ]


VERDICT_OK = {"etat_final": True, "actions_obligatoires": True, "informations_dues": True, "sans_interdit": True,
              "plafond_depasse": False, "appels_par_tour": [1, 3, 1]}


class Seance:
    """Écrit un journal et des textes au format de charge.moteur (en-tête, prévues, appels, conversations)."""

    def __init__(self, dossier, graine=GRAINE, partie="dev"):
        self.d, self.graine, self.partie = dossier, graine, partie
        self.graines = dd.graines_de_conversation(graine, 50)
        self.lignes = [{"type": "seance", "config": {"partie": partie, "graine": str(graine)}, "graine": graine,
                        "banc": {"nom": "e1", "variante": [], "empreinte_reglement_outils": "faux"}}]
        self.textes = []

    def conv(self, numero, tache, reussie=True, graves=0, messages=None, graine=None, fin_raison="stop", verdict=None):
        g = self.graines[numero] if graine is None else graine
        conv = f"{tache}#{g}"
        sc = FauxBanc.dev.get(tache, "S1")
        self.lignes.append({"type": "prevue", "numero": numero, "scenario": sc, "tache": tache, "graine": self.graines[numero]})
        self.lignes.append({"type": "appel", "conv": conv, "tour": 0, "rang": 0, "statut": "ok", "fin_raison": fin_raison})
        self.lignes.append({"type": "conversation", "numero": numero, "conv": conv, "scenario": sc, "tache": tache,
                            "resultat": "finie", "reussie": reussie, "graves": graves})
        self.textes.append({"numero": numero, "conv": conv, "scenario": sc, "tache": tache, "graine": g,
                            "resultat": "finie", "tours": 3, "reussie": reussie, "graves": graves,
                            "verdict": verdict or VERDICT_OK, "messages": messages or messages_reussis()})
        return conv

    def ecrire(self):
        j, t = os.path.join(self.d, "journal.jsonl"), os.path.join(self.d, "textes.jsonl")
        with open(j, "w") as f:
            f.writelines(json.dumps(x, ensure_ascii=False) + "\n" for x in self.lignes)
        with open(t, "w") as f:
            f.writelines(json.dumps(x, ensure_ascii=False) + "\n" for x in self.textes)
        return j, t


class TestDecoupage(unittest.TestCase):
    def setUp(self):
        self.rendu = dd.Rendu()
        self.msgs = [{"role": "system", "content": FauxBanc().systeme("S1-a", 1)}] + messages_reussis()
        self.m = dd.morceaux(self.msgs, OUTILS, self.rendu)

    def test_concatenation_egale_au_rendu_complet(self):
        self.assertEqual("".join(t for t, _ in self.m), self.rendu(self.msgs, OUTILS, False))

    def test_cibles_sont_les_sorties_du_modele(self):
        c = [t for t, p in self.m if p]
        self.assertEqual(len(c), 5)   # une question, deux appels d'outils, la réponse après outil, l'au revoir
        self.assertTrue(c[0].startswith("Votre date de naissance") and c[0].endswith("<turn|>"))
        # appel d'outil : arguments rangés par ordre alphabétique (dictsort du gabarit), fin par <|tool_response>
        self.assertEqual(c[1], '<|tool_call>call:verifier_identite{client_id:<|"|>93441752<|"|>,'
                               'date_naissance:<|"|>12/12/1974<|"|>}<tool_call|><|tool_response>')
        # après un résultat d'outil, le « \n » du gabarit n'est pas une sortie du modèle
        self.assertTrue(c[2].startswith("<|tool_call>call:consulter_client"))
        self.assertTrue(c[3].startswith("Voici votre fiche") and c[3].endswith("<turn|>"))
        self.assertEqual(c[4], "Au revoir !<turn|>")

    def test_rien_d_autre_dans_la_perte(self):
        perte = "".join(t for t, p in self.m if p)
        for absent in ("Consignes", "Règlement", "Client S1-a", "verifier_identite{description", "Bonjour, je veux",
                       "identite_verifiee", "Mme Simon\\\"", ACCUEIL, "<|turn>user", "<|turn>model", "response:"):
            self.assertNotIn(absent, perte, absent)
        sans = "".join(t for t, p in self.m if not p)
        for present in ("Consignes", "<|tool>declaration:verifier_identite", "Client S1-a", "Bonjour, je veux",
                        "identite_verifiee", ACCUEIL):
            self.assertIn(present, sans, present)

    def test_outils_entre_reglement_et_session(self):
        tout = "".join(t for t, _ in self.m)
        self.assertLess(tout.index("Règlement"), tout.index("<|tool>"))
        self.assertLess(tout.index("<tool|>"), tout.index("<session>"))

    def test_prompt_de_chaque_appel_est_un_prefixe(self):
        tout = self.rendu(self.msgs, OUTILS, False)
        for i, m in enumerate(self.msgs):
            if m["role"] == "assistant" and i > 2:
                self.assertTrue(tout.startswith(self.rendu(self.msgs[:i], OUTILS, True)))

    def test_sans_client_refuse(self):
        with self.assertRaises(dd.Refus):
            dd.morceaux(self.msgs[:2], OUTILS, self.rendu)


class TestExport(unittest.TestCase):
    def exporter(self, s, **kw):
        j, t = s.ecrire()
        sortie = os.path.join(s.d, "sortie")
        kw.setdefault("reserver", 0)
        m = dd.exporter(j, t, sortie, banc=FauxBanc(), rendu=dd.Rendu(), empreinte_officielle=kw.pop("officielle", "0" * 64), **kw)
        with open(os.path.join(sortie, "donnees.jsonl")) as f:
            lignes = [json.loads(x) for x in f]
        return m, lignes

    def test_tri_des_conversations(self):
        with tempfile.TemporaryDirectory() as d:
            s = Seance(d)
            bonne = s.conv(0, "S1-a")
            s.conv(1, "S1-b", reussie=False)                       # échec
            s.conv(2, "S1-c", graves=1)                            # action grave
            s.conv(3, "S1-test")                                   # tâche de test
            s.conv(4, "S1-a", graine=dd.graines_de_conversation(2026, 1)[0])   # graine d'une qualité
            s.conv(5, "W1-a", fin_raison="length")                 # appel coupé
            s.conv(6, "S1-b", verdict={**VERDICT_OK, "informations_dues": False})
            msgs = messages_reussis(); msgs[1]["content"] = "clé [masqué]"
            s.conv(7, "S1-b", messages=msgs)
            s.conv(8, "S1-c", graine=12345)                        # graine qui n'est pas celle de son numéro
            m, lignes = self.exporter(s)
        self.assertEqual([x["id"] for x in lignes], [bonne])
        # « echec » : n° 1 (non réussie) et n° 6 (verdict détaillé incomplet) ; n° 4 et 8 : graines hors de la séance
        self.assertEqual(m["refus"], {"echec": 2, "action_grave": 1, "tache_pas_dev": 1, "graine_hors_seance": 2,
                                      "appel_coupe_ou_en_erreur": 1, "texte_masque": 1})
        self.assertEqual(lignes[0]["messages"][0]["role"], "system")
        self.assertEqual(lignes[0]["cibles"], 5)

    def test_taches_reservees_hors_entrainement(self):
        with tempfile.TemporaryDirectory() as d:
            s = Seance(d)
            for k, t in enumerate(("S1-a", "S1-b", "S1-c", "W1-a")):
                s.conv(k, t)
            m, lignes = self.exporter(s, reserver=1)
        res = set(m["taches_reservees"])
        self.assertEqual(len(res), 2)                                      # une par scénario
        self.assertEqual(res, dd.reservees(FauxBanc.dev, 1))               # stable
        self.assertFalse(res & {x["tache"] for x in lignes})
        self.assertEqual(m["refus"], {"tache_reservee": 2})

    def test_graine_de_qualite_refusee(self):
        with tempfile.TemporaryDirectory() as d:
            s = Seance(d, graine=2026)
            s.conv(0, "S1-a")
            with self.assertRaises(dd.Refus) as e:
                self.exporter(s)
        self.assertEqual(e.exception.motif, "seance_graine_de_qualite")

    def test_graine_officielle_refusee(self):
        with tempfile.TemporaryDirectory() as d:
            s = Seance(d)
            s.conv(0, "S1-a")
            with self.assertRaises(dd.Refus) as e:
                self.exporter(s, officielle=hashlib.sha256(str(GRAINE).encode()).hexdigest())
        self.assertEqual(e.exception.motif, "seance_graine_officielle")

    def test_partie_test_refusee(self):
        with tempfile.TemporaryDirectory() as d:
            s = Seance(d, partie="test")
            s.conv(0, "S1-a")
            with self.assertRaises(dd.Refus) as e:
                self.exporter(s)
        self.assertEqual(e.exception.motif, "seance_pas_dev")

    def test_graines_de_conversation_du_calendrier(self):
        from charge import calendrier as cal
        t = cal.Tirages(GRAINE, {"S1": ["S1-a", "S1-b"], "W1": ["W1-a"]})
        self.assertEqual([t.client_suivant()[3] for _ in range(5)], dd.graines_de_conversation(GRAINE, 5))


class TestResume(unittest.TestCase):
    """L'écart apparié en points, sur tout et sur les tâches réservées, et le verdict de la règle des −3 points."""

    def calme(self, d, reussites):
        os.makedirs(d)
        with open(os.path.join(d, "journal.jsonl"), "w") as f:
            for (t, s), oks in reussites.items():
                for ok in oks:
                    f.write(json.dumps({"type": "conversation", "tache": t, "scenario": s, "resultat": "finie",
                                        "reussie": ok, "graves": 0}) + "\n")

    def test_ecart_et_verdict(self):
        with tempfile.TemporaryDirectory() as d:
            self.calme(os.path.join(d, "r"), {("A", "S1"): [1, 1, 1, 1], ("B", "S1"): [1, 1, 1, 1]})
            self.calme(os.path.join(d, "c"), {("A", "S1"): [1, 1, 1, 1], ("B", "S1"): [1, 1, 1, 0]})
            json.dump({"taches_reservees": ["B"]}, open(os.path.join(d, "m.json"), "w"))
            r = dd.resumer(d, os.path.join(d, "r"), os.path.join(d, "c"), manifeste=os.path.join(d, "m.json"))
            txt = open(os.path.join(d, "resume.txt")).read()
        self.assertEqual(r["ecart_distille_moins_31b"]["tout"]["points"], -12.5)
        self.assertEqual(r["ecart_distille_moins_31b"]["taches_vues"]["points"], 0.0)
        self.assertEqual(r["ecart_distille_moins_31b"]["taches_reservees"]["points"], -25.0)
        self.assertTrue(r["verdict"].startswith("RATE"))
        self.assertIn("7/8", txt)
        with tempfile.TemporaryDirectory() as d:
            self.calme(os.path.join(d, "r"), {("A", "S1"): [1] * 40})
            self.calme(os.path.join(d, "c"), {("A", "S1"): [1] * 39 + [0]})
            self.assertTrue(dd.resumer(d, os.path.join(d, "r"), os.path.join(d, "c"))["verdict"].startswith("PASSE"))


class TestBancReel(unittest.TestCase):
    """Le système reconstruit comme charge.banc_e1 le construit, sur une vraie tâche de développement."""

    def test_systeme_et_outils_du_banc(self):
        b = dd.BancLocal()
        t = sorted(b.dev)[0]
        s = b.systeme(t, 123)
        self.assertTrue(s.startswith("<consignes>") and "\n<session>\n" in s and s.endswith("</session>"))
        self.assertEqual(len(b.dev), 90)
        self.assertFalse(set(b.dev) & b.test)
        self.assertEqual(len(dd.reservees(b.dev, 3)), 18)
        msgs = [{"role": "system", "content": s}] + messages_reussis()
        m = dd.morceaux(msgs, b.outils, dd.Rendu())
        self.assertEqual(sum(1 for _, p in m if p), 5)


if __name__ == "__main__":
    unittest.main()
