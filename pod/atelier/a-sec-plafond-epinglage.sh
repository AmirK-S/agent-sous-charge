# La répétition à sec du plafond épinglé (21/11/2026), lue par pod/x30-26b-a-sec.sh quand X30_A_SEC_PLAFOND=1 (après les
# refus du Mac et les tests ; mêmes faux outils) :
#   X30_A_SEC_PLAFOND=1 /bin/bash pod/x30-26b-a-sec.sh       # ≈ 30 min ; code 0 = tout passe
# Elle PARCOURT la vraie grille (pod/atelier/grilles/plafond-epinglage.yaml), par le lanceur réel (pod/x30-26b-mac.sh,
# fichier de la location à 6,5 $ « sans_robots », VARS_EN_PLUS de la page de dépense) et le PILOTE AUTOMATIQUE
# (AUTO_SCRIPT=pod/atelier/plafond-epinglage.sh, aucune commande envoyée), jusqu'à la fermeture demandée par le script, la
# copie vérifiée, la preuve liée et la destruction.
# Le trafic : une TRANCHE du vrai enregistrement de développement (jetons de Gemma : le préfixe bancaire de 6 112 jetons y
# est, l'empreinte attendue en vient). Le crochet de la jonction est IMITÉ par le faux agent (charge/faux_agent.py,
# FausseJonction : compteurs au format du vrai, identification à la 2e requête, 511 blocs, vidage et réarmement) ; le pid du
# cœur moteur écrit dans vllm.log comme vLLM 0.32 ; le faux nvidia-smi rend mémoire et température. Les contrôles stricts
# de charge/jonction_essai.py sont donc joués tels quels à chaque passage.
# Ce qui est réduit, et pourquoi : débits × 0,1 (X30_PLAFOND_ECHELLE, refusée hors répétition : le Mac ne rejoue pas
# 707/min) ; chauffe 60 s, fenêtre 90 s (X30_ALTERNE_*), 3 min par passage. Le témoin T sert sur une carte lente
# (FAUX_LENT_SI_ENV=AGENT_JONCTION=6112) : il SATURE toujours ; l'épinglé tient ou sature selon le faux vLLM du Mac (son
# verdict dépend de la charge du Mac) : le contrôle vérifie que CHAQUE passage est celui que les règles donnent après les
# précédents, et que le verdict écrit est celui des règles.
echo "== plafond épinglé : les tests, puis la séance (x30-26b-mac.sh, pilote automatique)"
( cd "$DEPOT" && PYTHONPATH="$DEPOT" "$PY" -W ignore -m unittest charge.tests.test_plafond_epinglage charge.tests.test_jonction_essai charge.tests.test_jonction ) > "$BASE/tests-plafond.log" 2>&1
echo "code $?" >> "$BASE/tests-plafond.log"
REEL="${ENREGISTREMENT_REEL:-$HOME/.cache/agent-sous-charge/seances/mise-au-point-26b-20261117-0503/rejeu}"
[ -f "$REEL/conversations.jsonl" ] || { echo "ÉCHEC : enregistrement réel absent ($REEL)"; exit 1; }
"$PY" "$DEPOT/pod/a-sec-h100/tranche_rejeu.py" "$REEL" "$BASE/enreg-reel" --conversations 30 > "$BASE/tranche.log" 2>&1 || { echo "ÉCHEC : tranche"; exit 1; }
WE="$BASE/machine-e"; machine "$WE"
: > "$FAUX_ARGS"
# le fichier de la location comme louer_vast.py --seance x30 --plafond-seance 6.5 --sans-robots l'écrit (réserve 1,65 $ :
# trafic 0,05 + disque arrêté 48 h 1,60 ; 1,60 $/h)
python3 -c "import json, time; json.dump({'id': 9, 'fin_absolue': int(time.time()) + 40000, 'debut_facturation': int(time.time()), 'prix_h': 1.6, 'reserve_trafic_usd': 1.65, 'plafond_usd': 6.5, 'sans_robots': True, 'reserve_robots_usd': 0.0, 'hote': 'root@192.0.2.1', 'port_ssh': 22}, open('$BASE/loc-6.5.json', 'w'))"
export X30_PLAFOND_ECHELLE=0.1 X30_ALTERNE_CHAUFFE_S=60 X30_ALTERNE_FENETRE_S=90 X30_PLAFOND_PASSAGE_MIN=3 X30_ALTERNE_REFROIDIR_S=5
export FAUX_LENT_SI_ENV=AGENT_JONCTION=6112 FAUX_LENT_VITESSE=0.05
# ROBOTS_PLAFOND_USD=1.5 AUTO_QUALITE=1 dans VARS_EN_PLUS : la location « sans_robots » doit les défaire (le dernier gagne)
VARS_EN_PLUS="SANS_SGLANG=1 SANS_VENV_LC=1 AUTO_QUALITE=1 ROBOTS_PLAFOND_USD=1.5 X30_ABAB_MAX=0 AUTO_SCRIPT=pod/atelier/plafond-epinglage.sh AUTO_APRES_MIN=1" \
  x30mac --a-sec "$WE" --nom e --periode 20 --enregistrement "$BASE/enreg-reel" --location "$BASE/loc-6.5.json" > "$BASE/e.log" 2>&1 &
MAC=$!
# aucune commande : le pilote automatique part 1 min après l'ouverture ; la séance finit d'elle-même (FERMER du script)
for _ in $(seq 2700); do kill -0 "$MAC" 2>/dev/null || break; sleep 1; done
kill -0 "$MAC" 2>/dev/null && { echo "ÉCHEC : la séance ne finit pas d'elle-même en 45 min"; kill "$MAC" 2>/dev/null; }
wait "$MAC"; code_e=$?
tuer() { local p; for p in $(pgrep -P "$1" 2>/dev/null); do tuer "$p"; done; kill "$1" 2>/dev/null; }
for f in mcp.pid routeur.pid collecte.pid vllm.pid; do [ -f "$WE/$f" ] && tuer "$(cat "$WE/$f")"; done

DEPOT_A_SEC="$DEPOT" "$PY" - "$BASE" "$code_e" <<'CONTROLE_E'
import glob, json, os, sys
base, code_e = sys.argv[1], int(sys.argv[2])
M = os.path.join(base, "mac"); WE = os.path.join(base, "machine-e"); F = os.path.join(M, "e.finale", "seance")
AT = os.path.join(WE, "seance", "atelier")
lire = lambda *p: open(os.path.join(*p), errors="replace").read() if os.path.exists(os.path.join(*p)) else ""
existe = lambda *p: os.path.exists(os.path.join(*p))
jl = lambda *p: [json.loads(l) for l in open(os.path.join(*p)) if l.strip()] if existe(*p) else []
ok = []
def v(x, t): ok.append(bool(x)); print(("  OK    " if x else "  ÉCHEC ") + t)
print("\nCONTRÔLE DE LA RÉPÉTITION À SEC DU PLAFOND ÉPINGLÉ")
tl = lire(base, "tests-plafond.log")
v("code 0" in lire(base, "tests.log") and "code 0" in tl and "OK" in tl, "tests : test_x30, test_fin_machine, test_plafond_epinglage, test_jonction_essai, test_jonction")
sl = lire(F, "seance.log") or lire(WE, "seance", "seance.log")
ech = json.load(open(os.path.join(WE, "seance", "echeance.json"))) if existe(WE, "seance", "echeance.json") else {}
v(ech.get("plafond_usd") == 6.5 and ech.get("stockage_usd") == 1.65 and abs(ech["fin_absolue"] - ech["debut_facturation"] - 4.85 / 1.6 * 3600) < 2,
  f"budget : plafond 6,5 $ du fichier de la location, réserve 1,65 $, destruction au plus tard +{(ech.get('fin_absolue', 0) - ech.get('debut_facturation', 0)) // 60} min")
reg = lire(WE, "seance", "reglages.env")
env_ = lire(WE, "atelier-env.sh")
v("AUTO_QUALITE=0" in reg and "ROBOTS_PLAFOND_USD=0" in env_ and "sans robots" in lire(M, "e.log"),
  "location sans robots : ROBOTS_PLAFOND_USD=0 et AUTO_QUALITE=0 imposés APRÈS VARS_EN_PLUS (qui disait 1,5 et 1)")
v("PILOTE AUTOMATIQUE" in sl and "pod/atelier/plafond-epinglage.sh" in sl, "pilote automatique : le script du plafond épinglé lancé sans commande du Mac")
res = jl(AT, "resultats.jsonl")
ps = [l for l in res if l.get("type") == "plafond_epingle_passage"]
fin = [l for l in res if l.get("type") == "plafond_epingle"]
fin = fin[-1] if fin else {}
seq = [(p.get("phase"), p.get("lettre"), p.get("debit"), p.get("graine")) for p in ps]
# chaque passage est celui que les règles écrites avant donnent après les précédents (les classes du faux vLLM décident du
# chemin ; le témoin, sur carte lente, sature toujours)
sys.path.insert(0, os.environ.get("DEPOT_A_SEC", "."))
os.environ.update(A_SEC="1", X30_PLAFOND_ECHELLE="0.1")
import yaml
from charge import plafond_epinglage as pe
a = pe.valider(yaml.safe_load(open(os.path.join(os.environ.get("DEPOT_A_SEC", "."), "pod", "atelier", "grilles", "plafond-epinglage.yaml"))))
attendu = []
for i in range(len(ps)):
    e = pe.etat(ps[:i], a)
    attendu.append(None if e["fini"] else (e["phase"], e["lettre"], e["debit"], e["graine"]))
fin_regles = pe.etat(ps, a)
v(seq and seq == attendu and seq[0] == ("recherche", "E", 71, 7310311) and any(x[0] == "abab" for x in seq) and len(seq) >= 4
  and (fin_regles["fini"] or len(seq) == 6 or (fin.get("arret") or "").startswith("temps")),
  f"la vraie grille parcourue (débits × 0,1), chaque passage conforme aux règles : {seq}")
v(ps and all((p.get("controle_avant") or {}).get("ok") and (p.get("controle_apres") or {}).get("ok") for p in ps)
  and all(((p.get("controle_avant") or {}).get("blocs") == ([511, 511] if p.get("lettre") != "A" else [0, 0])) for p in ps),
  f"contrôles stricts de la jonction avant ET après CHAQUE passage (E : 511 blocs par moteur ; T : aucun) : "
  f"{[((p.get('controle_avant') or {}).get('ok'), (p.get('controle_apres') or {}).get('ok'), (p.get('controle_avant') or {}).get('blocs')) for p in ps]}")
cls = [(p.get("mesures") or {}).get("etat") for p in ps]
vf = pe.verdict_final(ps, a, fin.get("arret"))
v((fin.get("abab") or {}).get("verdict") == vf["verdict"] and all(c == "sature" for c, p in zip(cls, ps) if p.get("lettre") == "A")
  and not (fin.get("arret") or "").startswith("contrôle"),
  f"classes {cls} ; verdict écrit {(fin.get('abab') or {}).get('verdict')} = celui des règles ({(fin.get('abab') or {}).get('raison')}) ; arrêt {fin.get('arret')}")
v(all((p.get("mesures") or {}).get("fenetre_mur") for p in ps) and "durées des passages : chauffe 60 s, fenêtre 90 s" in sl,
  "durées posées par le code (réduites ici par X30_ALTERNE_*), fenêtre de chaque passage lue")
svcs = {os.path.dirname(os.path.dirname(f)) for f in glob.glob(os.path.join(AT, "services", "pe-*", "service-*", "jonction-*.json"))}
v(len(svcs) == len(ps), f"un service neuf par passage, chacun avec les compteurs de ses deux moteurs ({len(svcs)} services)")
rt = lire(F, "resume.txt")
v("PLAFOND ÉPINGLÉ" in rt and str(vf["verdict"]).upper() in rt, "sortie : resume.txt porte le plafond épinglé et le verdict de l'A/B/B/A")
v("FERMETURE DE L'ATELIER : fermeture demandée (plafond épinglé fini" in sl, "le script ferme l'atelier dès le verdict écrit (pas 30 min d'attente)")
fl = lire(WE, "fin", "fin.log")
v(code_e == 0 and lire(WE, "fin", "action").strip() == "destruction" and "preuve reconnue" in fl,
  f"fin (code {code_e}) : archive copiée et vérifiée, preuve liée, destruction par la machine")
def vivant(p):
    try:
        os.kill(int(p), 0); return True
    except (OSError, ValueError, TypeError):
        return False
sj = json.load(open(os.path.join(AT, "service.json"))) if existe(AT, "service.json") else {}
v(not existe(AT, "balayer.pid") and not any(vivant(p) for p in (sj.get("pids") or {}).values()) and not vivant(lire(WE, "vllm.pid").strip()),
  "aucun processus de la machine simulée ne survit (balayeur, instances)")
print("RÉSULTAT :", "réussi" if all(ok) else "ÉCHEC", f"({sum(ok)}/{len(ok)})", "·", base)
sys.exit(0 if all(ok) else 1)
CONTROLE_E
