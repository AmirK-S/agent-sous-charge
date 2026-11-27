"""La règle d'arrêt des grilles (protocole v8, § 6), sur la vraie fonction `paliers_grille` de pod/marches-commun.sh,
avec un faux moteur de charge qui écrit, pour chaque débit, un palier validé, rejeté ou tombé pour l'instrument : on joue
le centre ; validé, on monte jusqu'au premier rejeté ; rejeté, on descend jusqu'au premier validé ; l'instrument n'arrête
pas la montée et se rejoue en fin de marche. Grilles de 5 à 9 débits.

  python3 -m unittest charge.tests.test_grille
"""
import json
import os
import subprocess
import tempfile
import unittest

RACINE = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))


def fonction():
    s = open(os.path.join(RACINE, "pod", "marches-commun.sh")).read()
    i = s.index("paliers_grille() {")
    j = s.index("\n}\n", i) + 3
    return s[i:j]


def jouer(etats: dict, grille="137,154,171,188,205", rejouer=2, plafond=""):
    """etats : débit -> liste des états successifs (« valide », « rejete », « instrument ») ; rend l'ordre joué."""
    with tempfile.TemporaryDirectory() as d:
        json.dump(etats, open(os.path.join(d, "etats.json"), "w"))
        script = f'''
set -uo pipefail
cd "{RACINE}"
journal() {{ echo "$*" >> "{d}/journal.txt"; }}
actif() {{ :; }}
py() {{ python3 "$@"; }}
REJOUER_INSTRUMENT={rejouer}
PLAFOND_INSTRUMENT={plafond}
moteur() {{   # faux moteur : écrit le rapport du palier selon etats.json (n-ième passage de ce débit)
  local dd="$1" deb="$2"; mkdir -p "$dd"
  python3 - "$dd" "$deb" "{d}" <<'EOF'
import json, os, sys
dd, deb, d = sys.argv[1], float(sys.argv[2]), sys.argv[3]
etats = json.load(open(os.path.join(d, "etats.json")))
vus = json.load(open(os.path.join(d, "vus.json"))) if os.path.exists(os.path.join(d, "vus.json")) else {{}}
k = vus.get(str(int(deb)), 0); vus[str(int(deb))] = k + 1
json.dump(vus, open(os.path.join(d, "vus.json"), "w"))
e = etats[str(int(deb))][min(k, len(etats[str(int(deb))]) - 1)]
p95 = {{"valide": 5.0, "rejete": 12.0, "instrument": 6.0}}[e]
json.dump({{"paliers": [{{"debit_par_min": deb, "valide": e == "valide", "a_rejouer": e == "instrument",
            "instrument": int(e == "instrument"), "clients": 10, "tours": {{"p95_s": p95}},
            "conditions": {{"tour_p95": e != "rejete", "generateur": True}}}}]}}, open(os.path.join(dd, "rapport.json"), "w"))
EOF
}}
{fonction()}
paliers_grille "{d}/m" "{grille}"
'''
        r = subprocess.run(["bash", "-c", script], capture_output=True, text=True, timeout=120)
        if r.returncode:
            raise AssertionError(r.stderr[-2000:])
        ordre = [l.split()[:3] for l in open(os.path.join(d, "m", "grille.txt")) if l.strip()]
        rapport = json.load(open(os.path.join(d, "m", "rapport.json")))
        limite = json.load(open(os.path.join(d, "m", "limite.json")))["limite_tour_p95_10s"]
        if plafond:   # campagne v9 : le chiffre publié, avec sa forme (charge.campagne_v9.limite_publiee)
            from charge.campagne_v9 import limite_publiee
            limite = dict(limite, publiee=limite_publiee(os.path.join(d, "m")))
        return [(int(a), c) for a, _, c in ordre], rapport, limite


G7 = "174,185,195,205,215,226,236"


class TestRegleDArret(unittest.TestCase):
    def test_monte_depuis_le_centre_jusqu_au_premier_rejete(self):
        ordre, rapport, limite = jouer({"171": ["valide"], "188": ["rejete"], "205": ["valide"], "137": ["valide"], "154": ["valide"]})
        self.assertEqual(ordre, [(171, "valide"), (188, "rejete")])          # 205, 154 et 137 jamais joués
        self.assertEqual([p["debit_par_min"] for p in rapport["paliers"]], [171, 188])
        self.assertEqual(limite["encadrement"], [171 * 60, 188 * 60])

    def test_monte_jusqu_au_dernier(self):
        ordre, _, limite = jouer({str(x): ["valide"] for x in (137, 154, 171, 188, 205)})
        self.assertEqual([o[0] for o in ordre], [171, 188, 205])
        self.assertEqual(limite["methode"], "au moins le dernier palier validé")

    def test_descend_jusqu_au_premier_valide(self):
        ordre, _, limite = jouer({"171": ["rejete"], "154": ["rejete"], "137": ["valide"], "188": ["valide"]})
        self.assertEqual(ordre, [(171, "rejete"), (154, "rejete"), (137, "valide")])
        self.assertEqual(limite["encadrement"], [137 * 60, 154 * 60])

    def test_tout_rejete_pas_de_limite(self):
        ordre, _, limite = jouer({str(x): ["rejete"] for x in (137, 154, 171, 188, 205)})
        self.assertEqual([o[0] for o in ordre], [171, 154, 137])
        self.assertIsNone(limite["limite"])

    def test_grille_de_sept_part_de_d4(self):
        e = {str(x): ["valide"] for x in (174, 185, 195, 205, 215)}
        e.update({"226": ["rejete"], "236": ["rejete"]})
        ordre, _, limite = jouer(e, grille=G7)
        self.assertEqual(ordre, [(205, "valide"), (215, "valide"), (226, "rejete")])
        self.assertEqual(limite["encadrement"], [215 * 60, 226 * 60])

    def test_grille_de_sept_descend(self):
        e = {str(x): ["rejete"] for x in (195, 205, 215, 226, 236)}
        e.update({"174": ["valide"], "185": ["valide"]})
        ordre, _, limite = jouer(e, grille=G7)
        self.assertEqual(ordre, [(205, "rejete"), (195, "rejete"), (185, "valide")])
        self.assertEqual(limite["encadrement"], [185 * 60, 195 * 60])

    def test_grille_trop_courte_refusee(self):
        with self.assertRaises(AssertionError):
            jouer({"1": ["valide"]}, grille="10,20,30,40")

    def test_l_instrument_n_arrete_pas_et_se_rejoue_en_fin(self):
        ordre, rapport, _ = jouer({"171": ["instrument", "valide"], "188": ["rejete"]})
        self.assertEqual(ordre, [(171, "instrument"), (188, "rejete"), (171, "valide")])
        p171 = [p for p in rapport["paliers"] if p["debit_par_min"] == 171][0]
        self.assertTrue(p171["valide"]); self.assertEqual(len(p171["tentatives"]), 2)

    def test_v9_plafond_de_l_instrument(self):
        # 7 débits, centre validé, la montée s'arrête sous le plafond de l'instrument : « au moins, limitée par l'instrument »
        e = {str(x): ["valide"] for x in (174, 185, 195, 205, 215, 226, 236)}
        ordre, _, limite = jouer(e, grille=G7, plafond=215)
        self.assertEqual(ordre, [(205, "valide"), (215, "valide")])                # 226 et 236 jamais joués
        self.assertEqual(limite["publiee"]["forme"], "au moins, limitée par l'instrument")
        self.assertEqual(limite["publiee"]["non_joue_instrument_min"], 226)
        self.assertEqual(limite["publiee"]["limite_h"], 215 * 60)

    def test_v9_plafond_sans_effet_si_la_montee_s_arrete_avant(self):
        e = {"205": ["valide"], "215": ["rejete"]}
        ordre, _, limite = jouer(e, grille=G7, plafond=226)
        self.assertEqual(ordre, [(205, "valide"), (215, "rejete")])
        self.assertEqual(limite["publiee"]["forme"], "valeur")
        self.assertIsNone(limite["publiee"]["non_joue_instrument_min"])

    def test_v9_hors_grille(self):
        ordre, _, limite = jouer({str(x): ["valide"] for x in (174, 185, 195, 205, 215, 226, 236)}, grille=G7, plafond=236)
        self.assertEqual([o[0] for o in ordre], [205, 215, 226, 236])
        self.assertEqual(limite["publiee"]["forme"], "au moins, hors grille")

    def test_deux_reprises_au_plus(self):
        ordre, _, _ = jouer({"171": ["instrument"] * 5, "188": ["rejete"]})
        self.assertEqual([o for o in ordre if o[0] == 171], [(171, "instrument")] * 3)        # 1 + 2 reprises


if __name__ == "__main__":
    unittest.main()
