#!/usr/bin/env bash
# Répétition à sec du rejeu sans robots (banc/plan-optimisation.md § 1.2 et § 1.4) : le VRAI enregistrement d'avant gel
# (200 conversations, 1 482 appels en tokens) et le journal de sa séance (mots, latences des robots), rejoués par
# charge.moteur --rejeu contre le faux agent (/v1/completions en flux, prompt en tokens, file et cache de la fausse
# carte), en fcfs puis avec la priorité par échéance (--politique priority). Contrôles : la forme rejouée (appels par
# tour, tokens générés, prompt), le sel juste après le préfixe commun, le calendrier de Poisson des robots (mêmes
# intervalles, mêmes tâches que la graine), le cache jamais servi au-delà du préfixe au premier appel, l'analyse des
# paliers robots sur le même journal, la priorité transmise.
#   bash pod/rejeu-a-sec.sh          # environ 8 minutes ; code 0 = tout passe
set -uo pipefail
DEPOT="$(cd "$(dirname "$0")/.." && pwd)"
# shellcheck source=verrou-a-sec.sh
source "$DEPOT/pod/verrou-a-sec.sh"; prendre_verrou_a_sec rejeu-a-sec
SEANCES="$HOME/.cache/agent-sous-charge/seances/reperage-gel-h100-20261110-1306"
ENREG="${ENREGISTREMENT:-$SEANCES/rejeu/conversations.jsonl}"
JOURNAL_ENREG="${JOURNAL_ENREGISTREMENT:-$SEANCES/m1-moteur/enregistrement/journal.jsonl}"
[ -s "$ENREG" ] || { echo "enregistrement absent : $ENREG"; exit 3; }
BASE="$HOME/.cache/agent-sous-charge/a-sec-rejeu/$(date +%Y%m%d-%H%M%S)"
mkdir -p "$BASE"
PY="$HOME/.cache/agent-sous-charge/venv-tau/bin/python"
echo "Répétition à sec du rejeu sans robots · sortie $BASE"
servir() {   # servir <port> <politique> <journal des requêtes>
  (cd "$DEPOT" && exec "$PY" -m charge.faux_agent --port "$1" --vitesse 6 --max-seqs 64 --kv-tokens 2000000 --nom gemma \
     --politique "$2" --journal-requetes "$3") > "$BASE/faux-$1.log" 2>&1 &
  echo $!
}
attendre() { for _ in $(seq 100); do curl -s -o /dev/null "http://127.0.0.1:$1/health" && return 0; sleep 0.2; done; return 1; }
jouer() {   # jouer <nom> <port> [options…]
  local nom="$1" port="$2"; shift 2
  (cd "$DEPOT" && "$PY" -m charge.moteur --rejeu "$ENREG" --rejeu-journal "$JOURNAL_ENREG" --url "http://127.0.0.1:$port" \
     --modele gemma --paliers 20 --chauffe-min-s 60 --chauffe-max-s 60 --fenetre-s 120 --vidage-max-s 240 \
     --facteur-reflexion 0.15 --graine 2026 --traces non --carte simulee --sortie "$BASE/$nom" "$@") > "$BASE/$nom.log" 2>&1
  (cd "$DEPOT" && "$PY" -m charge.analyse "$BASE/$nom/journal.jsonl" > "$BASE/$nom/rapport.txt" 2>&1; \
   "$PY" -c "import json, sys; from charge import analyse; json.dump(analyse.analyser(sys.argv[1]), open(sys.argv[2], 'w'), ensure_ascii=False, indent=1)" \
     "$BASE/$nom/journal.jsonl" "$BASE/$nom/rapport.json")
}
P1=$(servir 8471 fcfs "$BASE/requetes-fcfs.jsonl"); attendre 8471 || { echo "faux agent muet"; kill "$P1"; exit 1; }
jouer fcfs 8471
kill "$P1" 2>/dev/null
P2=$(servir 8472 priority "$BASE/requetes-priorite.jsonl"); attendre 8472 || { echo "faux agent muet"; kill "$P2"; exit 1; }
jouer priorite 8472 --priorite
kill "$P2" 2>/dev/null

cd "$DEPOT" && "$PY" - "$BASE" "$ENREG" <<'CONTROLE'
import collections, json, os, statistics, sys
from charge import calendrier as cal, rejeu as rj
base, enreg = sys.argv[1:]
ok = []
def c(v, t): ok.append(bool(v)); print(("  OK    " if v else "  ÉCHEC ") + t)
R = rj.Reservoir(enreg)
print("\nCONTRÔLE DE LA RÉPÉTITION À SEC DU REJEU SANS ROBOTS")
print("  enregistrement :", json.dumps(R.resume(), ensure_ascii=False))
c(R.prefixe == 5578 and len(R.convs) == 200, f"enregistrement d'avant gel : {len(R.convs)} conversations, préfixe commun {R.prefixe} tokens")
for nom, req in (("fcfs", "requetes-fcfs.jsonl"), ("priorite", "requetes-priorite.jsonl")):
    L = [json.loads(l) for l in open(os.path.join(base, nom, "journal.jsonl"))]
    Q = [json.loads(l) for l in open(os.path.join(base, req))]
    tete = next(l for l in L if l["type"] == "seance")
    ch = tete["robot"]["sel_chiffres"]
    rap = json.load(open(os.path.join(base, nom, "rapport.json")))["paliers"][0]
    appels = [l for l in L if l["type"] == "appel" and l["statut"] == "ok"]
    tours = [l for l in L if l["type"] == "tour" and l["resultat"] == "ok"]
    c(tete["robot"]["type"] == "rejeu" and tete["robot"]["mots"] and tete["robot"]["latences_robot"] > 500,
      f"{nom} : en-tête du rejeu (mots et {tete['robot']['latences_robot']} latences de robots du journal enregistré, médiane {tete['robot']['latence_mediane_s']} s)")
    c(all(q["prompt"][R.prefixe:R.prefixe + 7] and all(t in ch for t in q["prompt"][R.prefixe:R.prefixe + 7]) for q in Q),
      f"{nom} : le sel de sept chiffres juste après le préfixe commun, sur les {len(Q)} requêtes (base {tete['robot']['sel_base']})")
    c(all(q["max_tokens"] == q["min_tokens"] and q["ignore_eos"] is True and q["temperature"] == 0.0 for q in Q),
      f"{nom} : max_tokens = min_tokens, ignore_eos, température 0")
    # le travail rejoué, au token près : chaque appel a la longueur de sortie et le prompt (plus le sel) enregistrés
    source = {l["conv"]: l["source"] for l in L if l["type"] == "conversation"}
    exacts = 0
    for x in appels:
        rec = R.convs[source[x["conv"]]]["tours"][x["tour"]][x["rang"]]
        exacts += x["generes"] == len(rec["token_ids"]) and x["tokens_entree"] == len(rec["prompt_token_ids"]) + 7
    apt = statistics.mean(t["appels"] for t in tours); gen = statistics.mean(a["generes"] for a in appels)
    ent = statistics.mean(a["tokens_entree"] for a in appels)
    c(exacts == len(appels) and len(appels) > 50,
      f"{nom} : le travail au token près sur les {len(appels)} appels (sortie et prompt enregistrés, plus 7 tokens de sel) ; "
      f"{apt:.3f} appels par tour, {gen:.1f} tokens générés, {ent:.0f} tokens d'entrée (sous les robots : 2,07, 51,2, 6 286)")
    premiers = [a for a in appels if a["tour"] == 0 and a["rang"] == 0]
    c(premiers and max(a["tokens_cache"] for a in premiers) <= R.prefixe and rap["conditions"]["cache_au_dela"],
      f"{nom} : premier appel jamais servi au-delà du préfixe ({max(a['tokens_cache'] for a in premiers)} tokens au plus) ; condition § 7.9 tenue")
    # le calendrier : les intervalles et les tâches de la graine des robots
    prevues = sorted((l for l in L if l["type"] == "prevue"), key=lambda l: l["numero"])
    t = cal.Tirages(2026, R.taches_par_scenario())
    attendu = [t.client_suivant() for _ in prevues]
    t2 = cal.Tirages(2026, R.taches_par_scenario())
    ecarts = [round(b["prevu"] - a["prevu"], 3) for a, b in zip(prevues, prevues[1:])]
    attendus = [round(t2.intervalle(20.0), 3) for _ in prevues][1:]
    c([p["tache"] for p in prevues] == [x[2] for x in attendu] and max(abs(a - b) for a, b in zip(ecarts, attendus)) <= 0.002,
      f"{nom} : le calendrier de Poisson des robots (graine 2026, 20/min) : {len(prevues)} arrivées, mêmes tâches et mêmes intervalles")
    c(rap["conditions"]["robots_a_l_heure"] and rap["generateur"]["robots_a_l_heure"]["sans_objet_rejeu"] and "tour_p95" in rap["conditions"],
      f"{nom} : la même analyse que les paliers robots (tour p95 {rap['tours']['p95_s']} s, premier token p99 {rap['premier_token']['p99_observe_s']} s, {rap['clients']} clients, valide {rap['valide']}) ; § 7.10 sans objet")
    if nom == "priorite":
        prevu_tour = {(l["conv"], l["tour"]): l["prevu"] for l in L if l["type"] == "tour"}
        c(all(isinstance(q["priority"], int) for q in Q), "priorite : priority transmise à chaque requête (échéance du tour, en ms)")
        bons = sum(1 for a in appels if (a["conv"], a["tour"]) in prevu_tour)
        c(bons == len(appels), "priorite : chaque appel rattaché à son tour")
    else:
        c(all(q.get("priority") is None for q in Q), "fcfs : pas de priority (le serveur sans --scheduling-policy priority la refuserait)")
print("RÉSULTAT :", "réussi" if all(ok) else "ÉCHEC", "·", base)
sys.exit(0 if all(ok) else 1)
CONTROLE
