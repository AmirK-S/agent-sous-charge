# La répétition à sec de la porte 0 du moonshot (20/11/2026), lue par pod/x30-26b-a-sec.sh quand X30_A_SEC_PORTE0=1 (après
# les refus du Mac et les tests ; mêmes faux outils) :
#   X30_A_SEC_PORTE0=1 /bin/bash pod/x30-26b-a-sec.sh       # ≈ 20 min ; code 0 = tout passe
# Le trafic : une TRANCHE du vrai enregistrement de développement de la mise au point (30 conversations entières, jetons
# de Gemma : le convertisseur en a besoin ; pod/a-sec-h100/tranche_rejeu.py), le tokenizer de Gemma du Mac
# (~/.cache/agent-sous-charge/tokenizers/gemma-4-26b-a4b). La séance par le lanceur réel (pod/x30-26b-mac.sh, plafond du
# fichier de la location, VARS_EN_PLUS de la page de dépense), pilotée par sur-machine.sh, sur une grille de même forme
# que pod/atelier/grilles/porte0-moonshot.yaml :
#   p0-26b-reference  le 26B (deux FP8 sous MPS, MTP 3) : témoin d'ouverture SEULEMENT (temoin_seul), jamais en recherche ;
#   p0-granite-*      Granite 4.0 H-Tiny : faux dépôt (pod/a-sec-h100/faux_candidat.py : gabarit RÉEL, tokenizer BPE
#   p0-lfm2-*         appris sur la tranche), installé EN FOND (pod/atelier/candidats.sh) : conversion réelle, contrôle
#                     bloquant réel (le recoupement par transformers, absent du Mac, dit « non recoupé ») ; servis par
#                     pod/atelier/servir_candidat.sh ; le balayage les ATTEND (attendre_prerequis) ;
#   puis, DANS LA MÊME SÉANCE, la grille de l'épinglage (pod/atelier/grilles/epinglage-jonction.yaml, la vraie), par le
#   script de la location commune (pod/atelier/porte0-epinglage.sh, une seule commande) : ajoutée seulement après la fin de
#   la porte 0, jouée avec sa chauffe (réduite ici) ; ses passages ne se répètent pas à sec (ni crochet de la jonction dans
#   le faux vLLM, ni température dans le faux nvidia-smi) : la répétition prouve l'ENCHAÎNEMENT et l'arrêt écrit et propre.
# Durées réduites comme la répétition de l'atelier ; 60/min. Contrôles assouplis : aucun en plus (CONTROLE_TEXTE_BLOQUANT=0).
echo "== porte 0 du moonshot : les tests, puis la séance (x30-26b-mac.sh), pilotage par sur-machine.sh"
( cd "$DEPOT" && PYTHONPATH="$DEPOT" "$PY" -W ignore -m unittest charge.tests.test_porte0 charge.tests.test_convertir_rejeu ) > "$BASE/tests-porte0.log" 2>&1
echo "code $?" >> "$BASE/tests-porte0.log"
REEL="${ENREGISTREMENT_REEL:-$HOME/.cache/agent-sous-charge/seances/mise-au-point-26b-20261117-0503/rejeu}"
GTOK="${GEMMA_TOKENIZER_MAC:-$HOME/.cache/agent-sous-charge/tokenizers/gemma-4-26b-a4b}"
[ -f "$REEL/conversations.jsonl" ] && [ -f "$GTOK/tokenizer.json" ] || { echo "ÉCHEC : enregistrement réel ($REEL) ou tokenizer de Gemma ($GTOK) absent"; exit 1; }
"$PY" "$DEPOT/pod/a-sec-h100/tranche_rejeu.py" "$REEL" "$BASE/enreg-reel" --conversations 30 > "$BASE/tranche.log" 2>&1 || { echo "ÉCHEC : tranche"; exit 1; }
WP="$BASE/machine-p"; machine "$WP"
GP="$BASE/porte0-court.yaml"
printf '%s\n' "nom: porte0-court" "mode: moteur" "attendre_prerequis: true" "temoin: {config: p0-26b-reference, debit: 60, cloture: si_temps}" "configs:" \
  "  - {NOM: p0-26b-reference, N_INSTANCES: 2, MPS: 1, POIDS: fp8, MTP_K: 3, ENV_EN_PLUS: \"VLLM_USE_V2_MODEL_RUNNER=0\", temoin_seul: true}" \
  "  - {NOM: p0-granite-x2-mps, MODELE: granite-4.0-h-tiny, N_INSTANCES: 2, MPS: 1, POIDS: bf16, MTP_K: 0, RETENTION: 0, HOTE_GIO_TOTAL: 0, ENV_EN_PLUS: \"VLLM_USE_V2_MODEL_RUNNER=0\", depart: 69, max_essais: 2}" \
  "  - {NOM: p0-lfm2-x2-mps, MODELE: lfm2-8b-a1b, N_INSTANCES: 2, MPS: 1, POIDS: bf16, MTP_K: 0, RETENTION: 0, HOTE_GIO_TOTAL: 0, ENV_EN_PLUS: \"VLLM_USE_V2_MODEL_RUNNER=0\", depart: 69, max_essais: 1}" \
  "  - {NOM: p0-granite-x1, MODELE: granite-4.0-h-tiny, N_INSTANCES: 1, MPS: 0, POIDS: bf16, MTP_K: 0, RETENTION: 0, HOTE_GIO_TOTAL: 0, depart: 69, max_essais: 1}" > "$GP"
: > "$FAUX_ARGS"
# le plafond du FICHIER DE LA LOCATION (louer_vast.py --seance x30 --plafond-seance 6.5), l'arrêt de l'atelier par
# ARRET_DUR_USD=2.5 et le reste par VARS_EN_PLUS, comme sur la machine (pod/page-depense-porte0-epinglage.md § 6)
python3 -c "import json, time; json.dump({'id': 9, 'fin_absolue': int(time.time()) + 40000, 'debut_facturation': int(time.time()), 'prix_h': 1.75, 'reserve_trafic_usd': 3.5, 'plafond_usd': 11.2, 'hote': 'root@192.0.2.1', 'port_ssh': 22}, open('$BASE/loc-11.2.json', 'w'))"
VARS_EN_PLUS="CANDIDATS=granite-4.0-h-tiny,lfm2-8b-a1b GEMMA_TOKENIZER=$GTOK ARRET_DUR_USD=7 SANS_SGLANG=1 SANS_VENV_LC=1 AUTO_QUALITE=0 ROBOTS_PLAFOND_USD=0 X30_ABAB_MAX=0 AUTO_SCRIPT=pod/atelier/porte0-epinglage.sh" \
  x30mac --a-sec "$WP" --nom p --periode 20 --enregistrement "$BASE/enreg-reel" --location "$BASE/loc-11.2.json" > "$BASE/p.log" 2>&1 &
MAC=$!
for _ in $(seq 600); do [ -f "$WP/seance/atelier/PRET" ] && break; kill -0 "$MAC" 2>/dev/null || break; sleep 1; done
SM=(bash "$DEPOT/pod/atelier/sur-machine.sh" --a-sec "$WP")
{
  "${SM[@]}" --envoyer "$GP=seance/atelier/porte0-court.yaml"
  "${SM[@]}" --attendre 4000 -- 'PORTE0_GRILLE=$SEANCE/atelier/porte0-court.yaml X30_ALTERNE_CHAUFFE_S=30 X30_ALTERNE_FENETRE_S=60 X30_ALTERNE_PASSAGE_MIN=3 X30_ALTERNE_REFROIDIR_S=5 bash pod/atelier/porte0-epinglage.sh'; echo "location commune : code $?"
  "${SM[@]}" --fermer "fin de la répétition de la porte 0"
} > "$BASE/pilotage-p.log" 2>&1
wait "$MAC"; code_p=$?
tuer() { local p; for p in $(pgrep -P "$1" 2>/dev/null); do tuer "$p"; done; kill "$1" 2>/dev/null; }
for f in mcp.pid routeur.pid collecte.pid vllm.pid; do [ -f "$WP/$f" ] && tuer "$(cat "$WP/$f")"; done

"$PY" - "$BASE" "$code_p" <<'CONTROLE_P'
import glob, hashlib, json, os, re, sys
base, code_p = sys.argv[1], int(sys.argv[2])
M = os.path.join(base, "mac"); WP = os.path.join(base, "machine-p"); F = os.path.join(M, "p.finale", "seance")
AT = os.path.join(WP, "seance", "atelier"); ET = os.path.join(WP, "seance", "etapes")
lire = lambda *p: open(os.path.join(*p), errors="replace").read() if os.path.exists(os.path.join(*p)) else ""
existe = lambda *p: os.path.exists(os.path.join(*p))
jl = lambda *p: [json.loads(l) for l in open(os.path.join(*p)) if l.strip()] if existe(*p) else []
args = lire(base, "faux-args.log").splitlines()
ok = []
def v(x, t): ok.append(bool(x)); print(("  OK    " if x else "  ÉCHEC ") + t)
print("\nCONTRÔLE DE LA RÉPÉTITION À SEC DE LA PORTE 0 DU MOONSHOT")
v("code 0" in lire(base, "tests.log") and "code 0" in lire(base, "tests-porte0.log") and "OK" in lire(base, "tests-porte0.log"),
  "tests : charge.tests.test_x30, test_fin_machine, test_porte0 et test_convertir_rejeu")
sl = lire(F, "seance.log") or lire(WP, "seance", "seance.log")
ech = json.load(open(os.path.join(WP, "seance", "echeance.json"))) if existe(WP, "seance", "echeance.json") else {}
v(ech.get("plafond_usd") == 11.2 and ech.get("arret_dur_usd") == 7
  and abs(ech["fin_seance"] - ech["debut_facturation"] - 7 / 1.75 * 3600) < 2,
  f"budget : plafond du fichier de la location 11,2 $, l'atelier fermé à 7 $ de location (ARRET_DUR_USD par VARS_EN_PLUS : "
  f"fin de séance +{(ech.get('fin_seance', 0) - ech.get('debut_facturation', 0)) // 60} min)")
reg = lire(WP, "seance", "reglages.env")
v("CANDIDATS=granite-4.0-h-tiny\\,lfm2-8b-a1b" in reg or "CANDIDATS=granite-4.0-h-tiny,lfm2-8b-a1b" in reg,
  "CANDIDATS passé par VARS_EN_PLUS (virgules), gardé dans les réglages de la séance")
for n in ("granite-4.0-h-tiny", "lfm2-8b-a1b"):
    dc = os.path.join(AT, "candidats", n)
    m = json.load(open(os.path.join(dc, "manifeste-conversion.json"))) if existe(dc, "manifeste-conversion.json") else {}
    cc = json.load(open(os.path.join(dc, "controle.json"))) if existe(dc, "controle.json") else {}
    v(existe(ET, f"candidat-{n}.fait") and m.get("session_a_part") and cc.get("ok") and cc["constats"]["recoupement"] == "non recoupé"
      and m.get("appels", 0) > 100 and m.get("rapport_prefixe", 0) >= 0.8 and (m.get("aller_retour_texte") or {}).get("identiques") == (m.get("aller_retour_texte") or {}).get("echantillon")
      and existe(F, "atelier", "candidats", n, "manifeste-conversion.json") and f"candidat {n} : PRÊT" in sl,
      f"{n} : faux dépôt vérifié, rejeu converti ({m.get('appels')} appels, préfixe {m.get('prefixe_commun')} contre {m.get('prefixe_commun_gemma')} "
      f"de Gemma, réponses × {m.get('rapport_jetons_reponse')}), contrôle bloquant passé (recoupement dit « non recoupé »), manifeste archivé")
res = jl(AT, "resultats.jsonl")
ess = [l for l in res if l.get("type") == "essai"]
par = {}
for e in ess:
    par.setdefault(e["config"], []).append(e)
et = lambda n: lire(AT, "balayage", n, "etat").strip()
tem = [l for l in res if l.get("type") == "temoin"]
t_c = min([e["t"] for e in ess if e.get("modele") not in (None, "gemma26")] or [0])
v(tem and tem[0]["moment"] == "ouverture" and tem[0]["config"] == "p0-26b-reference" and et("p0-26b-reference") == "saute"
  and not [e for e in par.get("p0-26b-reference", []) if not e.get("temoin")] and t_c and tem[0]["t"] < t_c,
  "témoin d'ouverture : le 26B joué avant les candidats, SEULEMENT en témoin (temoin_seul : aucune recherche)")
cs = [l for l in args if l.startswith("vllm serve ") and ("granite" in l or "lfm2" in l)]
v(cs and all("--enable-prefix-caching" in l and "--prefix-cache-retention-interval 0" in l and "--max-model-len 32768" in l
             and "--speculative-config" not in l and "--limit-mm-per-prompt" not in l and "--kv-offloading-size" not in l
             and "--host 127.0.0.1" in l and re.search(r"--served-model-name (granite-4\.0-h-tiny|lfm2-8b-a1b)", l)
             and "outils_figes" not in l for l in cs),
  f"candidats servis par servir_candidat.sh : instantané épinglé, nom servi, cache de préfixe, rétention 0, sans MTP, sans hôte, "
  f"sans --limit-mm, propre gabarit ({len(cs)} instances)")
g = par.get("p0-granite-x2-mps") or []
ok_trafic = False; sel_ok = False
if g and existe(g[0]["dossier"], "trafic.json"):
    src = os.path.join(WP, "rejeu-granite-4.0-h-tiny", "conversations.jsonl")
    tr = json.load(open(os.path.join(g[0]["dossier"], "trafic.json")))
    ok_trafic = tr.get("source_sha") == hashlib.sha256(open(src, "rb").read()).hexdigest()
    jn = "".join(open(f_, errors="replace").read() for f_ in glob.glob(os.path.join(g[0]["dossier"], "journal*.jsonl")))
    man = json.load(open(os.path.join(WP, "rejeu-granite-4.0-h-tiny", "manifeste-conversion.json")))
    sel_ok = bool(re.search(r'"sel_chiffres":\s*\[' + r",\s*".join(man["sel_chiffres"].split(",")) + r"\]", jn))
v(g and g[0]["debit"] == 69 and g[0].get("modele") == "granite-4.0-h-tiny" and ok_trafic and sel_ok,
  f"p0-granite-x2-mps : essais {[(e['debit'], e['etat']) for e in g]}, rejeu CONVERTI (empreinte de rejeu-granite) et sel du candidat")
v(et("p0-granite-x2-mps") == "fini" and et("p0-lfm2-x2-mps") == "fini" and par.get("p0-lfm2-x2-mps"),
  f"les deux candidats joués après leur installation en fond (attendre_prerequis) : granite {et('p0-granite-x2-mps')}, lfm2 {et('p0-lfm2-x2-mps')}")
svc = [json.load(open(f_)) for f_ in glob.glob(os.path.join(AT, "services", "p0-granite-x2-mps-*", "service.json"))]
v(svc and all((s_.get("place_calculee") or {}).get("modele") == "granite-4.0-h-tiny" and s_["place_calculee"]["tient"]
              and (s_.get("place_reelle") or {}).get("1", {}).get("mamba_cache_mode") == "align" for s_ in svc)
  and "contrôle du gabarit de Gemma sans objet" in sl,
  "place du candidat calculée avant (poids du dépôt), place réelle lue (cache de Mamba « align »), contrôle du gabarit de Gemma sans objet")
ids_ = [json.load(open(f_)) for f_ in glob.glob(os.path.join(AT, "services", "p0-granite-x2-mps-*", "identite.json"))]
v(ids_ and all("rejeu-granite" in json.dumps(i_["detail"].get("gabarit")) or i_["detail"]["gabarit"].get("chemin", "").endswith("chat_template.jinja") for i_ in ids_)
  and all(i_["detail"]["trafic"].get("conversations.jsonl") not in (None, "absent") for i_ in ids_),
  "identité du service candidat : son gabarit (chat_template.jinja du dépôt) et son rejeu converti")
alt = [l for l in res if l.get("type") == "alterne"]
t_p0 = max([e["t"] for e in ess if e.get("modele") not in (None, "gemma26")] or [0])
aj = [l for l in sl.splitlines() if "grille ajoutée" in l]
v(alt and alt[-1]["t"] > t_p0 and alt[-1].get("grille", "").endswith("epinglage-jonction.yaml") and alt[-1].get("arret")
  and len(aj) == 2 and "porte0" in aj[0] and "epinglage" in aj[1] and "location commune : épinglage fini" in sl
  and et("alterne-" + alt[-1]["grille"]) in ("fini", "saute"),
  f"location commune : la grille de l'épinglage ajoutée APRÈS la fin de la porte 0 et jouée dans la même séance, arrêtée "
  f"proprement sur un contrôle écrit avant ({(alt[-1].get('arret') or '')[:90] if alt else None})")
rt = lire(F, "resume.txt")
v("PORTE 0 :" in rt and "p0-granite-x2-mps" in rt, "sortie : resume.txt porte le verdict de la porte 0 par candidat")
fl = lire(WP, "fin", "fin.log")
v(code_p == 0 and lire(WP, "fin", "action").strip() == "destruction" and "preuve reconnue" in fl,
  f"fin (code {code_p}) : archive copiée et vérifiée, preuve liée, destruction par la machine")
def vivant(p):
    try:
        os.kill(int(p), 0); return True
    except (OSError, ValueError, TypeError):
        return False
sj = json.load(open(os.path.join(AT, "service.json"))) if existe(AT, "service.json") else {}
v(not existe(AT, "balayer.pid") and not any(vivant(p) for p in (sj.get("pids") or {}).values()) and not vivant(lire(WP, "vllm.pid").strip())
  and not vivant(lire(ET, "candidats.pid").strip()),
  "aucun processus de la machine simulée ne survit (balayeur, instances, installation des candidats)")
print("RÉSULTAT :", "réussi" if all(ok) else "ÉCHEC", f"({sum(ok)}/{len(ok)})", "·", base)
sys.exit(0 if all(ok) else 1)
CONTROLE_P
