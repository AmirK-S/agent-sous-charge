"""Contrôles locaux sans clé, location ni réseau."""
import importlib.util
import json
import math
import os
from pathlib import Path
import subprocess
import tempfile
import unittest

DEPOT = Path(__file__).resolve().parents[1]
from pod.louer_vast import minuterie_ultime
from outils.ultime_statistiques import comparer


class Ultime(unittest.TestCase):
    def test_arret_attend_processus_et_memoire(self):
        source = (DEPOT/'pod/seance-commune.sh').read_text()
        fonctions = source[source.index('descendants()'):source.index('# ------------------------------------------------------------------------------------------- fin')]
        arret = (DEPOT/'pod/r1-h100.sh').read_text().split('    arreter_deux() {', 1)[1].split('    apres_g26-deux()', 1)[0]
        for mode in ('liberee', 'occupee', 'inconnue', 'processus'):
            with self.subTest(mode=mode):
                script = fonctions + r'''
PORT_VLLM=8000
attendre_ports_arretes() { :; }
CARTE=nvidia-smi; tours=0; tues=""
descendants() { :; }
tuer_arbre() { tues="$tues $1"; }
sleep() { tours=$((tours+1)); }
kill() { [ "$MODE" = processus ] || [ "$tours" -lt 2 ]; }
wait() { :; }
nvidia-smi() {
  [ "$tues" = " 11 22 33" ] || exit 9
  [ "$tours" -ge 2 ] || exit 9
  case "$MODE" in
    liberee) if [ "$tours" -lt 4 ]; then echo 78000; else echo 100; fi ;;
    occupee) echo 78000 ;;
    inconnue) return 1 ;;
  esac
}
arreter_deux() {
''' + arret + r'''
PIDS_26="11 22"; ROUTEUR_PID=33; W=/tmp
rm() { :; }
arreter_deux || exit 7
[ "$tours" -eq 4 ] && [ -z "$PIDS_26$ROUTEUR_PID" ]
'''
                r = subprocess.run(['bash'], input=script, text=True, capture_output=True,
                                   env=dict(os.environ, MODE=mode))
                self.assertEqual(r.returncode, 0 if mode == 'liberee' else 7, r.stderr)
                if mode != 'liberee':
                    self.assertIn('après 60 s', r.stderr)

    def test_attente_ports_et_retour_arret(self):
        source = (DEPOT/'pod/seance-commune.sh').read_text()
        fonctions = source[source.index('descendants()'):source.index('# ------------------------------------------------------------------------------------------- fin')]
        for bloque in (False, True):
            script = fonctions + r"""
PORT_VLLM=8000; SERVICE=11; tours=0; controles=""
arreter_arbre() { :; }
port_service_occupe() { controles="$controles $1"; [ "$BLOQUE" = 1 ] || [ "$tours" -lt 3 ]; }
date() { echo "$tours"; }
sleep() { tours=$((tours+1)); }
servir_arreter || exit 7
[ -z "$SERVICE" ] && [ "$tours" = 3 ]
"""
            r = subprocess.run(['bash'], input=script, text=True, capture_output=True,
                               env=dict(os.environ, BLOQUE=str(int(bloque))))
            self.assertEqual(r.returncode, 7 if bloque else 0, r.stderr)
            if bloque:
                self.assertIn('port 8000 encore occupé après 60 s', r.stderr)

    def test_port_tenu_sans_health(self):
        import socket
        import sys
        source = (DEPOT/'pod/seance-commune.sh').read_text()
        fonctions = source[source.index('port_service_occupe()'):source.index('attendre_ports_arretes()')]
        with socket.socket() as serveur:
            serveur.bind(('127.0.0.1', 0))
            port = serveur.getsockname()[1]
            # Même sans listen ni /health, le bind du prochain moteur échouerait.
            script = fonctions + '\nport_service_occupe "$PORT_TEST"\n'
            # VTAU/bin/python : un lien vers l'interpréteur courant (Homebrew n'a que python3 à côté de lui)
            vtau = Path(tempfile.mkdtemp()); (vtau/'bin').mkdir(); (vtau/'bin'/'python').symlink_to(sys.executable)
            env = dict(os.environ, PORT_TEST=str(port), VTAU=str(vtau))
            r = subprocess.run(['bash'], input=script, text=True, capture_output=True, env=env)
            self.assertEqual(r.returncode, 0, r.stderr)
        r = subprocess.run(['bash'], input=script, text=True, capture_output=True, env=env)
        self.assertEqual(r.returncode, 1, r.stderr)

    def test_arret_deux_controle_tous_les_ports(self):
        arret = (DEPOT/'pod/r1-h100.sh').read_text().split('    arreter_deux() {', 1)[1].split('    apres_g26-deux()', 1)[0]
        script = r"""
PORT_VLLM=18000; N_INSTANCES_26=2; PIDS_26="11 22"; ROUTEUR_PID=33; W=/tmp
arreter_arbre() { [ "$*" = "11 22 33" ]; }
attendre_ports_arretes() { [ "$*" = "18000 18001 18002" ]; }
rm() { :; }
arreter_deux() {
""" + arret + '\narreter_deux\n'
        r = subprocess.run(['bash'], input=script, text=True, capture_output=True)
        self.assertEqual(r.returncode, 0, r.stderr)

    def test_marche_propage_arret_et_demarrage(self):
        source = (DEPOT/'pod/marches-commun.sh').read_text()
        fonction = source[source.index('marche() {'):]
        for mode in ('ok', 'arret', 'demarrage'):
            with tempfile.TemporaryDirectory() as t:
                script = r"""
set -u
SEANCE="$TMP_TEST"; ETAPES="$TMP_TEST"; HOTE_MODE=simple; ID=test
fait() { return 1; }; journal() { :; }; actif() { :; }
marquer() { touch "$ETAPES/$1.fait"; }
echouer() { echo "$2" > "$ETAPES/$1.echec"; }
servir() { mkdir -p "$1"; touch "$1/attention.txt"; [ "$MODE" != demarrage ]; }
servir_arreter() { [ "$MODE" != arret ]; }
""" + fonction + '\nmarche 1 essai gemma 1 - -paliers\n'
                r = subprocess.run(['bash'], input=script, text=True, capture_output=True,
                                   env=dict(os.environ, TMP_TEST=t, MODE=mode))
                self.assertEqual(r.returncode, 0 if mode == 'ok' else 1, r.stderr)
                if mode == 'arret':
                    self.assertFalse(Path(t, 'm1.fait').exists())
                    self.assertIn('arrêt incomplet', Path(t, 'm1.echec').read_text())

    def test_budget(self):
        self.assertEqual(minuterie_ultime(2.8), 384)
        for prix in (.1, 1, 2.8, 4, 12):
            for plafond in (5, 10, 20):
                d = minuterie_ultime(prix, plafond)
                if d:
                    self.assertLessEqual((d+40)*prix/60+.2, plafond)
        for prix, plafond in ((0,20),(math.nan,20),(1,21),(1,math.inf)):
            with self.assertRaises(ValueError):
                minuterie_ultime(prix, plafond)

    def test_difference(self):
        with tempfile.TemporaryDirectory() as t:
            for n,v in zip(('t1','l1','t2','l2'),(3,2,3,2)):
                Path(t,f'{n}.json').write_text(json.dumps({'paliers':[{'valide':True,'tours':{'p95_s':v},'premier_token':{'p99_observe_s':v}}]}))
            r=comparer(t)
            self.assertTrue(r['retenir'])
            self.assertEqual(r['mesures']['ttft_p99_s']['ic95_difference'],[-1,-1])
            p=Path(t,'l2.json'); p.write_text(p.read_text().replace('2}', '8}'))
            self.assertFalse(comparer(t)['retenir'])
        with tempfile.TemporaryDirectory() as t:   # IC à cheval sur zéro mais moyenne négative : retenu ; témoin non validé : sans effet
            for n,v,ok in zip(('t1','l1','t2','l2'),(10,6.5,9.9,9.5),(False,True,False,True)):
                Path(t,f'{n}.json').write_text(json.dumps({'paliers':[{'valide':ok,'tours':{'p95_s':v},'premier_token':{'p99_observe_s':v/5}}]}))
            r=comparer(t)
            self.assertGreater(r['mesures']['tour_p95_s']['ic95_difference'][1], 0)
            self.assertTrue(r['retenir'])
            p=Path(t,'l1.json'); p.write_text(p.read_text().replace('"valide": true','"valide": false'))
            self.assertFalse(comparer(t)['retenir'])   # un levier non validé : jamais retenu

    def jouer(self, restant):
        s=(DEPOT/'pod/ultime-h100-commun.sh').read_text()
        fonctions,ordre=s.split('u_etape options 5',1)
        prefixe=r'''
set -uo pipefail
SEANCE="$TMP_TEST"; ETAPES="$SEANCE/etapes"; mkdir -p "$ETAPES"
ICI="$DEPOT_TEST/pod"; DEPOT="$DEPOT_TEST"; W="$SEANCE"; HOTE_GIO=400; A_SEC=1
R1R_ECHELLE=1; ARGS_MOTEUR=(); ARGS_EN_PLUS=(); SPEC_FINALE='{}'; SPEC_26='{}'; U_PLACE_FP8=.97
journal() { echo "$*" >> "$SEANCE/journal"; }
py() { python3 "$@"; }
fait() { [ -f "$ETAPES/$1.fait" ]; }
marquer() { touch "$ETAPES/$1.fait"; }
echouer() { echo "$*" >> "$SEANCE/echecs"; }
temps_restant_s() { echo "$RESTANT_TEST"; }
servir() { :; }
'''
        stubs=r'''
u_options() { :; }
u_passage() {
  echo "$U_FAMILLE $1 $2 $U_MBT $U_K $U_API $U_DEBIT" >> "$SEANCE/passages"
  python3 - "$U_D/$2.json" "$2" <<'STATS'
import json,sys
v=3 if sys.argv[2].startswith('t') else 2
json.dump({'paliers':[{'valide':True,'tours':{'p95_s':v},'premier_token':{'p99_observe_s':v}}]},open(sys.argv[1],'w'))
STATS
}
u_limite31() { journal limite31; }
u_bancs() { journal bancs; }
u_sglang() { journal sglang; }
u_limite26() { journal limite26; }
'''
        with tempfile.TemporaryDirectory() as t:
            r=subprocess.run(['bash'],input=prefixe+fonctions+stubs+'u_etape options 5'+ordre,text=True,capture_output=True,
                env=dict(os.environ,TMP_TEST=t,DEPOT_TEST=str(DEPOT),RESTANT_TEST=str(restant)))
            self.assertEqual(r.returncode,0,r.stderr)
            return {p.name:p.read_text(errors='replace') for p in Path(t).iterdir() if p.is_file()}

    def test_alternance_complete(self):
        r=self.jouer(60000)
        lignes=[l.split() for l in r['passages'].splitlines()]
        self.assertEqual(len(lignes),28)
        for i in range(0,len(lignes),4):
            self.assertEqual([l[2] for l in lignes[i:i+4]],['t1','l1','t2','l2'])
            self.assertTrue(all(l[-1]==('197' if l[0]=='31' else '370') for l in lignes[i:i+4]))
        self.assertIn('limite26',r['journal'])

    def test_coupe_fin(self):
        r=self.jouer(60)
        self.assertNotIn('passages',r)
        self.assertEqual(len(r['sautees.txt'].splitlines()),12)

    def test_bancs_propagent_les_echecs_et_path(self):
        with tempfile.TemporaryDirectory() as tmp:
            d=Path(tmp); v=d/'venv/bin'; v.mkdir(parents=True)
            ninja=v/'ninja'; ninja.write_text('#!/bin/sh\nexit 0\n'); ninja.chmod(0o755)
            py=v/'python'; py.write_text('''#!/bin/sh
command -v ninja >/dev/null || exit 9
if [ "$1" = -c ]; then echo fp8; exit 0; fi
exit 1
'''); py.chmod(0o755)
            env=dict(os.environ,W=tmp,SEANCE=tmp,DEPOT=str(DEPOT),ENREG='absent',SPEC_FINALE='{}')
            for mode, candidats in (('verification',('3','8')),('fp8',('cutlass','triton','torch'))):
                r=subprocess.run(['bash',str(DEPOT/'pod/cumul-h100-pas.sh'),mode],env=env,capture_output=True,text=True)
                self.assertEqual(r.returncode,1,r.stderr)
                for c in candidats:
                    self.assertEqual((d/f'pas-{mode}/{c}.etat').read_text().strip(),'echec')
            ninja.unlink()
            r=subprocess.run(['bash',str(DEPOT/'pod/cumul-h100-pas.sh'),'verification'],env=env,capture_output=True,text=True)
            self.assertNotEqual(r.returncode,0)
            self.assertIn('ninja absent',r.stderr)


if __name__=='__main__':
    unittest.main()
