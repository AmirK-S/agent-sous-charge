#!/usr/bin/env bash
# Répétition à sec de la séance d'après (marches 5 à 7 de Gemma), de bout en bout, sur le Mac : les commandes exactes
# (pod/marches2-h100-mac.sh → pod/essai-h100-mac.sh, pod/marches2-h100.sh, pod/marches-commun.sh, servir-gemma*.sh)
# avec le faux vLLM (accepte --limit-mm-per-prompt, --kv-cache-dtype, --speculative-config, /tokenize,
# /v1/completions en identifiants, return_token_ids), un faux point d'API pour la capacité des robots, un faux outil de
# rejeu à l'interface d'E3 (pod/a-sec-h100/faux_rejeu.py, qui vérifie le format de l'enregistrement), robots scriptés
# sauf 1 conversation de robot IA par calme et par marche, minuterie en simulation (5 h 30), copie locale, destruction
# simulée. Sans FP8 (JOUER_FP8=0, défaut depuis le 10/11) : le MTP sur le moteur, dont un palier sature (240/min) :
# le moteur de charge saute le suivant. ninja n'existe pas sur le Mac : seule l'étape « ninja » le rend trouvable. Coupure SSH de
# COUPURE_S secondes (120) en pleine marche « moteur » : 0 perte.
#   bash pod/marches2-h100-a-sec.sh          # environ 40 minutes ; code 0 = tout passe
set -uo pipefail
DEPOT="$(cd "$(dirname "$0")/.." && pwd)"
# shellcheck source=verrou-a-sec.sh
source "$DEPOT/pod/verrou-a-sec.sh"; prendre_verrou_a_sec marches2-h100-a-sec   # une seule répétition à la fois (mêmes ports)
BASE="$HOME/.cache/agent-sous-charge/a-sec-marches2/$(date +%Y%m%d-%H%M%S)"
W="$BASE/machine"
mkdir -p "$W/venv/bin"
for o in vllm hf nsys; do ln -sf "$DEPOT/pod/a-sec-h100/$o" "$W/venv/bin/$o"; done
printf 'export PATH="%s/venv/bin:$PATH"\n' "$W" > "$W/venv/bin/activate"

GIO=1073741824
VTAU="$HOME/.cache/agent-sous-charge/venv-tau"
export A_SEC=1 W VTAU ROBOT=scripte ROBOTS_IA=1 CARTE=simulee BENCH_S=10
export FAUX_DEPOT="$W/agent-sous-charge" FAUX_ARGS="$BASE/faux-args.log" DEST="$BASE/mac" PY_MAC=python3
export SHM_LIBRE_OCTETS=$((450 * GIO)) MEMOIRE_OCTETS=$((684 * GIO))
export DEBITS_BASE=20 DEBITS_MOTEUR=20 DEBITS_MTP="40,240,300"
export N_ENREGISTRE=12 N_CALME_FP8=10 CONCURRENCE_CALME=4 N_ACCORD=50 FAUX_ECHEC_ARGS='"video":0'
export CAPACITE_PALIERS="5:10,10:10" CAPACITE_URL="http://127.0.0.1:8399/v1/chat/completions"
# le VRAI outil de rejeu d'E3 (outils/rejeu_force.py, copié avec le dépôt), avec un faux module vllm qui refuse tout
# paramètre inconnu de vLLM 0.32.0 : un raté d'interface (nom de configuration, format) se voit à sec
export REJEU_PYTHON="$DEPOT/pod/a-sec-h100/python-rejeu" FAUX_VLLM_JOURNAL="$BASE/faux-vllm-hors-ligne.log"
export CHAUFFE_MIN_S=20 CHAUFFE_MAX_S=30 STABILITE_S=20 FENETRE_S="${FENETRE_S:-90}" VIDAGE_MAX_S=120
export FACTEUR_REFLEXION=0.12 N_CALME=20
export COUPURE="$BASE/coupure" LENTEUR_S="${LENTEUR_S:-1}"
COUPURE_S="${COUPURE_S:-120}"
echo "Répétition à sec de la séance d'après · sortie $BASE"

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
bash "$DEPOT/pod/marches2-h100-mac.sh" --a-sec "$W" --nom marches2 --periode 5 \
  --envoyer "$BASE/enregistrement.jsonl=seance/rejeu/conversations.jsonl" &
principal=$!
(   # la coupure : 30 s après le début du journal de la marche « moteur », pendant COUPURE_S secondes
  until [ -f "$W/seance/m2-moteur/journal.jsonl" ]; do sleep 2; done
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
r = json.load(open(os.path.join(M, "marches2", "resume.json")))
ok = []
def c(v, t): ok.append(bool(v)); print(("  OK    " if v else "  ÉCHEC ") + t)
print("\nCONTRÔLE DE LA RÉPÉTITION À SEC DE LA SÉANCE D'APRÈS")
c(r["manifeste"]["conforme"], "manifeste : machine conforme")
c("minuterie lancée (340 min)" in journal, "minuterie lancée pour 5 h 40")
c("réglages écrits dans" in journal and "DEBITS_MTP=40,240,300" in journal and "JOUER_FP8=0" in journal and os.path.exists(os.path.join(S, "reglages.env")),
  "réglages de la séance écrits dans reglages.env et dans l'en-tête du journal")
c(journal.count("début de marches2") == 1, "une seule séance lancée")
c("hf download google/gemma-4-31B-it-assistant --revision 627c5ec1458b9086b841a91e0512fd31fd2fbbf1" in args,
  "tête MTP téléchargée à la révision épinglée")
serve_tous = [l for l in args.splitlines() if l.startswith("vllm serve google/gemma-4-31B-it ")]
mm = '--limit-mm-per-prompt {"image":0,"audio":0,"video":0}'
# le 1er service « video » 0 a planté (faux graphe AOT périmé) : on garde les services qui ont servi
serve = [serve_tous[0]] + serve_tous[2:]
tpl = lambda l: l.split("--chat-template ")[-1].split()[0]
c(len(serve_tous) == 4 and mm in serve_tous[1] and all(tpl(l).endswith("outils_figes.jinja") and "--kv-offloading-size 400 --kv-offloading-backend native" in l
                          and "--enable-prompt-tokens-details" in l and "842da3794eaa0b77d5f08bae87a17459d91ff475" in l for l in serve),
  f"{len(serve_tous)} démarrages (base, moteur planté puis relancé, MTP) : gabarit, hôte à 400 Gio, épinglés")
c(all("--chat-template-content-format string" in l for l in serve), "gabarit figé servi en format de contenu « string » (sinon vLLM ne coupe pas au bloc session)")
c("préfixe partagé 5589 tokens" in journal and "ARRÊT" not in journal, "contrôle du préfixe à la base, avant tout palier : tenu")
c(all("--max-num-batched-tokens 4096 --max-num-seqs 64" in l for l in serve), "réglage 4096 × 64 partout (E3 v11)")
c([mm in l for l in serve] == [False, True, True] and not any("FLASH_ATTN" in l for l in serve),
  "moteur « video » 0 aux marches 2 à 4 (E3 v11)")
c("cache de compilation AOT vidé avant la marche 2" in journal and "relance sans cache de compilation (VLLM_DISABLE_COMPILE_CACHE=1)" in journal
  and "repli sur la variante" not in journal, "cache AOT vidé avant la marche 2 ; après l'échec, relance sans cache, qui démarre (pas besoin du repli)")
c(not any("--kv-cache-dtype" in l for l in serve) and "marche 3 (FP8) non jouée" in journal and not os.path.exists(os.path.join(S, "m3-fp8")),
  "pas de FP8 (JOUER_FP8=0) : le MTP se joue sur le moteur")
spec = '--speculative-config {"method":"mtp","model":"google/gemma-4-31B-it-assistant","revision":"627c5ec1458b9086b841a91e0512fd31fd2fbbf1","num_speculative_tokens":3}'
c([spec in l for l in serve] == [False, False, True], "MTP (configuration exacte du plan) à la marche 4 seulement")
c(r["hote"]["mode"] == "natif" and "hôte à 400 Gio : mémoire du conteneur 684 Gio (> 500 Gio)" in journal and "420 Gio" in r["hote"]["raison"],
  f"hôte choisi par la mémoire (E3 v9) et journalisé ; place de l'hôte : {r['hote']['raison']}")
cap = json.load(open(os.path.join(S, "capacite-robots.json")))
c(cap["essais"] and cap["essais"][0]["fournisseur"] == "openai" and all(p["reussis"] == p["envoyes"] > 0 for p in cap["essais"][0]["paliers"]),
  f"capacité des robots mesurée pendant le démarrage : {[(p['debit_demande_s'], p['reussis'], p['envoyes']) for p in cap['essais'][0]['paliers']]}")
rc = json.load(open(os.path.join(S, "robots-choisis.json")))
c(set(rc) == {"20", "40,240,300"}, f"robots choisis par palier, règle écrite d'avance : {rc}")
c("base : enregistrement réutilisé : 120 appels" in journal and "envoyé : " in lire(M, "marches2.log"),
  "enregistrement réutilisé : envoyé par --envoyer (empreinte vérifiée), pas refait à la base")
hl = open(os.path.join(base, "faux-vllm-hors-ligne.log")).read().splitlines()
c("ninja : " in journal and "rejeu : ninja trouvé" in journal and os.path.islink(os.path.join(W, "venv", "bin", "ninja")),
  "ninja installé dans le venv par l'étape « ninja », trouvé dans l'environnement exact du rejeu (le faux vLLM l'exige comme le vrai)")
c(not os.path.exists(os.path.join(S, "rejeu", "base-a.jsonl")), "sans FP8, pas de rejeu du FP8 contre la base")
mg = json.load(open(os.path.join(S, "rejeu", "marges-mtp.json")))
c(os.path.exists(os.path.join(S, "rejeu", "mtp-tokens.jsonl")) and len(hl) == 1 and "'video': 0" in hl[0] and "kv_cache_dtype" not in hl[0]
  and "rejouer --config moteur" in journal and "preuve du MTP :" in journal,
  f"la preuve du MTP sous le moteur (vers-rejeu, rejouer --config moteur, marges), vrai outil d'E3 : {json.dumps(mg, ensure_ascii=False)[:100]}")
t = json.load(open(os.path.join(S, "m2-moteur", "accord-temoin.json")))
c(t["appels"] == 50, f"témoin sur le moteur (même accord, autre ordre) : {t}")
ac = json.load(open(os.path.join(S, "m4-mtp", "accord.json")))
c(ac["appels"] == 50 and ac["identiques"] == 1.0 and "accord glouton contre m2-moteur" in journal, f"accord glouton MTP contre le moteur : {ac}")
c(os.path.exists(os.path.join(S, "m4-mtp", "spec.json")), "acceptation du MTP relevée dans /metrics (avant et après les paliers)")
c(os.path.exists(os.path.join(S, "m2-moteur", "sante.json")), "santé du moteur")
attendus = {"m1-base": [20], "m2-moteur": [20], "m4-mtp": [40, 240]}
for cle, d in attendus.items():
    m = r["marches"][cle]
    c(m and [p["debit_par_min"] for p in m["paliers"]] == d, f"{cle} : paliers {[(p['debit_par_min'], p['tour_p95_s']) for p in (m or {}).get('paliers', [])]}")
c("paliers sautés 300" in r["marches"]["m4-mtp"]["arret"], f"arrêt anticipé : {r['marches']['m4-mtp']['arret']}")
c(os.path.exists(os.path.join(M, "marches2-copie-verifiee.json")), "copie finale vérifiée avant la destruction")
c("destruction SIMULÉE" in lire(M, "marches2.log"), "destruction demandée après la copie vérifiée")
debut, fin = int(lire(base, "coupure-debut")), int(lire(base, "coupure-fin"))
c(fin - debut >= 0 and "a disparu" not in lire(M, "marches2.log"), f"coupure SSH de {fin - debut} s : le suivi a continué")
for cle in list(attendus):
    machine = open(os.path.join(S, cle, "journal.jsonl"), "rb").read()
    flux = open(os.path.join(M, "marches2.flux", "seance", cle, "journal.jsonl"), "rb").read()
    copie = open(os.path.join(M, "marches2", cle, "journal.jsonl"), "rb").read()
    c(flux == machine and copie == machine, f"{cle} : flux continu et copie finale identiques ({len(machine)} octets)")
c(open(os.path.join(M, "marches2", "rejeu", "conversations.jsonl"), "rb").read() == open(os.path.join(S, "rejeu", "conversations.jsonl"), "rb").read(),
  "enregistrement des tokens présent dans la copie finale")
T = [json.loads(l) for l in open(os.path.join(S, "conversations-texte.jsonl"))]
brut = open(os.path.join(S, "conversations-texte.jsonl")).read()
c(T and all(t["messages"] and t["messages"][0]["role"] != "system" and "verdict" in t for t in T) and "sk-or" not in brut
  and "Bearer" not in brut and all(t["graves"] for t in T if t["graves"]),
  f"texte de l'échantillon (2 % par graine et toutes les actions graves) : {len(T)} conversations, avec verdict, sans message système ni clé")
c(open(os.path.join(M, "marches2", "conversations-texte.jsonl"), "rb").read() == brut.encode(), "texte copié à l'identique")
cout = 0.0
for d, _, fs in os.walk(S):
    for f in fs:
        if f == "journal.jsonl":
            for l in open(os.path.join(d, f)):
                x = json.loads(l)
                if x.get("type") == "robot" and x.get("cout_usd"):
                    cout += x["cout_usd"]
c(cout < 0.05, f"dépense OpenRouter de la répétition : {cout:.4f} $")
print(open(os.path.join(M, "marches2", "resume.txt")).read())
print("RÉSULTAT :", "réussi" if all(ok) else "ÉCHEC", "·", base)
sys.exit(0 if all(ok) else 1)
EOF
