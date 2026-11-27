#!/usr/bin/env bash
# Répétition à sec de la voie du kernel « FP8 réparé » (E3 v18), de bout en bout, sur le Mac : pod/kernel-fp8-h100-mac.sh →
# pod/essai-h100-mac.sh (flux continus, copie vérifiée, minuterie, destruction simulée) → pod/kernel-fp8-h100.sh, avec
# le faux vLLM (il écrit « kv lcm block sizes » comme vLLM 0.32.0), un faux noyau (pod/a-sec-h100/python-kernel : les
# appels qui demandent la carte, décisions K1 et K2 prises par le vrai decisions.py), le VRAI outil de rejeu d'E3 (faux
# module vllm), le vrai greffon (inactif hors carte), le vrai banc d'E1. Trois séances :
#   1. voie « noyau » complète (K0 à K4, la finale monte sa grille), avec une coupure SSH de COUPURE_S s pendant K4 ;
#   2. K2 refusé (noyau 8 % plus lent) : la séance s'arrête après K2, copie vérifiée, destruction ;
#   3. voie « triton » (Triton à 10 % de FA4) : K2 sauté, rejeu « fp8-triton », la finale descend sa grille.
# Avant : refus du lanceur sans l'enregistrement des 200 conversations.
#   bash pod/kernel-fp8-h100-a-sec.sh          # environ 50 minutes ; code 0 = tout passe
set -uo pipefail
DEPOT="$(cd "$(dirname "$0")/.." && pwd)"
# shellcheck source=verrou-a-sec.sh
source "$DEPOT/pod/verrou-a-sec.sh"; prendre_verrou_a_sec kernel-fp8-h100-a-sec
BASE="$HOME/.cache/agent-sous-charge/a-sec-kernel-fp8/$(date +%Y%m%d-%H%M%S)"
machine() {   # machine <dossier> : faux vllm, hf, nsys, ninja, et le python de la machine = le faux noyau
  mkdir -p "$1/venv/bin"
  for o in vllm hf nsys ninja; do ln -sf "$DEPOT/pod/a-sec-h100/$o" "$1/venv/bin/$o"; done
  ln -sf "$DEPOT/pod/a-sec-h100/python-kernel" "$1/venv/bin/python"
  printf 'export PATH="%s/venv/bin:$PATH"\n' "$1" > "$1/venv/bin/activate"
}
GIO=1073741824
VTAU="$HOME/.cache/agent-sous-charge/venv-tau"
export A_SEC=1 VTAU ROBOT=scripte ROBOTS_IA=1 CARTE=simulee BENCH_S=10 PY_MAC=python3
export FAUX_ARGS="$BASE/faux-args.log" DEST="$BASE/mac"
export SHM_LIBRE_OCTETS=$((450 * GIO)) MEMOIRE_OCTETS=$((684 * GIO))
export REJEU_PYTHON="$DEPOT/pod/a-sec-h100/python-rejeu" FAUX_VLLM_JOURNAL="$BASE/faux-vllm-hors-ligne.log"
export CHAUFFE_MIN_S=20 CHAUFFE_MAX_S=30 STABILITE_S=20 FENETRE_S="${FENETRE_S:-60}" VIDAGE_MAX_S=120
export FACTEUR_REFLEXION=0.12 N_CALME=8 CONCURRENCE=3 LENTEUR_S="${LENTEUR_S:-1}"
COUPURE_S="${COUPURE_S:-90}"
mkdir -p "$DEST"
echo "Répétition à sec de la voie du kernel FP8 · sortie $BASE"

# l'enregistrement (comme celui du 09/11) : synthétique, 20 conversations de 6 appels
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

echo "== refus sans l'enregistrement"
ENREGISTREMENT="$BASE/absent.jsonl" bash "$DEPOT/pod/kernel-fp8-h100-mac.sh" --a-sec "$BASE/machine-0" --nom refus > "$BASE/refus.log" 2>&1
echo "code $?" >> "$BASE/refus.log"

seance() {   # seance <nom> <variables…> : une séance complète par le lanceur du Mac
  local nom="$1"; shift
  local W="$BASE/machine-$nom"; machine "$W"
  echo "== séance $nom ($*)"
  env "$@" W="$W" FAUX_DEPOT="$W/agent-sous-charge" COUPURE="$BASE/coupure-$nom" ENREGISTREMENT="$BASE/enregistrement.jsonl" \
    bash "$DEPOT/pod/kernel-fp8-h100-mac.sh" --a-sec "$W" --nom "$nom" --periode 5 > "$BASE/$nom.log" 2>&1
  echo "code $?" >> "$BASE/$nom.log"
}
# 1. voie « noyau » : L = 3 000 clients/h (50/min) : la finale et le FP8 montent leur grille ; coupure pendant K4
(   until [ -f "$BASE/machine-noyau/seance/m1-finale/grille.txt" ]; do sleep 2; done
    sleep 20; date +%s > "$BASE/coupure-debut"; touch "$BASE/coupure-noyau"; echo "== coupure SSH simulée ($COUPURE_S s)"
    sleep "$COUPURE_S"; rm -f "$BASE/coupure-noyau"; date +%s > "$BASE/coupure-fin"; echo "== fin de la coupure" ) &
coupe=$!
seance noyau FAUX_VOIE=noyau LIMITE_FINALE_H=3000
wait "$coupe" 2>/dev/null
# 2. K2 refusé
seance k2-refus FAUX_VOIE=noyau FAUX_K2=refus LIMITE_FINALE_H=3000
# 3. voie « triton » : L = 18 000 clients/h (300/min) : d2 rejeté, on joue d1 et l'on s'arrête
seance triton FAUX_VOIE=triton LIMITE_FINALE_H=18000
tuer_arbre_a_sec() { local p; for p in $(pgrep -P "$1" 2>/dev/null); do tuer_arbre_a_sec "$p"; done; kill "$1" 2>/dev/null; }
for n in noyau k2-refus triton; do for f in minuterie.pid mcp.pid; do
  [ -f "$BASE/machine-$n/$f" ] && tuer_arbre_a_sec "$(cat "$BASE/machine-$n/$f")"; done; done

python3 - "$BASE" <<'CONTROLE'
import json, os, re, sys
base = sys.argv[1]; M = os.path.join(base, "mac")
lire = lambda *p: open(os.path.join(*p)).read()
existe = lambda *p: os.path.exists(os.path.join(*p))
args = lire(base, "faux-args.log")
ok = []
def c(v, t): ok.append(bool(v)); print(("  OK    " if v else "  ÉCHEC ") + t)
def regle(S, m, grille):
    g = [int(x) for x in grille.split(":")[1].split(",")]
    o = [(int(a), e) for a, _, e in (l.split() for l in open(os.path.join(S, m, "grille.txt")) if l.strip())]
    premiers, i = [], 0
    while i < len(o) and (not premiers or o[i][0] not in [x for x, _ in premiers]):
        premiers.append(o[i]); i += 1
    e = dict(premiers); attendu = [g[1]]
    if e.get(g[1]) == "rejete":
        attendu.append(g[0]); sens = "descend"
    else:
        sens = "monte"
        for d in g[2:]:
            attendu.append(d)
            if e.get(d) == "rejete":
                break
    return [x for x, _ in premiers] == attendu and all(e.get(x) == "instrument" for x, _ in o[i:]), sens, o
def grilles(j):
    l = [x for x in j.splitlines() if "K4 : grilles" in x][0]
    return l.split("finale ")[1].split(" ;")[0], l.split("FP8 réparé ")[1].strip()
print("\nCONTRÔLE DE LA RÉPÉTITION À SEC DE LA VOIE DU KERNEL FP8")
c("REFUS : l'enregistrement des 200 conversations est absent" in lire(base, "refus.log") and "code 3" in lire(base, "refus.log")
  and not existe(base, "machine-0", "seance"), "refus du lanceur sans l'enregistrement, rien n'est lancé")
for nom in ("noyau", "k2-refus", "triton"):
    S = os.path.join(base, f"machine-{nom}", "seance"); j = lire(S, "seance.log"); m = lire(M, f"{nom}.log")
    c("code 0" in lire(base, f"{nom}.log"), f"{nom} : le lanceur finit (code 0)")
    c("minuterie lancée (360 min)" in j, f"{nom} : minuterie lancée pour 6 h")
    c("K0 : copie corrigée dans" in j, f"{nom} : K0, copie corrigée (faux noyau)")
    c(os.path.exists(os.path.join(M, f"{nom}-copie-verifiee.json")) and "destruction SIMULÉE" in m, f"{nom} : copie finale vérifiée, puis destruction")
# 1. noyau
S = os.path.join(base, "machine-noyau", "seance"); j = lire(S, "seance.log")
c('"voie": "noyau"' in j, "noyau : K1, Triton trop lent, voie « noyau » (vrai decisions.k1)")
c("K2 :" in j and "noyau accepté" in j, "noyau : K2, noyau accepté (vrai decisions.k2)")
k3 = [l for l in j.splitlines() if "K3 :" in l]
c(k3 and '"lcm": 32' in k3[0] and '"suite": true' in k3[0] and '"verdict_rejeu": "équivalent"' in k3[0],
  f"noyau : K3, granularité 32 au journal du service et rejeu fp8-pages32 équivalent ({k3[0][-160:] if k3 else 'absent'})")
c(existe(S, "rejeu", "fp8-pages32.jsonl") and existe(S, "rejeu", "verdict-fp8-pages32.json"), "noyau : rejeu forcé du VRAI outil, fp8-pages32 contre fp8")
gf, gp = grilles(j)
jf, sf, of = regle(S, "m1-finale", gf); jp, sp, op = regle(S, "m2-fp8", gp)
c(jf and jp and "monte" in (sf, sp), f"noyau : K4, règle d'arrêt suivie, une grille au moins monte (faux agent bruité) : finale {sf} {of} ; FP8 {sp} {op}")
c(gf == "grille:40,45,50,55,60", f"noyau : grille de la finale 0,80 L à 1,20 L ({gf})")
c("K4 : seuil écrit d'avance" in j and existe(S, "m2-fp8", "calme", "rapport-calme.json"), "noyau : K4, décision écrite, qualité au calme du FP8")
debut, fin = int(lire(base, "coupure-debut")), int(lire(base, "coupure-fin"))
c(fin - debut > 0 and "a disparu" not in lire(M, "noyau.log"), f"noyau : coupure SSH de {fin - debut} s pendant K4 : le suivi a continué")
for p in sorted(x for x in os.listdir(os.path.join(S, "m1-finale")) if re.fullmatch(r"p\d+(-r\d+)?", x)):
    machine = open(os.path.join(S, "m1-finale", p, "journal.jsonl"), "rb").read()
    flux_p = os.path.join(M, "noyau.flux", "seance", "m1-finale", p, "journal.jsonl")
    copie = open(os.path.join(M, "noyau", "m1-finale", p, "journal.jsonl"), "rb").read()
    c(copie == machine and os.path.exists(flux_p) and open(flux_p, "rb").read() == machine,
      f"noyau : m1-finale/{p} : copie finale et flux continu identiques ({len(machine)} octets)")
# 2. K2 refusé
S = os.path.join(base, "machine-k2-refus", "seance"); j = lire(S, "seance.log")
c("noyau refusé" in j and "plus de 5 % plus lent" in j and "K2 refusé" in j and not existe(S, "k3") and not existe(S, "m1-finale"),
  "k2-refus : noyau 8 % plus lent, séance arrêtée après K2 (ni K3 ni K4)")
# 3. triton
S = os.path.join(base, "machine-triton", "seance"); j = lire(S, "seance.log")
c('"voie": "triton"' in j and not existe(S, "k2"), "triton : K1, voie « triton », K2 sauté")
k3 = [l for l in j.splitlines() if "K3 :" in l]
c(existe(S, "rejeu", "fp8-triton.jsonl") and k3 and '"suite": true' in k3[0], "triton : K3, rejeu fp8-triton équivalent")
gf, gp = grilles(j)
jf, sf, of = regle(S, "m1-finale", gf); jp, sp, op = regle(S, "m2-fp8", gp)
c(jf and jp and sf == "descend", f"triton : K4, règle d'arrêt suivie : finale {sf} {of} ; FP8 {sp} {op}")
# les services (faux vllm) : la finale = la configuration figée ; le FP8 réparé = la même, plus le cache FP8 à blocs de 16
fin_l = [l for l in args.splitlines() if l.startswith("vllm serve") and "disable_eagle_block_drop" in l]
c(fin_l and all('"method":"mtp"' in l and "--kv-offloading-size 400" in l and '"video":0' in l and "outils_figes" in l for l in fin_l)
  and any("--kv-cache-dtype fp8 --block-size 16" in l for l in fin_l) and any("kv-cache-dtype" not in l for l in fin_l),
  "services de K4 : finale (MTP avec disable_eagle_block_drop, hôte 400 Gio, « video » 0, gabarit) avec et sans le FP8 à blocs de 16")
c(any("TRITON_ATTN" in l for l in args.splitlines() if l.startswith("vllm serve")), "la voie triton sert avec --attention-backend TRITON_ATTN")
print("RÉSULTAT :", "réussi" if all(ok) else "ÉCHEC", "·", base)
sys.exit(0 if all(ok) else 1)
CONTROLE
