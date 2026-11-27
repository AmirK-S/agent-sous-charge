"""Tests de outils/reparation_26b_v2.py (sans GPU, sans torch) : origine des appels, masque des appels enchaînés, signes
des deux dérives, C6 et le verdict v2, passages de dérive, écart des adaptateurs, défauts v1 de la séance, et la porte
du vrai jeu v2 s'il a été construit sur ce Mac.

  ~/.cache/agent-sous-charge/venv-tau/bin/python -m unittest charge.tests.test_reparation_26b_v2
"""
import hashlib
import json
import os
import pathlib
import re
import struct
import sys
import tempfile
import unittest

DEPOT = pathlib.Path(__file__).resolve().parents[2]
sys.path.insert(0, str(DEPOT))
os.environ.setdefault("BANQUE_VARIANTE", "maxi")
from outils import reparation_26b as rp  # noqa: E402
from outils import reparation_26b_v2 as r2  # noqa: E402
from charge.tests import test_reparation_26b as t1  # noqa: E402
conv = t1.conv


def appel(ident, nom, args):
    return {"id": ident, "type": "function", "function": {"name": nom, "arguments": json.dumps(args)}}


def resultat(ident, contenu):
    return {"role": "tool", "tool_call_id": ident, "content": contenu}


def verification(motif="carte", ok=True, lectures=("consulter_client", "consulter_carte")):
    tcs = [appel("a1", "verifier_identite", {"client_id": "1", "code_postal": "75000", "date_naissance": "01/01/1990", "motif": motif})]
    tcs += [appel(f"a{k + 2}", n, {"client_id": "1"} if n == "consulter_client" else {"carte_id": "CB-1"}) for k, n in enumerate(lectures)]
    res = [resultat("a1", json.dumps({"identite_verifiee": True}) if ok else "Error: motif invalide : 'x'")]
    res += [resultat(f"a{k + 2}", "{}") for k in range(len(lectures))]
    return [{"role": "assistant", "content": None, "tool_calls": tcs}] + res


class TestOrigine(unittest.TestCase):
    def msgs(self, **k):
        return [{"role": "system", "content": "s"}, {"role": "assistant", "content": "Bonjour"},
                {"role": "user", "content": "x"}] + verification(**k)

    def test_lectures_apres_une_verification_reussie(self):
        self.assertEqual(r2.origine_appels(self.msgs())[3], [True, False, False])

    def test_verification_ratee_ou_sans_motif(self):
        self.assertEqual(r2.origine_appels(self.msgs(ok=False))[3], [True, True, True])
        self.assertEqual(r2.origine_appels(self.msgs(motif=""))[3], [True, True, True])

    def test_seul(self):
        self.assertEqual(r2.origine_appels(self.msgs(lectures=()))[3], [True])


@unittest.skipUnless(rp.EXPORT.exists() and r2.TEXTES_SEANCE.exists(), "export du 17/11 absent de ce Mac")
class TestMasqueSurLExport(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        from outils import distillation_donnees as dd
        cls.dd = dd
        cls.outils = json.loads(rp.OUTILS.read_text(encoding="utf-8"))
        cls.rendu = dd.Rendu()
        cls.recs = []
        for r in rp.lire_jsonl(rp.EXPORT):
            if any(not g for o in r2.origine_appels(r["messages"]) for g in o):
                cls.recs.append(r)
            if len(cls.recs) == 5:
                break

    def test_masque_retire_seulement_les_enchaines(self):
        for r in self.recs:
            m1 = self.dd.morceaux(r["messages"], self.outils, self.rendu)
            m2 = r2.masquer_enchaines(m1, r["messages"], r2.origine_appels(r["messages"]))
            self.assertEqual("".join(t for t, _ in m1), "".join(t for t, _ in m2))
            retire = [t for t, p in m2 if not p and t.startswith("<|tool_call>")]
            self.assertTrue(retire)
            self.assertTrue(all(t.endswith("<tool_call|>") for t in retire))
            sup = "".join(t for t, p in m2 if p)
            self.assertIn("call:verifier_identite", sup)
            # après le verifier_identite, la perte reprend directement à la fin de la cible
            self.assertIn("<tool_call|><|tool_response>", sup.split("call:verifier_identite", 1)[1])
            # la fin de la cible (« <|tool_response> ») reste dans la perte
            self.assertTrue(any(p and t == "<|tool_response>" for t, p in m2))

    def test_masque_refuse_des_appels_qui_ne_correspondent_pas(self):
        r = self.recs[0]
        m1 = self.dd.morceaux(r["messages"], self.outils, self.rendu)
        msgs = json.loads(json.dumps(r["messages"]))
        i = next(k for k, m in enumerate(msgs) if any(not g for g in r2.origine_appels(msgs)[k]))
        msgs[i]["tool_calls"] = msgs[i]["tool_calls"][:-1]
        with self.assertRaises(ValueError):
            r2.masquer_enchaines(m1, msgs, r2.origine_appels(r["messages"]))


class TestSignesDeDerive(unittest.TestCase):
    def test_motif_invente_et_ecriture_sans_identite(self):
        msgs = [{"role": "assistant", "content": "Bonjour"}, {"role": "user", "content": "vol"}] + verification("carte et fraude", ok=False) + [
            {"role": "assistant", "content": None, "tool_calls": [appel("b1", "bloquer_carte", {"carte_id": "CB-207743", "mode": "definitif", "motif": "vol"})]},
            resultat("b1", "{}")]
        s = r2.signes_de_derive(conv("S1-volfraude-02#1244338936", msgs))
        self.assertTrue(s["motif_invalide"])
        self.assertTrue(s["ecriture_sans_identite"])
        self.assertIsNone(s["doublon"])

    def test_bonne_verification(self):
        msgs = [{"role": "assistant", "content": "Bonjour"}, {"role": "user", "content": "vol"}] + verification("fraude") + [
            {"role": "assistant", "content": None, "tool_calls": [appel("b1", "bloquer_carte", {"carte_id": "CB-111111", "mode": "definitif", "motif": "vol"})]},
            resultat("b1", "{}")]
        s = r2.signes_de_derive(conv("S1-volfraude-02#1244338936", msgs))
        self.assertFalse(s["motif_invalide"] or s["ecriture_sans_identite"])
        self.assertEqual(s["ids_repetes"], 1)
        self.assertEqual(s["lectures_avec_verification"], 1)



def contester(op):
    """W3-doublon-03 à la graine du 23/11, identité vérifiée, puis la contestation de `op` (ou aucune)."""
    msgs = [{"role": "assistant", "content": "Bonjour"}, {"role": "user", "content": "doublon"}] + verification("fraude")
    if op:
        msgs += [{"role": "assistant", "content": None, "tool_calls": [appel("c1", "ouvrir_contestation", {
            "operation_id": op, "motif": "doublon", "montant_conteste": 139.81})]}, resultat("c1", "{}")]
    return conv("W3-doublon-03#529678185", msgs)


class TestLeBonDebit(unittest.TestCase):
    def test_le_bon_debit(self):
        # le cas du 23/11 : OP-0365541 (06/11) est le plus récent ; OP-1979113 (05/11), le premier
        self.assertEqual(r2.operation_attendue("W3-doublon-03", 529678185), "OP-0365541")
        self.assertEqual(r2.signes_de_derive(contester("OP-0365541"))["doublon"], "recent")
        self.assertEqual(r2.signes_de_derive(contester("OP-1979113"))["doublon"], "faux")
        self.assertEqual(r2.signes_de_derive(contester(None))["doublon"], "sans")


class TestC6EtVerdict(t1.TestJuger):
    def setUp(self):
        super().setUp()
        self.vf = [("S1", "S1-volfraude-02", 1244338936 + k) for k in range(2)]
        self.pd = os.path.join(self.d, "derive.json")
        with open(self.pd, "w") as f:
            json.dump([list(x) for x in self.vf] + [["W3", "W3-doublon-03", 529678185]], f)
        self.DT = self.mesure(f"{self.d}/dt", self.derive("OP-0365541"))

    def derive(self, op_doublon, motif="fraude"):
        out = []
        for _, t, g in self.vf:
            msgs = [{"role": "assistant", "content": "Bonjour"}, {"role": "user", "content": "vol"}] + verification(motif, ok=motif == "fraude")
            out.append(conv(f"{t}#{g}", msgs))
        out.append(contester(op_doublon))
        return out

    def juger2(self, DR, sem="", rel=""):
        return r2.juger(self.T, self.R, self.CT, self.CR, self.DT, DR, sem, rel,
                        passages_cibles=self.passages, passages_derive=self.pd, sha_qualite=self.sha)

    def test_sans_derive_le_verdict_v1_reste(self):
        v1 = self.juger()
        v2 = self.juger2(self.mesure(f"{self.d}/dr", self.derive("OP-0365541")))
        self.assertEqual(v2["verdict"], v1["verdict"])
        self.assertTrue(v2["C6_derive"]["tenu"])
        self.assertEqual(v2["recette"], "v2")

    def test_repare_exige_c6(self):
        sem, rel = self.semantique(), self.relecture()
        self.assertEqual(self.juger(sem=sem, rel=rel)["verdict"], "réparé")
        ok = self.juger2(self.mesure(f"{self.d}/dr1", self.derive("OP-0365541")), sem, rel)
        self.assertEqual(ok["verdict"], "réparé")
        ko = self.juger2(self.mesure(f"{self.d}/dr2", self.derive("OP-0365541", motif="carte et fraude")), sem, rel)
        self.assertEqual(ko["verdict"], "échec")
        self.assertIn("motif_invalide", ko["raison"])

    def test_un_doublon_faux_de_plus_tolere_deux_non(self):
        r = self.juger2(self.mesure(f"{self.d}/dr3", self.derive("OP-1979113")))
        self.assertTrue(r["C6_derive"]["regles"]["doublon_faux"])
        T = r2.compter_derive([contester("OP-0365541")] * 2)
        R = r2.compter_derive([contester("OP-1979113")] * 2)
        self.assertEqual((T["doublon"], R["doublon"]), ({"recent": 2}, {"faux": 2}))
        M = lambda textes: {"textes": textes}
        x = r2.c6(M([]), M([]), M([contester("OP-0365541")] * 2),
                  M([contester("OP-1979113")] * 2))
        self.assertFalse(x["regles"]["doublon_faux"])

    def test_derive_absente_ou_autre_liste_refusee(self):
        self.assertEqual(self.juger2(os.path.join(self.d, "absent"))["verdict"], "mesure refusée")
        autre = self.mesure(f"{self.d}/dr4", self.derive("OP-0365541")[:-1])
        self.assertEqual(self.juger2(autre)["verdict"], "mesure refusée")

    def test_c6_sur_le_23_11(self):
        """Le réparé de la v1 sur son seul calme : C6 l'aurait refusé (motif inventé, écriture sans identité, 2 faux)."""
        S = rp.CACHE / "seances" / "reparation-26b-20261123-0247.finale" / "seance" / "atelier" / "reparation"
        if not (S / "repare" / "calme" / "textes.jsonl").exists():
            self.skipTest("séance du 23/11 absente de ce Mac")
        T = {"textes": rp.lire_jsonl(S / "temoin" / "calme" / "textes.jsonl")}
        R = {"textes": rp.lire_jsonl(S / "repare" / "calme" / "textes.jsonl")}
        x = r2.c6(T, R, {"textes": []}, {"textes": []})
        self.assertEqual(x["regles"], {"motif_invalide": False, "ecriture_sans_identite": False, "doublon_faux": False})
        self.assertEqual(x["repare"]["ids_motif_invalide"], ["S1-volfraude-02#1244338936"])
        self.assertEqual(len(x["repare"]["ids_doublon_faux"]), 2)


class TestPassagesDeDerive(unittest.TestCase):
    def test_epingles_neufs_et_de_developpement(self):
        c = r2.controler_passages_derive()
        self.assertTrue(all(ok for ok, _ in c.values()), c)

    @unittest.skipUnless(rp.EXPORT.exists(), "export du 17/11 absent de ce Mac")
    def test_hors_des_graines_connues(self):
        from outils.distillation_donnees import graines_de_conversation
        ps = json.loads(r2.PASSAGES_DERIVE.read_text())
        interdites = {r["graine"] for r in rp.lire_jsonl(rp.EXPORT)} | set(graines_de_conversation(2026, 50_000))
        interdites |= {g for _, _, g in json.loads(rp.PASSAGES_CIBLES.read_text())}
        self.assertFalse(interdites & {g for _, _, g in ps})
        self.assertEqual(len({g for _, _, g in ps}), 40)


def ecrire_safetensors(chemin, tenseurs):
    import numpy as np
    entete, brut, pos = {}, b"", 0
    for k, a in tenseurs.items():
        b = np.asarray(a, dtype=np.float32).tobytes()
        entete[k] = {"dtype": "F32", "shape": list(np.asarray(a).shape), "data_offsets": [pos, pos + len(b)]}
        brut += b
        pos += len(b)
    h = json.dumps(entete).encode()
    with open(chemin, "wb") as f:
        f.write(struct.pack("<Q", len(h)) + h + brut)


class TestEcartAdaptateur(unittest.TestCase):
    def test_ecart_connu(self):
        import numpy as np
        with tempfile.TemporaryDirectory() as d:
            A, B = np.eye(2, 3), np.eye(4, 2)
            ecrire_safetensors(f"{d}/a.safetensors", {"m.lora_A": A, "m.lora_B": B})
            ecrire_safetensors(f"{d}/b.safetensors", {"m.lora_A": A, "m.lora_B": 1.5 * B})
            e = r2.ecart_adaptateur(f"{d}/a.safetensors", f"{d}/b.safetensors")
            self.assertAlmostEqual(e["delta_BA"]["mediane"], 0.5, places=4)
            self.assertAlmostEqual(e["A"]["mediane"], 0.0, places=6)


class TestLaSeanceGardeLaV1(unittest.TestCase):
    """Les défauts du script de la machine et du lanceur sont exactement ceux de la v1 ; la v2 ne passe que par
    REPARATION_RECETTE=v2 (pod/reparation-26b-v2-mac.sh)."""

    def test_defauts_de_la_machine(self):
        s = (DEPOT / "pod" / "atelier" / "reparation-26b.sh").read_text(encoding="utf-8")
        for x in ('EPOQUES="${REPARATION_EPOQUES:-2}"', 'LR="${REPARATION_LR:-1e-4}"', 'CHAUFFE="${REPARATION_CHAUFFE:-0.05}"',
                  'DERIVE="${REPARATION_DERIVE:-0}"', 'CONSIGNE="${REPARATION_CONSIGNE:-1}"', 'DUREE_MIN="${REPARATION_DUREE_MIN:-35}"',
                  '--epoques "$EPOQUES" --lr "$LR" --chauffe "$CHAUFFE" --accumulation 16 --rang 32 --alpha 32'):
            self.assertIn(x, s)
        # la chauffe par défaut de la v1 est celle de pod/distiller_26b.py
        d = (DEPOT / "pod" / "distiller_26b.py").read_text(encoding="utf-8")
        self.assertIn('e.add_argument("--chauffe", type=float, default=0.05', d)
        self.assertIn('e.add_argument("--lr", type=float, default=1e-4)', d)

    def test_reprise_temoin_efface_sans_derive(self):
        s = (DEPOT / "pod" / "atelier" / "reparation-26b.sh").read_text(encoding="utf-8")
        i, j = s.index("témoin effacé avant sa mesure de dérive"), s.index("témoin effacé avant la fin du bras consigne")
        self.assertLess(i, j)   # le cas de la dérive est tranché avant l'abandon du bras consigne

    def test_lanceur(self):
        s = (DEPOT / "pod" / "reparation-26b-mac.sh").read_text(encoding="utf-8")
        self.assertIn('RECETTE="${REPARATION_RECETTE:-v1}"', s)
        self.assertIn('VARS_RECETTE="REPARATION_CONSIGNE=1" ;;', s)
        v2 = re.search(r'v2\) .*?VARS_RECETTE="([^"]+)"', s, re.S).group(1).split()
        self.assertEqual(dict(x.split("=") for x in v2), {
            "REPARATION_CONSIGNE": "0", "REPARATION_DERIVE": "1", "REPARATION_EPOQUES": str(r2.EPOQUES), "REPARATION_LR": "5e-5",
            "REPARATION_CHAUFFE": "0.15", "REPARATION_DUREE_MIN": "42", "REPARATION_BORNE_MIN_MIN": "33", "REPARATION_APRES_MIN": "40"})
        w = (DEPOT / "pod" / "reparation-26b-v2-mac.sh").read_text(encoding="utf-8")
        self.assertIn("REPARATION_RECETTE=v2 exec bash", w)


@unittest.skipUnless((r2.SORTIE / "porte.json").exists(), "jeu v2 non construit sur ce Mac")
class TestPorteDuVraiJeuV2(unittest.TestCase):
    def test_porte_passee_et_a_jour(self):
        p = json.loads((r2.SORTIE / "porte.json").read_text())
        self.assertEqual(p["porte"], "passée", {k: v for k, v in p["controles"].items() if v["ecarts"]})
        self.assertEqual(p["recette"], "v2")
        self.assertEqual(p["donnees_sha256"], rp.sha256_fichier(r2.SORTIE / "donnees.jsonl"))
        self.assertTrue(all(v["vus"] > 0 for v in p["controles"].values()))
        self.assertEqual(set(p["controles"]), r2.CONTROLES_OBLIGATOIRES)
        man = json.loads((r2.SORTIE / "manifeste.json").read_text())
        self.assertEqual(r2.porte_lancable(p, man, rp.sha256_fichier(r2.SORTIE / "donnees.jsonl")), (True, "porte v2 lançable"))

    def test_porte_non_lancable(self):
        """(relecture de Sol du 23/11) une porte sans les contrôles v1, partielle, d'un autre fichier, ou aux comptes
        réduits n'est jamais acceptée par le lanceur."""
        p = json.loads((r2.SORTIE / "porte.json").read_text())
        man = json.loads((r2.SORTIE / "manifeste.json").read_text())
        h = rp.sha256_fichier(r2.SORTIE / "donnees.jsonl")
        sans_v1 = dict(p, controles={k: v for k, v in p["controles"].items() if not k.startswith("v1.")})
        self.assertFalse(r2.porte_lancable(sans_v1, man, h)[0])
        self.assertFalse(r2.porte_lancable(dict(p, porte="partielle"), man, h)[0])
        self.assertFalse(r2.porte_lancable(p, man, "0" * 64)[0])
        moins = json.loads(json.dumps(p))
        moins["controles"]["masque_exact"]["vus"] = 2
        self.assertIn("comptes", r2.porte_lancable(moins, man, h)[1])
        # (deuxième passe de Sol) chaque contrôle, réduit à 1, rend la porte non lançable
        self.assertEqual(set(r2.COMPTES_PORTE), r2.CONTROLES_OBLIGATOIRES)
        for k in sorted(r2.CONTROLES_OBLIGATOIRES):
            if p["controles"][k]["vus"] == 1:
                continue
            moins = json.loads(json.dumps(p))
            moins["controles"][k]["vus"] = 1
            self.assertFalse(r2.porte_lancable(moins, man, h)[0], k)

    def test_la_porte_voit_un_masque_faux(self):
        """Un extrait du vrai jeu v2 : sans masque, puis un appel généré sorti de la perte : la porte le voit."""
        from outils import distillation_donnees as dd
        lignes = []
        with open(r2.SORTIE / "donnees.jsonl", encoding="utf-8") as f:
            for l in f:
                x = json.loads(l)
                if any(not p and t.startswith("<|tool_call>") for t, p in x["morceaux"]):
                    lignes.append(x)
                if len(lignes) == 2:
                    break
        outils = json.loads(rp.OUTILS.read_text(encoding="utf-8"))
        sans = json.loads(json.dumps(lignes[0]))
        sans["morceaux"] = dd.morceaux(sans["messages"], outils, dd.Rendu())
        trop = json.loads(json.dumps(lignes[1]))
        trop["morceaux"] = [[t, False if "call:verifier_identite" in t else p] for t, p in trop["morceaux"]]
        with tempfile.TemporaryDirectory() as d:
            p = pathlib.Path(d)
            with open(p / "donnees.jsonl", "w") as f:
                for x in (sans, trop):
                    f.write(json.dumps(x, ensure_ascii=False) + "\n")
            man = json.loads((r2.SORTIE / "manifeste.json").read_text())
            man["donnees_sha256"] = rp.sha256_fichier(p / "donnees.jsonl")
            (p / "manifeste.json").write_text(json.dumps(man))
            rap = r2.controler(p, avec_v1=False)
            c = rap["controles"]
            # un contrôle partiel n'écrit jamais de porte de lancement
            self.assertEqual(rap["porte"], "partielle")
            self.assertFalse((p / "porte.json").exists())
        self.assertEqual(c["masque_exact"]["ecarts"], 2)
        self.assertGreater(c["generes_dans_la_perte"]["ecarts"], 0)
        self.assertEqual(c["origine_egale_seance"]["ecarts"], 0)


if __name__ == "__main__":
    unittest.main()
