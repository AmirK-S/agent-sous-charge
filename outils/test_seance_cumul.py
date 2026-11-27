"""Contrôles sans réseau de l'ordre, des portes et du budget de la séance cumulée."""
import json
import os
from pathlib import Path
import subprocess
import tempfile
import unittest

DEPOT = Path(__file__).resolve().parents[1]


class Budget(unittest.TestCase):
    def test_prix_et_plafond(self):
        from pod.louer_vast import minuterie_cumul
        self.assertEqual(minuterie_cumul(2.8), 598)
        for prix in (0.1, 2.5, 2.8, 4, 10):
            for plafond in (7, 15, 30):
                d = minuterie_cumul(prix, plafond)
                self.assertLessEqual(d, 600)
                if d:
                    self.assertLessEqual((d + 40) * prix / 60 + .20, plafond)
        for prix, plafond in ((0, 30), (-1, 30), (2.8, 31), (2.8, 0)):
            with self.assertRaises(ValueError):
                minuterie_cumul(prix, plafond)


class Orchestration(unittest.TestCase):
    def jouer(self, restant=36000, cascade=1, natif=1, echec=False):
        texte = (DEPOT/'pod/cumul-h100-commun.sh').read_text()
        fonctions, ordre = texte.split('export SEANCE ENREG W DEPOT A_SEC MBT SPEC_FINALE\n')
        with tempfile.TemporaryDirectory() as tmp:
            prefixe = r'''
set -uo pipefail
SEANCE="$TMP_TEST"; ETAPES="$SEANCE/etapes"; mkdir -p "$ETAPES"
DEPOT="$DEPOT_TEST"; ICI="$DEPOT/pod"; W="$SEANCE"; ENREG=""; A_SEC=1
HOTE_GIO=400; COUPE=0; R1R_ECHELLE=1; MBT=4096; SPEC_FINALE='{}'
ARGS_MOTEUR=(--limit-mm-per-prompt '{}'); ARGS_EN_PLUS=(); RETENTION=32
journal() { echo "$*" >> "$SEANCE/journal"; }
py() { python3 "$@"; }
fait() { [ -f "$ETAPES/$1.fait" ]; }
marquer() { touch "$ETAPES/$1.fait"; }
echouer() { echo "$*" >> "$SEANCE/echecs"; }
temps_restant_s() { echo "$RESTANT_TEST"; }
vider_cache_compilation() { :; }
marche() {
  echo "$2 ${AGENT_CASCADE_PREFIXE:-0} ${AGENT_OFFLOAD_PRIVE:-0} ${AGENT_OFFLOAD_PRIO:-basse} $HOTE_MODE $*" >> "$SEANCE/piles"
  [ "$ECHEC_TEST" = 0 ] || return 1
  marquer "m$1"
}
f2_deux_26() { echo "26 $HOTE_GIO $HOTE_MODE ${AGENT_OFFLOAD_PRIVE:-0}" >> "$SEANCE/piles"; }
'''
            remplacements = f'''
c_micro() {{ CUMUL_CASCADE={cascade}; CUMUL_NATIF={natif}; }}
c_pas() {{ journal verification; }}
c_fp8() {{ journal fp8; }}
'''
            env = dict(os.environ, TMP_TEST=tmp, DEPOT_TEST=str(DEPOT), RESTANT_TEST=str(restant), ECHEC_TEST=str(int(echec)))
            r = subprocess.run(['bash'], input=prefixe+fonctions+remplacements+ordre,
                               env=env, text=True, capture_output=True)
            self.assertEqual(r.returncode, 0, r.stderr)
            def lire(n):
                p = Path(tmp)/n
                return p.read_text() if p.exists() else ''
            return lire('piles'), lire('sautees.txt'), lire('echecs'), sorted(x.name for x in (Path(tmp)/'etapes').iterdir())

    def test_leviers_isoles_et_cumul(self):
        piles, sautees, erreurs, _ = self.jouer()
        lignes = piles.splitlines()
        self.assertTrue(lignes[0].startswith('base-folie2 0 0 basse simple'))
        self.assertTrue(lignes[1].startswith('cascade-seule 1 0 basse simple'))
        self.assertTrue(lignes[2].startswith('natif-seul 0 1 basse natif'))
        self.assertTrue(lignes[3].startswith('priorite-seule 0 0 normale simple'))
        self.assertTrue(lignes[4].startswith('cumul 1 1 normale natif'))
        self.assertIn('qualite_reglage', lignes[4])
        self.assertTrue(all('qualite_reglage' not in l for l in lignes[:4]))
        self.assertEqual(lignes[-1], '26 400 natif 1')
        self.assertFalse(sautees or erreurs)

    def test_cascade_fausse_exclue(self):
        piles, _, _, _ = self.jouer(cascade=0)
        self.assertNotIn('cascade-seule', piles)
        self.assertIn('cumul 0 1 normale natif', piles)

    def test_correctif_absent(self):
        piles, _, erreurs, _ = self.jouer(natif=0)
        self.assertNotIn('natif-seul', piles)
        self.assertNotIn('cumul ', piles)
        self.assertNotIn('26 ', piles)
        self.assertIn('correctif absent', erreurs)

    def test_coupe_toute_la_fin(self):
        piles, sautees, _, _ = self.jouer(restant=14*60)
        self.assertFalse(piles)
        self.assertEqual([l.split()[0] for l in sautees.splitlines()], ['0','1a','1b','1c','1d','1e','2','3','4'])

    def test_echec_non_marque_fait(self):
        _, _, erreurs, etapes = self.jouer(echec=True)
        self.assertIn('etape-1a', erreurs)
        self.assertNotIn('etape-1a.fait', etapes)


if __name__ == '__main__':
    unittest.main()
