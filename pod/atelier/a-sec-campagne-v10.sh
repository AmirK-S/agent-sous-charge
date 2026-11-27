# La répétition à sec de la campagne officielle v10 GELÉE (le 26B réparé v2, forme 3), lue par pod/x30-26b-a-sec.sh quand
# X30_A_SEC_V10=1 (après les refus du Mac et les tests de l'atelier ; mêmes faux outils : faux vLLM, faux MPS, vrai routeur
# à 6 processus, vrai générateur à plusieurs processus, vraie fin de la machine) :
#   /bin/bash pod/campagne-v10-a-sec.sh
# Le chemin RÉEL : pod/campagne-v10-mac.sh → pod/x30-26b-mac.sh → pod/x30-26b.sh, puis le PILOTE AUTOMATIQUE qui lance
# pod/atelier/campagne-v10.sh sur la machine. Deux passages, tous deux le 26B en forme 3 (une machine), P = 60/min (paliers
# 51 et 60), le contrôle avant envoi actif (AGENT_CONTROLE_ENVOI=1, prouvé par l'en-tête de chaque journal) :
#   1. la campagne entière : porte avant les paliers calculée (non bloquante à sec : les textes du faux vLLM ne valent rien),
#      rampe des robots, paliers dans l'ordre DESCENDANT (60 d'abord ; validé, 51 n'est pas joué), puis sur le Mac la qualité,
#      le contrôle sémantique, le plan de la relecture indépendante et le résultat (« en attente » de la relecture) ;
#   2. la porte FERMÉE (PORTE_FERMER_A_SEC=1, refusé hors de l'à sec) : arrêt propre avant la rampe, aucun palier, copie
#      vérifiée et destruction par la machine.
# (relance v10, mesures/v10-23-11.md) dans le passage 1, les robots sont REFUSÉS en continu au premier palier joué (HTTP 403
# simulé 20 s après son départ, REFUS_A_SEC=1) : la garde (15 s à sec, 60 s en vrai) doit l'arrêter tout de suite, le
# classer instrument, relire la marge de la clé, puis le rejouer ; la marge de la clé est lue sur une fausse réponse
# (ROBOTS_CLE_URL_A_SEC=file://…) par le Mac et par la machine (avant le calme, la rampe, chaque palier) ; un refus côté Mac
# de plus : une clé dont la marge ne paie pas le plafond des robots.
# (Les passages LFM2 et forme 2 de la répétition du 22/11, hors de la v10 gelée, sont dans l'historique : commit 7f62977.)
# Ce qui est simulé, et seulement cela : la carte, vLLM, MPS, les robots (scriptés : aucune API payante), la capacité des
# robots (un faux point d'API), les durées (chauffe 30 s, fenêtre 60 s, vidage 90 s ; calme 6 passages, calme ciblé 3).
# La référence v8 n'est pas recontrôlée (SAUTER_IDENTITE_A_SEC) mais ses calmes sont envoyés et lus par la porte.
echo "== campagne v10 : les tests"
( cd "$DEPOT" && PYTHONPATH="$DEPOT" "$PY" -W ignore -m unittest charge.tests.test_campagne_v10 charge.tests.test_gel_v10 charge.tests.test_relance_v10 ) > "$BASE/tests-v10.log" 2>&1
echo "code $?" >> "$BASE/tests-v10.log"
GR="$BASE/graines"; mkdir -p "$GR"
( cd "$DEPOT" && GRAINES_DIR="$GR" PYTHONPATH="$DEPOT" "$PY" -m charge.calendrier tirer --nom officielle-v10 ) > "$BASE/tirage.log" 2>&1
EMP=$(cd "$DEPOT" && GRAINES_DIR="$GR" "$PY" -c "from charge import calendrier as c; print(c.empreinte(c.lire_graine('officielle-v10')))")
SHA26=$(shasum -a 256 "$AD/adaptateur.safetensors" | cut -c1-64)
remplir() {   # remplir <sortie> <clé=valeur …> : le protocole gelé, ses valeurs remplacées
  local s="$1"; shift; cp "$DEPOT/banc/protocole-v10-brouillon.md" "$s"
  local kv; for kv in "$@"; do sed -i '' -e "s/\`${kv%%=*} = [^\`]*\`/\`${kv%%=*} = ${kv#*=}\`/" "$s"; done
}
P0="$BASE/protocole-non-rempli.md"
remplir "$P0" V10_GAGNANT=A_REMPLIR P_V10=A_REMPLIR FORME_V10=A_REMPLIR
P26="$BASE/protocole-26b.md"
remplir "$P26" V10_GAGNANT=26b P_V10=60 FORME_V10=3 ECART_BAS_V10=0.15 ECART_HAUT_V10=sans JEU_FINAL_V10=test \
  ADAPTATEUR_V10_SHA256="$SHA26" SUFFIX_K_V10=0 PREFIXE_V10=5568 OCCASIONS_V10=30
loc() { python3 -c "import json, sys, time; json.dump({'id': int(sys.argv[2]), 'fin_absolue': int(time.time()) + 60000, 'debut_facturation': int(time.time()), 'prix_h': 1.75, 'reserve_trafic_usd': 1.65, 'plafond_usd': 12, 'sans_robots': True, 'hote': 'root@192.0.2.' + sys.argv[2], 'port_ssh': 22}, open(sys.argv[1], 'w'))" "$1" "$2"; }
loc "$BASE/loc-a.json" 21; loc "$BASE/loc-p.json" 24
# (relance v10) les fausses réponses de GET /api/v1/key : une clé ample, une clé à 2 $ de sa limite
echo '{"data": {"label": "sk-or-v1-faux...faux", "limit": 1000, "usage": 10, "limit_remaining": 990}}' > "$BASE/cle-ample.json"
echo '{"data": {"label": "sk-or-v1-faux...faux", "limit": 200, "usage": 198, "limit_remaining": 2}}' > "$BASE/cle-courte.json"
( cd "$DEPOT" && PYTHONPATH="$DEPOT" exec "$PY" -m charge.faux_agent --port 8499 --vitesse 20 --max-seqs 512 --nom faux-robot ) > "$BASE.faux-robot.log" 2>&1 &
FAUX_ROBOT=$!
export GRAINES_DIR="$GR" EMPREINTE_ATTENDUE="$EMP" SAUTER_IDENTITE_A_SEC=1 ROBOTS_PLAFOND_V10_USD=5 ATTENTE_PAS_S=5 PAUSE_FEU_S=5
export CALME_ATTENDU_A_SEC=6 CIBLE_ATTENDU_A_SEC=3
V10_COURT="ROBOTS_CLE_URL_A_SEC=file://$BASE/cle-ample.json GARDE_REFUS_V10_S=15 ROBOT_V10=scripte CHAUFFE_V10_S=30 FENETRE_V10_S=60 VIDAGE_V10_S=90 STABILITE_V10_S=20 FACTEUR_REFLEXION_V10=0.12 N_CALME_V10=6 CONCURRENCE_V10=3 N_CIBLE_V10=3 MARGE_MOTEUR_V10_S=60 ANALYSE_MAX_V10_S=60 CAPACITE_DUREE_S=5 CAPACITE_URL=http://127.0.0.1:8499/v1/chat/completions AUTO_APRES_MIN=1"
tuer() { local p; for p in $(pgrep -P "$1" 2>/dev/null); do tuer "$p"; done; kill "$1" 2>/dev/null; }

mkdir -p "$BASE/autre-adaptateur"; head -c 4096 /dev/urandom > "$BASE/autre-adaptateur/adaptateur.safetensors"; cp "$AD/adaptateur.json" "$BASE/autre-adaptateur/"
echo "== campagne v10 : refus côté Mac (protocole non rempli, adaptateur d'une autre empreinte)"
PROTOCOLE_V10="$P0" bash "$DEPOT/pod/campagne-v10-mac.sh" --a-sec "$BASE/jamais-a" "$BASE/jamais-b" --nom refus-v10-1 \
  --loc-a "$BASE/loc-a.json" --adaptateur "$AD" > "$BASE/refus-v10-1.log" 2>&1; echo "code $?" >> "$BASE/refus-v10-1.log"
PROTOCOLE_V10="$P26" bash "$DEPOT/pod/campagne-v10-mac.sh" --a-sec "$BASE/jamais-a" "$BASE/jamais-b" --nom refus-v10-2 \
  --loc-a "$BASE/loc-a.json" --adaptateur "$BASE/autre-adaptateur" > "$BASE/refus-v10-2.log" 2>&1; echo "code $?" >> "$BASE/refus-v10-2.log"
echo "== campagne v10 : refus côté Mac (la marge de la clé des robots ne paie pas le plafond)"
ROBOTS_CLE_URL_A_SEC="file://$BASE/cle-courte.json" PROTOCOLE_V10="$P26" bash "$DEPOT/pod/campagne-v10-mac.sh" --a-sec "$BASE/jamais-a" "$BASE/jamais-b" \
  --nom refus-v10-3 --verifier --adaptateur "$AD" > "$BASE/refus-v10-3.log" 2>&1; echo "code $?" >> "$BASE/refus-v10-3.log"

echo "== campagne v10 : 1. le 26B réparé, forme 3, contrôle avant envoi, ordre descendant"
WA="$BASE/machine-a"; machine "$WA"
: > "$FAUX_ARGS"
ROBOTS_CLE_URL_A_SEC="file://$BASE/cle-ample.json" ENREGISTREMENT="$BASE/enreg" PROTOCOLE_V10="$P26" \
  VARS_EN_PLUS="$V10_COURT X30_LIBRE_GO_FORCE=200 PORTE_BLOQUANTE=0 REFUS_A_SEC=1 REFUS_A_SEC_APRES_S=20" \
  bash "$DEPOT/pod/campagne-v10-mac.sh" --a-sec "$WA" "$BASE/jamais-b" --nom v10-26b --periode 20 --loc-a "$BASE/loc-a.json" \
  --adaptateur "$AD" > "$BASE/v10-26b.log" 2>&1
code_26=$?
cp "$FAUX_ARGS" "$BASE/faux-args-26b.log"
for f in mcp.pid routeur.pid collecte.pid vllm.pid; do [ -f "$WA/$f" ] && tuer "$(cat "$WA/$f")"; done

echo "== campagne v10 : 2. la porte fermée : arrêt propre avant la rampe, destruction"
WP="$BASE/machine-p"; machine "$WP"
: > "$FAUX_ARGS"
ENREGISTREMENT="$BASE/enreg" PROTOCOLE_V10="$P26" VARS_EN_PLUS="$V10_COURT X30_LIBRE_GO_FORCE=200 PORTE_FERMER_A_SEC=1" \
  bash "$DEPOT/pod/campagne-v10-mac.sh" --a-sec "$WP" "$BASE/jamais-b" --nom v10-porte --periode 20 --loc-a "$BASE/loc-p.json" \
  --adaptateur "$AD" > "$BASE/v10-porte.log" 2>&1
code_p=$?
for f in mcp.pid routeur.pid collecte.pid vllm.pid; do [ -f "$WP/$f" ] && tuer "$(cat "$WP/$f")"; done
kill "$FAUX_ROBOT" 2>/dev/null

PYTHONPATH="$DEPOT" "$PY" - "$BASE" "$code_26" "$code_p" <<'CONTROLE_V10'
import json, os, sys
from charge import campagne_v10 as v10
base, c26, cp = sys.argv[1], int(sys.argv[2]), int(sys.argv[3])
M = os.path.join(base, "mac")
lire = lambda *p: open(os.path.join(*p), errors="replace").read() if os.path.exists(os.path.join(*p)) else ""
existe = lambda *p: os.path.exists(os.path.join(*p))
ok = []
def v(x, t): ok.append(bool(x)); print(("  OK    " if x else "  ÉCHEC ") + t)
def camp(nom, x):
    for d in (os.path.join(M, f"{nom}-a.finale", "seance", "atelier", "campagne-v10"), os.path.join(base, f"machine-{x}", "seance", "atelier", "campagne-v10")):
        if os.path.isdir(d):
            return d
    return ""
print("\nCONTRÔLE DE LA RÉPÉTITION À SEC DE LA CAMPAGNE V10 (gelée : 26B réparé, forme 3)")
v("code 0" in lire(base, "tests-v10.log") and "OK" in lire(base, "tests-v10.log"), "tests : charge.tests.test_campagne_v10 et test_gel_v10")
v("code 3" in lire(base, "refus-v10-1.log") and "A_REMPLIR" in lire(base, "refus-v10-1.log"), "refus : un protocole non rempli ne part pas (code 3)")
v("code 3" in lire(base, "refus-v10-2.log") and "empreinte" in lire(base, "refus-v10-2.log"), "refus : un adaptateur d'une autre empreinte ne part pas (code 3)")
v("code 3" in lire(base, "refus-v10-3.log") and "marge de la clé insuffisante" in lire(base, "refus-v10-3.log")
  and "sk-or-v1-faux" not in lire(base, "refus-v10-3.log") + lire(M, "refus-v10-3-marge-cle.json"),
  "refus : une clé des robots dont la marge ne paie pas le plafond ne part pas (code 3, limite à demander écrite, clé jamais écrite)")
# ---- 1. la campagne entière
ja = lire(base, "machine-a", "seance", "seance.log")
d = camp("v10-26b", "a")
v("GRILLE COMMENCE : paliers 51,60 (forme 3), ordre descendant" in ja and "GRILLE FINIE" in ja and "forme à une machine" in lire(M, "v10-26b.log"),
  "forme 3 : une machine, paliers 51 et 60, ordre descendant, GRILLE FINIE")
g = [l.split() for l in lire(d, "grille.txt").splitlines() if l.strip()]
v(g and g[0][:2] == ["60", "p60"], f"P (60/min) joué en premier : grille.txt {g}")
# ---- (relance v10) les robots refusés en continu au premier palier : garde, instrument, marge relue, rejeu
rr = json.loads(lire(d, "p60", "robots-refuses.json") or "{}")
v(g and g[0] == ["60", "p60", "instrument"] and rr.get("serie", {}).get("codes", {}).get("403")
  and "INTERROMPU par la garde des robots" in ja,
  f"robots refusés (403 simulé) : p60 interrompu par la garde, classé instrument ({(rr.get('raison') or '')[:90]})")
v(rr.get("t") is not None and rr["t"] < 20 + 15 + 30 and rr.get("serie", {}).get("duree_s", 0) >= 15,
  f"la garde coupe à temps : {rr.get('t')} s après le départ du palier (refus dès 20 s, garde 15 s), au lieu de chauffe + fenêtre + vidage")
v(len(g) >= 2 and g[1][:2] == ["60", "p60-2"], f"le palier coupé est rejoué tout de suite : {g[1] if len(g) >= 2 else 'pas de rejeu'}")
v(all(f"marge de la clé des robots ({x}" in ja for x in ("avant-calme", "avant-rampe", "avant-p60,", "apres-refus-", "avant-p60-2,"))
  and existe(d, "marge-cle-avant-calme.json") and "sk-or-v1-faux" not in lire(d, "marge-cle-avant-calme.json"),
  "marge de la clé relue par la machine avant le calme, la rampe, chaque palier et après les refus (fausse réponse, clé jamais écrite)")
v("clé des robots : marge de la clé suffisante" in lire(M, "v10-26b.log"), "Mac : marge de la clé lue avant le lancement")
e60 = [x[2] for x in g if x[0] == "60"]
v((e60[-1:] == ["valide"] and not any(x[0] == "51" for x in g)) or (e60[-1:] != ["valide"] and any(x[0] == "51" for x in g)),
  f"la règle descendante : 60 {e60} ; 51 {'joué' if any(x[0] == '51' for x in g) else 'non joué'} (joué seulement si 60 n'est pas validé)")
v("contrôle avant envoi actif" in ja and "contrôle avant envoi au calme" in ja, "machine : contrôle avant envoi forcé et relevé au calme")
pal = sorted({x[1] for x in g})
ctl = {s: v10.controle_envoi_actif(os.path.join(d, s))["actif"] for s in ["calme", "calme-cible"] + pal}
v(ctl and all(ctl.values()), f"contrôle avant envoi prouvé par l'en-tête des journaux (et chaque travailleur) : {ctl}")
pj = json.loads(lire(d, "porte.json") or "{}")
v(pj.get("qualite") and pj.get("semantique_calme") and pj.get("occasions") is not None and pj.get("controle_envoi"),
  f"porte avant les paliers calculée sur la machine (ouverte : {pj.get('ouverte')} ; raisons : {(pj.get('raisons') or [])[:2]})")
v("porte avant les paliers" in ja and ja.index("porte avant les paliers") < ja.index("GRILLE COMMENCE")
  and "capacité des robots (essai 1/2)" in ja and ja.index("porte avant les paliers") < ja.index("capacité des robots (essai 1/2)"),
  "la porte passe avant la rampe des robots et avant les paliers")
v(existe(base, "machine-a", "reference-v8", "b2", "calme", "journal.jsonl") and existe(base, "machine-a", "reference-v8", "reglement.txt"),
  "références v8 et règlement envoyés à la machine par le Mac")
v(existe(d, "capacite-robots.json") and existe(d, "plafond.json") and existe(d, "limite-v10.json") and existe(d, "budget-robots-fin.json"),
  "capacité des robots, plafond de l'instrument, limite, registre des robots")
r = json.loads(lire(M, "v10-26b-resultat.json") or "{}")
sel = r.get("selection") or {}
v(r.get("chiffre") is not None and (sel.get("regle") or {}).get("etat") == "en attente" and r.get("controle_envoi", {}).get("a")
  and r.get("phrase") and r.get("phrase_autorisee") is False,
  f"Mac : résultat en attente de la relecture indépendante, bilan du contrôle publié ({sel.get('etat')})")
v(existe(M, "v10-26b-relecture-v10", "plan.json") and existe(M, "v10-26b-relecture-v10", "relecture.tsv") and existe(M, "v10-26b-qualite.json")
  and existe(M, "v10-26b-semantique", "rapport.json"), "Mac : qualité appariée, contrôle sémantique, plan de la relecture indépendante")
v(c26 == 0 and lire(base, "machine-a", "fin", "action").strip() == "destruction", f"fin (code {c26}) : destruction par la machine après la preuve")
# ---- 2. la porte fermée
jp = lire(base, "machine-p", "seance", "seance.log")
dp = camp("v10-porte", "p")
v("ARRÊT PROPRE : porte fermée avant les paliers" in jp and "GRILLE COMMENCE" not in jp, "porte fermée : arrêt propre, aucune grille")
v(dp and not existe(dp, "capacite-robots.json") and not [n for n in os.listdir(dp) if n.startswith("p6") or n.startswith("p5")],
  "porte fermée : ni rampe des robots ni palier payés")
v(lire(base, "machine-p", "fin", "action").strip() == "destruction", f"porte fermée : copie vérifiée puis destruction par la machine (code {cp})")
print("RÉSULTAT :", "réussi" if all(ok) else "ÉCHEC", f"({sum(ok)}/{len(ok)})", "·", base)
sys.exit(0 if all(ok) else 1)
CONTROLE_V10
