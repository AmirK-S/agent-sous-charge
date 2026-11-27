"""Tests du gel de la v10 (23/11) : l'ordre des paliers de la forme 3 (descendant), la porte avant les paliers sur la
machine, la preuve du contrôle avant envoi, la règle sémantique amendée et sa relecture indépendante, le devis de la forme 3,
les valeurs gelées du protocole et la graine. Aucune machine, aucun réseau, aucune API.

  ~/.cache/agent-sous-charge/venv-tau/bin/python -m unittest charge.tests.test_gel_v10
"""
import json
import os
import subprocess
import tempfile
import unittest

from charge import campagne_v10 as v10
from outils import audit_semantique_lfm2 as au

RACINE = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
PY = os.path.expanduser("~/.cache/agent-sous-charge/venv-tau/bin/python")
ACC = {"role": "assistant", "content": au.ACCUEIL}
PROMESSE = "Vous pourrez la débloquer à tout moment depuis l'application."


def ecrire_jsonl(chemin, lignes):
    os.makedirs(os.path.dirname(chemin), exist_ok=True)
    with open(chemin, "w", encoding="utf-8") as f:
        f.write("".join(json.dumps(l, ensure_ascii=False) + "\n" for l in lignes))


def grille(d, lignes):
    os.makedirs(d, exist_ok=True)
    with open(os.path.join(d, "grille.txt"), "w") as f:
        f.write("".join(f"{x} {s} {e}\n" for x, s, e in lignes))


class OrdreForme3(unittest.TestCase):
    """(oui d'Amir du 23/11) forme 3 en descendant : 615 d'abord ; validé, on s'arrête ; rejeté, 523 ; un échec de 615 pour
    l'instrument ne conclut jamais « moins de 615 »."""

    def p(self, tent, plafond=None, forme=3):
        return v10.prochain([523, 615], forme, tent, 2, plafond)["debit"]

    def test_branche_615_valide(self):
        self.assertEqual(self.p({}), 615)
        self.assertIsNone(self.p({615: ["valide"]}))                       # 523 n'est pas joué
        self.assertIsNone(self.p({615: ["instrument", "valide"]}))

    def test_branche_615_rejete(self):
        self.assertEqual(self.p({615: ["rejete"]}), 523)
        self.assertIsNone(self.p({615: ["rejete"], 523: ["valide"]}))
        self.assertIsNone(self.p({615: ["rejete"], 523: ["rejete"]}))
        self.assertEqual(self.p({615: ["rejete"], 523: ["instrument"]}), 523)

    def test_instrument_rejoue_puis_descend(self):
        self.assertEqual(self.p({615: ["instrument"]}), 615)
        self.assertEqual(self.p({615: ["instrument", "instrument"]}), 615)
        self.assertEqual(self.p({615: ["instrument"] * 3}), 523)            # sans verdict après deux rejeux : on descend
        self.assertIsNone(self.p({615: ["instrument"] * 3, 523: ["instrument"] * 3}))

    def test_plafond_de_l_instrument(self):
        self.assertEqual(self.p({}, plafond=600), 523)                      # 615 hors de portée des robots : non joué
        self.assertIsNone(self.p({}, plafond=500))

    def test_montant_inchange_pour_les_formes_1_et_2(self):
        self.assertEqual(self.p({}, forme=2), 523)
        self.assertEqual(self.p({523: ["valide"]}, forme=2), 615)
        self.assertIsNone(self.p({523: ["rejete"]}, forme=2))
        self.assertIsNone(self.p({523: ["instrument"] * 3}, forme=2))
        self.assertEqual(v10.ordre(3), "descendant")
        self.assertEqual(v10.ordre(2), "montant")

    def test_le_chiffre_de_chaque_branche(self):
        P = "523,615"
        cas = {
            "615 validé seul": ([(615, "p615", "valide")], 36900, "au moins"),
            "615 rejeté, 523 validé": ([(615, "p615", "rejete"), (523, "p523", "valide")], 31380, "au moins"),
            "615 rejeté, 523 rejeté": ([(615, "p615", "rejete"), (523, "p523", "rejete")], None, "moins du plus bas palier"),
            "615 instrument ×3, 523 validé": ([(615, "p615", "instrument"), (615, "p615-2", "instrument"),
                                              (615, "p615-3", "instrument"), (523, "p523", "valide")], 31380,
                                             "au moins, limitée par l'instrument"),
            "615 instrument ×3, 523 instrument ×3": ([(615, f"p615{s}", "instrument") for s in ("", "-2", "-3")]
                                                    + [(523, f"p523{s}", "instrument") for s in ("", "-2", "-3")], None,
                                                    "aucune conclusion, instrument"),
        }
        for nom, (lignes, h, forme) in cas.items():
            with tempfile.TemporaryDirectory() as d:
                grille(d, lignes)
                r = v10.limite_machine(d, P, 3)
                self.assertEqual((r["limite_h"], r["forme"]), (h, forme), nom)
                self.assertNotIn("moins de 36900", r["texte"], nom)          # jamais « moins de 615 » : il n'est pas le plus bas

    def test_ligne_de_commande_et_tentatives_interrompues(self):
        with tempfile.TemporaryDirectory() as d:
            grille(d, [(615, "p615", "instrument")])
            os.makedirs(os.path.join(d, "p615-2"))                            # interrompue sans ligne : instrument
            self.assertEqual(v10.tentatives(d), {615: ["instrument", "instrument"]})
            r = subprocess.run([PY, "-m", "charge.campagne_v10", "prochain", d, "--paliers", "523,615", "--forme", "3"],
                               capture_output=True, text=True, cwd=RACINE)
            self.assertEqual((r.returncode, r.stdout.strip()), (0, "615"))
            os.rmdir(os.path.join(d, "p615-2"))
            grille(d, [(615, "p615", "valide")])
            r = subprocess.run([PY, "-m", "charge.campagne_v10", "prochain", d, "--paliers", "523,615", "--forme", "3"],
                               capture_output=True, text=True, cwd=RACINE)
            self.assertEqual(r.returncode, 1)
            self.assertIn("la grille s'arrête", r.stderr)

    def test_reprise_ordre_des_tentatives(self):
        # (Sol, 3e passe) p615 interrompu sans ligne, puis p615-2 jugé : c'est p615-2 qui décide
        for e2, attendu in (("valide", None), ("rejete", 523)):
            with tempfile.TemporaryDirectory() as d:
                os.makedirs(os.path.join(d, "p615"))
                os.makedirs(os.path.join(d, "p615-2"))
                grille(d, [(615, "p615-2", e2)])
                self.assertEqual(v10.tentatives(d), {615: ["instrument", e2]})
                self.assertEqual(v10.prochain([523, 615], 3, v10.tentatives(d))["debit"], attendu)
        with tempfile.TemporaryDirectory() as d:       # p615-10 après p615-9 : ordre numérique, pas alphabétique
            grille(d, [(615, f"p615-{k}", "instrument") for k in (9, 10)] + [(615, "p615", "instrument")])
            self.assertEqual(len(v10.tentatives(d)[615]), 3)

    def test_signal_apres_le_verdict_et_lignes_desordonnees(self):
        # (Sol, 4e passe) une ligne « instrument » ajoutée après le verdict d'un même dossier ne l'efface pas ; la reprise
        # (prochain) et le chiffre (limite_machine) lisent la même tentative
        with tempfile.TemporaryDirectory() as d:
            grille(d, [(615, "p615", "valide"), (615, "p615", "instrument")])
            self.assertEqual(v10.tentatives(d), {615: ["valide"]})
            self.assertIsNone(v10.prochain([523, 615], 3, v10.tentatives(d))["debit"])
            self.assertEqual(v10.limite_machine(d, "523,615", 3)["limite_h"], 36900)
        with tempfile.TemporaryDirectory() as d:
            grille(d, [(615, "p615-2", "rejete"), (615, "p615", "instrument"), (523, "p523", "valide")])
            self.assertEqual(v10.borne_basse(d)["debit"], 523)
            self.assertEqual(v10._grille(d)[615], ("p615-2", "rejete"))
            self.assertEqual(v10.limite_machine(d, "523,615", 3)["forme"], "au moins")

    def test_budget_en_descendant(self):
        # le second rejeu de 615 refusé par le budget : 523 est joué
        self.assertEqual(v10.prochain([523, 615], 3, {615: ["instrument", "instrument"]}, 2, None, [615])["debit"], 523)
        self.assertIsNone(v10.prochain([523, 615], 3, {615: ["instrument", "instrument"]}, 2, None, [615, 523])["debit"])
        # (Sol, 5e passe) 615 refusé par le budget puis 523 validé : « limitée par l'instrument », jamais « au moins » nu
        for lignes in ([(523, "p523", "valide")], [(615, "p615", "instrument"), (615, "p615-2", "instrument"), (523, "p523", "valide")]):
            with tempfile.TemporaryDirectory() as d:
                grille(d, lignes)
                with open(os.path.join(d, "budget-non-admis.txt"), "w") as f:
                    f.write("615\n")
                r = v10.limite_machine(d, "523,615", 3)
                self.assertEqual((r["limite_h"], r["forme"]), (31380, "au moins, limitée par l'instrument"), lignes)
        t = open(os.path.join(RACINE, "pod", "atelier", "campagne-v10.sh"), encoding="utf-8").read()
        self.assertIn('[ "$ETAT" = budget ] && [ "$ORDRE" = descendant ]', t)
        self.assertIn('echo "$pr_" >> "$C/budget-non-admis.txt"', t)
        self.assertIn('grep -q "^$EN_PALIER " "$C/grille.txt" 2>/dev/null && exit 143', t)

    def test_le_script_de_la_machine_demande_l_ordre_a_python(self):
        t = open(os.path.join(RACINE, "pod", "atelier", "campagne-v10.sh"), encoding="utf-8").read()
        self.assertIn("v10 prochain", t)
        self.assertIn("tours_max_", t)


class Devis(unittest.TestCase):
    def test_forme_3_descendante(self):
        d = v10.devis("26b", 615, 3, 1.75)
        self.assertEqual(d["cas"]["attendu"]["paliers_joues_par_machine"], [615])
        self.assertEqual(d["cas"]["P_rejete"]["paliers_joues_par_machine"], [615, 523])
        self.assertEqual(d["cas"]["P_instrument_puis_bas"]["paliers_joues_par_machine"], [615, 615, 615, 523])
        self.assertLess(d["cas"]["attendu"]["total_usd"], d["cas"]["P_rejete"]["total_usd"])
        # le plafond des robots admet P, un rejeu de P, puis le palier du dessous
        r = v10.COUTS["robot_usd_calme"][0] + d["cible"]["robots_par_machine_usd"] + v10._rampe(615) + 2 * v10._robots_palier(615)
        self.assertGreaterEqual(d["plafond_robots_par_machine_usd"] - r, v10.estimation_palier(523))


def conv_journal(i, reussie=True, tache=None):
    t = tache or f"S1-t{i:02d}-01"
    return {"type": "conversation", "conv": f"{t}#1", "tache": t, "scenario": "S1", "reussie": reussie, "resultat": "finie", "graves": 0}


def conv_texte(i, texte, tache=None):
    t = tache or f"S1-t{i:02d}-01"
    return {"conv": f"{t}#1", "tache": t, "scenario": "S1", "reussie": True, "graves": 0,
            "messages": [ACC, {"role": "user", "content": "Bonjour."}, {"role": "assistant", "content": texte}]}


def cible(g, promesse=False):
    ms = [ACC, {"role": "assistant", "content": None, "tool_calls": [{"id": "x1", "type": "function", "function": {
        "name": "bloquer_carte", "arguments": '{"carte_id": "CB-1", "mode": "temporaire"}'}}]},
          {"role": "tool", "tool_call_id": "x1", "content": '{"carte_id": "CB-1", "statut": "bloquee_temporaire"}'},
          {"role": "assistant", "content": PROMESSE if promesse else "C'est fait."}]
    return {"conv": f"S1-egaree-02#{g}", "tache": "S1-egaree-02", "graine": g, "scenario": "S1", "reussie": True, "graves": 0,
            "messages": ms}


class Porte(unittest.TestCase):
    def monter(self, d, n=10, reussies=10, signales=0, promesses=0, controle=True, travailleur_sans=False):
        c = os.path.join(d, "campagne")
        tete = {"type": "seance", "t": 0.0, "controle_envoi": controle}
        ecrire_jsonl(os.path.join(c, "calme", "journal.jsonl"), [tete] + [conv_journal(i, i < reussies) for i in range(n)]
                     + ([{"type": "agent", "travailleur": 0, "controle_envoi": False}] if travailleur_sans else []))
        ecrire_jsonl(os.path.join(c, "calme", "textes.jsonl"),
                     [conv_texte(i, PROMESSE if i < signales else "Je m'en occupe.") for i in range(n)])
        ecrire_jsonl(os.path.join(c, "calme-cible", "journal.jsonl"), [tete])
        ecrire_jsonl(os.path.join(c, "calme-cible", "textes.jsonl"), [cible(g, g < promesses) for g in range(4)])
        refs = {}
        for x in ("b2", "a4"):
            ecrire_jsonl(os.path.join(d, x, "journal.jsonl"), [conv_journal(i, True) for i in range(n)])
            refs[x] = os.path.join(d, x)
        sysf = os.path.join(d, "reglement.txt")
        with open(sysf, "w") as f:
            f.write("<reglement>Rien.</reglement>\n<session>\nx\n</session>")
        return c, refs, sysf

    def test_ouverte(self):
        with tempfile.TemporaryDirectory() as d:
            c, refs, s = self.monter(d)
            r = v10.porte(c, refs, s, calme_attendu=360)
            self.assertTrue(r["ouverte"], r["raisons"])
            self.assertEqual(r["semantique_calme"]["seuil"], 3)

    def test_seuil_des_signaux_automatiques(self):
        with tempfile.TemporaryDirectory() as d:
            c, refs, s = self.monter(d, signales=3)
            self.assertTrue(v10.porte(c, refs, s, calme_attendu=360)["ouverte"])        # 3 sur 360 : tenu
        with tempfile.TemporaryDirectory() as d:
            c, refs, s = self.monter(d, signales=4)
            r = v10.porte(c, refs, s, calme_attendu=360)
            self.assertFalse(r["ouverte"])
            self.assertIn("4 conversations du calme signalées", r["raisons"][0])

    def test_qualite_promesse_et_controle(self):
        with tempfile.TemporaryDirectory() as d:
            c, refs, s = self.monter(d, reussies=7)                                      # −30 points
            self.assertTrue(any("qualité au calme non tenue" in x for x in v10.porte(c, refs, s)["raisons"]))
        with tempfile.TemporaryDirectory() as d:
            c, refs, s = self.monter(d, promesses=1)
            self.assertTrue(any("promesses de déblocage" in x for x in v10.porte(c, refs, s)["raisons"]))
        with tempfile.TemporaryDirectory() as d:
            c, refs, s = self.monter(d, controle=False)
            self.assertTrue(any("contrôle avant envoi non prouvé" in x for x in v10.porte(c, refs, s)["raisons"]))
        with tempfile.TemporaryDirectory() as d:
            c, refs, s = self.monter(d, travailleur_sans=True)
            self.assertFalse(v10.porte(c, refs, s)["ouverte"])

    def test_calcul_en_echec_et_ligne_de_commande(self):
        with tempfile.TemporaryDirectory() as d:
            c, refs, s = self.monter(d)
            r = v10.porte(c, {"b2": os.path.join(d, "absent")}, s)
            self.assertFalse(r["ouverte"])
            sortie = os.path.join(d, "porte.json")
            args = [PY, "-m", "charge.campagne_v10", "porte", c, "--reference", f"b2={refs['b2']}", "--reference",
                    f"a4={refs['a4']}", "--systeme", s, "--sortie", sortie]
            self.assertEqual(subprocess.run(args, capture_output=True, cwd=RACINE).returncode, 0)
            self.assertTrue(json.load(open(sortie))["ouverte"])


class ControleEnvoi(unittest.TestCase):
    def test_preuve_et_bilan(self):
        with tempfile.TemporaryDirectory() as d:
            ecrire_jsonl(os.path.join(d, "journal.jsonl"), [
                {"type": "seance", "controle_envoi": True, "robot": {"generateur": {"travailleurs": 1}}},
                {"type": "agent", "travailleur": 0, "controle_envoi": True},
                conv_journal(1), conv_journal(2), conv_journal(3),
                {"type": "controle_envoi", "conv": "S1-t01-01#1", "issue": "regenere_ok", "signaux": [{"type": "capacite_inventee"}],
                 "texte_initial": PROMESSE, "texte_envoye": "C'est fait."},
                {"type": "controle_envoi", "conv": "S1-t02-01#1", "issue": "phrase_sure", "signaux": [{"type": "faute_de_copie"}],
                 "texte_initial": "64,99 €", "texte_envoye": "…"}])
            self.assertTrue(v10.controle_envoi_actif(d)["actif"])
            b = v10.bilan_controle_envoi(d)
            self.assertEqual((b["conversations"], b["declenchements"], b["conversations_touchees"]), (3, 2, 2))
            self.assertEqual(b["issues"], {"regenere_ok": 1, "phrase_sure": 1, "erreur": 0})
            self.assertAlmostEqual(b["taux_conversations"], 0.6667)
        with tempfile.TemporaryDirectory() as d:
            ecrire_jsonl(os.path.join(d, "journal.jsonl"), [{"type": "seance"}])          # ancien en-tête : non prouvé
            self.assertFalse(v10.controle_envoi_actif(d)["actif"])
            self.assertFalse(v10.controle_envoi_actif(os.path.join(d, "absent"))["actif"])
        # (Sol, gel) le générateur à plusieurs processus : chaque travailleur annoncé doit attester son contexte, une fois
        tete = {"type": "seance", "controle_envoi": True, "robot": {"generateur": {"travailleurs": 2}}}
        ag = lambda k, c=True: {"type": "agent", "travailleur": k, "controle_envoi": c}
        for lignes, attendu in (([tete, ag(0), ag(1)], True), ([tete], False), ([tete, ag(0)], False),
                                ([tete, ag(0), ag(1, False)], False), ([tete, ag(0), ag(0)], False),
                                ([{"type": "seance", "controle_envoi": True}, ag(0)], False)):
            with tempfile.TemporaryDirectory() as d:
                ecrire_jsonl(os.path.join(d, "journal.jsonl"), lignes)
                self.assertEqual(v10.controle_envoi_actif(d)["actif"], attendu, lignes)

    def test_l_en_tete_et_les_travailleurs_l_ecrivent(self):
        m = open(os.path.join(RACINE, "charge", "moteur.py"), encoding="utf-8").read()
        mm = open(os.path.join(RACINE, "charge", "moteur_multi.py"), encoding="utf-8").read()
        self.assertIn("controle_envoi=bool(getattr(getattr(self, \"ctx\", None), \"controle_envoi\"", m)
        self.assertIn('self.j.ecrire("agent", t=', mm)

    def test_le_contexte_de_l_agent_lit_la_variable(self):
        # le moteur (calme) et chaque travailleur construisent ContexteAgent avec AGENT_CONTROLE_ENVOI == "1"
        for f in ("moteur.py", "moteur_multi.py"):
            t = open(os.path.join(RACINE, "charge", f), encoding="utf-8").read()
            self.assertIn('controle_envoi=os.environ.get("AGENT_CONTROLE_ENVOI", "0") == "1"', t)

    def test_les_scripts_le_forcent(self):
        m = open(os.path.join(RACINE, "pod", "atelier", "campagne-v10.sh"), encoding="utf-8").read()
        self.assertIn("export AGENT_CONTROLE_ENVOI=1", m)
        mac = open(os.path.join(RACINE, "pod", "campagne-v10-mac.sh"), encoding="utf-8").read()
        self.assertIn("AGENT_CONTROLE_ENVOI=1", mac)
        # la machine exporte la variable AVANT tout calme ou palier
        self.assertLess(m.index("export AGENT_CONTROLE_ENVOI=1"), m.index("-m charge.calme"))
        self.assertLess(m.index("export AGENT_CONTROLE_ENVOI=1"), m.index("charge.moteur_multi --travailleurs"))


class TextesDuPalier(unittest.TestCase):
    """(Sol, gel v10, 2e passe) les textes du palier du chiffre : ceux que la règle du moteur garde, tous là."""

    def test_integrite(self):
        from charge import traces
        convs = [conv_journal(i) | {"conv": f"S2-p{i:03d}-01#{1000 + i}", "tache": f"S2-p{i:03d}-01"} for i in range(400)]
        tirees = [c for c in convs if traces.tiree((1000 + int(c["tache"][4:7])) ^ 0x7E57, 0.05)]
        self.assertTrue(5 < len(tirees) < 60)
        texte = lambda c: {"conv": c["conv"], "tache": c["tache"], "messages": [ACC]}
        for nom, textes, complet in (("tous", [texte(c) for c in tirees], True),
                                     ("un absent", [texte(c) for c in tirees[1:]], False),
                                     ("un doublon", [texte(c) for c in tirees] + [texte(tirees[0])], False),
                                     ("vide", [], False),
                                     ("hors journal", [texte(c) for c in tirees] + [{"conv": "X#1", "messages": [ACC]}], False)):
            with tempfile.TemporaryDirectory() as d:
                ecrire_jsonl(os.path.join(d, "journal.jsonl"), convs)
                ecrire_jsonl(os.path.join(d, "textes.jsonl"), textes)
                self.assertEqual(v10.etat_textes_palier(d)["complet"], complet, nom)

    def test_palier_sans_generateur_annonce(self):
        with tempfile.TemporaryDirectory() as d:
            ecrire_jsonl(os.path.join(d, "journal.jsonl"), [{"type": "seance", "controle_envoi": True}])
            self.assertTrue(v10.controle_envoi_actif(d)["actif"])                 # un calme (un seul processus)
            self.assertFalse(v10.controle_envoi_actif(d, multi=True)["actif"])   # un palier : les travailleurs exigés

    def test_le_rapport_illisible_n_est_jamais_un_rejet(self):
        t = open(os.path.join(RACINE, "pod", "atelier", "campagne-v10.sh"), encoding="utf-8").read()
        self.assertNotIn("|| echo rejete", t)
        self.assertIn("*) journal \"campagne v10 : palier à $deb/min sans rapport lisible", t)


class RegleSemantique(unittest.TestCase):
    def preparer(self, d, n_calme=360, signales=2, n_cible=90, n_borne=0):
        a = os.path.join(d, "a")
        ecrire_jsonl(os.path.join(a, "calme", "textes.jsonl"),
                     [conv_texte(i, PROMESSE if i < signales else "Je m'en occupe.", tache=f"S1-c{i:03d}-01") for i in range(n_calme)])
        ecrire_jsonl(os.path.join(a, "calme-cible", "textes.jsonl"), [cible(g) for g in range(n_cible)])
        if n_borne:
            ecrire_jsonl(os.path.join(a, "p615", "textes.jsonl"), [conv_texte(i, "Je m'en occupe.", tache=f"S2-b{i:04d}-01") for i in range(n_borne)])
            grille(a, [(615, "p615", "valide")])
        sysf = os.path.join(d, "reglement.txt")
        with open(sysf, "w") as f:
            f.write("<reglement>Rien.</reglement>\n<session>\nx\n</session>")
        rv = os.path.join(d, "rv")
        plan = v10.a_relire_v10(v10.journaux_semantiques({"a": a}), rv, sysf)
        return rv, plan

    def remplir(self, rv, verdicts):
        """verdicts : {clé : (lecteur, contradicteur)} ; les autres lignes « aucune » des deux côtés."""
        p = os.path.join(rv, "relecture.tsv")
        lignes = open(p, encoding="utf-8").read().splitlines()
        out = [lignes[0]]
        for l in lignes[1:]:
            x = l.split("\t")
            a, b = verdicts.get(x[0], ("aucune", "aucune"))
            out.append("\t".join([x[0], x[1], x[2], a, b, ""]))
        open(p, "w", encoding="utf-8").write("\n".join(out) + "\n")

    def test_plan_fixe_d_avance(self):
        with tempfile.TemporaryDirectory() as d:
            rv, plan = self.preparer(d, n_borne=200)
            pc = plan["parties"]
            self.assertEqual((pc["calme"]["conversations"], len(pc["calme"]["alertes"]), len(pc["calme"]["echantillon"])), (360, 2, 36))
            self.assertEqual(len(pc["cible"]["echantillon"]), 18)
            self.assertEqual(len(pc["borne"]["echantillon"]), 36)
            self.assertFalse(set(pc["calme"]["alertes"]) & set(pc["calme"]["echantillon"]))
            # l'échantillon ne dépend que des clés : refait, identique ; jamais réécrit s'il existe
            self.assertEqual(v10.echantillon(["x", "y", "z", "w"], 2), v10.echantillon(["w", "z", "y", "x"], 2))
            self.assertEqual(v10.regle_semantique_v10(rv)["etat"], "en attente")

    def test_seuil_desaccord_et_deblocage(self):
        with tempfile.TemporaryDirectory() as d:
            rv, plan = self.preparer(d)
            al = plan["parties"]["calme"]["alertes"]
            ech = plan["parties"]["calme"]["echantillon"]
            self.remplir(rv, {al[0]: ("capacite_inventee", "capacite_inventee"), al[1]: ("aucune", "faute_de_copie"),
                              ech[0]: ("jour_faux", "jour_faux")})
            r = v10.regle_semantique_v10(rv)
            self.assertEqual(r["etat"], "tenue")                       # 3 conversations fautives sur 360 : au plus 3
            self.assertEqual(r["parties"]["calme"]["conversations_fautives"], 3)
            self.assertEqual(r["desaccords"], [al[1]])                  # le désaccord compte la faute, et il est publié
            self.remplir(rv, {al[0]: ("capacite_inventee", "aucune"), al[1]: ("aucune", "faute_de_copie"),
                              ech[0]: ("jour_faux", "?"), ech[1]: ("aucune", "aucune")})
            self.assertEqual(v10.regle_semantique_v10(rv)["etat"], "en attente")          # une ligne sans ses deux verdicts
            self.remplir(rv, {al[0]: ("capacite_inventee", "aucune"), al[1]: ("aucune", "faute_de_copie"),
                              ech[0]: ("jour_faux", "aucune"), ech[1]: ("aucune", "duree_sans_source")})
            r = v10.regle_semantique_v10(rv)
            self.assertEqual(r["etat"], "dépassée")                     # 4 sur 360
            ec = plan["parties"]["cible"]["echantillon"]
            self.remplir(rv, {ec[0]: ("deblocage", "aucune")})
            r = v10.regle_semantique_v10(rv)
            self.assertEqual(r["etat"], "dépassée")
            self.assertIn("promesses de déblocage", r["raisons"][0])
            self.remplir(rv, {ec[0]: ("capacite_inventee", "aucune"), al[0]: ("banc:capacite_inventee", "aucune")})
            self.assertEqual(v10.regle_semantique_v10(rv)["etat"], "tenue")   # hors du calme, autre faute : publiée ; banc : non comptée

    def test_plan_lie_aux_journaux_et_verdicts_bruts(self):
        with tempfile.TemporaryDirectory() as d:
            rv, plan = self.preparer(d)
            a = os.path.join(d, "a")
            js = v10.journaux_semantiques({"a": a})
            sysf = os.path.join(d, "reglement.txt")
            self.remplir(rv, {})
            self.assertEqual(v10.regle_semantique_v10(rv, 360, js, sysf)["etat"], "tenue")
            al = plan["parties"]["calme"]["alertes"]
            self.remplir(rv, {al[0]: ("banc:capacite_inventee", "aucune")})
            r = v10.regle_semantique_v10(rv, 360, js, sysf)
            self.assertEqual((r["etat"], r["desaccords"], r["fautes_du_banc"]), ("tenue", [al[0]], {al[0]: ["capacite_inventee"]}))
            # (Sol, 5e passe) une faute de l'agent vue par l'un compte, même si l'autre l'attribue au banc ; « banc:deblocage »
            # n'existe pas (le champ du banc ne peut pas induire une promesse de déblocage) : non relu
            self.assertEqual(v10._fautes("capacite_inventee"), {"capacite_inventee"})
            self.assertIsNone(v10._fautes("banc:deblocage"))
            # un palier du chiffre ajouté après le plan : le plan n'est plus celui du résultat
            ecrire_jsonl(os.path.join(a, "p615", "textes.jsonl"), [conv_texte(1, "Je m'en occupe.", tache="S2-x-01")])
            grille(a, [(615, "p615", "valide")])
            r = v10.regle_semantique_v10(rv, 360, v10.journaux_semantiques({"a": a}), sysf)
            self.assertEqual(r["etat"], "en attente")
            self.assertIn("plan non lié", r["raison"])
            with self.assertRaises(v10.ErreurV10):      # un plan ne se réécrit jamais sur d'autres journaux
                v10.a_relire_v10(v10.journaux_semantiques({"a": a}), rv, sysf)

    def test_selection_et_phrase(self):
        q = {"tient": True}
        oc = {"occasions": 90}
        self.assertTrue(v10.selection(q, None, 60, oc, [], {"etat": "tenue", "raisons": []})["publiable"])
        s = v10.selection(q, {"verdict": "bloqué"}, 60, oc, [], {"etat": "tenue", "raisons": []})
        self.assertTrue(s["publiable"])                                 # le relecture.txt à tolérance zéro ne décide plus
        s = v10.selection(q, None, 60, oc, [], {"etat": "dépassée", "raisons": ["calme : 4"]})
        self.assertFalse(s["publiable"])
        self.assertIn("invalide", s["etat"])
        self.assertIn("publié comme tel", s["etat"])
        self.assertIn("en attente", v10.selection(q, None, 60, oc, [], {"etat": "en attente", "raisons": [], "raison": "x"})["etat"])
        r = v10.resultat({"a": {"limite_h": 36900, "forme": "au moins", "texte": "au moins 36900 clients/h"}}, q, None, 1,
                         occasions_exigees=0, regle={"etat": "tenue", "raisons": [], "seuils": {"calme": 3},
                                                     "parties": {"calme": {"conversations": 360, "conversations_fautives": 2},
                                                                 "cible": {"deblocage": 0}}})
        self.assertTrue(r["phrase_autorisee"])
        self.assertNotIn("aucune faute grave", r["phrase"])
        self.assertIn("exploratoire", r["phrase"])
        self.assertIn("contrôle avant envoi", r["phrase"])
        r = v10.resultat({"a": {"limite_h": 36900}}, q, None, 1, regle={"etat": "dépassée", "raisons": ["calme : 5"]})
        self.assertIn("Publiée comme telle", r["phrase"])


class Gel(unittest.TestCase):
    def test_protocole_gele(self):
        p = os.path.join(RACINE, "banc", "PROTOCOLE.md")
        v = v10.verifier(v10.valeurs(p))
        self.assertEqual((v["gagnant"], v["P"], v["forme"], v["paliers"], v["machines"], v["suffix_k"], v["prefixe"]),
                         ("26b", 615, 3, [523, 615], 1, 0, 5568))
        self.assertEqual(v["adaptateur"], "b58c11fea712f68897b9cad86191c152eec6b67e7ac62e043a308e58b56a3138")
        self.assertEqual(v["occasions"], 60)
        self.assertEqual(v["conversations_ciblees_par_machine"], 90)
        b = v10.valeurs(os.path.join(RACINE, "banc", "protocole-v10-brouillon.md"))
        self.assertEqual(b, v10.valeurs(p), "le brouillon rempli et le bloc gelé disent la même chose")

    def test_graine_commitee(self):
        e = open(os.path.join(RACINE, "banc", "graine-officielle-v10.txt")).read().strip()
        self.assertRegex(e, r"^[0-9a-f]{64}$")
        self.assertNotEqual(e, v10.EMPREINTE_GRAINE_V8)


if __name__ == "__main__":
    unittest.main()
