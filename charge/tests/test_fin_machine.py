"""charge/pod/fin_machine.sh à sec (SIMULATION=1) : la machine, seule propriétaire de sa fin (troisième relecture de Sol) —
producteurs arrêtés, archive publiée atomiquement, destruction seulement sur preuve liée (instance, exécution,
empreinte), sinon arrêt ; une reprise invalide l'ancienne preuve ; une instance redémarrée garde son archive."""
import hashlib
import os
import subprocess
import tempfile
import time
import unittest

ICI = os.path.dirname(os.path.abspath(__file__))
FIN = os.path.join(os.path.dirname(ICI), "pod", "fin_machine.sh")


def lancer(w, fin_dans_s=2, **env):
    e = {**os.environ, "W": w, "FIN_ABSOLUE_EPOCH": str(int(time.time()) + fin_dans_s), "SIMULATION": "1", "ID_INSTANCE": "777",
         "ATTENTE_PREUVE_S": "6", "MARGE_S": "0", "PERIODE_S": "0.2", "PERIODE_PREUVE_S": "0.2", "GRACE_S": "1", **env}
    e.pop("CONTAINER_ID", None)
    return subprocess.Popen(["bash", FIN], env=e)


def attendre(cond, s=30):
    for _ in range(int(s * 10)):
        if cond():
            return True
        time.sleep(0.1)
    return False


class FinMachine(unittest.TestCase):
    def setUp(self):
        self.w = tempfile.mkdtemp()
        self.d = os.path.join(self.w, "fin")

    def seance(self, execution="ex-1"):
        s = os.path.join(self.w, "seance")
        os.makedirs(os.path.join(s, "diagnostic"), exist_ok=True)
        open(os.path.join(s, "execution"), "w").write(execution + "\n")
        open(os.path.join(s, "diagnostic", "journal.jsonl"), "w").write('{"t": 1}\n')

    def action(self):
        f = os.path.join(self.d, "action")
        return open(f).read().strip() if os.path.exists(f) else None

    def journal(self):
        return open(os.path.join(self.d, "fin.log")).read()

    def test_avant_tout_ssh_echeance_arret_jamais_destruction(self):
        # le Mac coupé au démarrage : rien d'envoyé, pas de séance ; à l'échéance : ARRÊT, pas de destruction
        p = lancer(self.w)
        p.wait(30)
        self.assertEqual(self.action(), "arret")
        self.assertIn("pas de dossier de séance", self.journal())

    def test_echeance_producteurs_arretes_archive_puis_arret(self):
        self.seance()
        prod = subprocess.Popen(["sleep", "300"])
        open(os.path.join(self.w, "seance.pid"), "w").write(str(prod.pid))
        p = lancer(self.w, GRACE_S="999")
        # (20/11) 40 s ne suffisaient plus sur le Mac (39,9 et 40,2 s mesurées pour le même script, inchangé) : l'attente
        # du test seule est allongée, rien de la fin de la machine ne change
        p.wait(90)
        self.assertIsNotNone(prod.poll())                                   # le producteur est mort avant l'archive
        self.assertEqual(self.action(), "arret")                            # aucune preuve : arrêt
        a = os.path.join(self.w, "seance-finale.tar.zst")
        sha = hashlib.sha256(open(a, "rb").read()).hexdigest()
        self.assertEqual(open(a + ".sha256").read().split()[0], sha)
        self.assertIn(f'"empreinte": "{sha}"', open(os.path.join(self.d, "archive.json")).read())
        self.assertFalse(os.path.exists(a + ".tmp"))

    def test_installation_des_candidats_arretee_avant_l_archive(self):
        # (porte 0, relecture de Sol du 20/11, P0) le job des candidats en fond (seance/etapes/candidats.pid) est un
        # producteur : arrêté et vérifié avant l'archive, comme la séance
        self.seance("ex-c")
        os.makedirs(os.path.join(self.w, "seance", "etapes"), exist_ok=True)
        prod = subprocess.Popen(["sleep", "300"])
        open(os.path.join(self.w, "seance", "etapes", "candidats.pid"), "w").write(str(prod.pid))
        p = lancer(self.w, GRACE_S="999")
        p.wait(90)
        self.assertIsNotNone(prod.poll())
        self.assertIn("arrêt des producteurs", self.journal())
        self.assertIn(str(prod.pid), self.journal())
        self.assertTrue(os.path.exists(os.path.join(self.w, "seance-finale.tar.zst")))

    def test_fin_normale_destruction_seulement_apres_preuve_liee(self):
        self.seance("ex-2")
        os.makedirs(self.d, exist_ok=True)
        open(os.path.join(self.d, "demande-fin"), "w").close()
        p = lancer(self.w, fin_dans_s=3600, ATTENTE_PREUVE_S="20")
        aj = os.path.join(self.d, "archive.json")
        self.assertTrue(attendre(lambda: os.path.exists(aj)))
        self.assertIsNone(self.action())                                    # rien avant la preuve
        sha = open(os.path.join(self.w, "seance-finale.tar.zst.sha256")).read().split()[0]
        open(os.path.join(self.d, "preuve.txt"), "w").write(f"777 ex-2 {sha}\n")
        p.wait(30)
        self.assertEqual(self.action(), "destruction")
        j = self.journal()
        self.assertLess(j.index("preuve reconnue"), j.index("DESTRUCTION"))

    def test_preuve_d_une_autre_execution_refusee(self):
        self.seance("ex-nouvelle")
        os.makedirs(self.d, exist_ok=True)
        open(os.path.join(self.d, "demande-fin"), "w").close()
        p = lancer(self.w, fin_dans_s=3600)
        self.assertTrue(attendre(lambda: os.path.exists(os.path.join(self.d, "archive.json"))))
        sha = open(os.path.join(self.w, "seance-finale.tar.zst.sha256")).read().split()[0]
        open(os.path.join(self.d, "preuve.txt"), "w").write(f"777 ex-ancienne {sha}\n")   # l'exécution d'avant la reprise
        p.wait(30)
        self.assertEqual(self.action(), "arret")
        self.assertIn("preuve REFUSÉE", self.journal())

    def test_redemarree_garde_son_archive_puis_detruit_sur_preuve(self):
        self.seance("ex-3")
        p = lancer(self.w)
        p.wait(30)
        self.assertEqual(self.action(), "arret")
        sha = open(os.path.join(self.w, "seance-finale.tar.zst.sha256")).read().split()[0]
        os.remove(os.path.join(self.d, "action"))
        open(os.path.join(self.w, "seance", "nouveau"), "w").write("x")     # ne doit pas changer l'archive publiée
        p = lancer(self.w, RECUP_S="20")                                    # le redémarrage (onstart) : la récupération
        self.assertTrue(attendre(lambda: "récupération" in self.journal()))
        self.assertEqual(open(os.path.join(self.w, "seance-finale.tar.zst.sha256")).read().split()[0], sha)
        open(os.path.join(self.d, "preuve.txt"), "w").write(f"777 ex-3 {sha}\n")
        p.wait(30)
        self.assertEqual(self.action(), "destruction")

    def test_producteur_survivant_copie_prouvee_mais_arret(self):
        # quatrième relecture de Sol (P0-1) : un producteur survit ⇒ l'archive est faite (« destructible »: false), la copie
        # est prouvée, mais la clôture finit par l'ARRÊT, jamais la destruction
        self.seance("ex-5")
        os.makedirs(self.d, exist_ok=True)
        open(os.path.join(self.d, "demande-fin"), "w").close()
        p = lancer(self.w, fin_dans_s=3600, ATTENTE_PREUVE_S="20", PRODUCTEUR_IMMORTEL_TEST="4242")
        aj = os.path.join(self.d, "archive.json")
        self.assertTrue(attendre(lambda: os.path.exists(aj)))
        self.assertIn('"destructible": false', open(aj).read())
        sha = open(os.path.join(self.w, "seance-finale.tar.zst.sha256")).read().split()[0]
        open(os.path.join(self.d, "preuve.txt"), "w").write(f"777 ex-5 {sha}\n")
        p.wait(30)
        self.assertEqual(self.action(), "arret")
        self.assertIn("destruction interdite", self.journal())

    def test_un_pid_reattribue_ne_bloque_pas(self):
        # un ancien pid devenu un autre processus (après un redémarrage) : la fin de la machine démarre quand même
        autre = subprocess.Popen(["sleep", "60"])
        try:
            os.makedirs(self.d, exist_ok=True)
            open(os.path.join(self.d, "pid"), "w").write(str(autre.pid))
            p = lancer(self.w)
            p.wait(30)
            self.assertIn("armée", self.journal())
            self.assertEqual(self.action(), "arret")
        finally:
            autre.kill()

    def _fin_avec_preuve(self, execution: str, **env):
        self.seance(execution)
        os.makedirs(self.d, exist_ok=True)
        open(os.path.join(self.d, "demande-fin"), "w").close()
        p = lancer(self.w, fin_dans_s=3600, ATTENTE_PREUVE_S="20", **env)
        self.assertTrue(attendre(lambda: os.path.exists(os.path.join(self.d, "archive.json"))))
        sha = open(os.path.join(self.w, "seance-finale.tar.zst.sha256")).read().split()[0]
        open(os.path.join(self.d, "preuve.txt"), "w").write(f"777 {execution} {sha}\n")
        p.wait(30)
        return sha

    def test_v10_arret_conserve_apres_preuve_par_variable(self):
        # (protocole v10, § 5) FIN_ARRET_CONSERVE=1 : la preuve reçue ⇒ ARRÊT avec disque conservé, jamais la destruction
        self._fin_avec_preuve("ex-c1", FIN_ARRET_CONSERVE="1")
        self.assertEqual(self.action(), "arret-conserve")
        self.assertTrue(os.path.exists(os.path.join(self.d, "conservee")))
        self.assertFalse(os.path.exists(os.path.join(self.d, "arretee")))
        j = self.journal()
        self.assertLess(j.index("preuve reconnue"), j.index("ARRÊT AVEC DISQUE CONSERVÉ"))
        self.assertNotIn("DESTRUCTION", j)

    def test_v10_arret_conserve_par_le_fichier_de_la_seance(self):
        os.makedirs(self.d, exist_ok=True)
        open(os.path.join(self.d, "arret-conserve"), "w").write("1\n")   # écrit par pod/x30-26b.sh
        self._fin_avec_preuve("ex-c2")
        self.assertEqual(self.action(), "arret-conserve")

    def test_v10_sans_option_destruction_inchangee(self):
        os.makedirs(self.d, exist_ok=True)
        open(os.path.join(self.d, "arret-conserve"), "w").write("0\n")
        self._fin_avec_preuve("ex-c3")
        self.assertEqual(self.action(), "destruction")

    def test_v10_conserve_sans_preuve_arret_de_toujours(self):
        self.seance("ex-c4")
        p = lancer(self.w, FIN_ARRET_CONSERVE="1")
        p.wait(30)
        self.assertEqual(self.action(), "arret")                          # pas de preuve : l'arrêt de récupération
        self.assertTrue(os.path.exists(os.path.join(self.d, "arretee")))
        self.assertFalse(os.path.exists(os.path.join(self.d, "conservee")))

    def test_v10_redemarree_apres_conservation_jamais_detruite_sur_l_ancienne_preuve(self):
        self._fin_avec_preuve("ex-c5", FIN_ARRET_CONSERVE="1")
        self.assertEqual(self.action(), "arret-conserve")
        os.remove(os.path.join(self.d, "action"))
        p = lancer(self.w, RECUP_S="3")                                     # redémarrée (onstart), sans nouvelle preuve
        p.wait(30)
        self.assertEqual(self.action(), "arret")                           # l'ancienne preuve mise de côté : arrêt
        self.assertFalse(os.path.exists(os.path.join(self.d, "preuve.txt")))
        self.assertIn("ancienne preuve est mise de côté", self.journal())

    def test_seance_morte_sans_demande(self):
        self.seance("ex-4")
        open(os.path.join(self.w, "seance.pid"), "w").write("999999")      # un pid mort
        p = lancer(self.w, fin_dans_s=3600, GRACE_S="1", ATTENTE_PREUVE_S="2")
        p.wait(30)
        self.assertIn("morte sans demande de fin", self.journal())
        self.assertEqual(self.action(), "arret")


if __name__ == "__main__":
    unittest.main()
