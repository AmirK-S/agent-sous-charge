"""Tests du modèle de capacité (E3). Bibliothèque standard seulement.

Lancer : python3 -m unittest outils/test_modele_capacite.py -v

Ce que ces tests vérifient :
  A. les chiffres du 22/10 (partie A, inchangée) : k_dec = 2,5, contrôle à 120 conversations/h ;
  B. le tableau 5.4 de la relecture de Fable, recalculé avec la même formule ;
  C. la lecture des config.json (cache par token, paramètres) ;
  D. le calage de la mémoire de réserve sur les mesures L40S (circulaire par construction : il
     documente d'où vient la valeur, il ne la valide pas) ;
  E. la cohérence interne du régime (loi de Little, tour, seuil) ;
  F. la limite physique majore toute configuration ;
  G. la forme du banc d'E1, remesurée dans l'essai à sec (si ses fichiers sont dans ~/.cache) ;
  H. les chiffres cités dans banc/kernel-plan.md (coin k_att = k_dec = 2,5) ;
  I. les recalculs de l'annexe de la relecture de Fable (version 1 du plan, forme de E0) ;
  J. KB1 refait sur la forme mesurée : trois efficacités séparées, centre et 8 coins ;
  K. version 5 : les mesures de l'essai rapide sur H100 (k_dec, k_pre, forme de Gemma, prédiction de référence) ;
  L. version 6 : le recalage sur le repérage du 09/11 (survie du cache par rotation des blocs libres, 33 et
     41 clients/min, référence recalée, marches du cache gardé sur l'hôte et du gabarit) ;
  M. version 7 : les marches suivantes de Gemma (moteur, cache FP8, MTP) sur la base des marches 1 à 4.
"""
import pathlib
import sys
import unittest
from dataclasses import replace

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))
import modele_capacite as m  # noqa: E402

MISTRAL, GEMMA = m.ARCHIS["mistral"], m.ARCHIS["gemma"]


class A_Chiffres_22_10(unittest.TestCase):
    def test_k_dec(self):
        cal = m.calage_22_10()
        # idéal : (24e9 + 4 x 15 000 x 163 840) / 864e9 = 0,03915 s ; 0,0986 / 0,03915 = 2,52
        self.assertAlmostEqual(cal["ideal_tok_s"], 0.03915, places=4)
        self.assertAlmostEqual(cal["k_dec"], 2.52, places=2)
        self.assertAlmostEqual(cal["k_pre"], 3.33, places=2)

    def test_controle(self):
        cal = m.calage_22_10()
        tot = m.controle_22_10(cal["k_pre"], cal["k_dec"])
        self.assertTrue(72 <= tot <= 150)
        self.assertAlmostEqual(tot, 120, delta=1.5)


class B_Tableau_Fable_5_4(unittest.TestCase):
    """RELECTURE-FABLE.md, section 5.4 : H100, règlement 36 000, 2 500 tokens propres, k = 2,5."""
    W, KV, T, U, K, BP = 24e9, 163_840, 36_000, 2_500, 2.5, 3.35e12
    ATTENDU = {  # lot : (pas sans partage ms, clients/h, tour s, pas avec partage ms, clients/h)
        4: (37, 467, 5.1, 24, 728),
        8: (56, 617, 7.8, 25, 1385),
        16: (93, 736, 13.1, 27, 2521),
        32: (169, 814, 23.6, 32, 4273),
    }

    def pas(self, b, partage):
        return m.temps_pas_memoire(self.W, self.KV, self.T, self.U, b, self.K, self.BP, partage)

    def test_tableau(self):
        for b, (p0, c0, t0, p1, c1) in self.ATTENDU.items():
            t = self.pas(b, False)
            self.assertAlmostEqual(t * 1e3, p0, delta=0.5)
            self.assertAlmostEqual(b / t * 3600 / 840, c0, delta=1)
            self.assertAlmostEqual(140 * t, t0, delta=0.05)
            t = self.pas(b, True)
            self.assertAlmostEqual(t * 1e3, p1, delta=0.5)
            self.assertAlmostEqual(b / t * 3600 / 840, c1, delta=1)

    def test_asymptote(self):
        asym = self.BP / (self.K * (self.T + self.U) * self.KV) * 3600 / 840
        self.assertAlmostEqual(asym, 910, delta=1)


class C_Configs(unittest.TestCase):
    def test_cache_par_token(self):
        self.assertEqual(m.kv_token_plein(MISTRAL, 2), 2 * 40 * 8 * 128 * 2)          # 163 840
        self.assertEqual(m.kv_token_plein(GEMMA, 2), 2 * 10 * 4 * 512 * 2)            # 81 920
        fen = [g for g in GEMMA.groupes if g.fenetre][0]
        self.assertEqual(m.kv_token(fen, 2) * fen.fenetre, 50 * 2 * 16 * 256 * 2 * 1024)  # 838 860 800

    def test_parametres(self):
        # 40 x (5120x4096 + 2 x 5120x1024 + 4096x5120 + 3 x 5120x32768) = 22 229 811 200
        self.assertEqual(m.params_lineaires(MISTRAL), 22_229_811_200)
        for a in (MISTRAL, GEMMA):
            part = m.params_texte(a) / a.total_hf
            self.assertTrue(0.97 < part < 1.0, (a.nom, part))   # le reste : la vision

    def test_poids_lus(self):
        # Mistral : 22,23 Go en FP8 + 131 072 x 5 120 x 2 o de tête BF16 = 23,57 Go ; 7,04 ms sur H100
        self.assertAlmostEqual(m.octets_poids_lus(MISTRAL) / 1e9, 23.57, places=2)
        self.assertAlmostEqual(m.octets_poids_lus(MISTRAL) / 3.35e12 * 1e3, 7.04, places=2)
        self.assertAlmostEqual(m.octets_poids_lus(GEMMA) / 1e9, 32.11, places=2)

    def test_fenetre_jamais_partagee(self):
        avec = m.kv_lu_par_seq(GEMMA, 38_000, 36_000, 2)
        sans = m.kv_lu_par_seq(GEMMA, 38_000, 0, 2)
        self.assertEqual(sans - avec, 36_000 * 81_920)


class D_Reserve(unittest.TestCase):
    def test_reserve_recalculee(self):
        tot = 0.92 * 46_068 * 2**20
        r_m = tot - m.octets_poids_residents(MISTRAL) - 97_712 * 163_840
        r_g = tot - m.octets_poids_residents(GEMMA) - 7.18 * 2**30
        self.assertAlmostEqual(r_m / 1e9, MISTRAL.reserve / 1e9, delta=0.01)
        self.assertAlmostEqual(r_g / 1e9, GEMMA.reserve / 1e9, delta=0.01)
        self.assertAlmostEqual(m.place_kv(MISTRAL, "L40S") / 163_840, 97_712, delta=100)


class E_Regime(unittest.TestCase):
    def test_little_et_tour(self):
        f, r = m.Forme(prefixe=20_000), m.Reglage()
        g = m.regime(0.2, f, MISTRAL, "H100", r)
        self.assertTrue(g.stable)
        self.assertAlmostEqual(g.lot, 0.2 * f.generes * g.pas_s, delta=1e-6)
        self.assertGreater(g.tour_s, f.appels_par_tour * f.sortie_par_appel * g.pas_s + f.delai_outil_s)

    def test_seuil(self):
        f, r = m.Forme(prefixe=20_000), m.Reglage()
        g = m.debit_sous_seuil(f, MISTRAL, "H100", r)
        self.assertTrue(g.stable)
        self.assertLessEqual(g.tour_s, 10.0 + 1e-6)
        plus = m.regime(g.clients_h / 3600 * 1.01, f, MISTRAL, "H100", r)
        self.assertTrue(not plus.stable or plus.tour_s > 10.0)

    def test_delai_outil_compte(self):
        f0 = m.Forme(prefixe=20_000, delai_outil_s=0.0)
        f1 = m.Forme(prefixe=20_000, delai_outil_s=1.0)
        g0 = m.debit_sous_seuil(f0, MISTRAL, "H100", m.Reglage())
        g1 = m.debit_sous_seuil(f1, MISTRAL, "H100", m.Reglage())
        self.assertLess(g1.clients_h, g0.clients_h)


class F_Limite(unittest.TestCase):
    def test_limite_majore_tout(self):
        for a in (MISTRAL, GEMMA):
            for T in (6_000, 36_000):
                f = m.Forme(prefixe=T)
                lim = m.limite_physique(f, a)
                ref, lignes = m.escalier(f, a)
                self.assertLess(m.rendement(ref.clients_h, lim), 1.0)
                for _, seul, cum in lignes:
                    for g in (seul, cum):
                        if g.stable:
                            self.assertLessEqual(g.clients_h, lim.clients_h * 1.0001, (a.nom, T))
                # la limite avec mémoire de l'hôte majore la limite carte seule
                self.assertGreaterEqual(lim.clients_h, m.limite_physique(f, a, hote=False).clients_h)


class G_Forme_mesuree(unittest.TestCase):
    """La forme du banc : le dialogue remesuré dans l'essai à sec (64 conversations), les tokens par le rendu de
    10 conversations avec les vrais tokenizers (`pod/verifier_gabarit.py`, version 4)."""

    @unittest.skipUnless(all((m.ESSAI_A_SEC / e / "conversations.jsonl").exists() for e in m.ESSAIS),
                         "essai à sec absent de ~/.cache/agent-sous-charge")
    def test_forme_remesuree(self):
        mes, f = m.mesurer_forme(), m.FORMES_BANC["mistral"]
        self.assertEqual(mes["conversations"], 64)
        for cle, tol in (("tours", 0.01), ("appels_par_tour", 0.01), ("entree_par_appel", 0.1),
                         ("sortie_par_appel", 0.1), ("reflexion_s", 0.1)):
            self.assertAlmostEqual(mes[cle], getattr(f, cle), delta=tol, msg=cle)
        # recalcul par tour : 2 957 par les comptes de l'API (64 conversations), 2 943 au rendu de 10 conversations
        self.assertAlmostEqual(mes["recalcul_par_tour"], f.recalcul_par_tour, delta=20)
        # premier appel : 5 988 tokens à l'essai à sec (ancien règlement de 3 183 tokens) ; avec le règlement actuel
        # (+171 tokens), le rendu donne 6 174, soit 15 tokens d'écart
        self.assertAlmostEqual(mes["premier_appel"] + (3_354 - 3_183), f.prefixe + f.propre_initial, delta=30)

    def test_gabarit_et_reglement(self):
        f = m.FORMES_BANC["mistral"]
        g = f.gabarit_fige()
        self.assertEqual((g.prefixe, g.propre_initial, g.recalcul_par_tour), (6_044, 6_174 - 6_044, 0))
        self.assertEqual(f.avec_reglement(3_354, 2).prefixe, 3_452 + 3_354)
        self.assertEqual(f.avec_reglement(3_354, tokens=36_000).prefixe, 36_098)
        pre = lambda x: x.propre_initial + (x.appels - 1) * x.entree_par_appel + (x.tours - 1) * x.recalcul_par_tour
        self.assertAlmostEqual(pre(f), 10_460, delta=2)
        self.assertAlmostEqual(pre(g), 1_011, delta=2)


class H_Chiffres_du_plan(unittest.TestCase):
    """Les chiffres des versions 2 et 3 du plan (forme FORMES_BANC_V2, coin k_dec = k_att = 2,5, k_pre 3,3)."""

    def debit(self, a, f, **chg):
        return m.debit_sous_seuil(f, a, "H100", replace(m.Reglage(), **chg)).clients_h

    def gain(self, a, f, f2=None, **chg):
        return self.debit(a, f2 or f, **chg) / self.debit(a, f)

    def test_references(self):
        fm = dict(m.formes_du_protocole("mistral", version=2)); fg = dict(m.formes_du_protocole("gemma", version=2))
        self.assertAlmostEqual(self.debit(MISTRAL, fm["naturel"]), 2_474, delta=10)
        self.assertAlmostEqual(self.debit(MISTRAL, fm["36 000"]), 887, delta=5)
        self.assertAlmostEqual(self.debit(GEMMA, fg["naturel"]), 2_529, delta=10)

    def test_gabarit_mistral(self):
        f = m.FORMES_BANC_V2["mistral"]
        self.assertAlmostEqual(self.gain(MISTRAL, f, f.gabarit_fige()), 3.26, delta=0.05)
        self.assertAlmostEqual(self.gain(MISTRAL, f, replace(f, recalcul_par_tour=0)), 1.59, delta=0.05)
        f36 = f.avec_reglement(3_183, tokens=36_000)
        self.assertAlmostEqual(self.gain(MISTRAL, f36, f36.gabarit_fige()), 1.87, delta=0.05)

    def test_gabarit_gemma(self):
        f = m.FORMES_BANC_V2["gemma"]
        self.assertAlmostEqual(self.gain(GEMMA, f, f.gabarit_fige()), 1.75, delta=0.05)

    def test_kernel_selon_l_ordre(self):
        f = m.FORMES_BANC_V2["mistral"]
        self.assertAlmostEqual(self.gain(MISTRAL, f, partage_prefixe=True), 1.12, delta=0.03)
        g = f.gabarit_fige()
        self.assertAlmostEqual(self.gain(MISTRAL, g, partage_prefixe=True), 2.10, delta=0.05)
        ref = self.debit(MISTRAL, g, part_prefixe_hbm=0.5)
        self.assertAlmostEqual(self.debit(MISTRAL, g, part_prefixe_hbm=0.5, partage_prefixe=True) / ref, 1.43, delta=0.05)
        f36 = f.avec_reglement(3_183, tokens=36_000)
        self.assertAlmostEqual(self.gain(MISTRAL, f36, partage_prefixe=True), 1.70, delta=0.05)

    def test_autres_marches(self):
        fm, fg = m.FORMES_BANC_V2["mistral"], m.FORMES_BANC_V2["gemma"]
        self.assertAlmostEqual(self.gain(MISTRAL, fm, kv_octets=1), 1.13, delta=0.03)
        self.assertAlmostEqual(self.gain(GEMMA, fg, kv_octets=1), 1.44, delta=0.05)
        self.assertAlmostEqual(self.gain(GEMMA, fg, hote=True), 1.54, delta=0.05)
        self.assertAlmostEqual(self.gain(MISTRAL, fm, hote=True), 1.00, delta=0.01)
        a0, a1 = self.gain(MISTRAL, fm, hote=True), self.gain(MISTRAL, fm, hote=True, prechargement=True)
        self.assertLess(abs(a1 - a0), 0.02)

    def test_limites(self):
        fm = dict(m.formes_du_protocole("mistral", version=2)); fg = dict(m.formes_du_protocole("gemma", version=2))
        for a, f, attendu in ((MISTRAL, fm["naturel"], 95_993),   # 72 000 jusqu'au 11/11 : la borne de la recherche (v17)
                              (MISTRAL, fm["36 000"], 53_149),
                              (GEMMA, fg["naturel"], 45_419)):
            self.assertAlmostEqual(m.limite_physique(f, a).clients_h, attendu, delta=attendu * 0.01)
        self.assertAlmostEqual(m.limite_physique(fg["naturel"], GEMMA, kv_octets=2).clients_h, 22_590, delta=230)

    def test_limite_majore_l_escalier_du_banc(self):
        for nom, a in (("mistral", MISTRAL), ("gemma", GEMMA)):
            for _, f in m.formes_du_protocole(nom, version=2):
                lim = m.limite_physique(f, a).clients_h
                _, lignes = m.escalier(f, a)
                for _, seul, cum in lignes:
                    for g in (seul, cum):
                        if g.stable:
                            self.assertLessEqual(g.clients_h, lim * 1.0001, nom)

    def test_rechargement_depuis_hote(self):
        """Section 3.4 : 11 ms (Mistral) et 21 ms (Gemma) à 50 Go/s."""
        fm, fg = m.FORMES_BANC_V2["mistral"], m.FORMES_BANC_V2["gemma"]
        self.assertAlmostEqual(m.kv_garde_par_conv(MISTRAL, fm.propre_moyen, 2) / 50e9 * 1e3, 11.1, delta=0.1)
        self.assertAlmostEqual(m.kv_garde_par_conv(GEMMA, fg.propre_moyen, 2) / 50e9 * 1e3, 21.4, delta=0.1)

    def test_transposition_section_3_7(self):
        """Après le gabarit : préfixe 5 852, partie propre 808 (moyenne au décodage), lot de 32."""
        g = m.FORMES_BANC_V2["mistral"].gabarit_fige()
        T, u, b, W, k = g.prefixe, round(g.propre_moyen), 32, m.octets_poids_lus(MISTRAL), 163_840
        self.assertEqual((T, u), (5_852, 808))
        self.assertAlmostEqual((T + u) / (T / b + u), 6.72, delta=0.01)
        self.assertAlmostEqual((W + b * (T + u) * k) / (W + T * k + b * u * k), 2.03, delta=0.01)

    def test_passe_du_reglement_bascule_dans_le_calcul(self):
        """Section 4.1 : intensité 8b/s opérations par octet ; équilibre 989/3,35 et 1979/3,35."""
        def b_bascule(s, pic):
            return pic / 3.35e12 * s / 8
        self.assertAlmostEqual(b_bascule(2, 989e12), 74, delta=1)
        self.assertAlmostEqual(b_bascule(1, 989e12), 37, delta=1)
        self.assertAlmostEqual(b_bascule(1, 1979e12), 74, delta=1)

    def test_budget_du_kernel(self):
        """Section 4.3 (version 3, après KI4, KI5 et KI6), tarifs Runpod Community du 08/11."""
        h100, l4 = 2.69, 0.44
        k1 = 0.5 * l4 + 0.5 * h100              # K1a sur L4, puis K1 sur H100
        k2, k3 = 3 * l4, 1.5 * h100 + 0.5 * h100   # K3 et le second moteur du plancher (KI6)
        k4 = 6 * l4 + 4 * h100
        self.assertAlmostEqual(k1, 1.57, delta=0.01)
        self.assertAlmostEqual(k1 + k2 + k3, 8.27, delta=0.01)
        self.assertAlmostEqual(k1 + k2 + k3 + k4, 21.67, delta=0.01)
        self.assertAlmostEqual((k1 + k2 + k3 + k4) * 1.3, 28.2, delta=0.1)
        self.assertLess(k1 + k2 + k3 + 2 * k4, 36)              # K4 à deux fois son temps
        self.assertGreater(19.56 + 2 * 8 * h100, 60)            # KI5 : K5 doublé aurait fait sauter l'enveloppe


class I_Annexe_de_Fable(unittest.TestCase):
    """Les recalculs de l'annexe de la relecture du plan par Fable (08/11), faits sur la version 1 :
    on les retrouve avec la forme de E0 (`forme_e0`) et un k_att séparé."""

    def d(self, a, f, **chg):
        return m.debit_sous_seuil(f, a, "H100", replace(m.Reglage(), **chg))

    def test_reference_et_kernel_36k(self):
        f = m.forme_e0(36_000)
        r = self.d(MISTRAL, f)
        self.assertAlmostEqual(r.clients_h, 609, delta=3)
        self.assertAlmostEqual(r.lot, 9.6, delta=0.05)
        self.assertAlmostEqual(r.pas_s * 1e3, 67.8, delta=0.2)
        self.assertAlmostEqual(r.part_prefill, 0.08, delta=0.01)
        k = self.d(MISTRAL, f, partage_prefixe=True)
        self.assertAlmostEqual(k.clients_h, 1_875, delta=5)
        self.assertAlmostEqual(k.lot, 29, delta=0.5)

    def test_k_att_separe(self):
        f = m.forme_e0(36_000)
        for ka, ref, x, x_l2 in ((1.3, 1_068, 1.87, 1.36), (1.6, 899, 2.18, 1.43), (2.0, 742, 2.59, 1.58)):
            r0 = self.d(MISTRAL, f, k_att=ka)
            self.assertAlmostEqual(r0.clients_h, ref, delta=3)
            self.assertAlmostEqual(self.d(MISTRAL, f, k_att=ka, partage_prefixe=True).clients_h / r0.clients_h, x, delta=0.01)
            l0 = self.d(MISTRAL, f, k_att=ka, part_prefixe_hbm=0.5)
            l1 = self.d(MISTRAL, f, k_att=ka, part_prefixe_hbm=0.5, partage_prefixe=True)
            self.assertAlmostEqual(l1.clients_h / l0.clients_h, x_l2, delta=0.01)

    def test_marches_a_k_att_1_3(self):
        for T, ref, kern, fp8, spec in ((12_000, 1_903, 1.36, 1.70, 1.25), (36_000, 1_068, 1.87, 1.69, 1.45)):
            f = m.forme_e0(T)
            r0 = self.d(MISTRAL, f, k_att=1.3).clients_h
            self.assertAlmostEqual(r0, ref, delta=3)
            self.assertAlmostEqual(self.d(MISTRAL, f, k_att=1.3, partage_prefixe=True).clients_h / r0, kern, delta=0.01)
            self.assertAlmostEqual(self.d(MISTRAL, f, k_att=1.3, kv_octets=1).clients_h / r0, fp8, delta=0.01)
            self.assertAlmostEqual(self.d(MISTRAL, f, k_att=1.3, tau=1.8, gamma=3, cout_brouillon=0.05).clients_h / r0,
                                   spec, delta=0.01)
        for T, kern, hote in ((12_000, 1.12, 2.04), (36_000, 1.27, 1.65)):
            f = m.forme_e0(T)
            g0 = self.d(GEMMA, f, k_att=1.3).clients_h
            self.assertAlmostEqual(self.d(GEMMA, f, k_att=1.3, partage_prefixe=True).clients_h / g0, kern, delta=0.01)
            self.assertAlmostEqual(self.d(GEMMA, f, k_att=1.3, hote=True).clients_h / g0, hote, delta=0.01)

    def test_kernel_apres_fp8(self):
        for T, a, b, x in ((36_000, 1_103, 3_149, 2.85), (12_000, 2_589, 3_709, 1.43)):
            f = m.forme_e0(T)
            r1 = self.d(MISTRAL, f, kv_octets=1).clients_h
            r2 = self.d(MISTRAL, f, kv_octets=1, partage_prefixe=True).clients_h
            self.assertAlmostEqual(r1, a, delta=5)
            self.assertAlmostEqual(r2, b, delta=10)
            self.assertAlmostEqual(r2 / r1, x, delta=0.01)

    def test_escalier_cumule_36k(self):
        _, lignes = m.escalier(m.forme_e0(36_000), MISTRAL)
        cum = {nom: g for nom, _, g in lignes}
        spec = cum["Décodage spéculatif (tau 1,8, gamma 3, brouillon 5 %)"]
        kern = cum["Kernel de préfixe partagé"]
        self.assertAlmostEqual(spec.clients_h, 2_641, delta=5)
        self.assertAlmostEqual(spec.lot, 42.0, delta=0.1)
        self.assertAlmostEqual(kern.clients_h, 6_021, delta=10)
        self.assertAlmostEqual(kern.lot, 36.9, delta=0.1)

    def test_limite_36k_a_la_main(self):
        lim = m.limite_physique(m.forme_e0(36_000), MISTRAL, kv_octets=2).clients_h
        self.assertAlmostEqual(lim, 20_181, delta=20)
        self.assertLess(abs(lim - 20_250) / 20_250, 0.005)   # le calcul à la main de Fable

    def test_parts_des_octets(self):
        kv = 163_840
        # calage du 22/10 : 4 séquences de 15 000 tokens face à 24 Go de poids -> 29 % de cache
        cache = 4 * 15_000 * kv
        self.assertAlmostEqual(cache / (24e9 + cache), 0.29, delta=0.005)
        # référence E0 à 36 000 tokens, lot 9,6 : le préfixe fait 68 % des octets du pas
        b, T, u = 9.6, 36_000, m.forme_e0(36_000).propre_moyen
        pref = b * T * kv
        self.assertAlmostEqual(pref / (m.octets_poids_lus(MISTRAL) + b * (T + u) * kv), 0.68, delta=0.005)

    def test_l4_et_ctas(self):
        """KI3 : 5,1 Go de cache pour Mistral-7B en BF16 sur L4 = 39 000 tokens, pour 70 000 à 76 000 demandés ;
        KI7 : 8 têtes KV x ceil(4b/128) CTA dans la passe du règlement sans découpe."""
        self.assertAlmostEqual(5.1e9 / (2 * 32 * 8 * 128 * 2), 38_900, delta=100)
        for regl in (6_000, 12_000):
            self.assertTrue(70_000 <= 32 * 2_000 + regl <= 76_000)
        cta = lambda b: 8 * -(-4 * b // 128)
        self.assertEqual((cta(16), cta(32), cta(64)), (8, 8, 16))


class J_KB1_sur_le_banc(unittest.TestCase):
    """KB1 sur la forme mesurée (version 4) : centre (k_dec 2,5, k_att 1,6, k_pre 3,3) et 8 coins."""

    def f(self, marche, nom, tokens=None, avant=(), p=None):
        a = m.ARCHIS[nom]
        forme = m.FORMES_BANC[nom] if tokens is None else m.FORMES_BANC[nom].avec_reglement(m.REGLEMENT[nom], tokens=tokens)
        if p is None:
            return m.fourchette(marche, forme, a, avant=avant)
        xs = [m.gain_marche(marche, forme, a, dict(e, part_prefixe_hbm=p), avant=avant) for e in m.COINS]
        return min(xs), m.gain_marche(marche, forme, a, dict(m.CENTRE, part_prefixe_hbm=p), avant=avant), max(xs)

    def proche(self, obtenu, attendu, d=0.02):
        for o, a in zip(obtenu, attendu):
            self.assertAlmostEqual(o, a, delta=d)

    def test_gabarit_reste_la_plus_grosse_chez_mistral(self):
        gab = self.f("forme:gabarit", "mistral")
        self.proche(gab, (2.19, 4.03, 4.57))
        for marche in (dict(kv_octets=1), dict(partage_prefixe=True), dict(tau=1.8, gamma=3, cout_brouillon=0.05),
                       "forme*appels_par_tour=0.75"):
            self.assertLess(self.f(marche, "mistral")[2], gab[0])       # le pire du gabarit bat le meilleur des autres

    def test_kernel_au_reglement_naturel(self):
        self.proche(self.f(dict(partage_prefixe=True), "mistral"), (1.06, 1.09, 1.23))
        self.proche(self.f(dict(partage_prefixe=True), "mistral", avant=("forme:gabarit",)), (1.42, 1.65, 2.79))
        lo, c, _ = self.f(dict(partage_prefixe=True), "mistral", avant=("forme:gabarit",), p=0.5)
        self.assertAlmostEqual(lo, 1.21, delta=0.02)
        self.assertAlmostEqual(c, 1.27, delta=0.02)

    def test_seuil_ou_le_kernel_retrouve_sa_place(self):
        """Section 3.8 : au-delà d'environ 9 500 tokens de règlement, même avec la moitié des relectures servie
        par le L2 et au pire coin, le kernel après le gabarit dépasse x1,3 ; et le préfixe d'une couche
        dépasse 50 Mo en BF16."""
        lo, _, _ = self.f(dict(partage_prefixe=True), "mistral", tokens=9_517, avant=("forme:gabarit",), p=0.5)
        self.assertAlmostEqual(lo, 1.38, delta=0.02)
        lo, _, _ = self.f(dict(partage_prefixe=True), "mistral", tokens=6_708, avant=("forme:gabarit",), p=0.5)
        self.assertAlmostEqual(lo, 1.30, delta=0.01)      # 2 fois le règlement : juste à la limite
        pref = m.FORMES_BANC["mistral"].avec_reglement(3_354, tokens=9_517).gabarit_fige().prefixe
        self.assertAlmostEqual(pref * 8 * 128 * 2 * 2 / 1e6, 50, delta=0.1)

    def test_transposition_version_4(self):
        """Section 3.8, version 4 : préfixe 6 044 après le gabarit, partie propre 802, lot de 32."""
        g = m.FORMES_BANC["mistral"].gabarit_fige()
        T, u, b, W, k = g.prefixe, round(g.propre_moyen), 32, m.octets_poids_lus(MISTRAL), 163_840
        self.assertEqual((T, u), (6_044, 802))
        self.assertAlmostEqual((T + u) / (T / b + u), 6.91, delta=0.01)
        self.assertAlmostEqual((W + b * (T + u) * k) / (W + T * k + b * u * k), 2.07, delta=0.01)
        self.assertAlmostEqual(T * 8 * 128 * 2 * 2 / 1e6, 24.8, delta=0.05)          # 25 Mo par couche en BF16

    def test_prediction_marche_1(self):
        """Section 3.2 : au centre, Mistral de 2 677 à 10 792 clients/h ; au débit de la référence, le tour passe
        de 10 s à 2,6 s et la part du préremplissage de 68 % à 7 %."""
        f = m.FORMES_BANC["mistral"]
        ref = m.debit_sous_seuil(f, MISTRAL, "H100", m.Reglage(**m.CENTRE))
        apres = m.debit_sous_seuil(f.gabarit_fige(), MISTRAL, "H100", m.Reglage(**m.CENTRE))
        self.assertAlmostEqual(ref.clients_h, 2_677, delta=10)
        self.assertAlmostEqual(apres.clients_h, 10_792, delta=40)
        self.assertAlmostEqual(ref.part_prefill, 0.68, delta=0.01)
        r = m.regime(ref.clients_h / 3600, f.gabarit_fige(), MISTRAL, "H100", m.Reglage(**m.CENTRE))
        self.assertAlmostEqual(r.tour_s, 2.65, delta=0.05)
        self.assertAlmostEqual(r.part_prefill, 0.07, delta=0.01)
        self.assertAlmostEqual(self.f("forme:recalcul_par_tour=0", "mistral")[1], 1.58, delta=0.02)

    def test_gemma(self):
        self.proche(self.f("forme:gabarit", "gemma"), (1.55, 1.95, 2.12))
        self.proche(self.f(dict(hote=True), "gemma"), (1.35, 1.66, 1.77))
        self.proche(self.f(dict(partage_prefixe=True), "gemma", avant=("forme:gabarit",)), (1.12, 1.14, 1.29))


class K_Mesures_H100(unittest.TestCase):
    """Version 5 : k_dec, k_pre, la forme de Gemma et la prédiction de référence, tirés de l'essai rapide du 09/11."""

    def test_k_pre_du_banc_de_sante(self):
        # k_pre = rho / (lambda x préremplissage idéal), rho = 1 - pas mémoire / temps par token mesuré
        for nom, ka, attendu in (("gemma", 1.2, 2.34), ("gemma", 1.6, 2.07), ("gemma", 2.5, 1.47), ("mistral", 1.6, 2.43)):
            self.assertAlmostEqual(m.k_pre_depuis_sante(nom, ka), attendu, delta=0.01, msg=(nom, ka))

    def test_calcul_de_k_pre_gemma_a_la_main(self):
        x = m.MESURES_H100["gemma"]
        lot = 1.948433 * 199 * 0.040735                              # Little : 15,8 séquences en décodage
        self.assertAlmostEqual(lot, 15.79, delta=0.01)
        kv = m.kv_lu_par_seq(GEMMA, 3_113, 0, 2)                      # 1 024 x 819 200 + 3 113 x 81 920 octets
        self.assertEqual(kv, 1_024 * 819_200 + 3_113 * 81_920)
        t_mem = (1.72 * m.octets_poids_lus(GEMMA) + 1.6 * lot * kv) / 3.35e12
        self.assertAlmostEqual(t_mem * 1e3, 24.74, delta=0.05)
        rho = 1 - t_mem / x["tpot_sante_s"]
        self.assertAlmostEqual(rho, 0.393, delta=0.002)
        self.assertAlmostEqual(m.secondes_prefill(GEMMA, "H100", 0, 3_013, 1.0) * 1e3, 97.4, delta=0.3)

    @unittest.skipUnless((m.SEANCE_H100 / "gemma" / "calme" / "journal.jsonl").exists(), "séance H100 absente")
    def test_k_dec_du_palier_zero(self):
        self.assertAlmostEqual(m.k_dec_depuis_palier_zero("gemma"), 1.72, delta=0.01)
        self.assertAlmostEqual(m.k_dec_depuis_palier_zero("mistral"), 1.31, delta=0.01)

    def test_le_modele_retrouve_le_palier_zero(self):
        """Tour moyen côté agent mesuré au palier zéro : 3,00 s ; le modèle, à faible charge, 2,93 s."""
        g = m.regime(0.01, m.FORMES_H100["gemma"], GEMMA, "H100", m.reglage_h100("gemma"))
        self.assertAlmostEqual(g.tour_s, 3.00, delta=0.15)
        self.assertAlmostEqual(g.pas_s * 1e3, 16.6, delta=0.3)       # 17,3 ms mesurés au lot de 1,4

    def test_prediction_de_reference_gemma(self):
        lo, c, hi = m.fourchette_h100("gemma")
        self.assertAlmostEqual(c, 2_461, delta=15)
        self.assertAlmostEqual(lo, 2_277, delta=15)
        self.assertAlmostEqual(hi, 3_024, delta=20)
        r = m.debit_h100("gemma")
        self.assertAlmostEqual(r.tour_s * 2.0, 10.0, delta=0.01)       # le seuil : tour p95 = 2 x tour moyen
        self.assertAlmostEqual(r.lot, 8.9, delta=0.1)
        lim = m.limite_physique(m.FORMES_H100["gemma"], GEMMA).clients_h
        self.assertAlmostEqual(lim, 37_451, delta=100)
        self.assertAlmostEqual(c / lim, 0.066, delta=0.002)

    def test_escalier_gemma(self):
        ref = m.debit_h100("gemma").clients_h
        f = m.FORMES_H100["gemma"]
        for chg, forme, attendu in ((dict(), f.gabarit_fige(), 1.60), (dict(hote=True), f, 1.47),
                                    (dict(kv_octets=1), f, 1.47),
                                    (dict(tau=2.5, gamma=3, cout_brouillon=0.12), f, 1.61),
                                    (dict(partage_prefixe=True), f, 1.05)):
            self.assertAlmostEqual(m.debit_h100("gemma", forme=forme, **chg).clients_h / ref, attendu, delta=0.02, msg=chg)
        self.assertAlmostEqual(m.debit_h100("gemma", k_dec_facteur=0.95).clients_h / ref, 1.04, delta=0.01)


class L_Recalage_v6(unittest.TestCase):
    """Tolérance choisie : 10 % sur le tour moyen et le tour p95 au palier tenu (33/min), instable au palier qui
    dérive (41/min : lot, file et cache montent pendant la fenêtre, p95 plafonné par la patience de 30 s)."""

    def test_palier_33_reproduit(self):
        g = m.regime_v6("gemma", 33)
        self.assertTrue(g.stable)
        self.assertAlmostEqual(g.tour_s / 5.36, 1.0, delta=0.10)                       # 5,33 s modèle
        self.assertAlmostEqual(g.tour_s * m.RECALAGE_V6["facteur_p95"] / 11.55, 1.0, delta=0.10)  # 11,2 s
        self.assertLess(g.garde, 0.05)                                                 # ~2 % mesurés
        self.assertGreater(g.garde_intra, 0.9)                                         # 99 % gardés entre appels d'un tour
        self.assertAlmostEqual(g.rotation_s, 5.5, delta=0.5)                          # bien sous 31,6 s
        self.assertAlmostEqual(g.lot, 8.4, delta=1.5)
        self.assertAlmostEqual(g.neufs_s / 5_361, 1.0, delta=0.25)                     # +20 % : écart connu, noté au plan

    def test_palier_41_instable(self):
        self.assertFalse(m.regime_v6("gemma", 41).stable)

    def test_version_5_se_trompait_sur_la_survie(self):
        """Sans la rotation LRU, le modèle gardait plus de la moitié des caches à 33/min (mesuré : ~2 %)."""
        g = m.regime(33 / 60, m.FORMES_V6["gemma"], GEMMA, "H100", m.reglage_h100("gemma", k_pre=1.8))
        self.assertGreater(g.garde, 0.5)

    def test_reference_recalee(self):
        lo, c, hi = m.fourchette_v6("gemma")
        self.assertAlmostEqual(c, 1_789, delta=15)
        self.assertAlmostEqual(lo, 1_588, delta=15)
        self.assertAlmostEqual(hi, 2_032, delta=15)
        for debit, p95 in ((24, 8.8), (28, 9.6)):                                    # les deux paliers à jouer
            self.assertAlmostEqual(m.regime_v6("gemma", debit).tour_s * 2.1, p95, delta=0.1)

    def test_marches_du_recalcul(self):
        f = m.FORMES_V6["gemma"]
        for forme, chg, attendu in ((f, dict(hote=True), 2.03), (f.gabarit_fige(), {}, 1.91),
                                    (f.gabarit_fige(), dict(hote=True), 2.79)):
            self.assertAlmostEqual(m.gain_v6("gemma", forme, **chg)[1], attendu, delta=0.02, msg=chg)
        g = m.regime_v6("gemma", 33, hote=True)
        self.assertGreater(g.garde, 0.99)
        self.assertLess(g.pcie, 0.1)
        # 200 Gio d'hôte suffisent presque : la rotation sur le CPU dure des minutes
        self.assertGreater(m.debit_v6("gemma", hote=True, cpu_octets=200 * m.GIO).clients_h / 1_789, 1.85)

    @unittest.skipUnless((m.SEANCE_REPERAGE / "escalier" / "journal.jsonl").exists(), "journal du repérage absent")
    def test_journal_du_reperage(self):
        e = m.lire_escalier()
        self.assertEqual(e[33.0]["tours"], 1_095)
        self.assertAlmostEqual(e[33.0]["tour_p95_s"], 11.5, delta=0.1)
        self.assertAlmostEqual(e[33.0]["tour_moyen_s"], 5.36, delta=0.02)
        self.assertAlmostEqual(e[33.0]["cache_touche"], 0.775, delta=0.005)
        self.assertGreater(e[33.0]["suivants_perdus"], 0.99)
        self.assertAlmostEqual(e[41.0]["tour_p95_s"], 30.0, delta=0.1)


class M_Marches_suivantes_v7(unittest.TestCase):
    def test_base_cumul(self):
        ref, _ = m.predire_v7("cumul")
        self.assertAlmostEqual(ref.clients_h, 4_991, delta=20)       # gabarit + hôte à 200 Gio
        self.assertAlmostEqual(ref.part_prefill, 0.12, delta=0.02)   # le préremplissage ne domine plus
        self.assertAlmostEqual(ref.garde, 1.0, delta=0.01)
        self.assertEqual(m.paliers_v7(ref.clients_h), (71, 79, 91))

    def test_marches_sur_le_cumul(self):
        ref, lignes = m.predire_v7("cumul")
        seules = {n: a.clients_h / ref.clients_h for n, a, _ in lignes}
        cumul = {n: c.clients_h for n, _, c in lignes}
        self.assertAlmostEqual(seules["moteur"], 1.05, delta=0.01)
        self.assertAlmostEqual(seules["fp8"], 1.60, delta=0.02)
        self.assertAlmostEqual(seules["mtp"], 1.85, delta=0.02)
        self.assertAlmostEqual(cumul["moteur"], 5_255, delta=30)
        self.assertAlmostEqual(cumul["fp8"], 8_409, delta=50)
        self.assertAlmostEqual(cumul["mtp"], 14_930, delta=100)
        self.assertAlmostEqual(lignes[-1][2].lot, 32.0, delta=0.01)   # --max-num-seqs 32 atteint

    def test_mtp_sans_fp8_bute_sur_le_cpu(self):
        """Sans FP8, le MTP fait tourner les 200 Gio du CPU trop vite : la moitié des caches est perdue."""
        ref, _ = m.predire_v7("cumul")
        f, chg = m._forme_base("cumul"), m.BASES_V7["cumul"][1]
        g = m.debit_v6("gemma", f, **chg, **m.MARCHES_V7["mtp"])
        self.assertLess(g.garde, 0.5)
        g8 = m.debit_v6("gemma", f, **chg, **m.MARCHES_V7["mtp"], **m.MARCHES_V7["fp8"])
        self.assertGreater(g8.garde, 0.9)

    def test_recalage_sur_la_base_mesuree(self):
        k = m.k_pre_pour("cumul", 4_000)
        self.assertAlmostEqual(m.predire_v7("cumul", k_pre=k)[0].clients_h, 4_000, delta=20)
        ref, lignes = m.predire_v7("cumul", clients_h_mesures=4_000)
        self.assertAlmostEqual(ref.clients_h, 4_000, delta=20)
        with self.assertRaises(ValueError):
            m.k_pre_pour("cumul", 20_000)


class N_Recalage_sur_les_marches_v9(unittest.TestCase):
    """Version 9 : le modèle recalé sur les 9 paliers des marches 1 à 4 (09/11)."""

    def test_forme_mesuree(self):
        f, g = m.FORME_V9, m.FORME_V9.gabarit_fige()
        self.assertAlmostEqual(f.propre_moyen, 2_856, delta=40)   # au-delà du préfixe, tour suivant, sans gabarit
        self.assertAlmostEqual(g.propre_moyen, 800, delta=20)     # avec le gabarit
        self.assertAlmostEqual(f.appels, 7.35, delta=0.01)

    def test_les_paliers_mesures(self):
        """Chaque palier sous 10 s à 7 % près sur le tour p95 ; la marche 2 rejetée à 53/min."""
        for base, pts in m.MESURES_MARCHES.items():
            for cm, p95, _neufs, _lot, _perdus in pts:
                r = m.regime_v9(base, cm)
                if p95 > 12:
                    continue
                self.assertTrue(r.stable, (base, cm))
                self.assertAlmostEqual(r.tour_s * m.P95_V9, p95, delta=0.075 * p95, msg=(base, cm))
        self.assertGreater(m.regime_v9("hote", 53).tour_s * m.P95_V9, 10)

    def test_limites(self):
        lim = {b: m.debit_v9(b).clients_h for b in m.BASES_V9}
        self.assertAlmostEqual(lim["reference"], 1_657, delta=0.03 * 1_657)
        self.assertAlmostEqual(lim["hote"], 2_845, delta=0.03 * 2_845)
        self.assertGreater(lim["gabarit"], 3_600)                   # non atteinte à 60/min
        self.assertGreater(lim["cumul400"], 3_960)                  # non atteinte à 66/min
        self.assertAlmostEqual(lim["cumul"], 6_041, delta=60)
        self.assertLess(lim["cumul"], lim["cumul400"])             # 200 Gio coûtent face aux 400 de la marche 4
        self.assertLess(lim["cumul"], lim["cumul_natif"])

    def test_ecart_de_l_hote(self):
        """Du parfait (400 Gio, 50 Go/s, éviction nette) au simple à 200 Gio : de x2,55 à x1,70."""
        G, ref = m.GIO, m.debit_v9("reference").clients_h
        parfait = dict(hote=True, cpu_octets=400 * G, hote_o_s=50e9, cpu_utile=1.0, sigma_hote=None, t_fixe_s=0)
        d = lambda **c: m.debit_sous_seuil(m.FORME_V9, m.ARCHIS["gemma"], "H100", m.reglage_v9(**dict(parfait, **c)),
                                           facteur_p95=m.P95_V9).clients_h / ref
        self.assertAlmostEqual(d(), 2.55, delta=0.05)
        self.assertAlmostEqual(d(cpu_octets=200 * G), 2.17, delta=0.05)
        self.assertAlmostEqual(m.debit_v9("hote").clients_h / ref, 1.70, delta=0.05)

    def test_marches_5_a_7(self):
        lig = {n: (lo, c, hi) for n, lo, c, hi in m.fourchette_marches_v9("cumul")}
        self.assertAlmostEqual(lig["base"][1], 6_041, delta=60)
        self.assertAlmostEqual(lig["moteur"][1], 6_346, delta=60)
        self.assertAlmostEqual(lig["fp8"][1], 9_089, delta=90)
        self.assertAlmostEqual(lig["mtp"][1], 13_731, delta=140)
        self.assertTrue(all(lo <= c <= hi for lo, c, hi in lig.values()))
        _, lignes = m.predire_v9("cumul")
        self.assertAlmostEqual(lignes[-1][2].lot, 32.0, delta=0.01)          # --max-num-seqs 32 atteint au MTP
        self.assertGreater(m.predire_v9("cumul", lot_max=64)[1][-1][2].clients_h, 15_000)

    def test_versions_anterieures_intactes(self):
        """Les nouveaux champs gardent leurs valeurs par défaut : la v7 rend ses chiffres écrits."""
        self.assertAlmostEqual(m.predire_v7("cumul")[0].clients_h, 4_991, delta=20)

    @unittest.skipUnless((m.SEANCE_MARCHES / "m3-gabarit" / "journal.jsonl").exists(), "journaux de la séance absents")
    def test_lecture_des_journaux(self):
        o = m.lire_marches()
        g = o[("m3-gabarit", 41.0)]
        self.assertAlmostEqual(g["croissance"], 124, delta=3)
        self.assertAlmostEqual(g["au_dela_prefixe"], 802, delta=10)
        self.assertAlmostEqual(g["perdus"], 0.77, delta=0.02)
        self.assertAlmostEqual(o[("m2-hote", 53.0)]["perdus"], 0.08, delta=0.01)
        self.assertAlmostEqual(o[("m4-cumul", 66.0)]["perdus"], 0.0, delta=0.01)


class O_Compression_v10(unittest.TestCase):
    """Version 10 : le cache compressé au-delà du FP8, après les marches 5 à 7."""

    def test_le_plafond_de_lot_d_abord(self):
        apres, avant = m.gain_v10("plafond", lot_max=32)
        self.assertAlmostEqual(avant, 15_270, delta=150)
        self.assertAlmostEqual(apres / avant, 1.24, delta=0.02)

    def test_gains_centraux(self):
        g = {n: (lambda a, b: a / b)(*m.gain_v10(n)) for n in ("kv_unique", "int4", "nvfp4", "tq_k8v4", "int4_kv_unique")}
        self.assertAlmostEqual(g["kv_unique"], 1.04, delta=0.01)
        self.assertAlmostEqual(g["int4"], 1.16, delta=0.015)
        self.assertAlmostEqual(g["nvfp4"], 1.15, delta=0.015)
        self.assertAlmostEqual(g["tq_k8v4"], 1.085, delta=0.015)
        self.assertGreater(g["int4_kv_unique"], g["int4"])

    def test_le_gain_tient_a_la_vitesse_du_preremplissage(self):
        """Après les marches 5 à 7, la carte préremplit 60 % du temps : un moteur d'attention 10 % plus lent au
        préremplissage (Triton au lieu de FA3/FA4) mange les deux tiers du gain de l'INT4."""
        _, avant = m.gain_v10("int4")
        f = m.FORME_V9.gabarit_fige()
        c = dict(m.base_v10(lot_max=None), kv_octets=0.516, k_pre=m.RECALAGE_V9["k_pre"] * 1.10)
        lent = m.debit_sous_seuil(f, m.ARCHIS["gemma"], "H100", m.reglage_v9(**c), facteur_p95=m.P95_V9).clients_h
        self.assertAlmostEqual(lent / avant, 1.055, delta=0.015)
        g, _ = m.gain_v10("int4_glissantes")
        self.assertAlmostEqual(g / avant, 1.175, delta=0.015)     # les pleines en FP8 : rien de perdu

    def test_le_gain_depend_de_k_att(self):
        """Lire le cache coûte k_att : au coin 1,6 la compression vaut deux fois plus qu'au coin 0,6."""
        bas = m.gain_v10("int4", coin=m.COINS_V9[0][0], facteur_p95=2.09)
        haut = m.gain_v10("int4", coin=m.COINS_V9[2][0], facteur_p95=2.09)
        self.assertLess(bas[0] / bas[1], 1.13)
        self.assertGreater(haut[0] / haut[1], 1.22)

    def test_kv_unique_divise_les_couches_pleines(self):
        a = m.ARCHIS["gemma"]
        plein = sum(m.kv_token(g, 1) for g in a.groupes if g.k_egal_v)
        self.assertEqual(plein, 40_960)        # 10 couches x 2 x 4 têtes x 512 en FP8
        r0 = m.regime_v9("cumul", 60, **m.MARCHES_V7["fp8"])
        r1 = m.regime_v9("cumul", 60, kv_unique=True, **m.MARCHES_V7["fp8"])
        self.assertLess(r1.pas_s, r0.pas_s)


class P_Plafond_v11(unittest.TestCase):
    """Version 11 : recalage sur les marches 5 à 7 du 09/11 au soir, plafond de lot relevé."""

    def test_base_mesuree(self):
        for cm, p95, _lot in m.MESURES_MARCHES2["base"]:
            r = m.regime_v11(cm)
            self.assertAlmostEqual(r.tour_s * m.P95_V9, p95, delta=0.03 * p95, msg=cm)
        self.assertAlmostEqual(m.debit_v11().clients_h, 5_945, delta=0.04 * 5_945)

    def test_fp8_et_mtp_rejetes_au_plafond_32(self):
        self.assertGreater(m.regime_v11(119, 32, ("fp8",)).tour_s * m.P95_V9, 10)
        self.assertFalse(m.regime_v11(212, 32, ("fp8", "mtp")).stable)

    def test_plafond(self):
        b32, b64 = m.debit_v11(32).clients_h, m.debit_v11(64).clients_h
        self.assertAlmostEqual(b64 / b32, 1.08, delta=0.02)             # la base ne remplit pas 64 places
        t32, t64, t128 = (m.debit_v11(p, ("fp8", "mtp")).clients_h for p in (32, 64, 128))
        self.assertAlmostEqual(t64, 13_316, delta=130)
        self.assertAlmostEqual(t64 / t32, 1.24, delta=0.02)
        self.assertLess(t128 / t64, 1.05)                                # 64 places suffisent
        self.assertAlmostEqual(m.debit_v11(64, ("fp8",)).clients_h / b64, 1.03, delta=0.02)

    def test_fp8_paye_sous_le_mtp(self):
        """Le FP8 ne fait pas gagner de temps ; il garde les caches quand le MTP fait grossir le lot."""
        sans, avec = m.debit_v11(64, ("mtp",)), m.debit_v11(64, ("fp8", "mtp"))
        self.assertGreater(avec.clients_h / sans.clients_h, 1.07)
        self.assertGreater(avec.garde, sans.garde + 0.08)

    def test_paliers_visent_bas(self):
        lo, c, hi = m.fourchette_v11(64, ("fp8", "mtp"))
        p = m.paliers_v11(lo, c)
        self.assertLess(p[0], lo / 60)
        self.assertLess(p[1], c / 60)
        self.assertTrue(p[0] < p[1] < p[2])


class Q_Agent_et_poids_v12(unittest.TestCase):
    """Version 12 : l'agent qui travaille moins, les poids en 4 bits, après FP8 et MTP au plafond 64."""

    def test_forme_des_variantes(self):
        f0, f = m.forme_agent_v12(), m.forme_agent_v12("code_raccourcir")
        self.assertAlmostEqual(f0.appels - f.appels, 1.44, places=6)
        croissance = lambda x: (x.appels - 1) * x.entree_par_appel
        self.assertAlmostEqual(croissance(f0) - croissance(f), 240, places=6)
        self.assertAlmostEqual(f0.generes - f.generes, 1.44 * 36.7, places=6)

    def test_gains_agent(self):
        g = {a: m.gain_v12(a)[0] for a in m.AGENT_V12}
        self.assertAlmostEqual(g["parallele"], 1.05, delta=0.01)
        self.assertAlmostEqual(g["raccourcir"], 1.11, delta=0.01)
        self.assertAlmostEqual(g["code"], 1.17, delta=0.01)
        self.assertAlmostEqual(g["code_raccourcir"], 1.30, delta=0.015)

    def test_w4a16_perd_apres_le_mtp(self):
        """Activations en BF16 : le préremplissage double, et il fait 40 % du temps après le MTP."""
        self.assertLess(m.gain_v12(poids="w4a16")[2], 0.85)
        self.assertGreater(m.gain_v12(poids="w4a16", marches=())[0], 1.0)

    def test_w4a8_depend_de_son_noyau(self):
        self.assertAlmostEqual(m.gain_v12(poids="w4a8", pre=1.0)[0], 1.18, delta=0.015)
        self.assertAlmostEqual(m.gain_v12(poids="w4a8", pre=1.3)[0], 1.025, delta=0.015)

    def test_les_versions_ecrites_ne_bougent_pas(self):
        self.assertAlmostEqual(m.debit_v11(64, ("fp8", "mtp")).clients_h, 13_316, delta=130)


class R_Plafond64_v13(unittest.TestCase):
    """Version 13 : la séance « plafond 64 » du 10/11 (moteur, FP8 rejeté, MTP débordé)."""

    def p95(self, cm, **c):
        r = m.regime(cm / 60, m.forme_agent_v12().gabarit_fige(), m.ARCHIS["gemma"], "H100",
                     m.reglage_v11(64, (), **dict(m.RECALAGE_V13, **c)))
        return r.tour_s * m.P95_V9

    def test_moteur(self):
        for cm, p in ((95, 9.086), (104, 9.522), (114, 10.859)):
            self.assertAlmostEqual(self.p95(cm), p, delta=0.035 * p, msg=cm)
        self.assertAlmostEqual(m.debit_v13().clients_h, 6_455, delta=0.02 * 6_455)

    def test_fp8_rejete(self):
        self.assertAlmostEqual(m.debit_v13(fp8=True).clients_h, 5_615, delta=0.03 * 5_615)
        self.assertLess(m.debit_v13(fp8=True).clients_h / m.debit_v13().clients_h, 0.9)

    def test_mtp_sur_fp8_deborde_a_185(self):
        self.assertLess(m.debit_v13(fp8=True, mtp=True).clients_h, 185 * 60)
        self.assertLess(m.debit_v13(fp8=True, mtp=True).clients_h, 170 * 60)

    def test_predictions(self):
        mtp, al, al_mtp = (m.debit_v13(mtp=True).clients_h, m.debit_v13("allege").clients_h,
                           m.debit_v13("allege", mtp=True).clients_h)
        self.assertAlmostEqual(mtp, 9_674, delta=100)
        self.assertAlmostEqual(al, 9_737, delta=100)
        self.assertAlmostEqual(al_mtp, 12_706, delta=130)
        self.assertLess(mtp, 185 * 60)                                   # plus bas que 185/min
        self.assertLess(m.debit_v13(mtp=True, plafond=128).clients_h / mtp, 1.01)   # 64 places suffisent


class S_MTP_allege_v14(unittest.TestCase):
    """Version 14 : MTP sans FP8 et agent allégé mesurés le 10/11."""

    def p95(self, cm, allege, mtp):
        f = m.forme_allegee_v14() if allege else m.FORME_V12
        c = dict(m.RECALAGE_V13)
        if mtp:
            f = m.replace(f, recalcul_par_appel=f.recalcul_par_appel + m.MTP_RECALCUL_V14)
            c.update(m.MTP_V14)
        r = m.regime(cm / 60, f.gabarit_fige(), m.ARCHIS["gemma"], "H100", m.reglage_v11(64, (), **c))
        return r.tour_s * m.P95_V9 if r.stable else float("inf")

    def test_paliers(self):
        for cm, p, al, mt in ((130, 4.596, False, True), (145, 5.339, False, True), (160, 6.761, False, True),
                              (175, 4.862, True, True), (190, 6.668, True, True), (135, 11.943, True, False)):
            self.assertAlmostEqual(self.p95(cm, al, mt), p, delta=0.08 * p, msg=(cm, al, mt))
        self.assertEqual(self.p95(210, True, True), float("inf"))       # débordé, comme mesuré

    def test_limites(self):
        self.assertAlmostEqual(m.debit_v14(allege=True, mtp=True).clients_h, 11_667, delta=0.06 * 11_667)
        self.assertLess(m.debit_v14(allege=True).clients_h, 8_100)
        self.assertGreater(m.debit_v14(mtp=True).clients_h, 9_600)

    def test_l_allege_ne_retire_pas_le_decodage(self):
        self.assertAlmostEqual(m.forme_allegee_v14().generes, m.FORME_V12.generes, places=6)



class T_F1_et_banc_v15(unittest.TestCase):
    def test_f1_vaut_un_peu_plus_de_7_pourcent_sur_la_finale(self):
        a = m.debit_v15().clients_h
        b = m.debit_v15(f1=True).clients_h
        self.assertAlmostEqual(a, m.debit_v14(mtp=True, recalcul_mtp=10).clients_h, places=6)
        self.assertGreater(b / a, 1.06)
        self.assertLess(b / a, 1.10)

    def test_un_pas_plus_rapide_rend_plus_de_clients(self):
        a = m.debit_v15(pas=(0.015, 0.0008)).clients_h
        b = m.debit_v15(pas=(0.012, 0.0006)).clients_h
        self.assertGreater(b, a)
        self.assertGreater(m.debit_v15(tau=4.0).clients_h, m.debit_v15().clients_h)



class U_Genou_du_lien_v16(unittest.TestCase):
    def test_le_genou_retombe_sur_la_mesure(self):
        """Le premier token p99 franchit 2 s à 180/min, le tour p95 10 s à 183,7/min : le genou du lien est entre."""
        for pente in m.PENTES_LIEN:
            self.assertGreater(m.genou_lien(pente=pente), 179.0)
            self.assertLess(m.genou_lien(pente=pente), 185.0)

    def test_le_lien_natif_vaut_bien_moins_que_x1_43(self):
        for pente in m.PENTES_LIEN:
            g = m.genou_lien(25e9, pente=pente) / m.genou_lien(pente=pente)
            self.assertGreater(g, 1.03); self.assertLess(g, 1.15)

    def test_limite_au_plus_petit_des_deux(self):
        r = m.limite_v16()
        self.assertEqual(r["goulot"], "lien")
        self.assertEqual(m.limite_v16(octets_seq=0.5)["goulot"], "pas")



class V_Gemma26B_v17(unittest.TestCase):
    def test_les_parametres_retombent_sur_le_depot(self):
        a = m.ARCHIS["gemma26"]
        self.assertAlmostEqual(m.params_texte(a) / 25.2e9, 1.0, delta=0.01)        # 25,2B annoncés sans la vision
        self.assertLess(m.params_texte(a), a.total_hf)
        self.assertEqual(m.kv_token(a.groupes[0], 2), 204_800)                     # 4 fois moins que le 31B
        self.assertEqual(m.kv_token(a.groupes[1], 2), 20_480)

    def test_huit_experts_sur_128_calculent(self):
        f = m.facteur_calcul_moe()
        self.assertGreater(f, 0.12); self.assertLess(f, 0.22)

    def test_la_limite_physique_du_26b(self):
        p31 = m.limite_physique(m.FORME_V12, m.ARCHIS["gemma"]).clients_h
        p26 = m.limite_physique_26b().clients_h
        self.assertAlmostEqual(p31, 39_852, delta=50)                              # la borne de recherche n'y change rien
        self.assertGreater(p26, 4 * p31); self.assertLess(p26, 5 * p31)



class W_Moteur_CPU_v18(unittest.TestCase):
    def test_le_cpu_du_moteur_est_cache_pour_le_31b_et_borne_le_26b(self):
        self.assertLess(m.pas_minimal_moteur(19), 0.047)      # 31B à 177/min : la carte borne (94,9 % d'occupation)
        self.assertGreater(m.pas_minimal_moteur(54), 0.050)   # 26B à 372/min : le pas mesuré est de 63 ms


if __name__ == "__main__":
    unittest.main()
