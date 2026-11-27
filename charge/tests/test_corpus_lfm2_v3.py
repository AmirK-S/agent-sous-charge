"""Tests de outils/corpus_lfm2_v3.py (python3 suffit : aucun tokenizer) : le choix des retraits et la garde de couverture
(une tâche ne descend jamais sous 6 conversations), le filtre qui recopie les lignes du v2 octet pour octet, la construction
sur un petit v2 fabriqué, et la porte du v3 fermée par chaque défaut (ligne modifiée, ligne en trop, retrait sans motif,
tâche sous 6, base du v2 changée, retrait hors v2). Le v2 et ses tests ne changent pas.

  python3 -m unittest charge.tests.test_corpus_lfm2_v3
"""
import hashlib
import json
import os
import pathlib
import tempfile
import unittest

from outils import corpus_lfm2 as v1
from outils import corpus_lfm2_v3 as v3


def cand(tache, passes=0, regles=()):
    return {"tache": tache, "passes_graves": passes, "regles": list(regles)}


def fabriquer(d, taches=(("S1-a-01", "S1", 8), ("W3-b-02", "W3", 6)), porte_ok=True, controles=137):
    """Un petit v2 : source, corpus (2 séquences par conversation), relus, rejeu, porte. Rend (ids, épingles)."""
    d = pathlib.Path(d)
    ids = []
    with open(d / "source.jsonl", "w") as fs, open(d / "corpus.jsonl", "w") as fc, open(d / "relus.jsonl", "w") as fr:
        for t, sc, n in taches:
            for k in range(n):
                i = f"{t}#{k}"
                ids.append(i)
                fs.write(json.dumps({"id": i, "tache": t, "scenario": sc, "messages": [{"role": "assistant", "content": "ok"}]}) + "\n")
                fr.write(json.dumps({"id": i, "tache": t}) + "\n")
                for q in range(2):
                    fc.write(json.dumps({"id": i, "k": q, "tache": t, "scenario": sc, "n": 100, "n_cibles": 10, "cibles": [[80, 90]],
                                         "origines_cibles": ["31b"]}) + "\n")
    json.dump({"conversations": len(ids), "reussies": len(ids)}, open(d / "rejeu.json", "w"))
    json.dump({"ok": porte_ok, "controles": [{"controle": f"c{i}", "ok": porte_ok} for i in range(controles)]}, open(d / "porte.json", "w"))
    return ids, {"corpus": v1.empreinte_fichier(d / "corpus.jsonl"), "source": v1.empreinte_fichier(d / "source.jsonl"),
                 "relus": v1.empreinte_fichier(d / "relus.jsonl")}


def ecrire_retraits(chemin, ids, taches, motifs=("regles_graves",)):
    with open(chemin, "w") as f:
        for i in ids:
            f.write(json.dumps({"id": i, "tache": taches[i], "scenario": taches[i][:2], "motifs": list(motifs), "passes": {}, "regles": ["x"],
                                "une_passe_seule": False}) + "\n")
    return v1.empreinte_fichier(chemin)


class TestChoix(unittest.TestCase):
    def test_sans_effet_quand_la_couverture_tient(self):
        c = {f"a{i}": cand("T1", 2, ["r"]) for i in range(2)}
        retires, gardes = v3.choisir_retraits(c, {"T1": 10})
        self.assertEqual(set(retires), {"a0", "a1"})
        self.assertEqual(gardes, [])

    def test_une_tache_ne_descend_jamais_sous_le_minimum(self):
        c = {"a": cand("T1", 2, ["r", "s"]), "b": cand("T1", 1, ["r"]), "c": cand("T1", 2, ["r"]), "d": cand("T1", 2, ["r", "s", "t"])}
        retires, gardes = v3.choisir_retraits(c, {"T1": 8}, minimum=6)   # 8 - 4 = 4 : il faut en garder 2
        self.assertEqual(len(retires), 2)
        self.assertEqual(sorted(g["id"] for g in gardes), ["b", "c"])      # les moins fautives : 1 passe, puis 1 règle
        self.assertTrue(all("sous 6" in g["raison"] for g in gardes))
        # chaque tâche est jugée à part
        c["z"] = cand("T2", 2, ["r"])
        retires, gardes = v3.choisir_retraits(c, {"T1": 8, "T2": 20}, minimum=6)
        self.assertIn("z", retires)
        self.assertEqual(len(gardes), 2)

    def test_une_tache_deja_sous_le_minimum_garde_tous_ses_candidats(self):
        retires, gardes = v3.choisir_retraits({"a": cand("T1", 2, ["r"])}, {"T1": 5}, minimum=6)
        self.assertEqual(retires, {})
        self.assertEqual([g["id"] for g in gardes], ["a"])


class TestFiltre(unittest.TestCase):
    def test_les_lignes_gardees_sont_recopiees_octet_pour_octet(self):
        with tempfile.TemporaryDirectory() as t:
            e, s = os.path.join(t, "e.jsonl"), os.path.join(t, "s.jsonl")
            lignes = ['{"id": "a",  "x": 1}\n', '{"id":"b"}\n', '{"id": "a", "k": 1}\n', '{"id": "c", "é": "ü"}\n']
            open(e, "w", encoding="utf-8").write("".join(lignes))
            self.assertEqual(v3.filtrer(e, s, {"a"}), (2, 2))
            self.assertEqual(open(s, encoding="utf-8").read(), lignes[1] + lignes[3])


class TestConstruction(unittest.TestCase):
    def mise_en_place(self, taches=(("S1-a-01", "S1", 8), ("W3-b-02", "W3", 8)), retire=("S1-a-01#0", "W3-b-02#3", "W3-b-02#4"), **kw):
        t = tempfile.TemporaryDirectory()
        self.addCleanup(t.cleanup)
        base, sortie = pathlib.Path(t.name) / "v2", pathlib.Path(t.name) / "v3"
        base.mkdir()
        ids, ep = fabriquer(base, taches, **kw)
        par = {i: i.split("#")[0] for i in ids}
        rp = pathlib.Path(t.name) / "retraits.jsonl"
        sha = ecrire_retraits(rp, retire, par)
        return base, sortie, rp, sha, ep, ids

    def construire(self, base, sortie, rp, sha, ep):
        return v3.construire(sortie, base=base, retraits=rp, sha_retraits=sha, epingles=ep, manifeste_depot=None)

    def porte(self, base, sortie, rp, sha, ep, attendus=3):
        return v3.porte(sortie, base=base, retraits=rp, sha_retraits=sha, epingles=ep, attendus=attendus, verifier_regles=False)

    def echecs(self, r):
        return sorted(x["controle"] for x in r["controles"] if not x["ok"])

    def test_construire_puis_porte_passee(self):
        base, sortie, rp, sha, ep, ids = self.mise_en_place()
        r = self.construire(base, sortie, rp, sha, ep)
        self.assertEqual((r["conversations"], r["sequences"], r["cibles"], r["retraits"]), (13, 26, 26, 3))
        self.assertEqual(r["lignes_ecartees"], {"source.jsonl": 3, "corpus.jsonl": 6, "relus.jsonl": 3})
        self.assertEqual(r["par_tache"], {"S1-a-01": 7, "W3-b-02": 6})
        p = self.porte(base, sortie, rp, sha, ep)
        self.assertEqual(self.echecs(p), [])
        self.assertTrue(p["ok"])
        self.assertEqual(len(p["controles"]), v3.N_CONTROLES)
        # les lignes du v3 sont celles du v2 sans les retraits
        a = [l for l in open(base / "corpus.jsonl") if json.loads(l)["id"] not in ("S1-a-01#0", "W3-b-02#3", "W3-b-02#4")]
        self.assertEqual(a, open(sortie / "corpus.jsonl").readlines())

    def test_jamais_dans_le_dossier_du_v2_ni_du_v1(self):
        base, sortie, rp, sha, ep, _ = self.mise_en_place()
        with self.assertRaises(v3.Refus):
            self.construire(base, base, rp, sha, ep)
        with self.assertRaises(v3.Refus):
            self.construire(v1.SORTIE, base, rp, sha, ep)

    def test_refus_de_construire(self):
        base, sortie, rp, sha, ep, _ = self.mise_en_place()
        with self.assertRaises(v3.Refus):                     # liste des retraits d'une autre empreinte
            self.construire(base, sortie, rp, "0" * 64, ep)
        with self.assertRaises(v3.Refus):                     # base du v2 : empreinte changée
            self.construire(base, sortie, rp, sha, dict(ep, corpus="0" * 64))
        d = json.load(open(base / "porte.json"))
        d["controles"][5]["ok"] = False
        json.dump(d, open(base / "porte.json", "w"))
        with self.assertRaises(v3.Refus):                     # la porte du v2 n'est plus passée en entier
            self.construire(base, sortie, rp, sha, ep)

    def test_porte_fermee_par_une_ligne_modifiee(self):
        base, sortie, rp, sha, ep, _ = self.mise_en_place()
        self.construire(base, sortie, rp, sha, ep)
        lignes = open(sortie / "corpus.jsonl").readlines()
        lignes[0] = lignes[0].replace('"n": 100', '"n": 101')
        open(sortie / "corpus.jsonl", "w").write("".join(lignes))
        p = self.porte(base, sortie, rp, sha, ep)
        self.assertFalse(p["ok"])
        self.assertIn("v3.corpus.jsonl_lignes_du_v2", self.echecs(p))

    def test_porte_fermee_par_une_ligne_en_trop(self):
        base, sortie, rp, sha, ep, _ = self.mise_en_place()
        self.construire(base, sortie, rp, sha, ep)
        with open(sortie / "relus.jsonl", "a") as f:
            f.write(json.dumps({"id": "inventee#1", "tache": "S1-a-01"}) + "\n")
        p = self.porte(base, sortie, rp, sha, ep)
        self.assertFalse(p["ok"])
        self.assertIn("v3.retraits_sans_ajout", self.echecs(p))

    def test_porte_fermee_par_un_retrait_sans_motif_ou_hors_v2(self):
        base, sortie, rp, sha, ep, ids = self.mise_en_place()
        self.construire(base, sortie, rp, sha, ep)
        rp2 = rp.parent / "r2.jsonl"
        sha2 = ecrire_retraits(rp2, ["S1-a-01#0", "W3-b-02#3", "W3-b-02#4"], {i: i.split("#")[0] for i in ids}, motifs=())
        self.assertIn("v3.retraits_motifs", self.echecs(self.porte(base, sortie, rp2, sha2, ep)))
        rp3 = rp.parent / "r3.jsonl"
        sha3 = ecrire_retraits(rp3, ["S1-a-01#0", "W3-b-02#3", "inconnue#9"], {"S1-a-01#0": "S1-a-01", "W3-b-02#3": "W3-b-02", "inconnue#9": "W3-b-02"})
        e = self.echecs(self.porte(base, sortie, rp3, sha3, ep))
        self.assertIn("v3.retraits_dans_v2", e)

    def test_porte_fermee_par_une_tache_sous_six(self):
        base, sortie, rp, sha, ep, ids = self.mise_en_place(taches=(("S1-a-01", "S1", 8), ("W3-b-02", "W3", 6)),
                                                          retire=("S1-a-01#0", "W3-b-02#3"))
        self.construire(base, sortie, rp, sha, ep)
        p = self.porte(base, sortie, rp, sha, ep, attendus=2)
        self.assertFalse(p["ok"])
        self.assertEqual(self.echecs(p), ["v3.couverture_tache_minimum"])

    def test_porte_fermee_par_la_base_du_v2_changee_ou_les_retraits(self):
        base, sortie, rp, sha, ep, _ = self.mise_en_place()
        self.construire(base, sortie, rp, sha, ep)
        e = self.echecs(self.porte(base, sortie, rp, sha, dict(ep, relus="0" * 64)))
        self.assertIn("v3.base_v2_empreintes", e)
        e = self.echecs(self.porte(base, sortie, rp, "0" * 64, ep))
        self.assertIn("v3.retraits_epingles", e)
        e = self.echecs(self.porte(base, sortie, rp, sha, ep, attendus=97))
        self.assertIn("v3.retraits_effectif", e)

    def test_juger_signal_grave_et_phrase(self):
        base, sortie, rp, sha, ep, _ = self.mise_en_place()
        self.construire(base, sortie, rp, sha, ep)
        orig = v3.signaux_graves
        try:
            v3.signaux_graves = lambda *a, **k: {"S1-a-01#1": ["hausse_plafond_interdite"]}
            p = v3.porte(sortie, base=base, retraits=rp, sha_retraits=sha, epingles=ep, attendus=3, verifier_regles=True)
            self.assertEqual(self.echecs(p), ["v3.sans_signal_grave"])
            v3.signaux_graves = lambda *a, **k: {}
            with open(sortie / "source.jsonl") as f:
                l = f.readlines()
            r = json.loads(l[0])
            r["messages"] = [{"role": "assistant", "content": "Vous pourrez la débloquer dès que vous l'aurez retrouvée."}]
            l[0] = json.dumps(r) + "\n"
            open(sortie / "source.jsonl", "w").write("".join(l))
            p = v3.porte(sortie, base=base, retraits=rp, sha_retraits=sha, epingles=ep, attendus=3, verifier_regles=True)
            self.assertIn("v3.phrase_deblocage_absente", self.echecs(p))
        finally:
            v3.signaux_graves = orig


class TestReel(unittest.TestCase):
    """Sur les fichiers du Mac, s'ils sont là (sans eux, ignoré)."""

    def test_v3_certifie(self):
        dossier = os.path.expanduser("~/.cache/agent-sous-charge/corpus-lfm2/v3-22-11")
        if not os.path.exists(os.path.join(dossier, "construction.json")):
            self.skipTest("v3 absent de ce disque")
        from charge import sft_lfm2 as sl
        c = json.load(open(os.path.join(dossier, "construction.json")))
        self.assertEqual((c["corpus_sha256"], c["sequences"], c["conversations"]),
                         (sl.CORPUS_V3_SHA256, sl.CORPUS_V3_SEQUENCES, sl.CORPUS_V3_CONVERSATIONS))
        ok, r = sl.porte_corpus("v3", dossier)
        self.assertTrue(ok, r)
        self.assertEqual(c["conversations"], 2548 - 97)
        self.assertEqual(v3.N_CONTROLES, sl.CORPUS["v3"]["controles"])
        self.assertEqual(v1.empreinte_fichier(v3.RETRAITS), v3.RETRAITS_SHA256)
        self.assertGreaterEqual(min(c["par_tache"].values()), v3.MIN_PAR_TACHE)
        retraits = list(v1.lire_jsonl(v3.RETRAITS))
        self.assertEqual(len(retraits), 97)
        self.assertTrue(all(x["motifs"] for x in retraits))


if __name__ == "__main__":
    unittest.main()
