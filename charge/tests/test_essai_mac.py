"""pod/essai-h100-mac.sh : les --env se cumulent (11/11 : un second --env, celui de louer_vast.py --enchainer par exemple,
remplaçait le premier, et ROLE=folie disparaissait), et le dernier gagne sur une même variable.

  python3 -m unittest charge.tests.test_essai_mac
"""
import os
import subprocess
import tempfile
import unittest

POD = os.path.join(os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))), "pod")


def lancement(*args):
    d = tempfile.mkdtemp()
    env = {**os.environ, "DEST": os.path.join(d, "mac")}
    r = subprocess.run(["bash", os.path.join(POD, "essai-h100-mac.sh"), "--a-sec", os.path.join(d, "machine"), "--nom", "t",
                        "--imprimer-lancement", *args], capture_output=True, text=True, env=env, timeout=60)
    return r


class TestEnvCumules(unittest.TestCase):
    def test_deux_env_se_cumulent(self):
        r = lancement("--env", "ROLE=folie", "--env", "HOTE_GIO=150 MEMOIRE_MIN_GIO=240")
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertIn("export ROLE=folie HOTE_GIO=150 MEMOIRE_MIN_GIO=240;", r.stdout)

    def test_le_dernier_gagne_sur_une_meme_variable(self):
        r = lancement("--env", "ROLE=folie HOTE_GIO=400", "--env", "HOTE_GIO=150")
        cmd = r.stdout
        self.assertIn("export ROLE=folie HOTE_GIO=400 HOTE_GIO=150;", cmd)
        sortie = subprocess.run(["bash", "-c", "export ROLE=folie HOTE_GIO=400 HOTE_GIO=150; echo $ROLE $HOTE_GIO"],
                                capture_output=True, text=True).stdout.strip()
        self.assertEqual(sortie, "folie 150")

    def test_le_lanceur_folie_252_garde_role_folie(self):
        """Le chemin réel : folie-252-h100-mac.sh → folie-h100-mac.sh (--env ROLE=folie) → essai-h100-mac.sh, plus un
        --env donné à la fin (celui de louer_vast.py --env)."""
        d = tempfile.mkdtemp()
        env = {**os.environ, "DEST": os.path.join(d, "mac")}
        src = os.path.expanduser("~/.cache/agent-sous-charge/seances/reperage-gel-h100-20261110-1306")
        if not os.path.isdir(src):
            self.skipTest("enregistrement d'avant gel absent")
        r = subprocess.run(["bash", os.path.join(POD, "folie-252-h100-mac.sh"), "--a-sec", os.path.join(d, "m"),
                            "--imprimer-lancement", "--env", "GRAINE=7"], capture_output=True, text=True, env=env, timeout=60)
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertIn("export ROLE=folie HOTE_GIO=150 MEMOIRE_MIN_GIO=240 FOLIE_31B=descriptif GRAINE=7;", r.stdout)


if __name__ == "__main__":
    unittest.main()
