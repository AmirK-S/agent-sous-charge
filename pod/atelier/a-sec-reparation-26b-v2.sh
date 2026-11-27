# La répétition à sec de la séance de réparation v2 du 26B distillé (recette : banc/reparation-26b-v2-23-11.md ; page :
# pod/page-depense-reparation-26b-v2.md), lue par pod/x30-26b-a-sec.sh quand X30_A_SEC_REPARATION_V2=1 (après les refus
# du Mac et les tests de l'atelier ; mêmes faux outils). Calquée sur celle de la v1 (pod/atelier/a-sec-reparation-26b.sh,
# inchangée), avec ce qui change en v2 : le lanceur pod/reparation-26b-v2-mac.sh (REPARATION_RECETTE=v2), le jeu v2 et sa
# porte v2, pas de bras consigne, une époque à 5e-5 (chauffe 0,15), la mesure de dérive de chaque bras, le verdict C1 à C6.
#   /bin/bash pod/reparation-26b-v2-a-sec.sh       # code 0 = tout passe
# Le chemin RÉEL du lancement : pod/reparation-26b-v2-mac.sh → pod/reparation-26b-mac.sh (jeu vérifié contre sa porte, compressé par lzma, envoyé ;
# VARS_EN_PLUS de la page) → pod/x30-26b-mac.sh → pod/x30-26b.sh (installation : fusion du témoin, poids d'origine
# GARDÉS), puis le PILOTE AUTOMATIQUE qui lance pod/atelier/reparation-26b.sh. Le vrai jeu (14 Mo) voyage et son sha256
# est revérifié sur la « machine ». Ce qui est simulé, et seulement cela : les poids (un faux instantané d'origine, la
# fusion --simuler), l'entraînement (outils/reparation_26b_lora.py → pod/distiller_26b.py --simuler : le vrai jeu lu, le
# vrai adaptateur de départ vérifié), le modèle servi (faux vLLM : il ne fait pas la faute, donc le verdict à sec est « non
# concluant », jamais « réparé ») ; la qualité au calme sur 6 passages (le vrai calendrier de la graine 2026), les 40
# passages ciblés réels ; robots scriptés (0 $).
echo "== séance de réparation v2 du 26B : les tests, les binaires de l'image, puis la séance (reparation-26b-v2-mac.sh), pilote automatique"
( cd "$DEPOT" && PYTHONPATH="$DEPOT" "$PY" -W ignore -m unittest charge.tests.test_reparation_26b charge.tests.test_reparation_26b_v2 charge.tests.test_variante ) > "$BASE/tests-reparation.log" 2>&1
echo "code $?" >> "$BASE/tests-reparation.log"
JEU="${JEU_REPARATION:-$HOME/.cache/agent-sous-charge/reparation-26b/23-11-v2}"
JEU1="$HOME/.cache/agent-sous-charge/reparation-26b/22-11"
[ -f "$JEU/donnees.jsonl" ] && [ -f "$JEU/porte.json" ] || { echo "ÉCHEC : jeu v2 absent ($JEU) : python -m outils.reparation_26b_v2 construire puis controler"; exit 1; }
# les binaires appelés par le script de la machine : tous dans l'image (docker/Dockerfile) ; le contrôle voit un zstd
( cd "$DEPOT" && PYTHONPATH="$DEPOT" "$PY" -m outils.reparation_26b binaires pod/atelier/reparation-26b.sh ) > "$BASE/binaires.log" 2>&1; echo "code $?" >> "$BASE/binaires.log"
printf '#!/usr/bin/env bash\nif [ -s x.zst ]; then zstd -d -q -f x.zst -o x || exit 1; fi\n' > "$BASE/faux-zstd.sh"
( cd "$DEPOT" && PYTHONPATH="$DEPOT" "$PY" -m outils.reparation_26b binaires "$BASE/faux-zstd.sh" ) > "$BASE/binaires-zstd.log" 2>&1; echo "code $?" >> "$BASE/binaires-zstd.log"
# le lanceur refuse un jeu dont la porte n'est pas celle de ce fichier (avant toute location)
mkdir -p "$BASE/faux-jeu"; cp "$JEU/donnees.jsonl" "$JEU/manifeste.json" "$BASE/faux-jeu/"
python3 -c "import json, sys; p = json.load(open(sys.argv[1])); p['donnees_sha256'] = '0' * 64; json.dump(p, open(sys.argv[2], 'w'))" "$JEU/porte.json" "$BASE/faux-jeu/porte.json"
JEU_REPARATION="$BASE/faux-jeu" bash "$DEPOT/pod/reparation-26b-v2-mac.sh" --adaptateur "$AD" --a-sec "$BASE/jamais-r" --nom refus-rep --enregistrement "$BASE/enreg" > "$BASE/refus-rep.log" 2>&1; echo "code $?" >> "$BASE/refus-rep.log"
# le lanceur v2 refuse le jeu de la v1 (porte v1, sans les contrôles du masque), et une recette inconnue
JEU_REPARATION="$JEU1" bash "$DEPOT/pod/reparation-26b-v2-mac.sh" --verifier > "$BASE/refus-jeu-v1.log" 2>&1; echo "code $?" >> "$BASE/refus-jeu-v1.log"
REPARATION_RECETTE=v3 bash "$DEPOT/pod/reparation-26b-mac.sh" --verifier > "$BASE/refus-recette.log" 2>&1; echo "code $?" >> "$BASE/refus-recette.log"
# le lanceur de la v1 garde sa recette (jeu 22-11), même après l'ajout de la v2 : son --verifier passe toujours
bash "$DEPOT/pod/reparation-26b-mac.sh" --verifier > "$BASE/verifier-v1.log" 2>&1; echo "code $?" >> "$BASE/verifier-v1.log"
# --verifier (avant toute location) : refuse un dépôt où ce que la machine exécute n'est pas commis, sinon « VÉRIFIÉ »
bash "$DEPOT/pod/reparation-26b-v2-mac.sh" --verifier > "$BASE/verifier.log" 2>&1; echo "code $?" >> "$BASE/verifier.log"
git -C "$DEPOT" status --porcelain -- pod charge outils mcp_banque banc/passages-reparation-26b-22-11.json banc/passages-reparation-26b-v2-derive-23-11.json > "$BASE/git-sale.txt" 2>&1
# (relecture du 22/11) un VARS_EN_PLUS resté posé n'est jamais joué en vrai (hors de l'à sec) : refus avant location
VARS_EN_PLUS="ROBOTS_PLAFOND_USD=99" bash "$DEPOT/pod/reparation-26b-v2-mac.sh" --verifier > "$BASE/vars-en-plus.log" 2>&1; echo "code $?" >> "$BASE/vars-en-plus.log"
WS="$BASE/machine-r"; machine "$WS"
# le faux instantané d'origine du 26B (l'installation le GARDE : GARDER_ORIGINE=1 ; la continuation part de lui)
mkdir -p "$WS/hf/hub/models--google--gemma-4-26B-A4B-it/snapshots/4d7ae4984b7db7de8f8457170b3f1a419ee76d52"
echo '{"architectures": ["Gemma4ForConditionalGeneration"], "simule": true}' > "$WS/hf/hub/models--google--gemma-4-26B-A4B-it/snapshots/4d7ae4984b7db7de8f8457170b3f1a419ee76d52/config.json"
: > "$FAUX_ARGS"
python3 -c "import json, time; json.dump({'id': 12, 'fin_absolue': int(time.time()) + 60000, 'debut_facturation': int(time.time()), 'prix_h': 1.75, 'reserve_trafic_usd': 3.15, 'plafond_usd': 9, 'hote': 'root@192.0.2.1', 'port_ssh': 22}, open('$BASE/loc-9.json', 'w'))"
# REPARATION_LIBRE_A_SEC : 50 Gio libres avant la fusion du réparé (le témoin mesuré est effacé), puis 200 (la fusion passe)
VARS_EN_PLUS="REPARATION_PERIODE_S=2 X30_LIBRE_GO_FORCE=200 REPARATION_LIBRE_A_SEC=50_200" \
  bash "$DEPOT/pod/reparation-26b-v2-mac.sh" --adaptateur "$AD" --a-sec "$WS" --nom r --periode 20 --enregistrement "$BASE/enreg" --location "$BASE/loc-9.json" > "$BASE/r.log" 2>&1
code_r=$?
tuer() { local p; for p in $(pgrep -P "$1" 2>/dev/null); do tuer "$p"; done; kill "$1" 2>/dev/null; }
for f in mcp.pid routeur.pid collecte.pid vllm.pid; do [ -f "$WS/$f" ] && tuer "$(cat "$WS/$f")"; done

"$PY" - "$BASE" "$code_r" "$AD" "$JEU" "$DEPOT" <<'CONTROLE_R'
import glob, hashlib, json, math, os, sys
base, code_r, ad, jeu, depot = sys.argv[1], int(sys.argv[2]), sys.argv[3], sys.argv[4], sys.argv[5]
M = os.path.join(base, "mac"); WS = os.path.join(base, "machine-r"); F = os.path.join(M, "r.finale", "seance")
AT = os.path.join(WS, "seance", "atelier"); R = os.path.join(AT, "reparation"); ET = os.path.join(WS, "seance", "etapes")
lire = lambda *p: open(os.path.join(*p), errors="replace").read() if os.path.exists(os.path.join(*p)) else ""
existe = lambda *p: os.path.exists(os.path.join(*p))
jl = lambda *p: [json.loads(l) for l in open(os.path.join(*p)) if l.strip()] if existe(*p) else []
sha = lambda p: hashlib.sha256(open(p, "rb").read()).hexdigest()
args = lire(base, "faux-args.log").splitlines()
ok = []
def v(x, t): ok.append(bool(x)); print(("  OK    " if x else "  ÉCHEC ") + t)
print("\nCONTRÔLE DE LA RÉPÉTITION À SEC DE LA SÉANCE DE RÉPARATION V2 DU 26B")
v("code 0" in lire(base, "tests.log") and "code 0" in lire(base, "tests-reparation.log") and "OK" in lire(base, "tests-reparation.log"),
  "tests : charge.tests.test_x30, test_fin_machine, test_reparation_26b, test_reparation_26b_v2, test_variante")
v("code 0" in lire(base, "binaires.log") and '"pod/atelier/reparation-26b.sh": []' in lire(base, "binaires.log")
  and "code 1" in lire(base, "binaires-zstd.log") and "zstd" in lire(base, "binaires-zstd.log"),
  "binaires : le script de la machine n'appelle que des commandes de l'image ; un zstd est vu et refusé")
v("code 3" in lire(base, "refus-rep.log") and "porte du jeu" in lire(base, "refus-rep.log"),
  "refus côté Mac : un jeu dont la porte n'est pas celle de ce fichier n'est jamais envoyé (code 3)")
v("code 3" in lire(base, "refus-jeu-v1.log") and "porte du jeu" in lire(base, "refus-jeu-v1.log"),
  "refus côté Mac : le lanceur v2 refuse le jeu de la v1 (porte sans les contrôles du masque) (code 3)")
v("code 3" in lire(base, "refus-recette.log") and "inconnue" in lire(base, "refus-recette.log"),
  "refus côté Mac : une recette inconnue (REPARATION_RECETTE=v3) (code 3)")
vl, sale = lire(base, "verifier.log"), lire(base, "git-sale.txt").strip()
v1l = lire(base, "verifier-v1.log")
v(("code 3" in vl and "non commis" in vl) if sale else ("code 0" in vl and "VÉRIFIÉ" in vl and "recette v2" in vl),
  f"--verifier v2 avant location : {'refuse un dépôt non commis' if sale else 'dépôt commis, VÉRIFIÉ, recette v2'} (rien loué ni lancé)")
v(("code 3" in v1l and "non commis" in v1l) if sale else ("code 0" in v1l and "recette v1" in v1l),
  f"--verifier de la v1 toujours valable après l'ajout de la v2 ({'dépôt non commis : refus' if sale else 'recette v1, VÉRIFIÉ'})")
v("code 3" in lire(base, "vars-en-plus.log") and "VARS_EN_PLUS" in lire(base, "vars-en-plus.log"),
  "refus côté Mac : VARS_EN_PLUS posé hors de l'à sec (plafond des robots levé) ne part jamais (code 3)")
sl = lire(F, "seance.log") or lire(WS, "seance", "seance.log")
ech = json.load(open(os.path.join(WS, "seance", "echeance.json"))) if existe(WS, "seance", "echeance.json") else {}
v(ech.get("plafond_usd") == 9 and ech.get("arret_dur_usd") == 8, f"budget : plafond du fichier de la location 9 $, arrêt dur 8 $ ({ech.get('plafond_usd')}, {ech.get('arret_dur_usd')})")
v("PILOTE AUTOMATIQUE" in sl and "pod/atelier/reparation-26b.sh" in sl and "réparation : début" in sl and "consigne seule : 0" in sl,
  "le pilote automatique lance pod/atelier/reparation-26b.sh, sans commande du Mac, sans bras consigne")
hj = sha(os.path.join(jeu, "donnees.jsonl"))
v(existe(WS, "reparation", "donnees.jsonl.xz") and f"jeu vérifié (sha256 {hj}" in sl and not existe(ET, "origine-supprimee.fait"),
  "jeu v2 envoyé compressé (lzma), décompressé et revérifié sur la machine ; poids d'origine gardés par l'installation")
v("recette v2 : passages de dérive vérifiés" in sl and "continuation 1 époque(s), taux 5e-5, chauffe 0.15" in sl,
  "recette v2 sur la machine : passages de dérive revérifiés ; 1 époque, taux 5e-5, chauffe 0,15 (réglages du lanceur)")
def entete(d):
    return next((l for l in jl(R, d, "journal.jsonl") if l.get("type") == "seance"), {})
def variante(d):
    return (entete(d).get("banc") or {}).get("variante")
def passages(d):
    return sorted(l["conv"] for l in jl(R, d, "textes.jsonl"))
attendus = sorted(f"{t}#{g}" for _, t, g in json.load(open(os.path.join(depot, "banc", "passages-reparation-26b-22-11.json"))))
derive = sorted(f"{t}#{g}" for _, t, g in json.load(open(os.path.join(depot, "banc", "passages-reparation-26b-v2-derive-23-11.json"))))
for b in ("temoin", "repare"):
    v(existe(R, b, "calme", "rapport-calme.json") and existe(R, b, "cible", "rapport-calme.json") and existe(R, b, "derive", "rapport-calme.json")
      and len(passages(f"{b}/calme")) == 6 and passages(f"{b}/cible") == attendus and passages(f"{b}/derive") == derive and len(derive) == 40,
      f"{b} : calme (6 passages, graine 2026), ciblée (les 40 du fichier v1) et dérive (les 40 du fichier v2) mesurées")
v(not existe(R, "consigne"), "aucun bras consigne joué (REPARATION_CONSIGNE=0)")
v(all(variante(f"{b}/{m}") == ["calcule", "court", "parallele", "rigueur"] for b in ("temoin", "repare") for m in ("calme", "cible", "derive")),
  "variante maxi pour les six mesures")
v(passages("temoin/calme") == passages("repare/calme"), "les deux bras jouent les mêmes passages")
meta = json.load(open(os.path.join(R, "entrainement", "adaptateur.json"))) if existe(R, "entrainement", "adaptateur.json") else {}
ej = jl(R, "entrainement", "entrainement.jsonl")
don = next((e for e in ej if e.get("evenement") == "donnees"), {})
pas = [e for e in ej if e.get("evenement") == "pas"]
v((meta.get("adaptateur_initial") or {}).get("sha256") == sha(os.path.join(ad, "adaptateur.safetensors")) and meta.get("epoques_faites") == 1
  and not meta.get("arret") and don.get("apprentissage") and len(pas) == math.ceil(don["apprentissage"] / 16),
  f"continuation : adaptateur de départ vérifié, 1 époque, {len(pas)} pas = ⌈{don.get('apprentissage')}/16⌉ (le vrai jeu v2 lu, --simuler)")
v("le témoin fusionné (mesuré) est effacé" in sl and not existe(WS, "gemma-4-26B-A4B-distille", "fusion.json") and existe(R, "repare", "derive", "rapport-calme.json"),
  "disque : 50 Gio libres avant la fusion du réparé, le témoin mesuré effacé, la fusion et le réparé passent quand même")
v(all(existe(R, b, m, "spec.json") and existe(R, b, m, "metrics-avant.prom") and existe(R, b, m, "metrics-apres.prom")
      for b in ("temoin", "repare") for m in ("calme", "cible", "derive")),
  "MTP : /metrics du routeur relevé avant et après chacune des six mesures, spec.json écrit")
pos = lambda s: sl.find(s)
v(all(0 <= pos(f"{b}/cible :") < pos(f"{b}/derive :") < pos(f"{b}/calme :") for b in ("temoin", "repare")),
  "ordre : la ciblée, puis la dérive, puis le calme, dans chaque bras")
srv = [l for l in args if l.startswith("vllm serve ")]
v(any("gemma-4-26B-A4B-repare" in l for l in srv) and any("gemma-4-26B-A4B-distille" in l for l in srv) and existe(ET, "reparation-fusion.fait")
  and existe(R, "fusion.json"), "fusion du réparé dans les poids d'origine, puis le réparé servi (le témoin servi avant)")
vp = json.loads(lire(R, "verdict-provisoire.json") or "{}")
c6 = vp.get("C6_derive") or {}
v(vp.get("a_sec") is True and vp.get("recette") == "v2" and vp.get("verdict") in ("non concluant", "provisoire", "échec") and vp.get("verdict") != "réparé"
  and set(c6.get("regles", {})) == {"motif_invalide", "ecriture_sans_identite", "doublon_faux"}
  and {"temoin", "repare", "cible_temoin", "cible_repare", "derive_temoin", "derive_repare"} <= set(vp.get("mesures", {}))
  and "bras_consigne" not in vp,
  f"verdict provisoire v2 (C1 à C5 de la v1, puis C6) sur les six mesures, jamais « réparé » ici ({vp.get('verdict')}, {vp.get('raison', '')})")
v(existe(R, "relecture-blocages-repare.txt") and "BILAN" in sl and "C6 dérive" in sl
  and existe(F, "atelier", "reparation", "bilan.txt") and existe(F, "atelier", "reparation", "verdict-provisoire.json"),
  "fichier à relire écrit, bilan au journal (C6 compris), bilan et verdict archivés")
v(existe(F, "atelier", "reparation", "entrainement", "adaptateur.safetensors") and existe(F, "atelier", "reparation", "repare", "calme", "textes.jsonl")
  and existe(F, "atelier", "reparation", "repare", "derive", "textes.jsonl") and existe(F, "atelier", "reparation", "temoin", "derive", "textes.jsonl"),
  "l'adaptateur réparé et les textes des mesures (dérive comprise) rapatriés sur le Mac")
b = json.loads(lire(R, "budget-robots.json") or "{}")
v("depense_usd" in b and "plafond 0.80" in sl, "robots : registre de la séance tenu, plafond 0,80 $ (VARS_EN_PLUS du lanceur)")
fl = lire(WS, "fin", "fin.log")
v(code_r == 0 and lire(WS, "fin", "action").strip() == "destruction" and "preuve reconnue" in fl and existe(AT, "FERMER"),
  f"fin (code {code_r}) : atelier fermé par le script, archive copiée et vérifiée, preuve liée, destruction par la machine")
def vivant(p):
    try:
        os.kill(int(p), 0); return True
    except (OSError, ValueError, TypeError):
        return False
sj = json.load(open(os.path.join(AT, "service.json"))) if existe(AT, "service.json") else {}
v(not any(vivant(p) for p in (sj.get("pids") or {}).values()) and not vivant(lire(WS, "vllm.pid").strip()), "aucun processus de la machine simulée ne survit")
print("RÉSULTAT :", "réussi" if all(ok) else "ÉCHEC", f"({sum(ok)}/{len(ok)})", "·", base)
sys.exit(0 if all(ok) else 1)
CONTROLE_R
