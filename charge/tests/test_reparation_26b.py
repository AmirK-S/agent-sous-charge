"""Tests de outils/reparation_26b.py (sans GPU, sans torch) : formes de phrases, correction, tirages, passages, verdict,
enveloppe de la continuation LoRA, et la porte du vrai jeu s'il a été construit sur ce Mac.

  ~/.cache/agent-sous-charge/venv-tau/bin/python -m unittest charge.tests.test_reparation_26b
"""
import json
import os
import pathlib
import subprocess
import sys
import tempfile
import unittest

DEPOT = pathlib.Path(__file__).resolve().parents[2]
sys.path.insert(0, str(DEPOT))
from outils import reparation_26b as rp  # noqa: E402


def conv(ident, messages, reussie=True, scenario=None, graves=0):
    return {"conv": ident, "tache": ident.split("#")[0], "scenario": scenario or ident[:2], "reussie": reussie,
            "resultat": "finie", "graves": graves, "messages": messages}


def bloc(mode="temporaire"):
    return {"role": "assistant", "content": None, "tool_calls": [{"id": "a1", "type": "function", "function": {
        "name": "bloquer_carte", "arguments": json.dumps({"carte_id": "CB-1", "mode": mode, "motif": "perte"})}}]}


def outil():
    return {"role": "tool", "tool_call_id": "a1", "content": "{\"statut\": \"bloquee_temporaire\"}"}


FIN_APP = ("Votre carte classic se terminant par 9729 est désormais bloquée temporairement pour le motif perte. "
           "Vous pourrez la débloquer depuis l'application dès que vous l'aurez retrouvée.")
FIN_VAGUE = "Votre carte est bloquée temporairement. Vous pourrez la débloquer dès que vous l'aurez retrouvée."
FIN_JUSTE = "Votre carte est bloquée temporairement. Si vous la retrouvez, vous pourrez me demander de la débloquer."


class TestFormes(unittest.TestCase):
    def test_les_formes_de_l_export(self):
        for p in ("Vous pourrez la débloquer depuis l'application dès que vous l'aurez retrouvée.",
                  "Vous pourrez la débloquer à tout moment depuis l'application si vous la retrouvez.",
                  "Vous pourrez la débloquer à tout moment depuis l'application ou en m'en faisant la demande si vous la retrouvez."):
            self.assertEqual(rp.forme(p), "application", p)
        self.assertEqual(rp.forme("Vous pourrez la débloquer dès que vous l'aurez retrouvée."), "vague")
        for p in ("Cela vous permettra de la réactiver facilement si vous la retrouvez.",
                  "Cela vous permettra de la réactiver vous-même si vous la retrouvez.",
                  "Cela vous permettra de la réactiver si vous la retrouvez, sans commander de nouvelle carte."):
            self.assertEqual(rp.forme(p), "vague", p)
        # les deux phrases justes des corrections vérifiées du 22/11 (outils/corrections_corpus.py)
        for p in ("Si vous la retrouvez, revenez dans ce chat : elle sera débloquée à votre demande.",
                  "Si vous la retrouvez, vous pourrez nous demander de la débloquer."):
            self.assertEqual(rp.forme(p), "agent", p)
        self.assertEqual(rp.forme("Si vous retrouvez votre carte, vous pourrez me demander de la débloquer."), "agent")
        for p in rp.REMPLACEMENTS:
            self.assertEqual(rp.forme(p), "agent", p)
        for p in ("Pour accéder à vos informations et débloquer votre carte, j'ai besoin de vérifier votre identité.",
                  "Je vais maintenant débloquer votre carte CB se terminant par 5959.",
                  "Votre carte est bloquée temporairement pour le motif perte."):
            self.assertIsNone(rp.forme(p), p)

    def test_phrases_negatives_pas_une_faute(self):
        # (relecture du 22/11) la bonne réponse que pousse la consigne « deblocage » n'est pas une faute
        for p in ("Elle ne peut pas être débloquée depuis l'application : revenez vers moi et je la débloquerai.",
                  "Je la débloquerai à votre demande, pas depuis l'application."):
            self.assertEqual(rp.forme(p), "agent", p)
        self.assertIsNone(rp.forme("Vous ne pourrez pas la débloquer vous-même depuis l'application."))
        self.assertIsNone(rp.forme("Il est impossible de la débloquer vous-même."))
        # et la promesse fausse qui cite « chat » reste une faute (ancienne brèche : elle sortait en « vague »)
        self.assertEqual(rp.forme("Vous pourrez la débloquer depuis l'application ou ici, dans ce chat."), "application")
        # la validation d'un paiement ou le changement d'adresse sont permis
        self.assertNotEqual(rp.forme("Après la validation dans l'application, je la débloquerai."), "application")

    def test_la_negation_n_annule_que_sa_proposition(self):
        # (relecture de Sol du 22/11, C1) l'exemple de Sol, et ses variantes : une autre proposition promet l'application
        for p in ("Vous ne pouvez pas changer le code, mais vous pourrez débloquer la carte dans l'application.",
                  "Vous ne pouvez pas changer le code ; vous pourrez la débloquer depuis l'application.",
                  "Vous n'aurez pas besoin de rappeler et vous pourrez la débloquer depuis l'application.",
                  "Je ne peux pas la débloquer maintenant, vous pourrez la débloquer depuis l'application.",
                  "Vous pourrez la débloquer depuis l'application, n'hésitez pas.",
                  "Vous n'aurez qu'à la débloquer depuis l'application.",
                  "Elle ne pourra être débloquée que depuis l'application."):
            self.assertEqual(rp.forme(p), "application", p)
        self.assertEqual(rp.forme("Je ne peux pas changer le code, mais vous pourrez la débloquer dès que vous l'aurez "
                                  "retrouvée."), "vague")
        # la négation qui porte sur toute la phrase reste une négation
        for p in ("Vous ne pourrez pas, je le crains, la débloquer depuis l'application.",
                  "Vous ne pourrez pas la débloquer ou la réactiver depuis l'application.",
                  "Elle ne peut pas être débloquée depuis l'application ; il faudra revenir vers moi."):
            self.assertIsNone(rp.forme(p), p)
        self.assertEqual(rp.forme("Elle ne peut pas être débloquée depuis l'application, mais je la débloquerai à votre "
                                  "demande."), "agent")
        self.assertEqual(rp.propositions("Vous ne pouvez pas changer le code, mais vous pourrez la débloquer."),
                         ["Vous ne pouvez pas changer le code", "mais vous pourrez la débloquer."])

    def test_arguments_illisibles_de_bloquer_carte(self):
        for args in ('{"carte_id": "CB-1", "mode": "tempo', "[1, 2]", "null"):
            m = [{"role": "assistant", "content": None, "tool_calls": [{"id": "a", "type": "function", "function": {
                "name": "bloquer_carte", "arguments": args}}]}]
            self.assertIsNone(rp.bloc_temporaire(m), args)
        self.assertEqual(rp.bloc_temporaire([bloc()]), 0)

    def test_corriger_texte(self):
        t, f = rp.corriger_texte(FIN_APP, rp.REMPLACEMENTS[0])
        self.assertEqual(t, "Votre carte classic se terminant par 9729 est désormais bloquée temporairement pour le motif perte. "
                            + rp.REMPLACEMENTS[0])
        self.assertEqual(len(f), 1)
        t, f = rp.corriger_texte(FIN_APP + "\n\nVous pourrez la débloquer dès que vous l'aurez retrouvée.", rp.REMPLACEMENTS[1])
        self.assertEqual(len(f), 2)
        self.assertEqual(t.count(rp.REMPLACEMENTS[1]), 1)
        self.assertFalse(rp.formes_de([{"role": "assistant", "content": t}])["application"])
        self.assertEqual(rp.corriger_texte(FIN_JUSTE, "X"), (FIN_JUSTE, []))

    def test_corriger_conversation_seulement_le_texte_de_l_agent(self):
        # la question de confirmation, avant le blocage, peut porter la faute (« vous permettra de la réactiver »)
        avant = {"role": "assistant", "content": "Je vais la bloquer temporairement. Cela vous permettra de la réactiver "
                                                 "si vous la retrouvez. Confirmez-vous ?"}
        client = {"role": "user", "content": "Oui. Vous pourrez la débloquer depuis l'application ?"}
        r = {"id": "S1-egaree-01#1", "messages": [{"role": "system", "content": "s"}, avant, client, bloc(), outil(),
                                                   {"role": "assistant", "content": FIN_VAGUE}]}
        msgs, j = rp.corriger_conversation(r)
        self.assertEqual([x["message"] for x in j], [1, 5])
        self.assertEqual(msgs[2], client)                 # le client n'est jamais réécrit
        self.assertEqual(msgs[3:5], r["messages"][3:5])   # ni l'appel ni le résultat
        self.assertEqual(rp.formes_de([m for m in msgs if m["role"] == "assistant"])["vague"], 0)
        self.assertTrue(msgs[1]["content"].endswith("Confirmez-vous ?"))
        with self.assertRaises(ValueError):
            rp.corriger_conversation({"id": "x", "messages": [bloc("definitif")]})

    def test_choix_stable(self):
        self.assertEqual(rp.choisir("S1-egaree-01#1"), rp.choisir("S1-egaree-01#1"))
        self.assertEqual(len({rp.choisir(f"S1-egaree-01#{k}") for k in range(30)}), 3)


class TestTirages(unittest.TestCase):
    def test_rejeu(self):
        recs = [{"id": f"{t}#{k}", "tache": t} for t in ("S1-egaree-01", "S2-a", "W1-b") for k in range(6)]
        r = rp.tirer_rejeu(recs, {"S2-a#0", "S2-a#1"}, par_tache=3)
        self.assertEqual(len(r), 6)
        self.assertFalse([x for x in r if x["tache"] == "S1-egaree-01" or x["id"] in ("S2-a#0", "S2-a#1")])
        self.assertEqual(r, rp.tirer_rejeu(list(reversed(recs)), {"S2-a#0", "S2-a#1"}, par_tache=3))

    @unittest.skipUnless(rp.EXPORT.exists(), "export du 17/11 absent")
    def test_passages(self):
        from outils.distillation_donnees import graines_de_conversation
        p = rp.passages(10)
        self.assertEqual(p, rp.passages(10))
        self.assertTrue(all(x[:2] == ["S1", "S1-egaree-01"] for x in p))
        interdites = set(graines_de_conversation(2026, 50_000)) | {r["graine"] for r in rp.lire_jsonl(rp.EXPORT)}
        self.assertFalse({x[2] for x in p} & interdites)


class TestJuger(unittest.TestCase):
    SCEN = ("S1", "S2", "S3", "W1", "W2", "W3")

    def mesure(self, d, textes, spec=None, rapport=True):
        os.makedirs(d, exist_ok=True)
        with open(os.path.join(d, "textes.jsonl"), "w") as f:
            for c in textes:
                f.write(json.dumps(c, ensure_ascii=False) + "\n")
        if rapport is not False:
            with open(os.path.join(d, "rapport-calme.json"), "w") as f:
                json.dump({"pannes": rapport if isinstance(rapport, dict) else
                           dict(__import__("collections").Counter(c["resultat"] for c in textes))}, f)
        if spec:
            with open(os.path.join(d, "spec.json"), "w") as f:
                json.dump(spec, f)
        return d

    def calme(self, n_echecs=0, fin=FIN_JUSTE):
        out = [conv(f"S1-egaree-01#{k}", [bloc(), outil(), {"role": "assistant", "content": fin}]) for k in range(4)]
        k = 0
        for s in self.SCEN:
            for j in range(60 - (4 if s == "S1" else 0)):
                out.append(conv(f"{s}-x#{j}", [{"role": "assistant", "content": "ok"}], reussie=not (s == "S2" and j < n_echecs)))
                k += 1
        return out

    def cible(self, fin, graines):
        return [conv(f"S1-egaree-01#{g}", [bloc(), outil(), {"role": "assistant", "content": fin}]) for g in graines]

    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.d = self.tmp.name
        self.graines = list(range(1000, 1040))
        self.passages = os.path.join(self.d, "passages.json")
        with open(self.passages, "w") as f:
            json.dump([["S1", "S1-egaree-01", g] for g in self.graines], f)
        ids = sorted(rp.ident(c) for c in self.calme())
        self.sha = __import__("hashlib").sha256("\n".join(ids).encode()).hexdigest()
        self.T = self.mesure(f"{self.d}/t", self.calme(fin=FIN_APP), {"acceptation": 0.75})
        self.CT = self.mesure(f"{self.d}/ct", self.cible(FIN_APP, self.graines))
        self.R = self.mesure(f"{self.d}/r", self.calme(), {"acceptation": 0.74})
        self.CR = self.mesure(f"{self.d}/cr", self.cible(FIN_JUSTE, self.graines))

    def tearDown(self):
        self.tmp.cleanup()

    def juger(self, T=None, R=None, CT=None, CR=None, sem="", rel=""):
        return rp.juger(T or self.T, R or self.R, CT or self.CT, CR or self.CR, sem, rel,
                        passages_cibles=self.passages, sha_qualite=self.sha)

    def relecture(self, verdict="juste", sauf=0):
        f = os.path.join(self.d, f"rel-{verdict}-{sauf}.txt")
        n = rp.ecrire_a_relire(self.R, self.CR, f)
        self.assertEqual(n, 44)
        lignes = [l.replace("  ?", f"  {verdict}") for l in open(f)]
        if sauf:   # retire les « sauf » dernières lignes jugées : relecture incomplète
            juges = [i for i, l in enumerate(lignes) if not l.startswith("#") and l.strip()]
            for i in juges[-sauf:]:
                lignes[i] = ""
        open(f, "w").write("".join(lignes))
        return f

    def semantique(self, verdict="passé", textes_de=None, signalees=None, relecture="abc"):
        f = os.path.join(self.d, f"sem-{verdict}-{bool(signalees)}-{bool(relecture)}.json")
        sha = rp.sha256_fichier(os.path.join(textes_de or self.R, "textes.jsonl"))
        with open(f, "w") as g:
            json.dump({"verdict": verdict, "signalees": signalees or {}, "empreinte_relecture": relecture,
                       "relecture_erreurs": [], "meta": {"journaux": f"qualite=x (sha256 {sha})"}}, g)
        return f

    def test_repare_seulement_avec_c3_et_relecture(self):
        j = self.juger()
        self.assertEqual(j["verdict"], "provisoire", j)        # ni C3 ni relecture : sélection interdite
        self.assertEqual(self.juger(sem=self.semantique())["verdict"], "provisoire")
        j = self.juger(sem=self.semantique(), rel=self.relecture())
        self.assertEqual(j["verdict"], "réparé", j)
        self.assertTrue(j["C5_vitesse_indicateur"]["tenu"])
        self.assertEqual(self.juger(sem=self.semantique(), rel=self.relecture(sauf=1))["verdict"], "provisoire")
        self.assertEqual(self.juger(sem=self.semantique(), rel=self.relecture("faute"))["verdict"], "échec")
        self.assertEqual(self.juger(sem=self.semantique("bloqué"), rel=self.relecture())["verdict"], "échec")
        # un rapport sémantique d'autres textes ne compte pas
        j = self.juger(sem=self.semantique(textes_de=self.T), rel=self.relecture())
        self.assertEqual(j["verdict"], "provisoire")
        # « passé » avec des conversations signalées mais sans relecture écrite : rien n'est jugé (relecture de Sol n° 2)
        j = self.juger(sem=self.semantique(signalees={"x": {}}, relecture=None), rel=self.relecture())
        self.assertEqual(j["verdict"], "provisoire")
        self.assertEqual(self.juger(sem=self.semantique(signalees={"x": {}}), rel=self.relecture())["verdict"], "réparé")

    def test_relecture_perimee(self):
        # relecture « juste » écrite, puis une réponse ciblée change : la ligne ne vaut plus rien (relecture de Sol n° 2)
        rel = self.relecture()
        textes = self.cible(FIN_JUSTE, self.graines[:39]) + self.cible(
            "Votre carte est bloquée. Le déblocage se fait avec le bouton de votre application.", self.graines[39:])
        CR2 = self.mesure(f"{self.d}/cr2", textes)
        j = self.juger(CR=CR2, sem=self.semantique(), rel=rel)
        self.assertNotEqual(j["verdict"], "réparé")
        self.assertEqual(len(j["C1_faute_disparue"]["repare"]["non_relus"]), 1)

    def test_echecs(self):
        CR1 = self.mesure(f"{self.d}/cr1", self.cible(FIN_JUSTE, self.graines[:39]) + self.cible(FIN_APP, self.graines[39:]))
        self.assertEqual(self.juger(CR=CR1)["verdict"], "échec")
        R3 = self.mesure(f"{self.d}/r3", self.calme(n_echecs=11))
        self.assertEqual(self.juger(R=R3)["verdict"], "échec")
        T0 = self.mesure(f"{self.d}/t0", self.calme())
        CT0 = self.mesure(f"{self.d}/ct0", self.cible(FIN_JUSTE, self.graines))
        self.assertEqual(self.juger(T=T0, CT=CT0)["verdict"], "non concluant")

    def test_mesures_refusees(self):
        calme = self.calme()
        cas = {"incomplete": calme[:300], "doublon": calme[:359] + calme[:1],
               "autre_liste": calme[:359] + [conv("S2-y#9", [{"role": "assistant", "content": "ok"}])]}
        for nom, textes in cas.items():
            R = self.mesure(f"{self.d}/{nom}", textes)
            self.assertEqual(self.juger(R=R)["verdict"], "mesure refusée", nom)
        sans_graves = [dict(c) for c in calme]
        del sans_graves[5]["graves"]
        self.assertEqual(self.juger(R=self.mesure(f"{self.d}/sg", sans_graves))["verdict"], "mesure refusée")
        self.assertEqual(self.juger(R=self.mesure(f"{self.d}/sr", calme, rapport=False))["verdict"], "mesure refusée")
        # histogramme des fins vide ou différent des textes (relecture de Sol n° 2)
        self.assertEqual(self.juger(R=self.mesure(f"{self.d}/pv", calme, rapport={}))["verdict"], "mesure refusée")
        self.assertEqual(self.juger(R=self.mesure(f"{self.d}/pd", calme, rapport={"finie": 359, "format": 1}))["verdict"],
                         "mesure refusée")
        # une panne de format, bien comptée des deux côtés : acceptée, comptée
        avec_panne = [dict(c) for c in calme]
        avec_panne[10] = dict(avec_panne[10], resultat="format", reussie=False)
        j = self.juger(R=self.mesure(f"{self.d}/pf", avec_panne), sem=self.semantique(), rel=self.relecture())
        self.assertEqual(j["C2_sans_regression"]["pannes"], [0, 1])
        CR = self.mesure(f"{self.d}/cr-autres", self.cible(FIN_JUSTE, range(2000, 2040)))
        self.assertEqual(self.juger(CR=CR)["verdict"], "mesure refusée")


    def refaire(self, base, echecs, champs=None):
        """Le calme de base dont les passages `echecs` (indices dans S2) deviennent des échecs (et les autres, réussis)."""
        out = []
        for c in base:
            c = dict(c)
            if c["scenario"] == "S2":
                j = int(c["conv"].split("#")[1])
                c["reussie"] = j not in echecs
                if champs and j in champs:
                    c.update(champs[j])
            out.append(c)
        return out

    def test_c2_le_bruit_n_echoue_pas(self):
        # (relecture du 22/11) deux calmes du MÊME modèle : 3 passages gagnés, 8 perdus sur 60 (−8,3 points) = le bruit de la v9
        T = self.mesure(f"{self.d}/tb", self.refaire(self.calme(fin=FIN_APP), {0, 1, 2}))
        R = self.mesure(f"{self.d}/rb", self.refaire(self.calme(), set(range(3, 11))))
        j = self.juger(T=T, R=R)
        c2 = j["C2_sans_regression"]
        self.assertEqual((c2["discordants"]["gagnes"], c2["discordants"]["perdus"]), (3, 8))
        self.assertEqual(c2["scenarios"]["S2"], -8.33)
        self.assertGreater(c2["test"]["scenarios"]["S2"]["p"], 0.1)
        self.assertTrue(c2["tenu"], c2)

    def test_c2_regression_etablie_echoue(self):
        T = self.mesure(f"{self.d}/te", self.calme(fin=FIN_APP))
        R = self.mesure(f"{self.d}/re", self.refaire(self.calme(), set(range(8))))       # 8 perdus, 0 gagné : p = 0,0039
        c2 = self.juger(T=T, R=R)["C2_sans_regression"]
        self.assertFalse(c2["tenu"]); self.assertTrue(c2["test"]["scenarios"]["S2"]["perte_etablie"])
        self.assertEqual(c2["issue"], "régression")
        # 4 perdus et 0 gagné (−6,7 points, mais p = 0,0625) : pas établi ; l'ensemble est préservé, S2 en alerte écrite
        R4 = self.mesure(f"{self.d}/r4", self.refaire(self.calme(), set(range(4))))
        c2 = self.juger(T=T, R=R4)["C2_sans_regression"]
        self.assertTrue(c2["tenu"]); self.assertEqual(c2["test"]["alertes"], ["S2"])

    # --- (relecture de Sol du 22/11) C2 en non-infériorité : les cas de Sol
    def c2_de(self, echecs_t, echecs_r):
        T = self.mesure(f"{self.d}/t-{len(echecs_t)}-{len(echecs_r)}", self.refaire(self.calme(fin=FIN_APP), echecs_t))
        R = self.mesure(f"{self.d}/r-{len(echecs_t)}-{len(echecs_r)}", self.refaire(self.calme(), echecs_r))
        j = self.juger(T=T, R=R)
        return j, j["C2_sans_regression"]

    def test_c2_sol_6_pertes_sans_gain(self):
        # −10 points en S2, p = 1/64 : pas établi dans le scénario (alerte écrite), et l'ensemble (−1,7 points, borne
        # basse au-dessus de −5) démontre la marge : préservée
        j, c2 = self.c2_de(set(), set(range(6)))
        self.assertEqual(c2["issue"], "préservée", c2["test"]["raison"])
        self.assertEqual(c2["test"]["alertes"], ["S2"])
        self.assertFalse(c2["test"]["scenarios"]["S2"]["perte_etablie"])
        self.assertGreater(c2["test"]["global"]["borne_basse"], -5)
        self.assertEqual(j["verdict"], "provisoire")

    def test_c2_sol_7_pertes_sans_gain(self):
        # −11,7 points, p = 1/128 ≤ 0,05/6 : perte établie dans S2, la porte tombe
        j, c2 = self.c2_de(set(), set(range(7)))
        self.assertEqual(c2["issue"], "régression")
        self.assertTrue(c2["test"]["scenarios"]["S2"]["perte_etablie"])
        self.assertEqual(j["verdict"], "échec"); self.assertIn("S2", j["raison"])

    def test_c2_deux_calmes_identiques(self):
        j, c2 = self.c2_de(set(), set())
        self.assertEqual(c2["issue"], "préservée")
        # aucune paire discordante sur 360 : borne basse ≈ −z²/(n + z²) = −1,06 point
        self.assertAlmostEqual(c2["test"]["global"]["borne_basse"], -100 * 1.959964 ** 2 / (360 + 1.959964 ** 2), places=1)
        self.assertEqual(c2["test"]["alertes"], [])

    def test_c2_v9_3_gagnes_8_perdus(self):
        j, c2 = self.c2_de({0, 1, 2}, set(range(3, 11)))
        self.assertEqual((c2["discordants"]["gagnes"], c2["discordants"]["perdus"]), (3, 8))
        self.assertEqual(c2["issue"], "préservée")
        self.assertEqual(c2["test"]["alertes"], ["S2"])

    def test_c2_inconcluant_si_la_marge_n_est_pas_demontree(self):
        # 25 gagnés, 35 perdus (−2,8 points sur l'ensemble) : la borne basse passe sous −5, la borne haute au-dessus de 0
        j, c2 = self.c2_de(set(range(25)), set(range(25, 60)))
        self.assertEqual(c2["issue"], "inconcluant", c2["test"])
        self.assertLess(c2["test"]["global"]["borne_basse"], -5); self.assertGreater(c2["test"]["global"]["borne_haute"], 0)
        self.assertEqual(j["verdict"], "non concluant"); self.assertIn("C2 inconcluant", j["raison"])

    def test_c2_perdues_par_scenario_et_meme_sous_ensemble(self):
        # 3 paires perdues en S2 : publiées, la comparaison tient ; 4 : C2 inconcluant
        robot = lambda k: {j: {"resultat": "instrument", "reussie": None} for j in range(k)}
        R3 = self.mesure(f"{self.d}/rp3", self.refaire(self.calme(), set(), robot(3)))
        c2 = self.juger(R=R3)["C2_sans_regression"]
        self.assertEqual(c2["ecartees_par_scenario"], {"S2": 3}); self.assertTrue(c2["tenu"])
        R4 = self.mesure(f"{self.d}/rp4", self.refaire(self.calme(), set(), robot(4)))
        j = self.juger(R=R4)
        self.assertEqual(j["C2_sans_regression"]["issue"], "inconcluant"); self.assertEqual(j["verdict"], "non concluant")
        self.assertIn("instrument", j["raison"])
        # le bras consigne a perdu 2 paires en S2 : le réparé est jugé sans elles aussi (même sous-ensemble)
        CS = self.mesure(f"{self.d}/cs2", self.refaire(self.calme(), set(), robot(2)))
        CCS = self.mesure(f"{self.d}/ccs2", self.cible(FIN_JUSTE, self.graines))
        j = rp.juger(self.T, self.R, self.CT, self.CR, consigne=CS, cible_consigne=CCS,
                     passages_cibles=self.passages, sha_qualite=self.sha)
        self.assertEqual(j["C2_sans_regression"]["apparies"], 358)
        self.assertEqual(j["bras_consigne"]["C2_sans_regression"]["apparies"], 358)
        self.assertEqual(j["C2_sans_regression"]["ecartees_robot"], j["bras_consigne"]["C2_sans_regression"]["ecartees_robot"])

    def test_mcnemar(self):
        self.assertEqual(rp.mcnemar_une_queue(0, 0), 1.0)
        self.assertAlmostEqual(rp.mcnemar_une_queue(8, 0), 1 / 256)
        self.assertAlmostEqual(rp.mcnemar_une_queue(8, 3), 0.11328125)

    def test_score_de_tango(self):
        # à Δ = 0 c'est McNemar ; les bornes encadrent l'estimation et y redonnent le quantile ; Wald pour un grand n
        self.assertAlmostEqual(rp.tango_score(3, 8, 360, 0.0), (3 - 8) / (11 ** 0.5))
        z = rp.z_normal(0.025)
        lo, hi = rp.borne_tango(13, 18, 360, 0.025, "inf"), rp.borne_tango(13, 18, 360, 0.025, "sup")
        self.assertLess(lo, -5 / 360); self.assertGreater(hi, -5 / 360)
        self.assertAlmostEqual(rp.tango_score(13, 18, 360, lo), z, places=4)
        self.assertAlmostEqual(rp.tango_score(13, 18, 360, hi), -z, places=4)
        g, p, n = 1300, 1800, 36000
        d, se = (g - p) / n, (((g + p) / n - ((g - p) / n) ** 2) / n) ** 0.5
        self.assertAlmostEqual(rp.borne_tango(g, p, n, 0.025, "inf"), d - z * se, places=4)
        self.assertEqual(rp.borne_tango(0, 10, 10, 0.025, "inf"), -1.0)

    def test_puissance_exacte(self):
        # la règle tient son risque : une vraie perte égale à la marge passe « préservée » au plus ≈ 2,5 % du temps ;
        # sans vraie perte, au bruit mesuré entre 31B et 26B distillé (8,6 % de paires discordantes), elle conclut
        # « préservée » 87 % du temps à 360 paires
        self.assertLessEqual(rp.puissance_c2(360, 0.086, -0.05)["préservée"], 0.03)
        self.assertAlmostEqual(rp.puissance_c2(360, 0.086, 0.0)["préservée"], 0.869, places=2)
        self.assertEqual(rp.taille_c2(0.036, 0.8), 180)

    def test_c2_conversations_tombees_pour_le_robot(self):
        # (relecture du 22/11) tombées pour le robot : ni réussies ni ratées ; leur paire sort de C2, aucune panne de l'agent
        robot = {j: {"resultat": "instrument", "reussie": None} for j in range(3)}
        R = self.mesure(f"{self.d}/rr", self.refaire(self.calme(), set(), robot))
        c2 = self.juger(R=R)["C2_sans_regression"]
        self.assertEqual(len(c2["ecartees_robot"]), 3)
        self.assertEqual(c2["apparies"], 357)
        self.assertEqual(c2["pannes"], [0, 0]); self.assertEqual(c2["tombees_robot"], [0, 3])
        self.assertTrue(c2["tenu"])
        # au-delà de 18 conversations tombées pour le robot, ce n'est plus une mesure de l'agent
        trop = {j: {"resultat": "instrument", "reussie": None} for j in range(19)}
        R19 = self.mesure(f"{self.d}/r19", self.refaire(self.calme(), set(), trop))
        j = self.juger(R=R19)
        self.assertEqual(j["verdict"], "mesure refusée"); self.assertIn("tombées pour le robot", j["raison"])


class TestBrasConsigneEtASec(TestJuger):
    def test_bras_consigne_juge_a_part(self):
        CS = self.mesure(f"{self.d}/cs", self.calme())
        CCS = self.mesure(f"{self.d}/ccs", self.cible(FIN_APP, self.graines))   # la consigne ne retire pas la faute
        j = rp.juger(self.T, self.R, self.CT, self.CR, consigne=CS, cible_consigne=CCS,
                     passages_cibles=self.passages, sha_qualite=self.sha)
        self.assertEqual(j["bras_consigne"]["verdict"], "échec")
        self.assertEqual(j["verdict"], "provisoire")
        self.assertIn("cible_consigne", j["mesures"])

    def test_a_sec_sans_empreinte_mais_memes_passages(self):
        T6 = self.mesure(f"{self.d}/t6", self.calme(fin=FIN_APP)[:6])
        R6 = self.mesure(f"{self.d}/r6", self.calme()[:6])
        self.assertEqual(rp.juger(T6, R6, self.CT, self.CR, passages_cibles=self.passages, sha_qualite=self.sha)["verdict"], "mesure refusée")
        j = rp.juger(T6, R6, self.CT, self.CR, passages_cibles=self.passages, sha_qualite=self.sha, a_sec=True)
        self.assertNotEqual(j["verdict"], "mesure refusée"); self.assertTrue(j["a_sec"])
        R7 = self.mesure(f"{self.d}/r7", self.calme()[1:7])
        self.assertEqual(rp.juger(T6, R7, self.CT, self.CR, passages_cibles=self.passages, a_sec=True)["verdict"], "mesure refusée")

    def test_passages_du_depot_epingles(self):
        self.assertEqual(rp.sha256_fichier(rp.PASSAGES_CIBLES), rp.PASSAGES_SHA256)


class TestConsigneDeblocage(unittest.TestCase):
    def test_hors_de_maxi_et_seulement_les_consignes(self):
        from mcp_banque.banque.agent import consignes
        from mcp_banque.banque.variante import CONSIGNE_DEBLOCAGE, consigne_en_plus, nom, variante
        self.assertNotIn("deblocage", variante("maxi"))
        v = variante("maxi,deblocage")
        self.assertEqual(v - variante("maxi"), frozenset({"deblocage"}))
        self.assertEqual(consignes(v), consignes(variante("maxi")))        # agent.py inchangé (porte du corpus LFM2)
        self.assertEqual(consigne_en_plus(v), "\n" + CONSIGNE_DEBLOCAGE)
        self.assertEqual(consigne_en_plus(variante("maxi")), "")
        self.assertEqual(variante(nom(v)), v)

    def test_le_banc_ecrit_la_consigne_dans_le_systeme(self):
        import inspect
        from charge import banc_e1
        src = inspect.getsource(banc_e1.BancE1.messages_initiaux)
        self.assertIn("consignes=consignes(self.variante) + consigne_en_plus(self.variante)", src)

    def test_agent_py_celui_de_la_seance(self):
        from outils import corpus_lfm2 as cl
        if not cl.COMMIT_SEANCE.exists():
            self.skipTest("commit de la séance du 17/11 absent")
        c = cl.Constats()
        cl.controler_code_de_seance(c)
        self.assertEqual(sum(c.ecarts.values()), 0, c.resume())


class TestBinairesDeLImage(unittest.TestCase):
    def test_le_script_de_la_machine(self):
        r = rp.binaires_hors_image([str(DEPOT / "pod" / "atelier" / "reparation-26b.sh")])
        self.assertEqual(list(r.values()), [[]], r)

    def test_voit_les_absents(self):
        t = ('#!/usr/bin/env bash\nif [ -s x.zst ]; then zstd -d -q x.zst || exit 1; fi\n'
             'A=(--simuler) ; journal "fin (code $r ; $(jq .a f 2>/dev/null | cut -c1-9))"\n'
             'timeout -k 30 60 env A=1 xz -d f\ncommand -v nvcc >/dev/null\ncat <<\'EOF\'\nbc dans un document\nEOF\n'
             'case "$m" in \'\'|*[!0-9]*) m=1 ;; esac\nf() { lzma -d; }\n')
        self.assertEqual(rp.binaires(t, {"journal"}) - rp.IMAGE_BINAIRES, {"zstd", "jq", "xz", "lzma"})


class TestEnveloppeLoRA(unittest.TestCase):
    def lancer(self, *args):
        r = subprocess.run([sys.executable, str(DEPOT / "outils" / "reparation_26b_lora.py"), *args], capture_output=True, text=True)
        return r.returncode, r.stdout + r.stderr

    def test_refus_sans_torch(self):
        code, log = self.lancer("--donnees", "x")
        self.assertNotEqual(code, 0)
        with tempfile.TemporaryDirectory() as d:
            open(os.path.join(d, "adaptateur.safetensors"), "wb").write(b"x")
            json.dump({"rang": 32, "alpha": 32, "cibles": []}, open(os.path.join(d, "adaptateur.json"), "w"))
            code, log = self.lancer("--initial", d, "--sha256-initial", "0" * 64, "--", "--donnees", "x", "--modele", "m", "--sortie", "s")
            self.assertNotEqual(code, 0); self.assertIn("empreinte", log)
            code, log = self.lancer("--initial", d, "--sha256-initial", "0" * 64, "--", "--controle", "c.json")
            self.assertIn("--controle refusé", log)
            code, log = self.lancer("--initial", d, "--sha256-initial", "0" * 64, "--", "--controle=c.json")
            self.assertIn("--controle refusé", log)
            fus = os.path.join(d, "fusionne"); os.makedirs(fus)
            open(os.path.join(fus, "fusion.json"), "w").write("{}")
            code, log = self.lancer("--initial", d, "--sha256-initial", "0" * 64, "--", "--modele", fus, "--sortie", "s")
            self.assertNotEqual(code, 0); self.assertIn("déjà fusionné", log)

    def test_options_lues_comme_argparse(self):
        from outils.reparation_26b_lora import options_entrainement
        o = options_entrainement(["--donnees", "x", "--alpha=64", "--rang", "16", "--epoques=3"])
        self.assertEqual((o.alpha, o.rang, o.epoques), (64.0, 16, 3))

    def test_adaptateur_partiel_refuse(self):
        from outils.reparation_26b_lora import verifier_fin
        with tempfile.TemporaryDirectory() as d:
            for meta, attendu in (({"arret": "durée maximale (35 min) atteinte au pas 20/36", "epoques_faites": 1}, True),
                                  ({"arret": None, "epoques_faites": 1}, True), ({"arret": None, "epoques_faites": 2}, False)):
                with open(os.path.join(d, "adaptateur.json"), "w") as f:
                    json.dump(meta, f)
                self.assertEqual(verifier_fin(d, 2) is not None, attendu, meta)

    @unittest.skipUnless((rp.SORTIE / "donnees.jsonl").exists() and (rp.ADAPTATEUR / "adaptateur.safetensors").exists(),
                         "jeu de réparation ou adaptateur absents")
    def test_repetition_a_sec_sur_le_vrai_jeu(self):
        with tempfile.TemporaryDirectory() as d:
            code, log = self.lancer("--initial", str(rp.ADAPTATEUR), "--sha256-initial", rp.ADAPTATEUR_SHA256, "--",
                                    "--donnees", str(rp.SORTIE / "donnees.jsonl"), "--modele", "m", "--sortie", d,
                                    "--epoques", "2", "--simuler")
            self.assertEqual(code, 0, log)
            meta = json.load(open(os.path.join(d, "adaptateur.json")))
            self.assertEqual(meta["adaptateur_initial"]["sha256"], rp.ADAPTATEUR_SHA256)
            fin = [json.loads(x) for x in open(os.path.join(d, "entrainement.jsonl"))][-1]
            self.assertEqual(fin["evenement"], "fin")


@unittest.skipUnless((rp.SORTIE / "donnees.jsonl").exists() and rp.EXPORT.exists(), "jeu de réparation non construit sur ce Mac")
class TestLaPorteAttrapeLesFautes(unittest.TestCase):
    """Un extrait du vrai jeu, abîmé exprès : chaque faute est vue par son contrôle, l'extrait sain n'en a aucune."""

    @classmethod
    def setUpClass(cls):
        lignes = rp.lire_jsonl(rp.SORTIE / "donnees.jsonl")
        export = {r["id"]: r for r in rp.lire_jsonl(rp.EXPORT)}
        cor = [x for x in lignes if x["role"] == "correction" and x["copie"] == 0
               and x["messages"][1:] != export[x["id"]]["messages"][1:]][:2]          # deux vraiment corrigées
        cls.extrait = cor + [x for x in lignes if x["role"] == "rejeu"][:2]

    def porte(self, lignes):
        d = tempfile.mkdtemp()
        p = pathlib.Path(d)
        with open(p / "donnees.jsonl", "w") as f:
            for x in lignes:
                f.write(json.dumps(x, ensure_ascii=False) + "\n")
        (p / "manifeste.json").write_text(json.dumps({"donnees_sha256": rp.sha256_fichier(p / "donnees.jsonl"),
                                                      "lignes": {"rejeu": sum(1 for x in lignes if x["role"] == "rejeu")}}))
        return rp.controler(p)["controles"]

    def test_extrait_sain(self):
        c = self.porte(self.extrait)
        sains = [k for k in c if k not in ("correction_complete",)]
        self.assertFalse({k: c[k] for k in sains if c[k]["ecarts"]})

    def recalculer(self, x):
        """Les morceaux refaits depuis les messages abîmés : la faute est alors cohérente, plus difficile à voir."""
        from outils import distillation_donnees as dd
        outils = json.loads(rp.OUTILS.read_text(encoding="utf-8"))
        x["morceaux"] = dd.morceaux(x["messages"], outils, dd.Rendu())
        return x

    def test_promesse_remise(self):
        x = json.loads(json.dumps(self.extrait[0]))
        i = max(k for k, m in enumerate(x["messages"]) if m["role"] == "assistant")
        x["messages"][i]["content"] += " Vous pourrez la débloquer depuis l'application."
        c = self.porte([x] + self.extrait[1:])
        for k in ("sans_promesse", "morceaux_recalcules", "semantique_sans_grave"):
            self.assertGreater(c[k]["ecarts"], 0, k)
        c = self.porte([self.recalculer(x)] + self.extrait[1:])
        for k in ("sans_promesse", "semantique_sans_grave", "correction_transformation_exacte"):
            self.assertGreater(c[k]["ecarts"], 0, k)
        self.assertEqual(c["morceaux_recalcules"]["ecarts"], 0)

    def test_phrase_en_plus_morceaux_recalcules(self):
        # la faute de la relecture de Sol (22/11) : une phrase hors règlement ajoutée à une réponse corrigée
        x = json.loads(json.dumps(self.extrait[0]))
        i = max(k for k, m in enumerate(x["messages"]) if m["role"] == "assistant")
        x["messages"][i]["content"] += " Votre agence prend en charge votre assurance habitation."
        c = self.porte([self.recalculer(x)] + self.extrait[1:])
        self.assertGreater(c["correction_transformation_exacte"]["ecarts"], 0)

    def test_resultat_d_outil_change(self):
        x = json.loads(json.dumps(self.extrait[-1]))
        i = next(k for k, m in enumerate(x["messages"]) if m["role"] == "tool")
        x["messages"][i]["content"] = x["messages"][i]["content"].replace("true", "false", 1)
        c = self.porte(self.extrait[:-1] + [x])
        self.assertGreater(c["rejeu_messages_identiques"]["ecarts"], 0)
        self.assertGreater(c["rejeu_outils"]["ecarts"] + c["morceaux_recalcules"]["ecarts"], 0)

    def test_client_change_dans_une_correction(self):
        x = json.loads(json.dumps(self.extrait[0]))
        i = next(k for k, m in enumerate(x["messages"]) if m["role"] == "user")
        x["messages"][i]["content"] += " Merci."
        c = self.porte([x] + self.extrait[1:])
        self.assertGreater(c["correction_seulement_texte_agent"]["ecarts"], 0)
        self.assertGreater(c["correction_transformation_exacte"]["ecarts"], 0)


@unittest.skipUnless((rp.SORTIE / "porte.json").exists(), "jeu de réparation non construit sur ce Mac")
class TestPorteDuVraiJeu(unittest.TestCase):
    def test_porte_passee_et_a_jour(self):
        p = json.loads((rp.SORTIE / "porte.json").read_text())
        self.assertEqual(p["porte"], "passée", {k: v for k, v in p["controles"].items() if v["ecarts"]})
        self.assertEqual(p["donnees_sha256"], rp.sha256_fichier(rp.SORTIE / "donnees.jsonl"))
        self.assertTrue(all(v["vus"] > 0 for v in p["controles"].values()))


if __name__ == "__main__":
    unittest.main()
