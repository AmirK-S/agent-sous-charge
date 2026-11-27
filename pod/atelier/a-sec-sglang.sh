# La répétition à sec de l'atelier SGLang et 4 bits (19/11/2026), lue par pod/x30-26b-a-sec.sh quand X30_A_SEC_SGLANG=1
# (après les refus du Mac et les tests ; mêmes faux outils, même enregistrement) :
#   X30_A_SEC_SGLANG=1 /bin/bash pod/x30-26b-a-sec.sh       # ≈ 20 min ; code 0 = tout passe
# La séance lancée par le lanceur réel (pod/x30-26b-mac.sh), pilotée par sur-machine.sh dans l'ordre du mode d'emploi
# (pod/atelier/LISEZMOI.md § 8), sur une grille courte de même forme que pod/atelier/grilles/atelier-sglang-w4.yaml :
#   s-reference    vLLM, deux FP8 sous MPS : témoin d'ouverture et de clôture, base ;
#   s-sg-x1        SGLang (faux : pod/a-sec-h100/sglang-python, venv « installé » par installer.sh), une instance : servi par
#                  servir_sglang.sh (fraction calculée sur la mémoire libre), contrôle du texte, vidage par /flush_cache,
#                  rejeu en jetons, métriques sglang:, place réelle lue dans son journal ;
#   s-sg-x2-mps    SGLang, deux instances : refusée AVANT démarrage (FP8 en ligne : BF16 transitoires), la séance continue ;
#   s-w4x2-mps     le 4 bits : ATTEND la quantification (simulée), puis joué ;
#   s-sg-x1-plafond si_marge s-sg-x1 : joué (le faux tient avec de la marge) ; s-w4x2-plafond si_marge : ATTEND le 4 bits.
# Durées réduites comme la répétition de l'atelier ; 60/min. Contrôles assouplis : aucun en plus (CONTROLE_TEXTE_BLOQUANT=0).
echo "== atelier SGLang et 4 bits : les tests, puis la séance (x30-26b-mac.sh), pilotage par sur-machine.sh"
( cd "$DEPOT" && PYTHONPATH="$DEPOT" "$PY" -W ignore -m unittest charge.tests.test_sglang_w4 ) > "$BASE/tests-sglang.log" 2>&1
echo "code $?" >> "$BASE/tests-sglang.log"
WS="$BASE/machine-s"; machine "$WS"
GS="$BASE/sglang-court.yaml"
printf '%s\n' "nom: sglang-court" "mode: moteur" "depart: 60" "temoin: {config: s-reference, debit: 60}" \
  "aa_ouverture: {config: s-reference, debit: 69, paires: 1}" "configs:" \
  "  - {NOM: s-reference, N_INSTANCES: 2, MPS: 1, POIDS: fp8, MTP_K: 3, ENV_EN_PLUS: \"VLLM_USE_V2_MODEL_RUNNER=0\", max_essais: 1}" \
  "  - {NOM: s-sg-x1, MOTEUR: sglang, N_INSTANCES: 1, MPS: 0, POIDS: fp8, MTP_K: 3, HOTE_GIO_TOTAL: 0, max_essais: 1}" \
  "  - {NOM: s-sg-x2-mps, MOTEUR: sglang, N_INSTANCES: 2, MPS: 1, POIDS: fp8, MTP_K: 3, HOTE_GIO_TOTAL: 0, max_essais: 1}" \
  "  - {NOM: s-w4x2-mps, N_INSTANCES: 2, MPS: 1, POIDS: w4a16, MTP_K: 3, ENV_EN_PLUS: \"VLLM_USE_V2_MODEL_RUNNER=0\", max_essais: 1}" \
  "  - {NOM: s-sg-x1-plafond, MOTEUR: sglang, N_INSTANCES: 1, MPS: 0, POIDS: fp8, MTP_K: 3, HOTE_GIO_TOTAL: 0, depart: 69, max_essais: 2, si_marge: s-sg-x1}" \
  "  - {NOM: s-w4x2-plafond, N_INSTANCES: 2, MPS: 1, POIDS: w4a16, MTP_K: 3, ENV_EN_PLUS: \"VLLM_USE_V2_MODEL_RUNNER=0\", depart: 69, max_essais: 1, si_marge: s-w4x2-mps}" > "$GS"
: > "$FAUX_ARGS"
export X30_ABAB_MAX=0 X30_REPLI_MAX_ESSAIS=3
# (relecture de Sol, P0) le plafond vient du FICHIER DE LA LOCATION (louer_vast.py --seance x30 --plafond-seance 15) : le
# chemin exact, à sec ; une location hors de 2 à 20 $ refusée avant tout lancement
python3 -c "import json, time; json.dump({'id': 9, 'fin_absolue': int(time.time()) + 40000, 'debut_facturation': int(time.time()), 'prix_h': 1.75, 'reserve_trafic_usd': 3.5, 'plafond_usd': 15.0, 'hote': 'root@192.0.2.1', 'port_ssh': 22}, open('$BASE/loc-15.json', 'w'))"
python3 -c "import json, time; json.dump({'id': 9, 'fin_absolue': int(time.time()) + 40000, 'debut_facturation': int(time.time()), 'prix_h': 1.75, 'reserve_trafic_usd': 3.5, 'plafond_usd': 25.0, 'hote': 'root@192.0.2.1', 'port_ssh': 22}, open('$BASE/loc-25.json', 'w'))"
x30mac --a-sec "$BASE/jamais-25" --nom refus-25 --enregistrement "$BASE/enreg" --location "$BASE/loc-25.json" > "$BASE/refus-25.log" 2>&1; echo "code $?" >> "$BASE/refus-25.log"
x30mac --a-sec "$WS" --nom s --periode 20 --enregistrement "$BASE/enreg" --location "$BASE/loc-15.json" > "$BASE/s.log" 2>&1 &
MAC=$!
for _ in $(seq 600); do [ -f "$WS/seance/atelier/PRET" ] && break; kill -0 "$MAC" 2>/dev/null || break; sleep 1; done
SM=(bash "$DEPOT/pod/atelier/sur-machine.sh" --a-sec "$WS")
{
  "${SM[@]}" --envoyer "$GS=seance/atelier/sglang-court.yaml"
  "${SM[@]}" --attendre 120 -- '$VTAU/bin/python pod/atelier/balayer.py ajouter $SEANCE/atelier/sglang-court.yaml'; echo "ajouter : code $?"
  "${SM[@]}" --attendre 2400 -- '$VTAU/bin/python pod/atelier/balayer.py tourner'; echo "tourner (FP8, SGLang) : code $?"
  "${SM[@]}" --attendre 900 -- 'bash pod/atelier/installer.sh'; echo "quantification : code $?"
  "${SM[@]}" --attendre 2400 -- '$VTAU/bin/python pod/atelier/balayer.py tourner --cloture'; echo "tourner (4 bits, clôture) : code $?"
  "${SM[@]}" --attendre 120 -- '$VTAU/bin/python pod/atelier/balayer.py tableau'; echo "tableau : code $?"
  "${SM[@]}" --fermer "fin de la répétition SGLang et 4 bits"
} > "$BASE/pilotage-s.log" 2>&1
wait "$MAC"; code_s=$?
tuer() { local p; for p in $(pgrep -P "$1" 2>/dev/null); do tuer "$p"; done; kill "$1" 2>/dev/null; }
for f in mcp.pid routeur.pid collecte.pid vllm.pid; do [ -f "$WS/$f" ] && tuer "$(cat "$WS/$f")"; done

"$PY" - "$BASE" "$code_s" <<'CONTROLE_S'
import glob, json, os, re, sys
base, code_s = sys.argv[1], int(sys.argv[2])
M = os.path.join(base, "mac"); WS = os.path.join(base, "machine-s"); F = os.path.join(M, "s.finale", "seance")
AT = os.path.join(WS, "seance", "atelier"); ET = os.path.join(WS, "seance", "etapes")
lire = lambda *p: open(os.path.join(*p), errors="replace").read() if os.path.exists(os.path.join(*p)) else ""
existe = lambda *p: os.path.exists(os.path.join(*p))
jl = lambda *p: [json.loads(l) for l in open(os.path.join(*p)) if l.strip()] if existe(*p) else []
args = lire(base, "faux-args.log").splitlines()
ok = []
def v(x, t): ok.append(bool(x)); print(("  OK    " if x else "  ÉCHEC ") + t)
print("\nCONTRÔLE DE LA RÉPÉTITION À SEC DE L'ATELIER SGLANG ET 4 BITS")
v("code 0" in lire(base, "tests.log") and "code 0" in lire(base, "tests-sglang.log") and "OK" in lire(base, "tests-sglang.log"),
  "tests : charge.tests.test_x30, test_fin_machine et test_sglang_w4")
sl = lire(F, "seance.log") or lire(WS, "seance", "seance.log")
ech = json.load(open(os.path.join(WS, "seance", "echeance.json"))) if existe(WS, "seance", "echeance.json") else {}
v(ech.get("plafond_usd") == 15 and ech.get("arret_dur_usd") == 14 and abs(ech.get("stockage_usd", 0) - 3.5) < 1e-6
  and abs(ech["fin_absolue"] - ech["debut_facturation"] - (15 - 3.5) / 1.75 * 3600) < 2
  and "code 3" in lire(base, "refus-25.log") and "hors de 2 à 20" in lire(base, "refus-25.log") and not existe(base, "jamais-25", "seance"),
  f"budget : le plafond du FICHIER DE LA LOCATION (15 $, arrêt dur 14 $, réserve 3,5 $ : fin absolue +{(ech.get('fin_absolue', 0) - ech.get('debut_facturation', 0)) // 60} min) ; "
  "une location à 25 $ refusée avant tout lancement")
sj_ =json.load(open(os.path.join(AT, "sglang.json"))) if existe(AT, "sglang.json") else {}
v(existe(ET, "venv-sglang.fait") and not existe(ET, "sglang.incompatible") and sj_.get("sglang") == "0.5.23" and sj_.get("options_manquantes") == []
  and "SGLang : prêt" in sl and sl.find("SGLang : prêt") < sl.find("ATELIER OUVERT"),
  f"installation : le venv de SGLang installé et vérifié (version {sj_.get('sglang')}, modèles Gemma 4 et MTP, options) AVANT l'ouverture")
res = jl(AT, "resultats.jsonl")
ess = [l for l in res if l.get("type") == "essai"]
par = {}
for e in ess:
    par.setdefault(e["config"], []).append(e)
et = lambda n: lire(AT, "balayage", n, "etat").strip()
sgs = [l for l in args if l.startswith("sglang serve ") and not l.startswith("sglang serve (environnement)")]
sge = [l for l in args if l.startswith("sglang serve (environnement)")]
fr = [float(m) for l in sgs for m in re.findall(r"--mem-fraction-static ([0-9.]+)", l)]
v(sgs and all("--host 127.0.0.1" in l and "--speculative-algorithm NEXTN" in l and "--speculative-num-steps 3" in l
              and "--speculative-draft-model-revision 6e5aaaf4c42b98394530b8fda2e95cadd65c151c" in l and "--quantization fp8" in l
              and "--max-running-requests 64" in l and "--chunked-prefill-size 4096" in l and "outils_figes.jinja" in l
              and "--served-model-name gemma-4-26B-A4B-distille" in l and "gemma-4-26B-A4B-distille" in l.split("--model-path ")[1].split()[0]
              for l in sgs)
  and fr and all(0.80 <= f_ <= 0.88 for f_ in fr) and not sge,
  f"SGLang servi par servir_sglang.sh : même modèle fusionné, même gabarit, MTP 3 (NEXTN, tête épinglée), MNS 64, MBT 4096, "
  f"127.0.0.1, fraction statique calculée sur la mémoire libre ({fr}), ni PYTHONPATH ni variable de vLLM ({len(sgs)} services)")
s1 = (par.get("s-sg-x1") or [{}])[0]
e1 = json.load(open(os.path.join(s1["dossier"], "essai.json"))) if s1.get("dossier") and existe(s1["dossier"], "essai.json") else {}
vc = e1.get("vidage_cache") or {}
lg_ = e1.get("longueurs") or {}
v(lg_.get("ok") is True and lg_.get("appels", 0) > 0 and lg_.get("ecarts") == 0
  and all((json.load(open(os.path.join(x["dossier"], "essai.json"))).get("longueurs") or {}).get("ok") for x in ess if x.get("etat") == "tenu" and existe(x["dossier"], "essai.json")),
  f"rejeu : chaque appel a généré la longueur demandée (usage.completion_tokens, {lg_.get('appels')} appels sur s-sg-x1, et sur chaque essai tenu)")
ca_ = json.load(open(os.path.join(AT, "sglang.json"))) if existe(AT, "sglang.json") else {}
v(len(ca_.get("analyse_commandes") or []) == 3 and all(x.get("ok") for x in ca_["analyse_commandes"]),
  "SGLang : les commandes complètes (avec MTP, sans MTP, cache hiérarchique) analysées par son analyseur d'options")
v(s1.get("etat") == "tenu" and vc.get("ok") and vc.get("moteur") == "sglang" and all(x.get("route") == "/flush_cache" for x in vc.get("instances", {}).values())
  and (e1.get("trafic") or {}).get("sha_sequence") and ((e1.get("mtp") or {}).get("1") or {}).get("spec_accept_length"),
  f"s-sg-x1 : essai {s1.get('etat')} à {s1.get('debit')}/min, cache vidé par /flush_cache, rejeu en jetons (manifeste), MTP lu dans sglang: "
  f"({((e1.get('mtp') or {}).get('1') or {}).get('spec_accept_length')} jetons acceptés par pas)")
svc = [json.load(open(f_)) for f_ in glob.glob(os.path.join(AT, "services", "s-sg-x1-*", "service.json"))]
v(svc and all((s_.get("place_reelle") or {}).get("1", {}).get("moteur") == "sglang" and s_["place_reelle"]["1"].get("frozen_kv_mtp")
              and s_["place_reelle"]["1"].get("cache_tokens") for s_ in svc)
  and "contrôle du texte par instance" in sl and "/flush_cache de SGLang" in sl,
  f"s-sg-x1 : place réelle lue dans son journal (poids, cache, FROZEN_KV_MTP), contrôle du texte joué, vidage possible au démarrage")
ids_ = [json.load(open(f_)) for f_ in glob.glob(os.path.join(AT, "services", "s-sg-x1-*", "identite.json"))]
v(ids_ and all((i_["detail"].get("dependances") or {}).get("etat") == "present" for i_ in ids_),
  "s-sg-x1 : identité complète, dépendances lues par l'interpréteur de SGLang (X30_PYTHON_MOTEUR)")
svx = glob.glob(os.path.join(AT, "services", "s-sg-x1-*", "service.json"))   # s-sg-x1 et s-sg-x1-plafond
v(et("s-sg-x2-mps") == "refuse" and "BF16 transitoires" in sl and "s-sg-x2-mps" not in par
  and not glob.glob(os.path.join(AT, "services", "s-sg-x2-mps-*", "service.json")) and len(sgs) == len(svx),
  f"s-sg-x2-mps : refusée AVANT tout démarrage (FP8 en ligne de SGLang : BF16 transitoires), la séance continue "
  f"({len(sgs)} démarrages de SGLang pour {len(svx)} services)")
v(True,
  "s-sg-x2-mps : refusée AVANT tout démarrage (FP8 en ligne de SGLang : BF16 transitoires), la séance continue")
qf = os.path.getmtime(os.path.join(ET, "quantification.fait")) if existe(ET, "quantification.fait") else 1e18
v(par.get("s-w4x2-mps") and min(e["t"] for e in par["s-w4x2-mps"]) > qf and par.get("s-sg-x1-plafond")
  and max(e["t"] for e in par["s-sg-x1-plafond"]) < qf,
  "ordre : le 4 bits ATTEND la quantification ; le plafond de SGLang (si_marge tenue) passe avant elle")
pl_ = par.get("s-sg-x1-plafond") or []
v(pl_ and pl_[0]["debit"] == 69 and et("s-sg-x1-plafond") == "fini",
  f"s-sg-x1-plafond (si_marge s-sg-x1) : recherche jouée depuis 69/min : {[(e['debit'], e['etat']) for e in pl_]}")
w4p = et("s-w4x2-plafond")
v(w4p in ("fini", "saute") and (w4p == "fini") == bool(par.get("s-w4x2-plafond")) and (w4p != "saute" or "si_marge s-w4x2-mps" in lire(AT, "balayage", "s-w4x2-plafond", "raison")),
  f"s-w4x2-plafond (si_marge s-w4x2-mps) : attendu jusqu'à son criblage, puis {w4p} ({lire(AT, 'balayage', 's-w4x2-plafond', 'raison').strip()[:100]})")
aao = [l for l in res if l.get("type") == "aa_ouverture"]
aa_ = [l for l in res if l.get("type") == "aa"]
paa = sorted((e for e in ess if re.search(r"-aa\d+A[12]$", e["id"])), key=lambda e: e["t"])
t_ouv = min([e["t"] for e in ess if e.get("temoin") == "ouverture"] or [0])
v(len(aao) == 1 and len(aa_) == 1 and aa_[0]["configs"] == ["s-reference"] and aa_[0]["debit"] == 69 and len(paa) == 2
  and all(e["t"] >= t_ouv for e in paa) and all(e["t"] < min(x["t"] for x in par.get("s-sg-x1", [{"t": 1e18}])) for e in paa)
  and paa[0]["graine"] == paa[1]["graine"] and (aa_[0]["paires"][0].get("trafic") or {}).get("identique")
  and (aa_[0].get("effet_ordre") or {}).get("verdict"),
  f"paires A/A d'ouverture (aa_ouverture) : s-reference à 69/min, après le témoin et avant tout criblage, même graine, même "
  f"trafic ; effet d'ordre {(aa_[0].get('effet_ordre') or {}).get('verdict') if aa_ else None}")
tem = [l for l in res if l.get("type") == "temoin"]
v([t_["moment"] for t_ in tem] == ["ouverture", "cloture"] and all(t_["config"] == "s-reference" for t_ in tem)
  and (tem[1].get("trafic") or {}).get("identique") and [b["base"]["config"] for b in res if b.get("type") == "base"][:1] == ["s-reference"],
  "témoins : s-reference à l'ouverture et à la clôture, même trafic ; la référence vLLM est la base de la séance")
vs = [l for l in args if l.startswith("vllm serve ") and not l.startswith("vllm serve (environnement)")]
v(vs and all("--speculative-config" in l and "--quantization" in l or "w4a16" in l for l in vs) and all("--mem-fraction-static" not in l for l in vs),
  f"vLLM inchangé à côté de SGLang ({len(vs)} instances : arguments de vLLM seulement)")
rt = lire(F, "resume.txt")
v("s-sg-x1" in rt and "s-w4x2-mps" in rt and "CONCLUSION" in rt, "sortie : resume.txt porte SGLang et le 4 bits")
fl = lire(WS, "fin", "fin.log")
v(code_s == 0 and lire(WS, "fin", "action").strip() == "destruction" and "preuve reconnue" in fl,
  f"fin (code {code_s}) : archive copiée et vérifiée, preuve liée, destruction par la machine")
def vivant(p):
    try:
        os.kill(int(p), 0); return True
    except (OSError, ValueError, TypeError):
        return False
sj = json.load(open(os.path.join(AT, "service.json"))) if existe(AT, "service.json") else {}
v(not existe(AT, "balayer.pid") and not any(vivant(p) for p in (sj.get("pids") or {}).values()) and not vivant(lire(WS, "vllm.pid").strip()),
  "aucun processus de la machine simulée ne survit (balayeur, servir.sh parent, instances)")
print("RÉSULTAT :", "réussi" if all(ok) else "ÉCHEC", f"({sum(ok)}/{len(ok)})", "·", base)
sys.exit(0 if all(ok) else 1)
CONTROLE_S
