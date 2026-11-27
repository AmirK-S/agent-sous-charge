"""Essais locaux de l'enchère et de la reprise, sans réseau réel."""
import importlib.util
import json
import os
from pathlib import Path
import subprocess
import tempfile
import time
import unittest
from types import SimpleNamespace
from unittest.mock import patch

from pod import louer_vast as v
from pod import temps_marche as tm
from charge.tests.test_louer_vast import offre

ROOT = Path(__file__).resolve().parents[2]
spec = importlib.util.spec_from_file_location('depense_reelle_vast', ROOT / 'pod/depense_reelle_vast.py')
import sys
sys.path.insert(0, str(ROOT / 'pod'))
depense = importlib.util.module_from_spec(spec)
spec.loader.exec_module(depense)


class Enchere(unittest.TestCase):
    def setUp(self):
        self.site = tempfile.TemporaryDirectory()
        Path(self.site.name, 'sitecustomize.py').write_text("import builtins, io\n_orig = builtins.open\ndef ouvre(f, *a, **k):\n    return io.StringIO('boot-test') if str(f) == '/proc/sys/kernel/random/boot_id' else io.StringIO('100 0') if str(f) == '/proc/uptime' else _orig(f, *a, **k)\nbuiltins.open = ouvre\n")
        self.environ = patch.dict(os.environ, {'PYTHONPATH': self.site.name + os.pathsep + str(ROOT)})
        self.environ.start()
        self.addCleanup(self.environ.stop)
        self.addCleanup(self.site.cleanup)

    def test_recherche(self):
        a = SimpleNamespace(ram_min_gio=245, disque=180, duree_min_h=3, exclure_machines=set(), enchere=1.2,
                            enchere_max=1.5, volume_descendant_go=None, trafic_pire_max=None)
        offres = [offre(1, 1, min_bid=1.3), offre(2, 1), offre(3, 1, min_bid=1, cpu_ram=100), offre(4, 1, min_bid=1)]
        with patch.object(v, 'api', return_value={'offers': offres}) as api:
            choix, tableau = v.chercher_enchere(a, 'faux')
        self.assertEqual(api.call_args.args[2]['type'], 'bid')
        self.assertEqual(choix[0]['id'], 4)
        self.assertAlmostEqual(choix[2], 1.5 + 0.1333 * 180 / 720)
        self.assertIn('min_bid inconnu', tableau[1][1])
        self.assertIn('sous min_bid', tableau[0][1][0])
        self.assertTrue(tableau[2][1])

    def test_classement(self):
        cas = [(None, False, 'illisible'), ('absente', False, 'absente'),
               ({'actual_status': 'loading'}, False, 'demarrage'),
               ({'actual_status': 'running'}, False, 'marche'),
               ({'actual_status': 'stopped', 'intended_status': 'stopped'}, True, 'arret_voulu'),
               ({'actual_status': 'running', 'intended_status': 'stopped'}, True, 'arret_en_cours'),
               ({'actual_status': 'offline', 'intended_status': 'stopped'}, True, 'arret_en_cours'),
               ({'actual_status': 'stopped', 'intended_status': 'running'}, True, 'pause'),
               ({'actual_status': 'running', 'intended_status': 'running', 'cur_state': 'stopped'}, True, 'pause')]
        for inst, vu, attendu in cas:
            self.assertEqual(v.classer_enchere(inst, vu), attendu)

    def test_garde_pause_reprise(self):
        with tempfile.TemporaryDirectory() as d:
            f = Path(d) / 'x-machine.json'
            f.write_text(json.dumps({'id': 1, 'fin_absolue': 9999999, 'mode': 'interruptible', 'enchere_h_actuelle': 1,
                'enchere_max_h': 1.5, 'reprise_borne_min': 20, 'releve_apres_min': 10, 'hote': 'root@old', 'port_ssh': 22}))
            t = [1000]
            marche = {'actual_status': 'running', 'intended_status': 'running', 'ssh_host': 'new', 'ssh_port': 23}
            pause = {'actual_status': 'stopped', 'intended_status': 'running', 'min_bid': 1.1}
            suite = iter([marche, pause, marche, 'absente'])
            with patch.object(v, 'GARDE_APRES_S', 600):
                self.assertEqual(v.garder_enchere(str(f), lambda: t[0], lambda _: t.__setitem__(0, t[0] + 45), lambda: next(suite), lambda *x: {}), 0)
            m = json.loads(f.read_text()); self.assertEqual((m['hote'], m['port_ssh']), ('root@new', 23))
            e = json.loads((Path(d) / 'x-enchere-etat.json').read_text())
            self.assertEqual(e['pause_totale_s'], 45)
            log = (Path(d) / 'x-enchere.jsonl').read_text()
            for x in ('PAUSE', 'REPRISE', 'MIN_BID_AU_DESSUS'): self.assertIn(x, log)

    def test_garde_arret(self):
        with tempfile.TemporaryDirectory() as d:
            f = Path(d) / 'x-machine.json'
            f.write_text(json.dumps({'id': 1, 'fin_absolue': 9999999, 'mode': 'interruptible', 'enchere_h_actuelle': 1,
                'enchere_max_h': 1.5, 'reprise_borne_min': 20, 'releve_apres_min': 10, 'recuperation_auto': True}))
            t = [1000]; actions = []
            def lire():
                if any(a[2] == {'state': 'stopped'} for a in actions):
                    return {'actual_status': 'stopped', 'intended_status': 'stopped'}
                return {'actual_status': 'running' if t[0] == 1000 else 'stopped', 'intended_status': 'running'}
            def agir(*args): actions.append(args); return {'success': True}
            with patch.object(v.time, 'sleep'), patch.object(v, 'recuperer_auto', return_value=0) as rec, patch.object(v, 'alerter'):
                v.garder_enchere(str(f), lambda: t[0], lambda _: t.__setitem__(0, t[0] + 600), lire, agir)
            self.assertEqual([a[2] for a in actions], [{'client_id': 'me', 'price': 1.5}, {'state': 'stopped'}])
            rec.assert_not_called()
            self.assertEqual(json.loads(f.read_text())["enchere_relevee_a"], 2200)
            self.assertTrue(json.loads((Path(d) / 'x-enchere-etat.json').read_text())['arret_apres_pause'])

    def test_pause_a_l_echeance(self):
        with tempfile.TemporaryDirectory() as d:
            f = Path(d) / 'x-machine.json'
            f.write_text(json.dumps({'id': 1, 'fin_absolue': 1000, 'mode': 'interruptible', 'enchere_h_actuelle': 1,
                'enchere_max_h': 1, 'reprise_borne_min': 20, 'releve_apres_min': 10}))
            t = [1000]; actions = []
            def lire():
                if actions: return {'actual_status': 'stopped', 'intended_status': 'stopped'}
                return {'actual_status': 'running' if t[0] == 1000 else 'stopped', 'intended_status': 'running'}
            def agir(*args): actions.append(args); return {'success': True}
            with patch.object(v, 'GARDE_APRES_S', 30), patch.object(v.time, 'sleep'), patch.object(v, 'alerter'):
                v.garder_enchere(str(f), lambda: t[0], lambda _: t.__setitem__(0, t[0] + 45), lire, agir)
            self.assertEqual([a[2] for a in actions], [{'state': 'stopped'}])
            self.assertTrue(json.loads((Path(d) / 'x-enchere-etat.json').read_text())['arret_apres_pause'])

    def test_reprise_decisions(self):
        with tempfile.TemporaryDirectory() as d:
            w = Path(d); (w / 'reprise').mkdir(); (w / 'seance').mkdir()
            cmd = ['bash', str(ROOT / 'pod/reprise-enchere.sh'), 'demarrage']
            env = {**os.environ, 'W': d}
            (w / 'reprise/lancement.sh').write_text('echo lancé\n')
            (w / 'reprise/regles.env').write_text('REPRISE_BORNE_MIN=20\nREPRISE_MAX_RELANCES=1\n')
            (w / 'seance/echeance.json').write_text(json.dumps({'fin_seance': time.time() + 3600}))
            (w / 'activite').touch(); (w / 'reprise/battement').write_text(f'{time.time()} 100 boot-test\n'); (w / 'seance.pid').write_text('123')
            subprocess.run(cmd, env=env, check=True)
            decision = json.loads((w / 'reprise/decisions.jsonl').read_text().splitlines()[-1])
            self.assertEqual(decision['decision'], 'relancer')
            self.assertTrue((w / 'seance.pid.avant-coupure-1').exists())
            (w / 'reprise/relances.jsonl').write_text('{"decision":"relancer"}\n')
            subprocess.run(cmd, env=env, check=True)
            self.assertTrue((w / 'seance/FIN').exists())
            self.assertTrue((w / 'fin/demande-fin').exists())

    def test_reprise_ferme_ou_ne_fait_rien(self):
        for cas in ('long', 'finie', 'echeance'):
            with self.subTest(cas=cas), tempfile.TemporaryDirectory() as d:
                w = Path(d); (w / 'reprise').mkdir(); (w / 'seance').mkdir()
                (w / 'reprise/lancement.sh').write_text('true\n')
                (w / 'reprise/regles.env').write_text('REPRISE_BORNE_MIN=1\nREPRISE_MAX_RELANCES=1\n')
                (w / 'seance/echeance.json').write_text(json.dumps({'fin_seance': time.time() + (200 if cas == 'echeance' else 3600)}))
                (w / 'activite').touch()
                (w / 'reprise/battement').write_text(f'{time.time()} 100 boot-test\n')
                if cas == 'long':
                    os.utime(w / 'activite', (time.time() - 120, time.time() - 120))
                    (w / 'reprise/battement').write_text(f'{time.time()-120} 0 boot-test\n')
                if cas == 'finie': (w / 'seance/FIN').touch()
                subprocess.run(['bash', str(ROOT / 'pod/reprise-enchere.sh'), 'demarrage'], env={**os.environ, 'W': d}, check=True)
                decision = json.loads((w / 'reprise/decisions.jsonl').read_text().splitlines()[-1])
                self.assertEqual(decision['decision'], 'aucune' if cas == 'finie' else 'fermer')
                if cas != 'finie':
                    self.assertTrue((w / 'seance/coupure-sans-relance.txt').exists())
                    self.assertTrue((w / 'fin/demande-fin').exists())
                    self.assertIn('COUPURE', (w / 'seance/seance.log').read_text())

    def test_reprise_lance_apres_fin_machine(self):
        try:
            subprocess.run(['ps', '-o', 'command=', '-p', str(os.getpid())], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, check=True)
        except (OSError, subprocess.CalledProcessError):
            self.skipTest('lecture des processus interdite dans le bac à sable')
        with tempfile.TemporaryDirectory() as d:
            w = Path(d); (w / 'reprise').mkdir(); (w / 'seance').mkdir(); (w / 'fin').mkdir()
            (w / 'reprise/lancement.sh').write_text('touch "$W/marque"\n')
            (w / 'reprise/regles.env').write_text('REPRISE_BORNE_MIN=20\nREPRISE_MAX_RELANCES=1\n')
            (w / 'seance/echeance.json').write_text(json.dumps({'fin_seance': time.time() + 3600}))
            (w / 'activite').touch()
            (w / 'reprise/battement').write_text(f'{time.time()} 100 boot-test\n')
            env = {**os.environ, 'W': d}
            subprocess.run(['bash', str(ROOT / 'pod/reprise-enchere.sh'), 'demarrage'], env=env, check=True)
            faux = w / 'fin_machine.sh'; faux.write_text('while :; do sleep 1; done\n')
            proc = subprocess.Popen(['bash', str(faux)])
            try:
                (w / 'fin/pid').write_text(str(proc.pid))
                subprocess.run(['bash', str(ROOT / 'pod/reprise-enchere.sh'), 'relancer'], env=env, check=True, timeout=10)
                self.assertTrue((w / 'marque').exists())
                self.assertEqual(len((w / 'reprise/relances.jsonl').read_text().splitlines()), 2)
            finally:
                proc.terminate(); proc.wait(timeout=10)

    def test_depense(self):
        m = {'id': 1, 'debut_facturation': 0, 'plafond_usd': 5}
        lignes = [{'amount': 3.1, 'items': [{'type': 'gpu', 'amount': 3, 'description': '2.000 hours at $1.500/hour'},
                  {'type': 'disk', 'amount': .1, 'description': '2.000 hours at $0.050/hour'}]}]
        r = depense.bilan(m, lignes, 7200)
        self.assertAlmostEqual(r['total'], 3.1)
        self.assertEqual(r['heures'], {'gpu': 2, 'disque': 2})
        self.assertEqual(r['heures_horloge'], 2)

    def test_creation_et_defaut(self):
        import contextlib
        import io
        with tempfile.TemporaryDirectory() as d:
            cle = Path(d) / 'cle.pub'; cle.write_text('ssh-ed25519 AAAAtest essai')
            o = offre(9, 1, min_bid=1, machine_id=5, end_date=time.time() + 12 * 3600)
            inst = {'actual_status': 'running', 'ssh_host': 'example.test', 'ssh_port': 22}
            for mode in (False, True):
                requetes = []
                def api(methode, chemin, corps=None, cle=''):
                    requetes.append((methode, chemin, corps))
                    if chemin == '/bundles/': return {'offers': [o]}
                    if '/asks/' in chemin: return {'success': True, 'new_contract': 42}
                    if chemin.endswith('/ssh'): return {'success': True}
                    if chemin == '/instances/42/': return {'instances': inst}
                    raise AssertionError(chemin)
                args = ['louer_vast.py', '--seance', 'x30', '--cle-ssh', str(cle), '--nom', 'test', '--plafond-seance', '12']
                if mode: args += ['--interruptible', '--enchere', '1.2', '--enchere-max', '1.5']
                with patch.object(sys, 'argv', args), patch.dict(os.environ, {'DEST': d}), patch.object(v, 'api', side_effect=api), patch.object(v, 'cle_vast', return_value='test'), patch.object(v, 'digest_registre', return_value=v.DIGEST), patch.object(v, 'lancer_garde', return_value=123), patch.object(v, 'ssh_repond', return_value=True), patch.object(v, 'onstart_fin', return_value='FIN_MACHINE'), contextlib.redirect_stdout(io.StringIO()):
                    self.assertEqual(v.main(), 0)
                recherches = [x[2] for x in requetes if x[1] == '/bundles/']
                self.assertEqual(recherches[0]['type'], 'bid' if mode else 'on-demand')
                corps = next(x[2] for x in requetes if '/asks/' in x[1])
                # 26/11 : false en enchère (no_such_ask sinon, l'emplacement est d'abord à évincer), true au prix fixe
                self.assertEqual(corps['cancel_unavail'], not mode)
                m = json.loads((Path(d) / 'test-machine.json').read_text())
                if mode:
                    self.assertEqual(m['facteur_disque_arrete'], 2.0)
                    self.assertFalse(m['recuperation_auto'])
                    self.assertAlmostEqual(m['reserve_detail']['disque_arrete_48h'], 2 * v.reserve_disque_arrete(o, 180))
                    self.assertEqual(corps['price'], 1.2)
                    self.assertAlmostEqual(m['prix_h'], 1.5 + .1333 * 180 / 720)
                    self.assertAlmostEqual(m['prix_attendu_h'], 1.2 + .1333 * 180 / 720)
                    self.assertLess(corps['onstart'].index('demarrage >>'), corps['onstart'].index('FIN_MACHINE'))
                    self.assertGreater(corps['onstart'].index('relancer >>'), corps['onstart'].index('FIN_MACHINE'))
                else:
                    self.assertNotIn('price', corps)
                    attendu = ("mkdir -p /root/.ssh && chmod go-w /root && chmod 700 /root/.ssh && "
                               "(grep -qxF 'ssh-ed25519 AAAAtest essai' /root/.ssh/authorized_keys 2>/dev/null || echo 'ssh-ed25519 AAAAtest essai' >> /root/.ssh/authorized_keys) && "
                               "chmod 600 /root/.ssh/authorized_keys && chown -R root:root /root/.ssh ; FIN_MACHINE")
                    self.assertEqual(corps['onstart'], attendu)
                    self.assertEqual(recherches[0], {'gpu_name': {'eq': 'H100 SXM'}, 'num_gpus': {'eq': 1}, 'rentable': {'eq': True}, 'verified': {'in': [True, False]}, 'type': 'on-demand', 'order': [['dph_total', 'asc']], 'limit': 100, 'cpu_ram': {'gte': 245 * 1024}})
                    self.assertNotIn('mode', m)

    def test_options_refusees(self):
        import contextlib
        import io
        for args in (['--interruptible', '--enchere', '1'], ['--enchere', '1'],
                     ['--seance', 'x30', '--interruptible', '--enchere', '1', '--enchere-max', '.5'],
                     ['--seance', 'x30', '--interruptible', '--enchere', '1', '--reprise-borne-min', '5']):
            with patch.object(sys, 'argv', ['louer_vast.py'] + args), contextlib.redirect_stderr(io.StringIO()):
                with self.assertRaises(SystemExit): v.main()

    def test_reserve_personnalisee(self):
        import contextlib
        import io
        with tempfile.TemporaryDirectory() as d:
            cle = Path(d) / 'cle.pub'; cle.write_text('ssh-ed25519 AAAAtest essai')
            o = offre(9, 1, end_date=time.time() + 12 * 3600)
            def reserve(extra):
                args = ['louer_vast.py', '--seance', 'x30', '--cle-ssh', str(cle), '--nom', 'test', '--plafond-seance', '6', '--chercher-seulement'] + extra
                sortie = io.StringIO()
                with patch.object(sys, 'argv', args), patch.dict(os.environ, {'DEST': d}), patch.object(v, 'api', return_value={'offers': [o]}), patch.object(v, 'cle_vast', return_value='test'), patch.object(v, 'digest_registre', return_value=v.DIGEST), contextlib.redirect_stdout(sortie):
                    self.assertEqual(v.main(), 0)
                return sortie.getvalue()
            normal = reserve([])
            personnalise = reserve(['--volume-descendant-go', '20', '--trafic-pire-max', '1'])
            self.assertIn('trafic au pire 0.39 $', normal)
            self.assertIn('trafic au pire 0.15 $', personnalise)
            self.assertNotEqual(normal.split('réserve ')[1].split(' =')[0], personnalise.split('réserve ')[1].split(' =')[0])

    def test_lire_location_non_interruptible(self):
        with tempfile.TemporaryDirectory() as d:
            f = Path(d) / 'location.json'
            f.write_text(json.dumps({'id': 1, 'debut_facturation': 1, 'prix_h': 1, 'fin_absolue': 10, 'reserve_trafic_usd': 1, 'hote': 'root@x', 'port_ssh': 22}))
            r = subprocess.run([sys.executable, str(ROOT / 'pod/atelier/lire_location.py'), str(f)], capture_output=True, text=True, check=True)
            self.assertEqual(r.stdout, "LOC_OK=1 DEBUT_F=1 PRIX=1 RESERVE=1 LOC_PLAFOND='' LOC_SANS_ROBOTS=0 MACHINE='vast 1 root@x 22'\n")

    def test_depense_filtre_et_pagination(self):
        appels = []
        def lire(methode, chemin, corps, cle):
            appels.append(chemin)
            if len(appels) == 1: return {'success': True, 'results': [{'source': 'instance-1'}, {'source': 'instance-2'}], 'next_token': 'suivant'}
            return {'success': True, 'results': [{'source': 'instance-1'}], 'next_token': None}
        lignes, tronque = depense.lignes_facture(1, 100, 200, 'faux', lire)
        self.assertEqual(len(lignes), 2)
        self.assertFalse(tronque)
        self.assertIn('after_token=suivant', appels[1])

    def test_illisible_a_echeance(self):
        with tempfile.TemporaryDirectory() as d:
            f = Path(d) / 'x-machine.json'
            f.write_text(json.dumps({'id': 1, 'fin_absolue': 100, 'enchere_h_actuelle': 1, 'enchere_max_h': 1, 'reprise_borne_min': 20, 'releve_apres_min': 10}))
            actions = []
            def lire(): return {'actual_status': 'stopped', 'intended_status': 'stopped'} if actions else None
            with patch.object(v, 'GARDE_APRES_S', 30), patch.object(v.time, 'sleep'), patch.object(v, 'alerter'):
                self.assertEqual(v.garder_enchere(str(f), lambda: 130, lambda _: None, lire, lambda *x: actions.append(x)), 1)
            self.assertEqual(actions[0][2], {'state': 'stopped'})

    def test_arret_voulu_sans_recuperation(self):
        for reprend in (True, False):
            with self.subTest(reprend=reprend), tempfile.TemporaryDirectory() as d:
                f = Path(d) / 'x-machine.json'
                f.write_text(json.dumps({'id': 1, 'fin_absolue': 1000 if reprend else 100, 'enchere_h_actuelle': 1, 'enchere_max_h': 1, 'reprise_borne_min': 20, 'releve_apres_min': 10}))
                marche = {'actual_status': 'running', 'intended_status': 'running'}
                arret = {'actual_status': 'stopped', 'intended_status': 'stopped'}
                t = [50]; actions = []
                def lire():
                    if t[0] == 50: return marche
                    if reprend and t[0] >= 100: return 'absente' if t[0] >= 125 else marche
                    return arret
                def agir(*args): actions.append(args); return {'success': True}
                with patch.object(v, 'GARDE_APRES_S', 0), patch.object(v, 'alerter'), patch.object(v.time, 'sleep'):
                    resultat = v.garder_enchere(str(f), lambda: t[0], lambda _: t.__setitem__(0, t[0] + 25), lire, agir)
                etat = json.loads((Path(d) / 'x-enchere-etat.json').read_text())
                evenements = [json.loads(l).get('evenement') for l in (Path(d) / 'x-enchere.jsonl').read_text().splitlines()]
                self.assertEqual(evenements.count('ARRET_CONSTATE'), 1)
                self.assertTrue(etat['garde_finie'])
                self.assertEqual(resultat, 0 if reprend else 1)
                self.assertEqual('REPRISE_APRES_ARRET' in evenements, reprend)
                self.assertEqual([x[2] for x in actions], [] if reprend else [{'state': 'stopped'}])
                self.assertEqual(bool(etat.get('arret_demande_par_garde')), not reprend)
                if not reprend: self.assertEqual(etat['arret_demande_a'], 100)
                self.assertEqual(bool(etat.get('arretee_sans_recuperation')), not reprend)

    def test_depense_api_illisible(self):
        with tempfile.TemporaryDirectory() as d:
            f = Path(d) / 'x-machine.json'; sortie = Path(d) / 'bilan.json'
            f.write_text(json.dumps({'id': 1, 'debut_facturation': 0}))
            with patch.object(sys, 'argv', ['depense', '--location', str(f), '--sortie', str(sortie)]), patch.object(v, 'cle_vast', return_value=''), patch.object(depense, 'lignes_facture', side_effect=ValueError('illisible')):
                depense.main()
            self.assertEqual(json.loads(sortie.read_text()), {'facture': False, 'erreur': 'illisible'})

    def test_refus_relance_si_cloture(self):
        with tempfile.TemporaryDirectory() as d:
            w = Path(d); (w / 'seance').mkdir(); (w / 'fin').mkdir()
            (w / 'fin/archive.json').write_text('preuve')
            r = subprocess.run(['bash', str(ROOT / 'pod/x30-26b.sh')], env={**os.environ, 'W': d, 'REPRISE_RELANCE': '1'})
            self.assertEqual(r.returncode, 0)
            self.assertEqual((w / 'fin/archive.json').read_text(), 'preuve')
            self.assertIn('RELANCE REFUSÉE', (w / 'seance/seance.log').read_text())

    def test_ancienne_decision(self):
        with tempfile.TemporaryDirectory() as d:
            w = Path(d); (w / 'reprise').mkdir()
            (w / 'reprise/decisions.jsonl').write_text('{"decision":"relancer","demarrage":1}\n')
            (w / 'reprise/demarrages.jsonl').write_text('{"demarrage":1}\n{"demarrage":2}\n')
            subprocess.run(['bash', str(ROOT / 'pod/reprise-enchere.sh'), 'relancer'], env={**os.environ, 'W': d}, check=True, timeout=5)
            self.assertFalse((w / 'reprise/relance-1').exists())

    def test_regles_et_horloge(self):
        for regles, futur, raison in [(None, False, 'règles illisibles'), ('REPRISE_BORNE_MIN=121\nREPRISE_MAX_RELANCES=1', False, 'règles illisibles'), ('REPRISE_BORNE_MIN=20\nREPRISE_MAX_RELANCES=4', False, 'règles illisibles'), ('REPRISE_BORNE_MIN=20\nREPRISE_MAX_RELANCES=1', True, 'horloge incohérente')]:
            with self.subTest(raison=raison, regles=regles), tempfile.TemporaryDirectory() as d:
                w = Path(d); (w / 'reprise').mkdir(); (w / 'seance').mkdir()
                (w / 'reprise/lancement.sh').write_text('true')
                if regles: (w / 'reprise/regles.env').write_text(regles)
                (w / 'activite').touch()
                (w / 'reprise/battement').write_text(f'{time.time()} 100 boot-test\n')
                if futur: os.utime(w / 'activite', (time.time()+600, time.time()+600))
                subprocess.run(['bash', str(ROOT / 'pod/reprise-enchere.sh'), 'demarrage'], env={**os.environ, 'W': d}, check=True)
                decision = json.loads((w / 'reprise/decisions.jsonl').read_text())
                self.assertEqual((decision['decision'], decision['raison']), ('fermer', raison))
                self.assertIn('uptime_s', decision); self.assertIn('heure_systeme', decision)
                self.assertEqual((w / 'reprise/decisions.jsonl').read_text(), (w / 'seance/reprise/decisions.jsonl').read_text())

    def test_bilan_intervalles(self):
        m = {'id': 1, 'debut_facturation': 0, 'enchere_h': 1, 'enchere_h_actuelle': 2, 'enchere_relevee_a': 3600, 'stockage_h': .1}
        etat = {'absente_a': 7200, 'pauses': [{'debut': 1800, 'fin': 5400}]}
        r = depense.bilan(m, [], 10800, 3600, False, etat)
        self.assertTrue(r['fin_connue'])
        self.assertAlmostEqual(r['comparaisons']['gpu']['attendu_usd'], 1.5)
        self.assertAlmostEqual(r['comparaisons']['disque']['attendu_usd'], .2)
        self.assertTrue(r['comparaisons']['gpu']['estime'])
        self.assertEqual(r['fin_source'], 'constat_absente')
        self.assertEqual(depense.bilan({**m, 'detruite': 7000}, [], 10800)['fin_source'], 'detruite')
        self.assertIsNone(r['comparaisons']['descendant']['attendu_usd'])
        facture = [{'amount': 2.3, 'items': [{'type': 'gpu', 'amount': 1.6}, {'type': 'disk', 'amount': .3}, {'type': 'bwd', 'amount': .4}]}]
        c = depense.bilan(m, facture, 10800, 3600, False, etat)['comparaisons']
        self.assertAlmostEqual(c['gpu']['ecart_usd'], .1)
        self.assertAlmostEqual(c['disque']['ecart_usd'], .1)
        self.assertAlmostEqual(c['descendant']['facture_usd'], .4)
        self.assertIsNone(c['descendant']['ecart_usd'])
        self.assertFalse(depense.bilan(m, [], 10800)['fin_connue'])

    def test_reprise_prep_incomplete_battement_registre(self):
        for cas, attendu, raison in [
            ('manquant', 'fermer', 'préparation interrompue avant le lancement'),
            ('frais', 'relancer', 'reprise possible'),
            ('vieux', 'fermer', 'trou trop long'),
            ('incoherent', 'fermer', 'horloge incohérente'),
            ('registre', 'fermer', 'registre des relances illisible'),
            ('dossier', 'fermer', 'relances épuisées'),
            ('cloture', 'aucune', 'clôture commencée avant la coupure'),
            ('echeance', 'fermer', 'échéance proche ou illisible'),
        ]:
            with self.subTest(cas=cas), tempfile.TemporaryDirectory() as d:
                w = Path(d); (w / 'reprise').mkdir(); (w / 'seance').mkdir(); (w / 'fin').mkdir()
                if cas != 'manquant': (w / 'reprise/lancement.sh').write_text('true')
                (w / 'reprise/regles.env').write_text('REPRISE_BORNE_MIN=1\nREPRISE_MAX_RELANCES=1\n')
                (w / 'seance/echeance.json').write_text(json.dumps({'fin_seance': time.time() + (800 if cas == 'echeance' else 3600)}))
                age = 130 if cas == 'vieux' else 1
                (w / 'reprise/battement').write_text(f'{time.time()-age} 100 boot-test\n')
                (w / 'reprise/battement.pid').write_text('123')
                if cas == 'registre': (w / 'reprise/relances.jsonl').write_text('{"decision":')
                if cas == 'dossier': (w / 'reprise/relance-1').mkdir()
                if cas == 'cloture': (w / 'fin/fin.log').write_text('fin : fin : demandée\n')
                # /proc/uptime est simulé aussi sur macOS, pour tester les deux horloges.
                site = w / 'site'; site.mkdir()
                (site / 'sitecustomize.py').write_text("import builtins, io\n_orig = builtins.open\ndef ouvre(f, *a, **k):\n    return io.StringIO('" + ('400' if cas == 'incoherent' else str(100 + age)) + " 0') if str(f) == '/proc/uptime' else io.StringIO('boot-test') if str(f) == '/proc/sys/kernel/random/boot_id' else _orig(f, *a, **k)\nbuiltins.open = ouvre\n")
                env = {**os.environ, 'W': d, 'PYTHONPATH': str(site)}
                subprocess.run(['bash', str(ROOT / 'pod/reprise-enchere.sh'), 'demarrage'], env=env, check=True)
                decision = json.loads((w / 'reprise/decisions.jsonl').read_text())
                self.assertTrue((w / 'reprise/battement.pid.avant-coupure-1').exists())
                self.assertEqual((decision['decision'], decision['raison']), (attendu, raison))
                if attendu != 'relancer':
                    self.assertTrue((w / 'fin/demande-fin').exists())
                    self.assertTrue((w / 'seance/FIN').exists())

    def test_relancer_reverifie_avant_lancement(self):
        for cas in ('demande-fin', 'FIN', 'archive.json', 'echeance', 'illisible'):
            with self.subTest(cas=cas), tempfile.TemporaryDirectory() as d:
                w = Path(d); (w / 'reprise').mkdir(); (w / 'seance').mkdir(); (w / 'fin').mkdir()
                (w / 'reprise/lancement.sh').write_text('touch "$W/marque"\n')
                (w / 'reprise/regles.env').write_text('REPRISE_BORNE_MIN=20\nREPRISE_MAX_RELANCES=1\n')
                (w / 'seance/echeance.json').write_text(json.dumps({'fin_seance': time.time() + 3600}))
                (w / 'activite').touch()
                (w / 'reprise/battement').write_text(f'{time.time()} 100 boot-test\n')
                env = {**os.environ, 'W': d}
                subprocess.run(['bash', str(ROOT / 'pod/reprise-enchere.sh'), 'demarrage'], env=env, check=True)
                if cas in ('demande-fin', 'archive.json'): (w / 'fin' / cas).touch()
                if cas == 'FIN': (w / 'seance/FIN').touch()
                if cas == 'echeance': (w / 'seance/echeance.json').write_text(json.dumps({'fin_seance': time.time() + 300}))
                if cas == 'illisible': (w / 'seance/echeance.json').write_text('{')
                # Le PID courant est vivant ; ps est simulé car sa lecture est interdite dans certains bacs à sable.
                faux = w / 'bin'; faux.mkdir(); ps = faux / 'ps'; ps.write_text('#!/bin/sh\necho fin_machine\n'); ps.chmod(0o755)
                tr = faux / 'tr'; tr.write_text('#!/bin/sh\necho fin_machine\n'); tr.chmod(0o755)
                (w / 'fin/pid').write_text(str(os.getpid()))
                env['PATH'] = str(faux) + os.pathsep + env['PATH']
                subprocess.run(['bash', str(ROOT / 'pod/reprise-enchere.sh'), 'relancer'], env=env, check=True, timeout=5)
                self.assertFalse((w / 'marque').exists())
                self.assertEqual(json.loads((w / 'reprise/decisions.jsonl').read_text().splitlines()[-1])['raison'], 'refus tardif')
                self.assertTrue((w / 'fin/demande-fin').exists())
                self.assertIn('COUPURE : fermer (refus tardif)', (w / 'seance/seance.log').read_text())

    def test_refus_relance_echeance_proche(self):
        with tempfile.TemporaryDirectory() as d:
            w = Path(d); (w / 'seance').mkdir(); (w / 'fin').mkdir()
            (w / 'seance/echeance.json').write_text(json.dumps({'fin_seance': time.time() + 300}))
            (w / 'fin/preuve.txt').write_text('conserver')
            r = subprocess.run(['bash', str(ROOT / 'pod/x30-26b.sh')], env={**os.environ, 'W': d, 'REPRISE_RELANCE': '1'})
            self.assertEqual(r.returncode, 0)
            self.assertEqual((w / 'fin/preuve.txt').read_text(), 'conserver')
            self.assertIn('RELANCE REFUSÉE', (w / 'seance/seance.log').read_text())

    def test_onstart(self):
        with tempfile.TemporaryDirectory() as d:
            w = Path(d); script = w/'reprise.sh'; bin = w/'bin'; bin.mkdir()
            script.write_text('#!/bin/bash\nprintf "%s %s\\n" "$1" "$REPRISE_ONSTART" >> "$MARQUES"\n')
            for nom in ('timeout', 'nohup', 'setsid'):
                f = bin/nom
                f.write_text('#!/bin/sh\n' + ('shift\n' if nom == 'timeout' else '') + 'exec "$@"\n'); f.chmod(0o755)
            with patch.object(v, 'onstart_fin', return_value='echo fin >> "$MARQUES"'):
                commande = v.onstart_reprise(123)
            commande = commande.replace('/workspace/agent-sous-charge/pod/reprise-enchere.sh', str(script)).replace('/workspace/fin/reprise.log', str(w/'reprise.log'))
            # Le bac à sable tue les processus détachés : exécuter le crochet en avant-plan pour vérifier son environnement.
            commande = commande.replace(' < /dev/null &)', ' < /dev/null )')
            env = {**os.environ, 'PATH':str(bin)+os.pathsep+os.environ['PATH'], 'MARQUES':str(w/'marques')}
            subprocess.run(['bash', '-c', commande], env=env, check=True, timeout=5)
            for _ in range(100):
                lignes = (w/'marques').read_text().splitlines()
                if len(lignes) == 3: break
                time.sleep(.01)
            self.assertEqual([x.split()[0] for x in lignes], ['demarrage', 'fin', 'relancer'])
            self.assertTrue(lignes[0].split()[1]); self.assertEqual(lignes[0].split()[1], lignes[2].split()[1])

    def test_budget_recuperations_cumulatif(self):
        with tempfile.TemporaryDirectory() as d:
            f = Path(d) / 'x-machine.json'
            m = {'prix_h': 1, 'fin_absolue': time.time() + 3600, 'reserve_detail': {'disque_arrete_48h': 2}}
            script = ROOT / 'pod/cout_recuperation.py'
            def calcul(): return subprocess.check_output([sys.executable, str(script), str(f), '3600'], text=True).strip()
            f.write_text(json.dumps(m))
            registre = Path(d) / 'x-recuperations.jsonl'
            registre.write_text('{"cout": 1}\n')
            self.assertEqual(calcul(), '1.0 2.0')
            m['mode'] = 'interruptible'; f.write_text(json.dumps(m))
            self.assertEqual(calcul(), '1.0 1.0')
            registre.write_text('{"cout": 1}\n{invalide\n')
            self.assertEqual(calcul(), '1.0 0')

    def test_ajout_registre_recuperation(self):
        with tempfile.TemporaryDirectory() as d:
            w = Path(d); f = w / 'x-machine.json'; bin = w / 'bin'; bin.mkdir()
            f.write_text(json.dumps({'id': 1, 'prix_h': 1, 'fin_absolue': time.time()+100, 'reserve_detail': {'disque_arrete_48h': 1}, 'mode': 'interruptible'}))
            shim = bin / 'python3'
            shim.write_text('#!/bin/bash\ncase "$1" in */loueur_outils.py) if [ "$2" = demarrer ] && [ -s "$REGISTRE" ]; then touch "$MARQUE"; fi; echo \'{"etat":"absente"}\'; exit 0;; esac\nexec "' + sys.executable + '" "$@"\n')
            shim.chmod(0o755)
            env = {**os.environ, 'PATH': str(bin) + os.pathsep + os.environ['PATH'], 'RECUP_MAX_S': '0', 'RECUP_COUT_S': '3600', 'REGISTRE': str(w/'x-recuperations.jsonl'), 'MARQUE': str(w/'registre-avant-demarrage')}
            cmd = ['bash', str(ROOT / 'pod/recuperer-cloture.sh'), '--location', str(f), '--dest', str(w / 'sortie')]
            r = subprocess.run(cmd, env=env, capture_output=True, text=True)
            self.assertEqual(r.returncode, 3)
            self.assertIn('toute récupération est une nouvelle dépense', r.stdout)
            self.assertFalse((w/'x-recuperations.jsonl').exists())
            verrou = w/'x-recuperation.verrou'; verrou.mkdir()
            self.assertEqual(subprocess.run(cmd + ['--hors-budget'], env=env, capture_output=True).returncode, 3)
            verrou.rmdir()
            r = subprocess.run(cmd + ['--hors-budget'], env=env, capture_output=True, text=True)
            self.assertIn('extraction, attente de la preuve et arrêt ne sont pas bornés', r.stdout)
            self.assertTrue((w/'registre-avant-demarrage').exists())
            self.assertFalse(verrou.exists())
            self.assertTrue(json.loads((w/'x-recuperations.jsonl').read_text())['hors_budget'])

    def test_recuperation_verifie_et_hors_enchere(self):
        with tempfile.TemporaryDirectory() as d:
            w = Path(d); f = w/'x-machine.json'; bin = w/'bin'; bin.mkdir()
            m = {'id': 1, 'prix_h': 1, 'fin_absolue': time.time()+100, 'reserve_detail': {'disque_arrete_48h': 2}, 'mode': 'interruptible'}
            f.write_text(json.dumps(m))
            shim = bin/'python3'
            shim.write_text("""#!/bin/bash
case "$1" in
  */loueur_outils.py)
    if [ "$2" = arreter ]; then echo x >> "$ESSAIS"; exit 0; fi
    if [ "$2" = etat ]; then
      if [ -f "$ESSAIS" ] && [ "$(wc -l < "$ESSAIS" | tr -d ' ')" -ge 2 ]; then echo '{"etat":"arretee","voulu":"stopped","reel":"stopped"}';
      else echo '{"etat":"arretee","voulu":"running","reel":"stopped"}'; fi
    fi
    exit 0;;
esac
exec "$PY_REEL" "$@"
""")
            shim.chmod(0o755)
            sleep = bin/'sleep'; sleep.write_text('#!/bin/sh\nexit 0\n'); sleep.chmod(0o755)
            env = {**os.environ, 'PATH': str(bin)+os.pathsep+os.environ['PATH'], 'PY_REEL': sys.executable, 'RECUP_MAX_S': '0', 'ESSAIS':str(w/'essais')}
            cmd = ['bash', str(ROOT/'pod/recuperer-cloture.sh'), '--location', str(f), '--dest', str(w/'out')]
            r = subprocess.run(cmd+['--hors-budget'], env=env, capture_output=True, text=True)
            self.assertEqual(len((w/'essais').read_text().splitlines()), 2)
            self.assertIn('ALERTE', r.stdout); self.assertIn('état vérifié', r.stdout)
            (w/'essais').unlink(); m.pop('mode'); f.write_text(json.dumps(m))
            r = subprocess.run(cmd, env=env, capture_output=True, text=True)
            self.assertNotEqual(r.returncode, 3)
            self.assertFalse((w/'essais').exists())

    def test_recuperation_etat_illisible_dix_essais(self):
        with tempfile.TemporaryDirectory() as d:
            w = Path(d); f = w/'x-machine.json'; bin = w/'bin'; bin.mkdir()
            f.write_text(json.dumps({'id': 1, 'prix_h': 1, 'fin_absolue': time.time()+100, 'reserve_detail': {'disque_arrete_48h': 2}, 'mode': 'interruptible'}))
            shim = bin/'python3'
            shim.write_text("""#!/bin/bash
case "$1" in
  */loueur_outils.py)
    [ "$2" = arreter ] && echo x >> "$ESSAIS"
    [ "$2" = etat ] && echo '{'
    exit 0;;
esac
exec "$PY_REEL" "$@"
""")
            shim.chmod(0o755)
            sleep = bin/'sleep'; sleep.write_text('#!/bin/sh\nexit 0\n'); sleep.chmod(0o755)
            env = {**os.environ, 'PATH':str(bin)+os.pathsep+os.environ['PATH'], 'PY_REEL':sys.executable, 'RECUP_MAX_S':'0', 'ESSAIS':str(w/'essais')}
            r = subprocess.run(['bash', str(ROOT/'pod/recuperer-cloture.sh'), '--location', str(f), '--dest', str(w/'out'), '--hors-budget'], env=env, capture_output=True, text=True, timeout=10)
            self.assertEqual(len((w/'essais').read_text().splitlines()), 10)
            self.assertGreaterEqual(r.stdout.count('ALERTE'), 10)
            self.assertIn('arrêt de l\'instance 1 non confirmé après 10 essais', r.stdout)
            self.assertFalse((w/'x-recuperation.verrou').exists())

    def test_boot_id_inconnu_ou_different(self):
        for boot in ('-', 'autre-demarrage'):
            with self.subTest(boot=boot), tempfile.TemporaryDirectory() as d:
                w = Path(d); (w/'reprise').mkdir(); (w/'seance').mkdir()
                (w/'reprise/lancement.sh').write_text('true')
                (w/'reprise/regles.env').write_text('REPRISE_BORNE_MIN=20\nREPRISE_MAX_RELANCES=1\n')
                (w/'seance/echeance.json').write_text(json.dumps({'fin_seance':time.time()+3600}))
                (w/'reprise/battement').write_text(f'{time.time()} 30 {boot}\n')
                subprocess.run(['bash', str(ROOT/'pod/reprise-enchere.sh'), 'demarrage'], env={**os.environ, 'W':d}, check=True)
                obj = json.loads((w/'reprise/decisions.jsonl').read_text())
                self.assertEqual((obj['decision'], obj['raison']), ('fermer', 'hôte redémarré ou non prouvé'))
                self.assertGreater(obj['trou_uptime_s'], 0)
                self.assertTrue((w/'seance/FIN').exists())

    def test_onstart_decision_propre_apres_coupure(self):
        with tempfile.TemporaryDirectory() as d:
            w = Path(d); (w/'reprise').mkdir(); (w/'seance').mkdir()
            (w/'reprise/lancement.sh').write_text('touch "$W/marque"\n')
            (w/'reprise/regles.env').write_text('REPRISE_BORNE_MIN=20\nREPRISE_MAX_RELANCES=1\n')
            (w/'seance/echeance.json').write_text(json.dumps({'fin_seance':time.time()+3600}))
            (w/'reprise/battement').write_text(f'{time.time()} 100 boot-test\n')
            script = str(ROOT/'pod/reprise-enchere.sh')
            env = {**os.environ, 'W':d, 'REPRISE_ONSTART':'premier'}
            subprocess.run(['bash', script, 'demarrage'], env=env, check=True)
            self.assertEqual(json.loads((w/'reprise/decision-premier.json').read_text())['decision'], 'relancer')
            # Le démarrage suivant échoue avant sa première écriture, après la coupure précédente.
            site = w/'site'; site.mkdir()
            (site/'sitecustomize.py').write_text("import builtins\n_orig=builtins.open\ndef ouvre(f,*a,**k):\n if str(f).endswith('demarrages.jsonl'): raise OSError('panne simulée')\n return _orig(f,*a,**k)\nbuiltins.open=ouvre\n")
            env2 = {**env, 'REPRISE_ONSTART':'suivant', 'PYTHONPATH':str(site)}
            r = subprocess.run(['bash', script, 'demarrage'], env=env2, capture_output=True)
            self.assertNotEqual(r.returncode, 0)
            env2['PYTHONPATH'] = os.environ['PYTHONPATH']
            subprocess.run(['bash', script, 'relancer'], env=env2, check=True, timeout=5)
            self.assertFalse((w/'marque').exists())
            self.assertFalse((w/'reprise/relance-1').exists())
            self.assertTrue((w/'fin/demande-fin').exists())
            self.assertIn('démarrage sans décision', (w/'seance/coupure-sans-relance.txt').read_text())

    def test_collision_identifiant_et_echec_avant_publication(self):
        for echec in (False, True):
            with self.subTest(echec=echec), tempfile.TemporaryDirectory() as d:
                w = Path(d); (w/'reprise').mkdir(); (w/'seance').mkdir()
                (w/'reprise/lancement.sh').write_text('touch "$W/marque"\n')
                (w/'reprise/regles.env').write_text('REPRISE_BORNE_MIN=20\nREPRISE_MAX_RELANCES=1\n')
                (w/'seance/echeance.json').write_text(json.dumps({'fin_seance':time.time()+3600}))
                (w/'reprise/battement').write_text(f'{time.time()} 100 boot-test\n')
                script = str(ROOT/'pod/reprise-enchere.sh')
                env = {**os.environ, 'W':d, 'REPRISE_ONSTART':'meme'}
                subprocess.run(['bash', script, 'demarrage'], env=env, check=True)
                fichier = w/'reprise/decision-meme.json'; ancienne = fichier.read_text()
                if echec:
                    site = w/'site'; site.mkdir()
                    (site/'sitecustomize.py').write_text("import builtins, io\n_orig=builtins.open\ndef ouvre(f,*a,**k):\n if str(f).endswith('seance.log') and a and a[0]=='a': raise OSError('panne')\n if str(f)=='/proc/uptime': return io.StringIO('100 0')\n if str(f)=='/proc/sys/kernel/random/boot_id': return io.StringIO('boot-test')\n return _orig(f,*a,**k)\nbuiltins.open=ouvre\n")
                    env['PYTHONPATH'] = str(site)
                r = subprocess.run(['bash', script, 'demarrage'], env=env, capture_output=True)
                self.assertEqual(r.returncode == 0, not echec)
                self.assertEqual(fichier.read_text(), ancienne)
                self.assertEqual(json.loads((w/'reprise/demarrages.jsonl').read_text().splitlines()[-1])['demarrage'], 2)
                if not echec:
                    decisions = list((w/'reprise').glob('decision-meme-reutilise-*.json'))
                    self.assertEqual(len(decisions), 1)
                    self.assertEqual(json.loads(decisions[0].read_text())['raison'], 'identifiant de démarrage réutilisé')
                env['PYTHONPATH'] = os.environ['PYTHONPATH']
                subprocess.run(['bash', script, 'relancer'], env=env, check=True, timeout=5)
                self.assertTrue((w/'fin/demande-fin').exists())
                self.assertFalse((w/'marque').exists())
                self.assertFalse((w/'reprise/relance-1').exists())

    def test_decision_non_publiee_si_ecriture_incomplete(self):
        with tempfile.TemporaryDirectory() as d:
            w = Path(d); (w/'reprise').mkdir(); (w/'seance').mkdir(); site = w/'site'; site.mkdir()
            (w/'reprise/lancement.sh').write_text('true')
            (w/'reprise/regles.env').write_text('REPRISE_BORNE_MIN=20\nREPRISE_MAX_RELANCES=1\n')
            (w/'seance/echeance.json').write_text(json.dumps({'fin_seance':time.time()+3600}))
            (w/'reprise/battement').write_text(f'{time.time()} 100 boot-test\n')
            (site/'sitecustomize.py').write_text("import builtins, io\n_orig=builtins.open\ndef ouvre(f,*a,**k):\n if str(f).endswith('seance.log') and a and a[0]=='a': raise OSError('écriture interrompue')\n if str(f)=='/proc/uptime': return io.StringIO('100 0')\n if str(f)=='/proc/sys/kernel/random/boot_id': return io.StringIO('boot-test')\n return _orig(f,*a,**k)\nbuiltins.open=ouvre\n")
            script = str(ROOT/'pod/reprise-enchere.sh')
            env = {**os.environ, 'W':d, 'REPRISE_ONSTART':'coupe', 'PYTHONPATH':str(site)}
            r = subprocess.run(['bash', script, 'demarrage'], env=env, capture_output=True)
            self.assertNotEqual(r.returncode, 0)
            self.assertEqual(json.loads((w/'reprise/decisions.jsonl').read_text())['decision'], 'relancer')
            self.assertFalse((w/'reprise/decision-coupe.json').exists())
            env['PYTHONPATH'] = os.environ['PYTHONPATH']
            subprocess.run(['bash', script, 'relancer'], env=env, check=True, timeout=5)
            self.assertTrue((w/'fin/demande-fin').exists())
            self.assertFalse((w/'reprise/relance-1').exists())

    def test_garde_exception_et_suivi_incertitude(self):
        with tempfile.TemporaryDirectory() as d:
            f = Path(d)/'x-machine.json'
            f.write_text(json.dumps({'id': 1, 'fin_absolue': 1000, 'enchere_h_actuelle': 1}))
            def erreur(): raise RuntimeError('lecture interrompue')
            with patch.object(v, 'alerter') as alerte, patch.object(v.sys, 'platform', 'linux'):
                with self.assertRaisesRegex(RuntimeError, 'lecture interrompue'):
                    v.garder_enchere(str(f), lambda: 50, lambda _: None, erreur, lambda *args: {})
                alerte.assert_called_once()
            etat = json.loads((Path(d)/'x-enchere-etat.json').read_text())
            self.assertFalse(etat['garde_finie']); self.assertIn('lecture interrompue', etat['garde_erreur'])

    def test_suivi_garde_en_erreur_reste_incertain_apres_echeance(self):
        source = (ROOT/'pod/essai-h100-mac.sh').read_text()
        debut = source.index('      arret_par_nous=0')
        fin = source.index('    fi\n  fi\n  if [ $(( $(date +%s) - derniere_copie ))', debut)
        extrait = source[debut:fin]
        with tempfile.TemporaryDirectory() as d:
            f = Path(d)/'etat.json'
            for erreur, attendu in ((True, '0'), (False, '4')):
                f.write_text(json.dumps({'garde_erreur':'panne' if erreur else '', 'garde_finie':True}))
                script = 'dire() { :; }\nechecs=4; etat=arretee; reel=stopped; voulu=running; maintenant=5000; fin_enchere=1; derniere_pause=0\n' + extrait + '\nprintf "%s" "$echecs"\n'
                env = {**os.environ, 'PY':sys.executable, 'ENCHERE_ETAT':str(f)}
                r = subprocess.run(['bash', '-c', script], env=env, check=True, capture_output=True, text=True)
                self.assertEqual(r.stdout, attendu)

    def test_duree_non_prouvable(self):
        for cas in ('absent', 'illisible', 'redemarre', 'uptime_actuel_illisible'):
            with self.subTest(cas=cas), tempfile.TemporaryDirectory() as d:
                w = Path(d); (w/'reprise').mkdir(); (w/'seance').mkdir()
                (w/'reprise/lancement.sh').write_text('true')
                (w/'reprise/regles.env').write_text('REPRISE_BORNE_MIN=20\nREPRISE_MAX_RELANCES=1\n')
                (w/'seance/echeance.json').write_text(json.dumps({'fin_seance': time.time()+3600}))
                if cas != 'absent': (w/'reprise/battement').write_text(f'{time.time()} {"-" if cas == "illisible" else 100 if cas == "uptime_actuel_illisible" else 999999999999} boot-test\n')
                env = {**os.environ, 'W': d}
                if cas == 'uptime_actuel_illisible':
                    site = w/'site'; site.mkdir()
                    (site/'sitecustomize.py').write_text("import builtins, subprocess\n_orig = builtins.open\ndef ouvre(f, *a, **k):\n    if str(f) == '/proc/uptime': raise OSError('illisible')\n    return _orig(f, *a, **k)\nbuiltins.open = ouvre\nsubprocess.check_output = lambda *a, **k: 'Linux'\n")
                    env['PYTHONPATH'] = str(site)
                subprocess.run(['bash', str(ROOT/'pod/reprise-enchere.sh'), 'demarrage'], env=env, check=True)
                obj = json.loads((w/'reprise/decisions.jsonl').read_text())
                self.assertEqual((obj['decision'], obj['raison']), ('fermer', 'durée de la coupure non prouvable'))

    def test_identifiant_demarrage_darwin_et_absent(self):
        with patch('builtins.open', side_effect=OSError), patch.object(tm.subprocess, 'check_output', side_effect=['Darwin\n', '{ sec = 900, usec = 0 }']):
            self.assertEqual(tm.identifiant_demarrage(), '900')
        with patch('builtins.open', side_effect=OSError), patch.object(tm.subprocess, 'check_output', return_value='Linux\n'):
            self.assertIsNone(tm.identifiant_demarrage())

    def test_temps_marche_darwin_et_echec(self):
        with patch('builtins.open', side_effect=OSError), patch.object(tm.subprocess, 'check_output', side_effect=['Darwin\n', '{ sec = 900, usec = 0 }']), patch.object(tm.time, 'time', return_value=1000):
            self.assertEqual(tm.temps_marche(), 100)
        with patch('builtins.open', side_effect=OSError), patch.object(tm.subprocess, 'check_output', return_value='Linux\n'):
            self.assertIsNone(tm.temps_marche())

    def test_relancer_sans_decision_ou_fin_machine(self):
        for cas in ('sans_decision', 'sans_fin'):
            with self.subTest(cas=cas), tempfile.TemporaryDirectory() as d:
                w = Path(d); (w/'reprise').mkdir(); (w/'fin').mkdir(); (w/'seance').mkdir(); (w/'bin').mkdir()
                (w/'reprise/demarrages.jsonl').write_text('{"demarrage": 3}\n')
                if cas == 'sans_decision': (w/'seance.pid').write_text('123')
                else: (w/'reprise/decisions.jsonl').write_text('{"decision":"relancer","demarrage":3}\n')
                (w/'fin/echeance').write_text('12345')
                (w/'fin/fin_machine.sh').write_text('touch "$W/lance-fin"\n')
                sommeil = w/'bin/sleep'; sommeil.write_text('#!/bin/sh\nexit 0 boot-test\n'); sommeil.chmod(0o755)
                setsid = w/'bin/setsid'; setsid.write_text('#!/bin/sh\nexec "$@"\n'); setsid.chmod(0o755)
                env = {**os.environ, 'W': d, 'PATH':str(w/'bin')+os.pathsep+os.environ['PATH']}
                subprocess.run(['bash', str(ROOT/'pod/reprise-enchere.sh'), 'relancer'], env=env, capture_output=True, timeout=10)
                obj = json.loads((w/'reprise/decisions.jsonl').read_text().splitlines()[-1])
                self.assertEqual(obj['raison'], 'démarrage sans décision' if cas == 'sans_decision' else 'fin_machine absent')
                self.assertTrue((w/'seance/FIN').exists()); self.assertTrue((w/'fin/demande-fin').exists())
                self.assertIn('COUPURE', (w/'seance/seance.log').read_text())
                self.assertIn(obj, [json.loads(x) for x in (w/'seance/coupures.jsonl').read_text().splitlines()])
                if cas == 'sans_decision': self.assertTrue((w/'seance.pid.avant-coupure-3').exists())
                for _ in range(100):
                    if (w/'lance-fin').exists(): break
                    time.sleep(.01)
                self.assertTrue((w/'lance-fin').exists())

    def test_calmes_incomplets_comptes_sur_disque(self):
        texte = (ROOT/'pod/atelier/lfm2-gardee.sh').read_text()
        debut = texte.index('  rc_=1\n  deja_=0')
        fin = texte.index('\nfi\nif [ "$SECOND"', debut)
        boucle = texte[debut:fin]
        for nombre in (0, 1, 2):
            with self.subTest(nombre=nombre), tempfile.TemporaryDirectory() as d:
                g = Path(d); (g/'garde').mkdir()
                for n in range(nombre): (g/f'garde/calme.incomplet-{n}').mkdir()
                (g/'garde/calme.non-valide-1').mkdir()
                programme = "G=$1\njournal() { :; }\nservir_garde() { :; }\nko() { echo KO:$*; exit 8; }\nmesurer() { echo essai; return 6; }\n" + boucle
                r = subprocess.run(['bash', '-c', programme, 'test', d], capture_output=True, text=True)
                self.assertEqual(r.stdout.count('essai\n'), 2-nombre)
                if nombre == 2: self.assertIn('essais comptés sur toutes les relances', r.stdout)


    def test_onstart_reserve_identifiant(self):
        c = v.onstart_reprise(123)
        i_res, i_dem, i_fin = c.index("mkdir /workspace/reprise/onstart-$O"), c.index("$R demarrage"), c.index("fin_machine.sh")
        self.assertLess(i_res, i_dem)
        self.assertLess(i_dem, i_fin)
        self.assertIn("|| O=REUTILISE-", c)
        i_pid = c.index("mv -f $p_ $p_.avant-coupure-$O")
        self.assertLess(i_res, i_pid)
        self.assertLess(i_pid, i_dem)
        for nom in ("seance.pid", "vllm.pid", "mcp.pid", "seance/etapes/candidats.pid", "reprise/battement.pid"):
            self.assertIn(nom, c[i_res:i_dem])

    def test_reprise_identifiant_reutilise_ferme(self):
        with tempfile.TemporaryDirectory() as d:
            w = Path(d); (w / 'reprise').mkdir(); (w / 'seance').mkdir()
            (w / 'reprise/lancement.sh').write_text('true\n')
            (w / 'reprise/regles.env').write_text('REPRISE_BORNE_MIN=20\nREPRISE_MAX_RELANCES=1\n')
            (w / 'seance/echeance.json').write_text(json.dumps({'fin_seance': time.time() + 7200}))
            (w / 'activite').touch()
            env = {**os.environ, 'W': d, 'REPRISE_ONSTART': 'REUTILISE-1'}
            subprocess.run(['bash', str(ROOT / 'pod/reprise-enchere.sh'), 'demarrage'], env=env, check=True)
            decision = json.loads((w / 'reprise/decisions.jsonl').read_text().splitlines()[-1])
            self.assertEqual(decision['decision'], 'fermer')
            self.assertTrue((w / 'fin/demande-fin').exists())
            subprocess.run(['bash', str(ROOT / 'pod/reprise-enchere.sh'), 'relancer'], env=env, check=False, timeout=60)
            self.assertFalse((w / 'reprise/relances.jsonl').exists() and 'relancer' in (w / 'reprise/relances.jsonl').read_text())

    def _onstart_joue(self, d, bin_dir=None):
        """La chaîne d'onstart ENTIÈRE, jouée dans un dossier (à la place de /workspace) ; seul le lancement de fin_machine
        est remplacé par une marque (« fin-lancee ») ; la boucle d'arrêt ne fait qu'un tour."""
        f = int(time.time()) + 3600
        c = v.onstart_reprise(f)
        c = c.replace(v.onstart_fin(f), 'touch /workspace/fin-lancee')
        c = c.replace('while :; do', 'for i_ in 1; do').replace('sleep 60', 'true')
        return c.replace('/workspace', d)

    def _faux_reprise(self, w, corps='echo "$1" >> "$(dirname "$0")/appels"'):
        (w / 'agent-sous-charge/pod').mkdir(parents=True, exist_ok=True)
        (w / 'agent-sous-charge/pod/reprise-enchere.sh').write_text(corps + '\n')

    def test_onstart_pid_ecartes_ou_vides_avant_fin_machine(self):
        import stat
        with tempfile.TemporaryDirectory() as d:
            w = Path(d); self._faux_reprise(w); (w / 'seance/etapes').mkdir(parents=True)
            for f in ('seance.pid', 'vllm.pid', 'mcp.pid'): (w / f).write_text('4242')
            (w / 'seance/etapes/candidats.pid').write_text('4343')
            os.chmod(w / 'seance/etapes', stat.S_IRUSR | stat.S_IXUSR)   # mv refusé : le fichier est vidé
            try:
                subprocess.run(['bash', '-c', self._onstart_joue(d)], check=True, timeout=60)
                time.sleep(1)
            finally:
                os.chmod(w / 'seance/etapes', stat.S_IRWXU)
            for f in ('seance.pid', 'vllm.pid', 'mcp.pid'):
                self.assertFalse((w / f).exists())
            self.assertEqual((w / 'seance/etapes/candidats.pid').read_text(), '')
            self.assertTrue((w / 'fin-lancee').exists())
            appels = (w / 'agent-sous-charge/pod/appels').read_text().split()
            self.assertEqual(appels[:2], ['demarrage', 'relancer'])

    def test_onstart_pid_impossible_ni_fin_machine_ni_relance_arret_api(self):
        import stat
        with tempfile.TemporaryDirectory() as d, tempfile.TemporaryDirectory() as b:
            w = Path(d); self._faux_reprise(w); (w / 'seance/etapes').mkdir(parents=True)
            # un faux curl : note l'appel, aucun réseau
            (Path(b) / 'curl').write_text('#!/bin/bash\necho "$@" >> ' + d + '/curl-appels\n'); os.chmod(Path(b) / 'curl', 0o755)
            (w / 'seance/etapes/candidats.pid').write_text('4343')
            os.chmod(w / 'seance/etapes/candidats.pid', stat.S_IRUSR)
            os.chmod(w / 'seance/etapes', stat.S_IRUSR | stat.S_IXUSR)
            # et le dossier reprise/ qui refuse aussi l'écriture : rien ne doit dépendre d'un fichier marque
            (w / 'reprise').mkdir()
            env = {**os.environ, 'PATH': b + ':' + os.environ['PATH'], 'CONTAINER_API_KEY': 'factice', 'CONTAINER_ID': '42'}
            try:
                subprocess.run(['bash', '-c', self._onstart_joue(d)], check=False, timeout=60, env=env)
                time.sleep(2)
            finally:
                os.chmod(w / 'seance/etapes', stat.S_IRWXU); os.chmod(w / 'seance/etapes/candidats.pid', stat.S_IRWXU)
            self.assertFalse((w / 'fin-lancee').exists())
            self.assertFalse((w / 'agent-sous-charge/pod/appels').exists())
            appel = (w / 'curl-appels').read_text()
            self.assertIn('{"state": "stopped"}', appel)
            self.assertIn('/instances/42/', appel)

    def test_onstart_complet_collision_puis_demarrage_en_echec_ferme(self):
        with tempfile.TemporaryDirectory() as d:
            w = Path(d); (w / 'seance').mkdir(); (w / 'fin').mkdir(); (w / 'reprise').mkdir()
            # le vrai reprise-enchere.sh, mais un démarrage qui échoue avant toute écriture
            self._faux_reprise(w, '[ "$1" = demarrage ] && exit 1\nexec bash ' + str(ROOT / 'pod/reprise-enchere.sh') + ' "$@"')
            c = self._onstart_joue(d).replace('O=$(cat /proc/sys/kernel/random/uuid 2>/dev/null || echo "$(date +%s%N)-$$-${RANDOM:-0}")', 'O=fixe')
            (w / 'reprise/onstart-fixe').mkdir()   # collision imposée : l'identifiant a déjà servi
            (w / 'reprise/decision-fixe.json').write_text(json.dumps({'decision': 'relancer', 'demarrage': 1}))
            (w / 'reprise/demarrages.jsonl').write_text(json.dumps({'demarrage': 1}) + '\n')
            (w / 'reprise/lancement.sh').write_text('touch "$W/relance-faite"\n')
            (w / 'seance/echeance.json').write_text(json.dumps({'fin_seance': time.time() + 7200}))
            subprocess.run(['bash', '-c', c], check=False, timeout=60, env={**os.environ, 'W': d})
            for _ in range(60):
                if (w / 'seance/FIN').exists(): break
                time.sleep(1)
            self.assertFalse((w / 'relance-faite').exists())
            self.assertTrue((w / 'fin/demande-fin').exists())
            self.assertTrue((w / 'seance/FIN').exists())
