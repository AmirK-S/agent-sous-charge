# La répétition à sec de la séance « LFM2 gardé » du 23/11 (page : pod/page-depense-lfm2-gardee.md), lue par
# pod/x30-26b-a-sec.sh quand X30_A_SEC_LFM2_GARDEE=1 (après les refus du Mac et les tests de l'atelier ; mêmes faux outils) :
#   /bin/bash pod/lfm2-gardee-a-sec.sh       # code 0 = tout passe ; une seule répétition à la fois (verrou)
# Le chemin RÉEL du lancement : pod/lfm2-gardee-mac.sh (adaptateur de l'époque 5 vérifié et envoyé ; VARS_EN_PLUS de la page)
# → pod/x30-26b-mac.sh → pod/x30-26b.sh (ouverture sans le 26B, LFM2 brut installé), puis le PILOTE AUTOMATIQUE qui lance
# pod/atelier/lfm2-gardee.sh. Le VRAI adaptateur (46 Mo, l'archive de la location 3) voyage et son sha256 est revérifié sur
# la « machine ». Ce qui est simulé, et seulement cela : les poids (faux dépôt LFM2, la fusion --simuler recopie le faux
# instantané), le modèle servi (faux vLLM), les calmes sur 6 passages (les 6 premiers de la graine 2026, ceux de la
# référence), robots scriptés (0 $). Les contrôles de l'agent jouent réellement (charge/agent.py) et l'en-tête de chaque
# journal doit les prouver.
echo "== séance LFM2 gardé : les tests, les refus du lanceur, puis la séance (lfm2-gardee-mac.sh), pilote automatique"
( cd "$DEPOT" && PYTHONPATH="$DEPOT" "$PY" -W ignore -m unittest charge.tests.test_lfm2_gardee charge.tests.test_controle_actions charge.tests.test_controle_envoi charge.tests.test_sft_lfm2 ) > "$BASE/tests-gardee.log" 2>&1
echo "code $?" >> "$BASE/tests-gardee.log"
REEL="${ENREGISTREMENT_REEL:-$HOME/.cache/agent-sous-charge/seances/mise-au-point-26b-20261117-0503/rejeu}"
GTOK="${GEMMA_TOKENIZER_MAC:-$HOME/.cache/agent-sous-charge/tokenizers/gemma-4-26b-a4b}"
AE5="$(cd "$DEPOT" && python3 -c "from charge.lfm2_gardee import ARCHIVE_E5; print(ARCHIVE_E5)")"
[ -f "$REEL/conversations.jsonl" ] && [ -f "$GTOK/tokenizer.json" ] && [ -f "$AE5/adaptateur.safetensors" ] \
  || { echo "ÉCHEC : enregistrement réel ($REEL), tokenizer de Gemma ($GTOK) ou adaptateur de l'époque 5 ($AE5) absent"; exit 1; }
"$PY" "$DEPOT/pod/a-sec-h100/tranche_rejeu.py" "$REEL" "$BASE/enreg-reel" --conversations 30 > "$BASE/tranche.log" 2>&1 || { echo "ÉCHEC : tranche"; exit 1; }
# le lanceur refuse un adaptateur qui n'est pas l'époque 5 finie (avant toute location) : une époque intermédiaire
mkdir -p "$BASE/faux-e4"; cp "$AE5/adaptateur.safetensors" "$BASE/faux-e4/"
python3 -c "import json, sys; m = json.load(open(sys.argv[1])); m['epoque'] = 4; json.dump(m, open(sys.argv[2], 'w'))" "$AE5/adaptateur.json" "$BASE/faux-e4/adaptateur.json"
ADAPTATEUR_LFM2_E5="$BASE/faux-e4" bash "$DEPOT/pod/lfm2-gardee-mac.sh" --verifier > "$BASE/refus-e4.log" 2>&1; echo "code $?" >> "$BASE/refus-e4.log"
# et d'autres poids sous le bon adaptateur.json
mkdir -p "$BASE/faux-poids"; cp "$AE5/adaptateur.json" "$BASE/faux-poids/"; head -c 4096 /dev/urandom > "$BASE/faux-poids/adaptateur.safetensors"
ADAPTATEUR_LFM2_E5="$BASE/faux-poids" bash "$DEPOT/pod/lfm2-gardee-mac.sh" --verifier > "$BASE/refus-poids.log" 2>&1; echo "code $?" >> "$BASE/refus-poids.log"
GARDEE_SECOND_CALME=2 bash "$DEPOT/pod/lfm2-gardee-mac.sh" --verifier > "$BASE/refus-second.log" 2>&1; echo "code $?" >> "$BASE/refus-second.log"
# --verifier (avant toute location) : refuse un dépôt où ce que la machine exécute n'est pas commis, sinon « VÉRIFIÉ »
bash "$DEPOT/pod/lfm2-gardee-mac.sh" --verifier > "$BASE/verifier-gardee.log" 2>&1; echo "code $?" >> "$BASE/verifier-gardee.log"
git -C "$DEPOT" status --porcelain -- pod charge outils mcp_banque banc/passages-lfm2-gardee-23-11.json > "$BASE/git-sale-gardee.txt" 2>&1
# un VARS_EN_PLUS resté posé n'est jamais joué en vrai (hors de l'à sec) : refus avant location
VARS_EN_PLUS="ROBOTS_PLAFOND_USD=99" bash "$DEPOT/pod/lfm2-gardee-mac.sh" --verifier > "$BASE/vars-en-plus-gardee.log" 2>&1; echo "code $?" >> "$BASE/vars-en-plus-gardee.log"
WS="$BASE/machine-g"; machine "$WS"
: > "$FAUX_ARGS"
python3 -c "import json, time; json.dump({'id': 13, 'fin_absolue': int(time.time()) + 60000, 'debut_facturation': int(time.time()), 'prix_h': 1.75, 'reserve_trafic_usd': 3.15, 'plafond_usd': 6, 'hote': 'root@192.0.2.1', 'port_ssh': 22}, open('$BASE/loc-6.json', 'w'))"
FAUX_HF_GEMMA_TOKENIZER="$GTOK" VARS_EN_PLUS="X30_MOTEUR_CHAUFFE_S=30 GARDEE_PERIODE_S=2 X30_LIBRE_GO_FORCE=200" \
  bash "$DEPOT/pod/lfm2-gardee-mac.sh" --adaptateur "$AD" --a-sec "$WS" --nom g --periode 20 --enregistrement "$BASE/enreg-reel" --location "$BASE/loc-6.json" > "$BASE/g.log" 2>&1
code_g=$?
tuer() { local p; for p in $(pgrep -P "$1" 2>/dev/null); do tuer "$p"; done; kill "$1" 2>/dev/null; }
for f in mcp.pid routeur.pid collecte.pid vllm.pid; do [ -f "$WS/$f" ] && tuer "$(cat "$WS/$f")"; done

"$PY" - "$BASE" "$code_g" "$AE5" "$DEPOT" <<'CONTROLE_G'
import hashlib, json, os, sys
base, code_g, ae5, depot = sys.argv[1], int(sys.argv[2]), sys.argv[3], sys.argv[4]
sys.path.insert(0, depot)
from charge import lfm2_gardee as lg
M = os.path.join(base, "mac"); WS = os.path.join(base, "machine-g"); F = os.path.join(M, "g.finale", "seance")
AT = os.path.join(WS, "seance", "atelier"); G = os.path.join(AT, "gardee"); ET = os.path.join(WS, "seance", "etapes")
lire = lambda *p: open(os.path.join(*p), errors="replace").read() if os.path.exists(os.path.join(*p)) else ""
existe = lambda *p: os.path.exists(os.path.join(*p))
jl = lambda *p: [json.loads(l) for l in open(os.path.join(*p)) if l.strip()] if existe(*p) else []
sha = lambda p: hashlib.sha256(open(p, "rb").read()).hexdigest()
args = lire(base, "faux-args.log").splitlines()
ok = []
def v(x, t): ok.append(bool(x)); print(("  OK    " if x else "  ÉCHEC ") + t)
print("\nCONTRÔLE DE LA RÉPÉTITION À SEC DE LA SÉANCE LFM2 GARDÉ")
v("code 0" in lire(base, "tests.log") and "code 0" in lire(base, "tests-gardee.log") and "OK" in lire(base, "tests-gardee.log"),
  "tests : charge.tests.test_x30, test_fin_machine, test_lfm2_gardee, test_controle_actions, test_controle_envoi, test_sft_lfm2")
v("code 3" in lire(base, "refus-e4.log") and "epoque = 4" in lire(base, "refus-e4.log"),
  "refus côté Mac : un adaptateur d'une autre époque n'est jamais envoyé (code 3)")
v("code 3" in lire(base, "refus-poids.log") and "sha256" in lire(base, "refus-poids.log"),
  "refus côté Mac : d'autres poids sous le bon adaptateur.json (sha256 faux) (code 3)")
v("code 3" in lire(base, "refus-second.log") and "GARDEE_SECOND_CALME" in lire(base, "refus-second.log"),
  "refus côté Mac : GARDEE_SECOND_CALME hors de 0 et 1 (code 3)")
vl, sale = lire(base, "verifier-gardee.log"), lire(base, "git-sale-gardee.txt").strip()
v(("code 3" in vl and "non commis" in vl) if sale else ("code 0" in vl and "VÉRIFIÉ" in vl),
  f"--verifier avant location : {'refuse un dépôt non commis' if sale else 'dépôt commis, VÉRIFIÉ'} (rien loué ni lancé)")
v("code 3" in lire(base, "vars-en-plus-gardee.log") and "VARS_EN_PLUS" in lire(base, "vars-en-plus-gardee.log"),
  "refus côté Mac : VARS_EN_PLUS posé hors de l'à sec (plafond des robots levé) ne part jamais (code 3)")
sl = lire(F, "seance.log") or lire(WS, "seance", "seance.log")
ech = json.load(open(os.path.join(WS, "seance", "echeance.json"))) if existe(WS, "seance", "echeance.json") else {}
v(ech.get("plafond_usd") == 6 and ech.get("arret_dur_usd") == 5, f"budget : plafond du fichier de la location 6 $, arrêt dur 5 $ ({ech.get('plafond_usd')}, {ech.get('arret_dur_usd')})")
reg = lire(WS, "seance", "reglages.env")
v("PILOTE AUTOMATIQUE" in sl and "pod/atelier/lfm2-gardee.sh" in sl and "lfm2-gardee : début" in sl and "SFT_SANS_26B=1" in reg
  and "CANDIDATS=lfm2-8b-a1b" in reg and "second calme (envoi seul) : 1" in sl,
  "le pilote automatique lance pod/atelier/lfm2-gardee.sh, sans commande du Mac ; ouverture sans le 26B, LFM2 brut installé")
v(existe(WS, "lfm2-e5", "adaptateur.safetensors") and sha(os.path.join(WS, "lfm2-e5", "adaptateur.safetensors")) == lg.ADAPTATEUR_E5_SHA256
  and "adaptateur de l'époque 5 vérifié" in sl and "0. LFM2 brut prêt" in sl,
  "le vrai adaptateur de l'époque 5 envoyé (46 Mo) et revérifié sur la machine ; LFM2 brut prêt avant")
at = json.loads(lire(G, "autotest-controles.json") or "{}")
v(at.get("ok") is True and "0. contrôles de l'agent vérifiés sur la machine" in sl and existe(F, "atelier", "gardee", "autotest-controles.json"),
  f"autotest des deux contrôles sur la « machine » avant le calme gardé ({at})")
v(existe(ET, "candidat-lfm2-8b-a1b-sft.fait") and existe(ET, "gardee-fusion.fait") and existe(WS, "lfm2-8b-a1b-sft", "config.json")
  and "LFM2 GARDÉ PRÊT" in sl, "fusion dans $W/lfm2-8b-a1b-sft (simulée), gabarit vérifié, candidat marqué")
qa = [l for l in args if l.startswith("vllm serve ") and "lfm2-8b-a1b-sft" in l and "--tool-call-parser lfm2" in l]
v(len(qa) >= 1, f"LFM2 gardé servi avec l'analyseur lfm2 ({len(qa)} lancement(s) de vLLM)")
sonde = json.loads(lire(G, "mcp-variante.json") or "{}")
v(sonde.get("ok") is True and sonde.get("attendu") == "maxi" and sonde.get("rigueur_vue") is True,
  f"serveur MCP dédié en variante maxi, sondé ({sonde})")
ids6 = lg.passages()[:6]
def entete(d):
    return next((l for l in jl(G, d, "calme", "journal.jsonl") if l.get("type") == "seance"), {})
for b, ce, ca in (("garde", True, True), ("envoi", True, False)):
    D = os.path.join(G, b, "calme")
    c = lg.controles(D, ce, ca); e = lg.etat_calme(D, 6)
    t = sorted(x["conv"] for x in jl(G, b, "calme", "textes.jsonl"))
    h = entete(b)
    v(existe(D, "rapport-calme.json") and existe(D, "VALIDE") and c["ok"] and e["complet"] and t == sorted(ids6)
      and (h.get("banc") or {}).get("variante") == ["calcule", "court", "parallele", "rigueur"]
      and (h.get("config") or {}).get("partie") == "dev" and str((h.get("config") or {}).get("graine")) == "2026",
      f"{b} : calme mesuré, contrôles prouvés par l'en-tête (envoi {ce}, actions {ca} : {c['raison'] or 'ok'}), les 6 premiers "
      f"passages de la référence ({e['raison'] or 'complet'}), variante maxi, dev, graine 2026")
    v(existe(D, "bilan-controles.json") and "controle_actions" in lire(D, "bilan-controles.json"), f"{b} : bilan des contrôles écrit")
pos = lambda s: sl.find(s)
v(0 <= pos("3. calme GARDÉ") < pos("4. calme ENVOI SEUL"), "ordre : le calme gardé (celui qui tranche) d'abord, puis l'envoi seul")
v("ROBOTS_PLAFOND_USD=0.60" in lire(base, "g.log") + reg + lire(WS, "seance", "execution") or "plafond 0.60" in sl,
  "robots : plafond de la séance 0,60 $ (VARS_EN_PLUS du lanceur)")
v(existe(G, "bilan.txt") and "BILAN" in sl and existe(F, "atelier", "gardee", "bilan.txt")
  and all(existe(F, "atelier", "gardee", b, "calme", f) for b in ("garde", "envoi") for f in ("textes.jsonl", "journal.jsonl", "rapport-calme.json")),
  "bilan au journal ; textes, journaux et rapports des deux calmes rapatriés sur le Mac (archive finale)")
# la chaîne du Mac sur ce qui est rapatrié : les lots (format de la relecture) et la règle, qui refuse 6 passages
tg = os.path.join(F, "atelier", "gardee", "garde", "calme", "textes.jsonl")
noms = lg.lots(tg, "asec", os.path.join(base, "etiq")) if os.path.exists(tg) else []
fz = os.path.join(base, "fautes-a-sec.json")
json.dump({"asec": {"conversations": 6, "ids_lus": ids6, "confirmees_conv": [], "lots_en_echec": [], "fautes_sans_jugement": 0,
                    "jugements_hors_cle": 0, "jugements_discordants": 0, "modele_contradicteur": "opus"}}, open(fz, "w"))
r = lg.juger(tg, fz, "asec", ids=ids6) if os.path.exists(tg) else {}
v(noms == ["asec-000"] and lire(base, "etiq", "lots", "asec-000.txt").count("### ") == 6 and r.get("verdict") == "invalide"
  and any("la règle se lit sur les 360" in x for x in r.get("raisons", [])),
  f"sur le Mac : lots de relecture écrits ({noms}), et la règle refuse de conclure sur 6 passages ({r.get('verdict')} : {r.get('raisons')})")
fl = lire(WS, "fin", "fin.log")
v(code_g == 0 and lire(WS, "fin", "action").strip() == "destruction" and "preuve reconnue" in fl and existe(AT, "FERMER"),
  f"fin (code {code_g}) : atelier fermé par le script, archive copiée et vérifiée, preuve liée, destruction par la machine")
def vivant(p):
    try:
        os.kill(int(p), 0); return True
    except (OSError, ValueError, TypeError):
        return False
sj = json.load(open(os.path.join(AT, "service.json"))) if existe(AT, "service.json") else {}
v(not any(vivant(p) for p in (sj.get("pids") or {}).values()) and not vivant(lire(WS, "vllm.pid").strip()), "aucun processus de la machine simulée ne survit")
print("RÉSULTAT :", "réussi" if all(ok) else "ÉCHEC", f"({sum(ok)}/{len(ok)})", "·", base)
sys.exit(0 if all(ok) else 1)
CONTROLE_G
code_controle_g=$?

# Deux séances supplémentaires rejouent une coupure réelle des processus de la machine simulée.
seance_coupee() {
  local nom="$1" borne="$2" attente="$3" ws="$BASE/machine-$1" loc="$BASE/loc-$1.json" coupe="$BASE/COUPURE-$1" coupeur
  machine "$ws"
  python3 - "$BASE/loc-6.json" "$loc" "$borne" <<'PY'
import json, sys
with open(sys.argv[1]) as f: m = json.load(f)
m.update(mode='interruptible', reprise_borne_min=int(sys.argv[3]), reprise_max_relances=1)
with open(sys.argv[2], 'w') as f: json.dump(m, f)
PY
  (
    nombre=1; [ "$nom" = gd ] && nombre=2
    tour=1
    while [ "$tour" -le "$nombre" ]; do
      cible="$ws/seance/atelier/gardee/garde/calme/journal.jsonl"
      [ "$tour" = 2 ] && cible="$ws/seance/atelier/gardee/envoi/calme/journal.jsonl"
      limite=$(( $(date +%s) + 1200 ))
      while [ ! -s "$cible" ]; do
        [ "$(date +%s)" -lt "$limite" ] || exit 1
        sleep 2
      done
      touch "$coupe"
      couper_arbre() { local enfant; for enfant in $(pgrep -P "$1" 2>/dev/null); do couper_arbre "$enfant"; done; kill -KILL "$1" 2>/dev/null; }
      for f in seance.pid vllm.pid mcp.pid collecte.pid routeur.pid seance/etapes/candidats.pid fin/pid; do
        [ -s "$ws/$f" ] && couper_arbre "$(cat "$ws/$f")"
      done
      sleep "$attente"
      O="$(date +%s)-$$-$tour"
      A_SEC=1 REPRISE_ONSTART="$O" W="$ws" PATH="${PATH_MACHINE_A_SEC:-$PATH}" bash "$DEPOT/pod/reprise-enchere.sh" demarrage
      fin=$(cat "$ws/fin/echeance")
      env FIN_ABSOLUE_EPOCH="$fin" W="$ws" SIMULATION=1 ID_INSTANCE=a-sec ATTENTE_PREUVE_S="${ATTENTE_PREUVE_S:-300}" PERIODE_S=2 GRACE_S="${GRACE_S:-120}" \
        nohup bash "$DEPOT/charge/pod/fin_machine.sh" >> "$ws/fin/lancement.log" 2>&1 < /dev/null &
      A_SEC=1 REPRISE_ONSTART="$O" W="$ws" PATH="${PATH_MACHINE_A_SEC:-$PATH}" bash "$DEPOT/pod/reprise-enchere.sh" relancer
      rm -f "$coupe"
      tour=$((tour + 1))
    done
  ) > "$BASE/$nom-coupeur.log" 2>&1 & coupeur=$!
  COUPURE="$coupe" FAUX_HF_GEMMA_TOKENIZER="$GTOK" VARS_EN_PLUS="X30_MOTEUR_CHAUFFE_S=30 GARDEE_PERIODE_S=2 X30_LIBRE_GO_FORCE=200" \
    bash "$DEPOT/pod/lfm2-gardee-mac.sh" --adaptateur "$AD" --a-sec "$ws" --nom "$nom" --periode 20 --enregistrement "$BASE/enreg-reel" --location "$loc" > "$BASE/$nom.log" 2>&1
  code=$?
  wait "$coupeur" || return 1
  for f in mcp.pid routeur.pid collecte.pid vllm.pid; do [ -s "$ws/$f" ] && tuer "$(cat "$ws/$f")"; done
  "$PY" - "$BASE" "$nom" "$code" <<'PY'
import glob, json, os, sys
base, nom, code = sys.argv[1], sys.argv[2], int(sys.argv[3])
w = os.path.join(base, 'machine-' + nom)
def contenu(p):
    try:
        with open(p) as f: return f.read()
    except OSError: return ''
def existe(*p): return os.path.exists(os.path.join(*p))
ok = []
def v(test, message):
    ok.append(bool(test)); print(('  OK    ' if test else '  ÉCHEC ') + nom + ' : ' + message)
decisions = [json.loads(x) for x in contenu(os.path.join(w, 'seance/coupures.jsonl')).splitlines() if x.strip()]
attendue = 'relancer' if nom == 'gc' else 'fermer'
v(any(x.get('decision') == attendue for x in decisions), 'décision ' + attendue)
v('COUPURE' in contenu(os.path.join(w, 'seance/seance.log')), 'coupure au journal')
garde = os.path.join(w, 'seance/atelier/gardee/garde')
if nom == 'gc':
    v(bool(glob.glob(os.path.join(garde, 'calme.non-valide-*'))), 'calme interrompu mis à part')
    v(existe(garde, 'calme/VALIDE'), 'calme rejoué et validé')
    v(existe(base, 'mac', nom + '.finale/seance/reprise/decisions.jsonl'), 'décisions archivées sur le Mac')
else:
    if nom == 'gl':
        v(existe(w, 'seance/coupure-sans-relance.txt') and not existe(garde, 'calme/VALIDE'), 'calme interrompu sans relance')
        v(not contenu(os.path.join(w, 'reprise/relances.jsonl')), 'aucune relance')
    else:
        v(any(x.get('raison') == 'relances épuisées' for x in decisions), 'relances épuisées')
        v(existe(garde, 'calme/VALIDE') and not existe(w, 'seance/atelier/gardee/envoi/calme/VALIDE'), 'garde validé, envoi interrompu')
v(existe(w, 'seance/FIN'), 'séance fermée')
v(existe(base, 'mac', nom + '-copie-verifiee.json') and existe(base, 'mac', nom + '.finale/seance'), 'archive copiée et vérifiée')
v(contenu(os.path.join(w, 'fin/action')).strip() == 'destruction', 'destruction après copie')
v(code == 0 and 'ALERTE' not in contenu(os.path.join(base, nom + '.log')), 'suivi sans alerte')
print("RÉSULTAT :", "réussi" if all(ok) else "ÉCHEC", f"({sum(ok)}/{len(ok)})", "·", base)
sys.exit(0 if all(ok) else 1)
PY
}
seance_coupee gc 2 40; code_gc=$?
seance_coupee gl 1 90; code_gl=$?
seance_coupee gd 2 40; code_gd=$?
[ "$code_controle_g" = 0 ] && [ "$code_gc" = 0 ] && [ "$code_gl" = 0 ] && [ "$code_gd" = 0 ]
