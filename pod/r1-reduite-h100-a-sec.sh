#!/usr/bin/env bash
# Répétition à sec de la R1 réduite (une machine, ROLE=r), de bout en bout, sur le Mac : pod/r1-reduite-h100-mac.sh →
# pod/essai-h100-mac.sh → pod/r1-h100.sh, faux vLLM, faux nsys et ncu, faux python de la machine (python-r1), VRAI
# enregistrement d'avant gel et journal de sa séance, vrai outil de rejeu forcé (faux module vllm). Deux séances :
#   1. complète : la minuterie de 6 h, les estimations × 0,02 : les sept priorités jouées ;
#   2. coupée : une minuterie courte, les estimations réelles × 0,1 : les étapes sautées sont exactement la fin de la
#      liste des priorités, et la séance finit proprement (copie vérifiée, destruction).
#   bash pod/r1-reduite-h100-a-sec.sh          # environ 35 minutes ; code 0 = tout passe
set -uo pipefail
DEPOT="$(cd "$(dirname "$0")/.." && pwd)"
# shellcheck source=verrou-a-sec.sh
source "$DEPOT/pod/verrou-a-sec.sh"; prendre_verrou_a_sec r1-reduite-h100-a-sec
BASE="$HOME/.cache/agent-sous-charge/a-sec-r1-reduite/$(date +%Y%m%d-%H%M%S)"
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
export SHM_LIBRE_OCTETS=$((450 * GIO)) MEMOIRE_OCTETS=$((684 * GIO))
export DEBITS_FINALE="20,30" DEBITS_COURT="20,30" FENETRE_COURT_S=45 CHAUFFE_MAX_COURT_S=30
export CHAUFFE_MIN_S=30 CHAUFFE_MAX_S=45 STABILITE_S=20 FENETRE_S=60 VIDAGE_MAX_S=120 FACTEUR_REFLEXION=0.15
export CONCURRENCE_CALME=4 N_QUALITE_FP8=6 N_ACCORD=50 NSYS_DEBIT=20 NSYS_ATTENTE_S=30 NSYS_DUREE_S=5
export REJEU_PYTHON="$DEPOT/pod/a-sec-h100/python-rejeu" FAUX_VLLM_JOURNAL="$BASE/faux-vllm-hors-ligne.log" LENTEUR_S=1
mkdir -p "$DEST"
echo "Répétition à sec de la R1 réduite · sortie $BASE"
seance() {   # seance <nom> <variables…>
  local nom="$1"; shift
  local W="$BASE/machine-$nom"; machine "$W"
  echo "== séance $nom ($*)"
  env "$@" bash "$DEPOT/pod/r1-reduite-h100-mac.sh" --a-sec "$W" --nom "$nom" --periode 5 > "$BASE/$nom.log" 2>&1
  echo "code $?" >> "$BASE/$nom.log"
  for f in minuterie.pid mcp.pid; do [ -f "$W/$f" ] && kill "$(cat "$W/$f")" 2>/dev/null; done
}
seance complete R1R_ECHELLE=0.02
# coupée : 20 min de minuterie, 2 de marge ; estimations × 0,1 (finale 4,5 min, cache 3,2, FP8 4,5, f1 6,5, profil 7, natif 3,2) :
# à sec, la finale et les deux réglages courts prennent environ 12 min ; le temps manque à f1 ou au profileur
seance coupee R1R_ECHELLE=0.1 DUREE_MAX_MIN=20 MARGE_FIN_MIN=2

python3 - "$BASE" <<'CONTROLE'
import json, os, re, sys
base = sys.argv[1]; M = os.path.join(base, "mac")
lire = lambda *p: open(os.path.join(*p)).read()
existe = lambda *p: os.path.exists(os.path.join(*p))
args = lire(base, "faux-args.log")
ok = []
def c(v, t): ok.append(bool(v)); print(("  OK    " if v else "  ÉCHEC ") + t)
PRIO = ["2 recalage de la finale", "3 42,57 Gio de cache", "4 FP8 du cache sous le MTP, qualité au calme",
        "5 f1 : accords et rejeu forcé", "6 nsys et ncu sur la finale", "7 connecteur natif"]
print("\nCONTRÔLE DE LA RÉPÉTITION À SEC DE LA R1 RÉDUITE")
for nom in ("complete", "coupee"):
    S = os.path.join(base, f"machine-{nom}", "seance"); j = lire(S, "seance.log")
    c("code 0" in lire(base, f"{nom}.log"), f"{nom} : le lanceur finit (code 0)")
    c(existe(M, f"{nom}-copie-verifiee.json") and "destruction SIMULÉE" in lire(M, f"{nom}.log"), f"{nom} : copie finale vérifiée, puis destruction")
    c("R1, machine r" in j and "lien de l'hôte et mémoire" in j and existe(S, "lien-hote.json")
      and j.index("lien de l'hôte et mémoire") < j.index("marche 1 ("), f"{nom} : (1) lien de l'hôte et mémoire, avant tout service")
    sautees = [l.strip() for l in open(os.path.join(S, "sautees.txt"))] if existe(S, "sautees.txt") else []
    if nom == "complete":
        c("minuterie lancée (360 min)" in j and not sautees, "complete : minuterie de 6 h, aucune étape sautée")
        for d in (20, 30):
            oj = json.load(open(os.path.join(S, "m1-finale", f"p{d}", "octets.json")))
            cj = json.load(open(os.path.join(S, "m1-finale", f"p{d}", "cache.json")))
            c(oj.get("octets_par_sequence_moyen") and "hote_vers_carte_go_s" in cj,
              f"complete : (1) m1-finale/p{d} : {oj.get('go_par_sequence_moyen')} Go par séquence, lien {cj.get('hote_vers_carte_go_s')} Go/s")
        g = [l.split() for l in open(os.path.join(S, "m1-finale", "grille.txt")) if l.strip()]
        c([int(float(l[0])) for l in g] == [20, 30], "complete : (2) la finale rejouée à 20 et 30/min (177 et 197 en vrai)")
        sv = [l for l in args.splitlines() if l.startswith("vllm serve") and "/machine-complete/" in l]
        has = lambda i, x: i < len(sv) and x in sv[i]
        c(len(sv) == 7 and has(0, "disable_eagle_block_drop") and has(1, "--kv-cache-memory-bytes 45708258816")
          and has(2, "--kv-cache-dtype fp8") and has(2, '"method":"mtp"') and "speculative" not in sv[3]
          and has(4, "--prefix-cache-retention-interval 32") and "speculative" not in sv[4] and has(5, "disable_eagle_block_drop")
          and has(6, "--kv-offloading-backend native"),
          f"complete : {len(sv)} services dans l'ordre : finale, 42,57 Gio, FP8 sous le MTP, moteur, moteur + rétention, finale sous nsys, finale + connecteur natif")
        q = json.load(open(os.path.join(S, "m3-finale-fp8", "qualite", "rapport-calme.json")))
        c(q["conversations"] == 6, f"complete : (4) FP8 du cache, qualité au calme ({q['conversations']} conversations ; 90 en vrai)")
        c("rejeu forcé de f1 :" in j and existe(S, "rejeu", "marges-retention32.json")
          and existe(S, "m4-moteur", "accord.jsonl") and existe(S, "m5-moteur-retention32", "accord.jsonl"), "complete : (5) f1 : accords et rejeu forcé (marges)")
        c("nsys start --session=r1" in args and existe(S, "ncu", "finale-decodage.ncu-rep") and existe(S, "ncu", "finale-preremplissage.ncu-rep"),
          "complete : (6) nsys et ncu sur la finale")
        c("kv_connector=OffloadingConnector" in lire(S, "m7-finale-natif", "service", "connecteur.txt"), "complete : (7) le connecteur natif (/dev/shm 450 Gio libres)")
        r = json.load(open(os.path.join(S, "recalage.json")))
        c(r["configurations"]["finale"]["rejouee"] and {"finale-kvmax", "finale-fp8", "finale-natif"} <= set(r["sans_reference"]),
          "complete : recalage de la finale, et 42,57 Gio, FP8, natif publiés à part contre elle")
        c(not any(x in args for x in ("--max-num-seqs 32", "--api-server-count", "--priorite")) and not existe(S, "pas") and not existe(S, "cascade")
          and not existe(S, "rejeu-allege") and not existe(S, "rejeu-hors-scenario"),
          "complete : rien de ce qui attend la R1 complète (MTP seul, agent allégé, hors scénario, 32 séquences, API × 2, banc des pas, cascade)")
    else:
        c("minuterie lancée (20 min)" in j and sautees and sautees == PRIO[len(PRIO) - len(sautees):] and len(sautees) < len(PRIO),
          f"coupee : les étapes sautées sont la fin des priorités : {sautees}")
        faites = PRIO[:len(PRIO) - len(sautees)]
        c(all(f"« {p.split(' ', 1)[1]} » :" in j for p in faites) and "SAUTÉE" in j, f"coupee : jouées dans l'ordre : {faites}")
print("RÉSULTAT :", "réussi" if all(ok) else "ÉCHEC", "·", base)
sys.exit(0 if all(ok) else 1)
CONTROLE
