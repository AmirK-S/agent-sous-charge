#!/usr/bin/env bash
# Répétition à sec de la séance « folie 2 » (une machine, ROLE=folie2), de bout en bout, sur le Mac :
# pod/folie2-h100-mac.sh → pod/essai-h100-mac.sh → pod/r1-h100.sh, faux vLLM (le 31B, puis deux instances du 26B qui se
# partagent la mémoire de la carte), vrai routeur (charge/routeur.py), faux hf, faux nsys (environnement d'échantillonnage
# refusé, comme chez Vast), VRAI enregistrement d'avant gel et journal de sa séance, vrai banc d'E1 (robots scriptés).
# Deux séances :
#   1. complète : minuterie de 145 min, estimations × 0,02 : toutes les étapes (31B en BF16 et f1 à 32, nsys, FP8 +
#      rétention 128 sur la fourchette du BF16, 26B en deux instances) ; 684 Gio de conteneur mesurés : hôte 400 ;
#   2. coupée : minuterie de 40 min, estimations × 0,3, le FP8 estimé à 100 min : il est sauté seul, le 26B joue.
#   bash pod/folie2-h100-a-sec.sh          # environ 40 minutes ; code 0 = tout passe
set -uo pipefail
DEPOT="$(cd "$(dirname "$0")/.." && pwd)"
# shellcheck source=verrou-a-sec.sh
source "$DEPOT/pod/verrou-a-sec.sh"; prendre_verrou_a_sec folie2-h100-a-sec
BASE="$HOME/.cache/agent-sous-charge/a-sec-folie2/$(date +%Y%m%d-%H%M%S)"
machine() {
  mkdir -p "$1/venv/bin"
  for o in vllm hf nsys ncu ninja; do ln -sf "$DEPOT/pod/a-sec-h100/$o" "$1/venv/bin/$o"; done
  ln -sf "$DEPOT/pod/a-sec-h100/python-r1" "$1/venv/bin/python"
  printf 'export PATH="%s/venv/bin:$PATH"\n' "$1" > "$1/venv/bin/activate"
}
GIO=1073741824
VTAU="$HOME/.cache/agent-sous-charge/venv-tau"
export A_SEC=1 VTAU ROBOT=scripte ROBOTS_IA=1 CARTE=simulee BENCH_S=5 PY_MAC=python3 FAUX_DEPOT="$DEPOT" FAUX_NSYS_STATUS=echec
export FAUX_ARGS="$BASE/faux-args.log" VLLM_CACHE_ROOT="$BASE/vllm-cache" DEST="$BASE/mac"
export SHM_LIBRE_OCTETS=$((125 * GIO)) MEMOIRE_OCTETS=$((684 * GIO))
# le faux agent tient vers 40 à 60/min (sous 60/min, une fenêtre de 120 s n'a pas assez d'appels pour certifier le premier
# token p99 : rejeté) : le 31B à 60, 90, 135/min ; le 26B (deux instances, deux faux agents) dès 60/min × 1,5
export DEBITS_31_F2="60,90,135" DEBITS_FLUX_31="60 90 135" NSYS_DEBIT_F2=60
export DEBIT_26_DEPART=60 MAX_PALIERS_26=3 DEBITS_FLUX_26="60 90 135 40" PAS_26=1.5
export N_QUALITE_FP8=6 CHAUFFE_MIN_S=45 CHAUFFE_MAX_S=60 STABILITE_S=20 FENETRE_S=120 VIDAGE_MAX_S=120 FACTEUR_REFLEXION=0.15
export CONCURRENCE_CALME=4 NSYS_ATTENTE_S=30 NSYS_DUREE_S=5 LENTEUR_S=1
mkdir -p "$DEST"
echo "Répétition à sec de la séance folie 2 · sortie $BASE"
seance() {   # seance <nom> <variables…>
  local nom="$1"; shift
  local W="$BASE/machine-$nom"; machine "$W"
  echo "== séance $nom ($*)"
  env "$@" bash "$DEPOT/pod/folie2-h100-mac.sh" --a-sec "$W" --nom "$nom" --periode 5 > "$BASE/$nom.log" 2>&1
  echo "code $?" >> "$BASE/$nom.log"
  for f in minuterie.pid mcp.pid routeur.pid; do [ -f "$W/$f" ] && kill "$(cat "$W/$f")" 2>/dev/null; done
}
seance complete R1R_ECHELLE=0.02
seance coupee R1R_ECHELLE=0.3 DUREE_MAX_MIN=40 MARGE_FIN_MIN=2 EST_F2_FP8=100

python3 - "$BASE" <<'CONTROLE'
import json, os, re, sys
base = sys.argv[1]; M = os.path.join(base, "mac")
lire = lambda *p: open(os.path.join(*p), errors="replace").read()
existe = lambda *p: os.path.exists(os.path.join(*p))
args = lire(base, "faux-args.log")
ok = []
def c(v, t): ok.append(bool(v)); print(("  OK    " if v else "  ÉCHEC ") + t)
def tete(p):
    for l in open(p):
        d = json.loads(l)
        if d.get("type") == "seance":
            return d
spec = lambda l: json.loads(l.split("--speculative-config ")[1].split(" --")[0]) if "--speculative-config" in l else None
grille = lambda d: [l.split() for l in open(os.path.join(d, "grille.txt")) if l.strip()]
print("\nCONTRÔLE DE LA RÉPÉTITION À SEC DE LA SÉANCE FOLIE 2")
for nom, kv in (("complete", "bf16"), ("coupee", "bf16")):
    S = os.path.join(base, f"machine-{nom}", "seance"); j = lire(S, "seance.log")
    sv = [l for l in args.splitlines() if l.startswith("vllm serve") and f"/machine-{nom}/" in l]
    g31 = [l for l in sv if l.startswith("vllm serve google/gemma-4-31B-it ")]
    g26 = [l for l in sv if l.startswith("vllm serve google/gemma-4-26B-A4B-it ")]
    c("code 0" in lire(base, f"{nom}.log"), f"{nom} : le lanceur finit (code 0)")
    c(existe(M, f"{nom}-copie-verifiee.json") and "destruction SIMULÉE" in lire(M, f"{nom}.log"), f"{nom} : copie finale vérifiée, puis destruction")
    h = json.load(open(os.path.join(S, "hote.json")))
    c("R1, machine folie2" in j and "choisi selon la mémoire mesurée" in j and h["hote_gio"] == 400
      and j.index("lien de l'hôte et mémoire") < j.index("marche 1 ("),
      f"{nom} : l'hôte choisi selon la mémoire mesurée du conteneur (684 Gio : {h['hote_gio']} Gio), le lien de l'hôte avant tout service")
    c("téléchargement en fond de google/gemma-4-26B-A4B-it @ 4d7ae4984b7db7de8f8457170b3f1a419ee76d52" in j
      and j.index("téléchargement en fond") < j.index("marche 1 ("), f"{nom} : les poids du 26B téléchargés en fond pendant l'étape 1")
    D1 = os.path.join(S, f"m1-officiel-{kv}-f1")
    l = g31[0] if g31 else ""
    ret = "128" if kv == "fp8" else "32"
    c(l and "--gpu-memory-utilization 0.97" in l and "--kv-cache-memory-bytes" not in l and f"--prefix-cache-retention-interval {ret}" in l
      and (("--kv-cache-dtype fp8" in l) == (kv == "fp8")) and spec(l)["disable_eagle_block_drop"] is True and "--kv-offloading-size 400" in l
      and not existe(S, "etapes", "m1.echec"),
      f"{nom} : (1) le 31B officiel : finale + place mesurée par vLLM (0,97) + cache {kv} + rétention {ret} + hôte 400, démarré")
    g = grille(D1)
    joues = [int(x[0]) for x in g]
    regle = joues == [60, 90, 135][:len(joues)] and all(x[2] == "valide" for x in g[:-1]) and (len(g) == 3 or g[-1][2] != "valide")
    c(g and regle and all(tete(os.path.join(D1, x[1], "journal.jsonl"))["robot"]["type"] == "rejeu" for x in g),
      f"{nom} : (1) paliers rejoués sans robots, règle d'arrêt tenue : {[(x[0], x[2]) for x in g]}")
    q = json.load(open(os.path.join(D1, "qualite", "rapport-calme.json")))
    c(q["conversations"] == 6 and existe(D1, "spec.json") and existe(D1, "limite.json"),
      f"{nom} : (1) qualité au calme (6 ; 90 en vrai), acceptation du MTP et limite écrites")
    ns = [x for x in args.splitlines() if x.startswith("nsys ") and f"/machine-{nom}/" in x]
    lance = [x for x in ns if x.startswith("nsys launch")]
    c(lance and "--trace=cuda,nvtx " in lance[0] and "servir-gemma-outils-figes.sh" in lance[0] and any(x.startswith("nsys start --session=r1 --sample=none --cpuctxsw=none") for x in ns)
      and lire(S, "nsys", "etat.txt").strip() == "pris" and len(g31) >= 2 and g31[1].split("--speculative-config")[1] == g31[0].split("--speculative-config")[1],
      f"{nom} : (2) nsys en trace CUDA seule (échantillonnage refusé par l'environnement : passé outre), sur le même 31B à 60/min")
    sautees = [x.strip() for x in open(os.path.join(S, "sautees.txt"))] if existe(S, "sautees.txt") else []
    if nom == "complete":
        c("minuterie lancée (145 min)" in j and not sautees, "complete : minuterie de 145 min, aucune étape sautée")
        D2 = os.path.join(S, "m2-fp8-retention128")
        f = [x[0] for x in grille(D2)] if existe(D2, "grille.txt") else []
        # la fourchette du BF16 : le plus haut validé et le premier non validé au-dessus (× 1,11 ou ÷ 1,11 s'il en manque un)
        v = [int(x[0]) for x in g if x[2] == "valide"]; r = [int(x[0]) for x in g if x[2] != "valide"]
        haut = max(v) if v else None
        dessus = min([x for x in r if haut is None or x > haut], default=None)
        haut = haut if haut is not None else round(dessus / 1.11)
        dessus = dessus if dessus is not None else round(haut * 1.11)
        attendu = [str(haut), str(dessus)]
        l2 = g31[2] if len(g31) >= 3 else ""
        c(l2 and "--kv-cache-dtype fp8" in l2 and "--prefix-cache-retention-interval 128" in l2 and "--gpu-memory-utilization 0.97" in l2
          and "--kv-cache-memory-bytes" not in l2 and f == attendu and not existe(S, "etapes", "m2.echec")
          and json.load(open(os.path.join(D2, "qualite", "rapport-calme.json")))["conversations"] == 6
          and j.index("(2b)") < j.index("marche 3 (g26-deux)"),
          f"complete : (2b) en second, FP8 + rétention 128 sur la fourchette du BF16 ({f}), qualité au calme, avant le 26B")
        D3 = os.path.join(S, "m3-g26-deux")
        ports = sorted(int(x.split("--port ")[-1].split()[0]) for x in g26)
        c(len(g26) == 2 and len(set(ports)) == 2 and all("--gpu-memory-utilization 0.47" in x and "--stream-interval 4" in x and "--kv-offloading-size 200" in x
                                                    and "--prefix-cache-retention-interval 32" in x and "--kv-cache-dtype" not in x and "--quantization fp8" in x
                                                    and spec(x)["model"] == "google/gemma-4-26B-A4B-it-assistant" for x in g26),
          f"complete : (3) deux instances du 26B (ports {ports}), 0,47 de la carte et 200 Gio d'hôte chacune, --stream-interval 4, f1 à 32")
        p1 = re.search(r"instance 1 \(port \d+\) : place du cache : ([^\n]*)", j); p2 = re.search(r"instance 2 \(port \d+\) : place du cache : ([^\n]*)", j)
        libre = lambda t: float(re.search(r"Free memory on device \(([\d.]+)/", t).group(1)) if t and "Free memory" in t else None
        c(p1 and p2 and libre(p1.group(1)) and libre(p2.group(1)) and libre(p2.group(1)) < libre(p1.group(1)) - 30,
          f"complete : (3) la seconde instance mesure sa place sur la mémoire que la première laisse ({libre(p1.group(1)) if p1 else None} puis {libre(p2.group(1)) if p2 else None} Gio libres)")
        c(("hachage xxhash" in j) or ("hachage par défaut (paquet xxhash absent" in j), "complete : (3) le hachage xxhash, ou son absence, au journal")
        r = json.load(open(os.path.join(D3, "routeur.json")))
        c(len(r["instances"]) == 2 and len(r["conversations"]) == 2 and all(v > 0 for v in r["conversations"].values()),
          f"complete : (3) le routeur répartit les conversations sur les deux instances : {r['conversations']}, requêtes {r['requetes']}")
        g3 = grille(D3)
        cp = json.load(open(os.path.join(D3, g3[0][1], "cpu.json")))
        c(g3 and g3[0][0] == "60" and existe(D3, "spec.json") and "routeur_moyen" in cp and "modele_2_moyen" in cp,
          f"complete : (3) paliers rejoués dès 60/min ({[(x[0], x[2]) for x in g3]}), CPU des deux instances et du routeur relevés")
        c(not existe(S, "etapes", "m3.echec") and "m3.fait" in os.listdir(os.path.join(S, "etapes")), "complete : (3) marche finie, services et routeur arrêtés")
        rc = json.load(open(os.path.join(S, "recalage.json")))
        c("officiel-bf16-f1" in rc.get("sans_reference", {}), "complete : recalage écrit, le 31B officiel compris")
    else:
        c("minuterie lancée (40 min)" in j and sautees == ["2b 31B + FP8 du cache, rétention 128"] and len(g26) == 2 and len(g31) == 2
          and existe(S, "m3-g26-deux", "grille.txt") and "m3.fait" in os.listdir(os.path.join(S, "etapes")),
          f"coupee : le FP8 sauté seul, faute de temps pour lui et le 26B ; le 26B joué ({sautees})")
print("RÉSULTAT :", "réussi" if all(ok) else "ÉCHEC", "·", base)
sys.exit(0 if all(ok) else 1)
CONTROLE
