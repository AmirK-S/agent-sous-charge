#!/usr/bin/env bash
# Répétition à sec du repérage avant le gel (E3 v14), de bout en bout, sur le Mac : pod/reperage-gel-h100-mac.sh →
# pod/essai-h100-mac.sh, pod/reperage-gel-h100.sh, pod/marches-commun.sh, avec le faux vLLM, le vrai banc d'E1 et sa
# variante, le VRAI outil de rejeu d'E3 (faux module vllm qui exige ninja), un faux point d'API pour la capacité des
# robots ; le 1er démarrage « video » 0 plante comme le 09/11 ; coupure SSH de COUPURE_S s (120) pendant W3 : 0 perte.
#   bash pod/reperage-gel-h100-a-sec.sh          # environ 50 minutes ; code 0 = tout passe
set -uo pipefail
DEPOT="$(cd "$(dirname "$0")/.." && pwd)"
# shellcheck source=verrou-a-sec.sh
source "$DEPOT/pod/verrou-a-sec.sh"; prendre_verrou_a_sec reperage-gel-h100-a-sec   # une seule répétition à la fois (mêmes ports)
BASE="$HOME/.cache/agent-sous-charge/a-sec-reperage-gel/$(date +%Y%m%d-%H%M%S)"
W="$BASE/machine"
mkdir -p "$W/venv/bin"
for o in vllm hf nsys; do ln -sf "$DEPOT/pod/a-sec-h100/$o" "$W/venv/bin/$o"; done
printf 'export PATH="%s/venv/bin:$PATH"\n' "$W" > "$W/venv/bin/activate"

GIO=1073741824
VTAU="$HOME/.cache/agent-sous-charge/venv-tau"
export A_SEC=1 W VTAU ROBOT=scripte ROBOTS_IA=1 CARTE=simulee BENCH_S=10
export FAUX_DEPOT="$W/agent-sous-charge" FAUX_ARGS="$BASE/faux-args.log" DEST="$BASE/mac" PY_MAC=python3
export SHM_LIBRE_OCTETS=$((450 * GIO)) MEMOIRE_OCTETS=$((684 * GIO))
export GRILLE_MTP="grille:30,40,60,240,300" GRILLE_SANS_DROP="grille:40,240,260,280,300" GRILLE_CUMUL="grille:30,40,60,240,300" GRILLE_CUMUL_SANS_DROP="grille:40,240,260,280,300" D5_REFERENCE_CAMPAGNE=5 REPARTIR_AU_DESSUS=25 N_W3=6 N_QUALITE=12
export N_ENREGISTRE=12 N_CALME_ASTERISQUE=10 CONCURRENCE_CALME=4 N_ACCORD=50 FAUX_ECHEC_ARGS='"video":0'
export CAPACITE_PALIERS="5:10,10:10" CAPACITE_URL="http://127.0.0.1:8399/v1/chat/completions"
# le VRAI outil de rejeu d'E3 (outils/rejeu_force.py, copié avec le dépôt), avec un faux module vllm qui refuse tout
# paramètre inconnu de vLLM 0.32.0 : un raté d'interface (nom de configuration, format) se voit à sec
export REJEU_PYTHON="$DEPOT/pod/a-sec-h100/python-rejeu" FAUX_VLLM_JOURNAL="$BASE/faux-vllm-hors-ligne.log"
export CHAUFFE_MIN_S=20 CHAUFFE_MAX_S=30 STABILITE_S=20 FENETRE_S="${FENETRE_S:-90}" VIDAGE_MAX_S=120
export FACTEUR_REFLEXION=0.12 N_CALME=20
export COUPURE="$BASE/coupure" LENTEUR_S="${LENTEUR_S:-1}"
COUPURE_S="${COUPURE_S:-120}"
echo "Répétition à sec du repérage avant le gel · sortie $BASE"

# le faux point d'API des robots (capacité) : le faux agent, rapide
(cd "$DEPOT" && PYTHONPATH="$DEPOT" exec "$VTAU/bin/python" -m charge.faux_agent --port 8399 --vitesse 20 --max-seqs 256 \
  --nom faux-robot) > "$BASE.faux-robot.log" 2>&1 &
faux_robot=$!

# l'enregistrement réutilisé (comme celui du 09/11) : synthétique, 20 conversations de 6 appels, envoyé par --envoyer
python3 - "$BASE/enregistrement.jsonl" <<'PYEOF'
import json, random, sys
r = random.Random(7)
with open(sys.argv[1], "w") as f:
    f.write(json.dumps({"type": "entete", "modele": "google/gemma-4-31B-it", "revision": "842da3794eaa0b77d5f08bae87a17459d91ff475",
                        "vllm": "0.32.0", "service": ["servir-gemma-outils-figes.sh", "--max-num-seqs", "32"], "gabarit_sha256": "0" * 64,
                        "partie": "dev", "graine": 2026, "date": "2026-11-09T19:30:00Z"}) + "\n")
    for c in range(20):
        for k in range(6):
            f.write(json.dumps({"type": "appel", "conv": f"S1-faux-{c:02d}#1", "appel": k, "tour": k // 2, "rang": k % 2,
                                "prompt_token_ids": [r.randrange(50000) for _ in range(60 + 20 * k)],
                                "token_ids": [r.randrange(50000) for _ in range(12)], "fin_raison": "stop"}) + "\n")
PYEOF
touch "$W/faux-echec-aot"   # le 1er démarrage du service « video » 0 plante comme le 09/11 (faux vLLM)
bash "$DEPOT/pod/reperage-gel-h100-mac.sh" --a-sec "$W" --nom reperage-gel --periode 5 \
  --envoyer "$BASE/enregistrement.jsonl=seance/rejeu/conversations.jsonl" &
principal=$!
(   # la coupure : 30 s après le début du premier palier du MTP seul, pendant COUPURE_S secondes
  until [ -f "$W/seance/m2-mtp/grille.txt" ]; do sleep 2; done
  sleep 30; date +%s > "$BASE/coupure-debut"; touch "$COUPURE"; echo "== coupure SSH simulée ($COUPURE_S s)"
  sleep "$COUPURE_S"; rm -f "$COUPURE"; date +%s > "$BASE/coupure-fin"; echo "== fin de la coupure"
) &
wait "$principal"
wait "$!" 2>/dev/null
kill "$faux_robot" 2>/dev/null
tuer_arbre_a_sec() { local p; for p in $(pgrep -P "$1" 2>/dev/null); do tuer_arbre_a_sec "$p"; done; kill "$1" 2>/dev/null; }
for f in minuterie.pid mcp.pid; do [ -f "$W/$f" ] && tuer_arbre_a_sec "$(cat "$W/$f")"; done   # l'arbre : le serveur MCP est un enfant
pkill -f "charge.faux_agent" 2>/dev/null

python3 - "$BASE" <<'EOF'
import json, os, sys
base = sys.argv[1]; W = os.path.join(base, "machine"); S = os.path.join(W, "seance"); M = os.path.join(base, "mac")
lire = lambda *p: open(os.path.join(*p)).read()
args = lire(base, "faux-args.log")
journal = lire(S, "seance.log")
r = json.load(open(os.path.join(M, "reperage-gel", "resume.json")))
ok = []
def c(v, t): ok.append(bool(v)); print(("  OK    " if v else "  ÉCHEC ") + t)
def regle(m, grille):
    """L'ordre joué (grille.txt) suit la règle d'arrêt du § 16.4 bis ; rend (respectée, sens, ordre)."""
    g = [int(x) for x in grille.split(":")[1].split(",")]
    o = [(int(a), e) for a, _, e in (l.split() for l in open(os.path.join(S, m, "grille.txt")) if l.strip())]
    premiers, i = [], 0
    while i < len(o) and (not premiers or o[i][0] not in [x for x, _ in premiers]):
        premiers.append(o[i]); i += 1
    reprises = o[i:]
    attendu = [g[1]]
    e = dict(premiers)
    if e.get(g[1]) == "rejete":
        attendu.append(g[0]); sens = "descend"
    else:
        sens = "monte"
        for d in g[2:]:
            attendu.append(d)
            if e.get(d) == "rejete":
                break
    juste = [x for x, _ in premiers] == attendu and all(e.get(x) == "instrument" for x, _ in reprises)
    return juste, sens, o
print("\nCONTRÔLE DE LA RÉPÉTITION À SEC DU REPÉRAGE AVANT LE GEL (§ 16.4, étapes 1 à 6 ; grilles du § 16.4 bis)")
c(r["manifeste"]["conforme"], "manifeste : machine conforme")
c("minuterie lancée (300 min)" in journal, "minuterie lancée pour 5 h")
c("réglages écrits dans" in journal and "GRILLE_MTP=grille:30,40,60,240,300" in journal, "réglages et grilles dans reglages.env et l'en-tête du journal")
serve = [l for l in args.splitlines() if l.startswith("vllm serve google/gemma-4-31B-it ")]
mm = '--limit-mm-per-prompt {"image":0,"audio":0,"video":0}'
drop = '"disable_eagle_block_drop":true'
c(len(serve) == 6 and all(mm in l and "--max-num-seqs 64" in l and "outils_figes.jinja" in l and "--kv-offloading-size 400" in l
                          and "kv-cache-dtype" not in l for l in serve),
  f"{len(serve)} démarrages (moteur planté puis relancé, MTP seul, option, cumul, qualité) : gabarit, hôte, 4096 × 64, « video » 0, sans FP8")
c(['"method":"mtp"' in l for l in serve] == [False, False, True, True, True, True] and drop in serve[3] and drop not in serve[2],
  "MTP seul (étape 2), puis l'option (étape 3), puis le meilleur service (étapes 4 et 5)")
c("étape 1 : capacité des robots contre 1,3 × (" in journal and 'robot : {"modele": "openai/gpt-6-luna"' in journal, "étape 1 : capacité des robots et empreinte")
q0 = json.load(open(os.path.join(S, "m1-moteur", "qualite", "rapport-calme.json")))
c(q0["conversations"] == 12 and "pass_4" in q0, f"étape 0 : qualité au calme du moteur, la référence de (c) : {q0['reussite']['total']}")
G = {"m2-mtp": "grille:30,40,60,240,300", "m3-sansdrop": "grille:40,240,260,280,300"}
sens = {}
for m, g in G.items():
    juste, s_, o = regle(m, g)
    sens[m] = s_
    c(juste, f"{m} : la règle d'arrêt est suivie ({s_}) : {o}")
c(set(sens.values()) == {"monte", "descend"}, f"une grille monte, une descend : {sens}")
dec = json.load(open(os.path.join(S, "decisions.json")))
c("D1, disable_eagle_block_drop" in journal and journal.index("D1, disable") < journal.index("marche 4 (cumul) : service"),
  f"D1 écrite à la fin de l'étape 3, avant l'étape 4 : {dec['D1']['retenu']} ({'; '.join(dec['D1']['raisons'])[:100]})")
c((drop in serve[4]) == dec["D1"]["retenu"] and (drop in serve[5]) == dec["D1"]["retenu"], "les étapes 4 et 5 sont servies selon D1")
g4 = "grille:40,240,260,280,300" if dec["D1"]["retenu"] else "grille:30,40,60,240,300"
juste, s4, o4 = regle("m4-cumul", g4)
c(juste, f"m4-cumul : la règle d'arrêt est suivie ({s4}) : {o4}")
F = os.path.join(S, "m4-cumul")
def tete(p):
    for l in open(p):
        d = json.loads(l)
        if d.get("type") == "seance":
            return d
vs, va = (tete(os.path.join(F, x, "journal.jsonl"))["banc"]["variante"] for x in ("w3-sans", "w3-avec"))
c(vs == [] and va == ["calcule", "court", "parallele"] and journal.index("W3 avec la variante") < journal.index("marche 4 (cumul)") + 10**9,
  f"étape 4 : W3 sans {vs} puis avec {va}, avant la grille du cumul")
p_cumul = [d for d in os.listdir(F) if d.startswith("p")]
c(p_cumul and all(tete(os.path.join(F, d, "journal.jsonl"))["banc"]["variante"] == va for d in p_cumul), "étape 4 : la grille du cumul jouée avec la variante")
c("D2 provisoire (conditions a et b)" in journal, f"D2 provisoire écrite à la fin de l'étape 4 : {dec['D2_provisoire']['retenue']}")
qf = json.load(open(os.path.join(S, "qualite-finale.json")))
c("par_scenario_candidat" in qf and qf.get("taches_communes", 0) >= 1, f"étape 5 : qualité de la configuration retenue contre le moteur : {qf.get('ecart_points')} points")
c(os.path.exists(os.path.join(S, "rejeu", "marges-sansdrop.json")) and os.path.exists(os.path.join(S, "rejeu", "marges-temoin.json"))
  and journal.index("rejeu « sansdrop »") < journal.index("rejeu « temoin »"),
  "rejeux sous le moteur : l'option (étape 3), puis le bras témoin (étape 6)")
c("CONFIGURATION À FIGER : MTP" in journal, "configuration à figer écrite")
c(os.path.exists(os.path.join(M, "reperage-gel-copie-verifiee.json")) and "destruction SIMULÉE" in lire(M, "reperage-gel.log"), "copie finale vérifiée, puis destruction")
debut, fin = int(lire(base, "coupure-debut")), int(lire(base, "coupure-fin"))
c(fin - debut >= 0 and "a disparu" not in lire(M, "reperage-gel.log"), f"coupure SSH de {fin - debut} s : le suivi a continué")
for m in ("m2-mtp", "m3-sansdrop"):
    for p in sorted(x for x in os.listdir(os.path.join(S, m)) if x.startswith("p")):
        cle = f"{m}/{p}"
        machine = open(os.path.join(S, cle, "journal.jsonl"), "rb").read()
        flux_p = os.path.join(M, "reperage-gel.flux", "seance", cle, "journal.jsonl")
        flux = open(flux_p, "rb").read() if os.path.exists(flux_p) else None
        copie = open(os.path.join(M, "reperage-gel", cle, "journal.jsonl"), "rb").read()
        c(copie == machine and (flux is None or flux == machine), f"{cle} : copie finale identique{'' if flux is None else ', flux continu identique'} ({len(machine)} octets)")
print(open(os.path.join(M, "reperage-gel", "resume.txt")).read())
print("RÉSULTAT :", "réussi" if all(ok) else "ÉCHEC", "·", base)
sys.exit(0 if all(ok) else 1)
EOF
