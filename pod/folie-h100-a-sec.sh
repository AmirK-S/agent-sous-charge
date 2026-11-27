#!/usr/bin/env bash
# Répétition à sec de la séance « folie » (une machine, ROLE=folie), de bout en bout, sur le Mac : pod/folie-h100-mac.sh
# → pod/essai-h100-mac.sh → pod/r1-h100.sh, faux vLLM (le 26B et le 31B), faux hf, faux nsys, faux python de la machine,
# VRAI enregistrement d'avant gel, journal de sa séance et qualité de la finale du 31B (331/360), vrai banc d'E1 (robots
# scriptés, un robot IA par passage), vrai outil de rejeu forcé (faux module vllm). Deux séances :
#   1. complète : minuterie de 6 h, estimations × 0,02 : toutes les priorités jouées ; le 26B monte de 20/min × 1,5 ;
#   2. coupée : minuterie courte, estimations × 0,1 : les étapes sautées sont la fin des priorités.
# VARIANTE=252 : une machine de 252 Gio par le lanceur ordinaire : l'hôte choisi sur la mesure (150 Gio), la séance
# complète seule.
#   bash pod/folie-h100-a-sec.sh          # environ 45 minutes ; code 0 = tout passe
#   VARIANTE=252 bash pod/folie-h100-a-sec.sh
set -uo pipefail
DEPOT="$(cd "$(dirname "$0")/.." && pwd)"
# shellcheck source=verrou-a-sec.sh
source "$DEPOT/pod/verrou-a-sec.sh"; prendre_verrou_a_sec folie-h100-a-sec
BASE="$HOME/.cache/agent-sous-charge/a-sec-folie/$(date +%Y%m%d-%H%M%S)"
machine() {
  mkdir -p "$1/venv/bin"
  for o in vllm hf nsys ncu ninja; do ln -sf "$DEPOT/pod/a-sec-h100/$o" "$1/venv/bin/$o"; done
  ln -sf "$DEPOT/pod/a-sec-h100/python-r1" "$1/venv/bin/python"
  printf 'export PATH="%s/venv/bin:$PATH"\n' "$1" > "$1/venv/bin/activate"
}
GIO=1073741824
VTAU="$HOME/.cache/agent-sous-charge/venv-tau"
export A_SEC=1 VTAU ROBOT=scripte ROBOTS_IA=1 CARTE=simulee BENCH_S=5 PY_MAC=python3 FAUX_DEPOT="$DEPOT"
export FAUX_ARGS="$BASE/faux-args.log" VLLM_CACHE_ROOT="$BASE/vllm-cache" DEST="$BASE/mac"
VARIANTE="${VARIANTE:-}"
LANCEUR=folie-h100-mac.sh; export HOTE_ATTENDU=400 NOM_31B_ATTENDU=finale-place-fp8
export SHM_LIBRE_OCTETS=$((450 * GIO)) MEMOIRE_OCTETS=$((684 * GIO))
if [ "$VARIANTE" = 252 ]; then   # 257 963 Mo annoncés par Vast, environ 251,9 Gio de conteneur
  # par le lanceur ordinaire : l'hôte choisi sur la mémoire mesurée (11/11)
  HOTE_ATTENDU=150; NOM_31B_ATTENDU=finale-place-fp8-hote150; MEMOIRE_OCTETS=$((251 * GIO))
fi
# la montée du 26B : 60/min et des fenêtres de 120 s (assez d'appels pour certifier le premier token p99 : 459 au moins),
# le faux agent tient vers 40 à 60/min et sature avant 240 : la montée s'arrête au premier rejeté
export DEBIT_26_DEPART=60 PAS_26=1.5 MAX_PALIERS_26=4 DEBITS_FLUX_26="60 90 135 202 40" DEBITS_COURT_31="20,30"
export SEUIL_API_MIN=10   # à sec, la limite du faux agent dépasse 10/min : l'étape « deux serveurs d'API » est jouée
export FENETRE_COURT_S=45 CHAUFFE_MAX_COURT_S=30 N_QUALITE_26=8 N_QUALITE_FP8=6 N_ACCORD=50
export CHAUFFE_MIN_S=45 CHAUFFE_MAX_S=60 STABILITE_S=20 FENETRE_S=120 VIDAGE_MAX_S=120 FACTEUR_REFLEXION=0.15
export CONCURRENCE_CALME=4 NSYS_ATTENTE_S=30 NSYS_DUREE_S=5
export REJEU_PYTHON="$DEPOT/pod/a-sec-h100/python-rejeu" FAUX_VLLM_JOURNAL="$BASE/faux-vllm-hors-ligne.log" LENTEUR_S=1
mkdir -p "$DEST"
echo "Répétition à sec de la séance folie · sortie $BASE"
seance() {   # seance <nom> <variables…>
  local nom="$1"; shift
  local W="$BASE/machine-$nom"; machine "$W"
  echo "== séance $nom ($*)"
  env "$@" bash "$DEPOT/pod/$LANCEUR" --a-sec "$W" --nom "$nom" --periode 5 > "$BASE/$nom.log" 2>&1
  echo "code $?" >> "$BASE/$nom.log"
  for f in minuterie.pid mcp.pid; do [ -f "$W/$f" ] && kill "$(cat "$W/$f")" 2>/dev/null; done
}
seance complete R1R_ECHELLE=0.02
if [ "$VARIANTE" != 252 ]; then
# coupée : 30 min de minuterie, 2 de marge ; estimations × 0,5 (qualité 20 min, montée 20, FP8 15…) : la qualité et la
# montée tiennent, le FP8 du 26B n'a plus le temps, et tout ce qui suit est sauté
seance coupee R1R_ECHELLE=0.5 DUREE_MAX_MIN=30 MARGE_FIN_MIN=2
fi

python3 - "$BASE" <<'CONTROLE'
import json, os, re, sys
base = sys.argv[1]; M = os.path.join(base, "mac")
lire = lambda *p: open(os.path.join(*p), errors="replace").read()   # le journal du faux vLLM reçoit des écritures concurrentes
existe = lambda *p: os.path.exists(os.path.join(*p))
args = lire(base, "faux-args.log")
ok = []
def c(v, t): ok.append(bool(v)); print(("  OK    " if v else "  ÉCHEC ") + t)
PRIO = ["2a 26B : qualité au calme (8)", "2b 26B : paliers rejoués jusqu'à la limite", "2c 26B : FP8 du cache", "2d 26B : deux serveurs d'API",
        "3 31B : finale + place + FP8 du cache, qualité", "4a f1 : accords et rejeu forcé", "4b nsys sur la meilleure configuration"]
def tete(p):
    for l in open(p):
        d = json.loads(l)
        if d.get("type") == "seance":
            return d
print("\nCONTRÔLE DE LA RÉPÉTITION À SEC DE LA SÉANCE FOLIE")
H, N31 = os.environ["HOTE_ATTENDU"], os.environ["NOM_31B_ATTENDU"]
for nom in (("complete",) if H != "400" else ("complete", "coupee")):
    S = os.path.join(base, f"machine-{nom}", "seance"); j = lire(S, "seance.log")
    c("code 0" in lire(base, f"{nom}.log"), f"{nom} : le lanceur finit (code 0)")
    c(existe(M, f"{nom}-copie-verifiee.json") and "destruction SIMULÉE" in lire(M, f"{nom}.log"), f"{nom} : copie finale vérifiée, puis destruction")
    c("R1, machine folie" in j and "lien de l'hôte et mémoire" in j and j.index("lien de l'hôte et mémoire") < j.index("marche 1 ("),
      f"{nom} : (1) lien de l'hôte et mémoire, avant tout service")
    sautees = [l.strip() for l in open(os.path.join(S, "sautees.txt"))] if existe(S, "sautees.txt") else []
    if nom == "complete":
        c("minuterie lancée (360 min)" in j and not sautees, "complete : minuterie de 6 h, aucune étape sautée")
        c("téléchargement de google/gemma-4-26B-A4B-it @ 4d7ae4984b7db7de8f8457170b3f1a419ee76d52" in j
          and "tête MTP du 26B, google/gemma-4-26B-A4B-it-assistant @ 6e5aaaf4c42b98394530b8fda2e95cadd65c151c" in j
          and j.index("google/gemma-4-26B-A4B-it @") < j.index("téléchargement de google/gemma-4-31B-it @"),
          "complete : les poids du 26B et sa tête MTP au début, ceux du 31B à l'étape 3")
        sv = [l for l in args.splitlines() if l.startswith("vllm serve") and "/machine-complete/" in l]
        spec = lambda l: json.loads(l.split("--speculative-config ")[1].split(" --")[0]) if "--speculative-config" in l else None
        g26 = [l for l in sv if l.startswith("vllm serve google/gemma-4-26B-A4B-it ")]
        c(len(g26) >= 3 and all("4d7ae4984b7db7de8f8457170b3f1a419ee76d52" in l and "outils_figes" in l and "--quantization fp8" in l
                                and f"--kv-offloading-size {H}" in l and '"video":0' in l
                                and spec(l)["model"] == "google/gemma-4-26B-A4B-it-assistant" and spec(l)["disable_eagle_block_drop"] is True
                                for l in g26[:3])
          and all("--prefix-cache-retention-interval 32" in l for l in g26[:2]) and "--prefix-cache-retention-interval 128" in g26[2]
          and "--kv-cache-memory-bytes" in g26[1] and "kv-cache-dtype" not in g26[1]
          and "--kv-cache-dtype fp8" in g26[2] and "--kv-cache-memory-bytes" not in g26[2] and g26[2].rstrip().split("--gpu-memory-utilization ")[-1].split()[0] == "0.97",
          "complete : le 26B (révision, gabarit, FP8 en ligne, tête MTP du 26B, bloc gardé, rétention 32, hôte), puis la place maximale (mesurée sur sa propre configuration), "
          "puis + FP8 du cache avec la place mesurée par vLLM (--gpu-memory-utilization 0.97, jamais la taille du BF16) et la rétention à 128 (blocs du FP8)")
        l3 = next((l for l in j.splitlines() if "26B, g26-fp8 : place du cache :" in l), "")
        c("Available KV cache memory" in l3 and "26B, g26-place : place du cache" in j and not existe(S, "etapes", "m3.echec")
          and "relance en BF16" not in j,
          "complete : le 26B + FP8 du cache démarre (blocs de 128, rétention 128 ; sans repli en BF16) ; la place de chaque service au journal")
        c("choisi selon la mémoire mesurée" in j and f'"hote_gio": {H}' in j,
          f"complete : l'hôte choisi selon la mémoire du conteneur mesurée ({'684' if H == '400' else '251'} Gio : {H} Gio)")
        q = json.load(open(os.path.join(S, "m1-g26", "qualite", "rapport-calme.json")))
        qg = json.load(open(os.path.join(S, "qualite-g26.json")))
        c(q["conversations"] == 8 and qg.get("reference") == "331/360" and "pannes de format au calme" in j and qg.get("par_tache")
          and (qg.get("forme_26b") or {}).get("generes_par_appel"),
          f"complete : (2a) qualité du 26B au calme ({q['conversations']} ; 360 en vrai), appariée tâche par tâche contre {qg.get('reference')} du 31B, "
          f"forme naturelle {qg.get('forme_26b')}, pannes de format relevées")
        c(j.count("FP8 à la volée") >= 3, "complete : les lignes « Quantizing » du FP8 à la volée relevées à chaque service du 26B (experts)")
        g = [l.split() for l in open(os.path.join(S, "m2-g26-place", "grille.txt")) if l.strip()]
        d = [int(float(x[0])) for x in g]; e = [x[2] for x in g]
        monte = d[0] == 60 and all(b > a for a, b in zip(d, d[1:])) and all(x == "valide" for x in e[:-1]) and (e[-1] != "valide" or len(d) == 4)
        descend = d[0] == 60 and e[0] != "valide" and all(b < a for a, b in zip(d, d[1:]))
        c(monte and len(d) >= 2, f"complete : (2b) la montée du 26B depuis 60/min (190 en vrai), jusqu'au premier rejeté : {list(zip(d, e))}")
        c(existe(S, "fourchette-g26.txt") and existe(S, "m2-g26-place", "spec.json") and existe(S, "m2-g26-place", "limite.json"),
          f"complete : (2b) fourchette {lire(S, 'fourchette-g26.txt').strip()}, acceptation du MTP et limite écrites")
        for x in d:
            P_ = os.path.join(S, "m2-g26-place", f"p{x}")
            cp = json.load(open(os.path.join(P_, "cpu.json")))
            c(existe(P_, "metrics-fenetre-0-debut.prom") and existe(P_, "metrics-fenetre-0-fin.prom") and existe(P_, "vllm-releves.log")
              and cp.get("releves") and "generateur_moyen" in cp and "modele_moyen" in cp and "retard_envoi_p99_s" in cp and cp.get("forme"),
              f"complete : (2b) p{x} : /metrics de la fenêtre, lignes Deferred et KV fetch, CPU (générateur {cp.get('generateur_moyen')} %, service {cp.get('modele_moyen')} %), "
              f"retard d'envoi p99 {cp.get('retard_envoi_p99_s')} s, forme du travail")
        f = lire(S, "fourchette-g26.txt").strip().split(",")
        g3 = [int(float(l.split()[0])) for l in open(os.path.join(S, "m3-g26-fp8", "grille.txt")) if l.strip()]
        c(g3 == [int(x) for x in f], f"complete : (2c) le 26B + FP8 du cache rejoué à la fourchette {g3}")
        octets = lambda l: l.split("--kv-cache-memory-bytes ")[1].split()[0] if "--kv-cache-memory-bytes " in l else None
        c(len(g26) >= 4 and "--api-server-count 2" in g26[3] and octets(g26[3]) and octets(g26[3]) == octets(g26[1]) and existe(S, "m7-g26-api2", "grille.txt"),
          "complete : (2d) le meilleur palier et le suivant rejoués avec deux serveurs d'API")
        g31 = [l for l in sv if l.startswith("vllm serve google/gemma-4-31B-it ")]
        c(g31 and "--kv-cache-memory-bytes" not in g31[0] and "--gpu-memory-utilization 0.97" in g31[0] and "--kv-cache-dtype fp8" in g31[0]
          and not existe(S, "etapes", "m4.echec")
          and spec(g31[0]).get("disable_eagle_block_drop") is True
          and f"--kv-offloading-size {H}" in g31[0] and json.load(open(os.path.join(S, f"m4-{N31}", "qualite", "rapport-calme.json")))["conversations"] == 6
          and (H == "400" or ("NON COMPARABLE à la finale" in j and "hôte réduit à 150 Gio" in j)),
          "complete : (3) le 31B, finale + place mesurée par vLLM + FP8 du cache sous le MTP (démarré malgré le pic simulé), recalage court et qualité au calme (6 ; 90 en vrai)")
        c(len(g31) >= 3 and spec(g31[1]) is None and "--prefix-cache-retention-interval 32" in g31[2] and "rejeu forcé de f1 :" in j
          and existe(S, "rejeu", "marges-retention32.json"), "complete : (4a) f1 : accords du moteur et du moteur avec la rétention, rejeu forcé")
        ch = re.search(r"nsys : la meilleure configuration est (\S+)", j)
        c(ch and "nsys start --session=r1" in args and (("gemma-4-26B" in sv[-1]) == (ch.group(1) == "m2-g26-place")),
          f"complete : (4b) nsys sur la meilleure configuration ({ch.group(1) if ch else None})")
        r = json.load(open(os.path.join(S, "recalage.json")))
        sr = r.get("sans_reference", {})
        c({"g26-place", "g26-fp8", N31} <= set(sr) and all("gain_sur_la_finale_robots" in v for v in sr.values()),
          "complete : recalage sans référence robots, avec le gain sur la finale des robots : " + ", ".join(f"{k} {v.get('limite')}" for k, v in sr.items()))
        t = tete(os.path.join(S, "m2-g26-place", f"p{d[0]}", "journal.jsonl"))
        c(t["robot"]["type"] == "rejeu" and t["robot"]["prefixe_commun"] == 5578 and t["config"]["modele"] == "google/gemma-4-26B-A4B-it",
          "complete : le 26B rejoue l'enregistrement du 31B tel quel (même tokenizer, préfixe commun de 5 578 tokens)")
        c(not any(x in args for x in ("--max-num-seqs 32", "--priorite", "ncu ")) and not existe(S, "pas")
          and not existe(S, "rejeu-allege") and not existe(S, "rejeu-hors-scenario"), "complete : rien d'autre (ni ncu, ni 32 séquences, ni allégé, ni échéance)")
    else:
        c("minuterie lancée (30 min)" in j and sautees and sautees == PRIO[len(PRIO) - len(sautees):] and len(sautees) < len(PRIO),
          f"coupee : les étapes sautées sont la fin des priorités : {sautees}")
        faites = PRIO[:len(PRIO) - len(sautees)]
        c(all(f"« {p.split(' ', 1)[1]} » :" in j for p in faites), f"coupee : jouées dans l'ordre : {faites}")
if H != "400":
    c(all(f"--kv-offloading-size {H}" in l for l in args.splitlines() if l.startswith("vllm serve google/")),
      f"plan B : tous les services avec l'hôte réduit à {H} Gio")
print("RÉSULTAT :", "réussi" if all(ok) else "ÉCHEC", "·", base)
sys.exit(0 if all(ok) else 1)
CONTROLE
