#!/usr/bin/env bash
# Répétition à sec de la mise au point de la v9 sur le Mac, avec les commandes exactes (pod/mise-au-point-26b-mac.sh →
# pod/essai-h100-mac.sh → pod/mise-au-point-26b.sh) : faux vLLM (deux instances du 26B qui se partagent la mémoire de
# la carte), vrai routeur, vrai banc d'E1 avec l'agent maxi, robots scriptés (**aucun appel à une API payante**), un faux
# adaptateur distillé (fusion simulée), des copies du protocole. Durées réduites (chauffe 30 s, fenêtre 90 s, montée
# 60, 120, 240, 480/min, pas de 25 % : le faux serveur certifie le p99 du 1er token à partir de 459 appels par fenêtre),
# 12 conversations enregistrées, qualité sur 6.
# 1. Trois refus côté Mac : adaptateur incomplet ; L_FINALE déjà inscrit ; protocole « aucun » avec un adaptateur.
# 2. Cinq arrêts côté machine, avant tout service : graine 2026, graine de la distillation, graine v8, partie « test »,
#    adaptateur d'une autre empreinte.
# 3. Le temps : aucun palier ne tient (EST_PALIER_MIN=999) : pas de L_FINALE, l'inscription est refusée, le protocole
#    reste intact ; le 26B d'origine servi.
# 4. La séance A, poids distillés : service comme la campagne, enregistrement, montée du témoin (règle rejouée sur les
#    états), genou, bras corrigé (identifiants réécrits : à sec, CORRIGE_IDS remplace « 50 puis 51 », le faux serveur
#    n'ayant pas les tokens de Gemma), décision recalculée sur la copie, L_FINALE, copie vérifiée, destruction, inscription.
# 5. La séance Q, **reprise** de la séance A sur une copie de sa machine, avec la grille du bras corrigé FORGÉE à
#    « validé, validé » (le seul moyen à sec d'emprunter à coup sûr le chemin de la qualité) : rien n'est rejoué
#    (enregistrement, témoin), le service redémarre au gabarit corrigé, contrôle, qualité appariée sur les mêmes
#    passages, décision, montée du corrigé s'il est retenu, inscription.
#   bash pod/mise-au-point-26b-a-sec.sh          # environ 35 minutes ; code 0 = tout passe
set -uo pipefail
DEPOT="$(cd "$(dirname "$0")/.." && pwd)"
# shellcheck source=verrou-a-sec.sh
source "$DEPOT/pod/verrou-a-sec.sh"; prendre_verrou_a_sec mise-au-point-26b-a-sec
BASE="$HOME/.cache/agent-sous-charge/a-sec-mise-au-point/$(date +%Y%m%d-%H%M%S)"
machine() {   # machine <dossier> : une machine simulée (faux vllm, hf, nsys)
  mkdir -p "$1/venv/bin"
  for o in vllm hf nsys; do ln -sf "$DEPOT/pod/a-sec-h100/$o" "$1/venv/bin/$o"; done
  printf 'export PATH="%s/venv/bin:$PATH"\n' "$1" > "$1/venv/bin/activate"
}
GIO=1073741824
VTAU="$HOME/.cache/agent-sous-charge/venv-tau"
export A_SEC=1 VTAU ROBOT=scripte ROBOTS_IA=0 CARTE=simulee PY_MAC=python3 PY_TAU="$VTAU/bin/python"
export FAUX_DEPOT="$DEPOT" FAUX_ARGS="$BASE/faux-args.log" VLLM_CACHE_ROOT="$BASE/vllm-cache"
export DEST_RACINE="$BASE/mac" SHM_LIBRE_OCTETS=$((300 * GIO)) MEMOIRE_OCTETS=$((684 * GIO))
export N_ENREG=12 N_QUALITE=6 CONCURRENCE=3 DEBITS_MONTEE=60,120,240,480 PAS_AFFINAGE=1.25
export CHAUFFE_MIN_S=30 CHAUFFE_MAX_S=30 STABILITE_S=20 FENETRE_S=90 VIDAGE_MAX_S=120 FACTEUR_REFLEXION=0.12 ARRET_P95_S=15
# des ports à part (un serveur MCP oublié par une ancienne répétition a déjà tenu 8765 sur ce Mac)
export PORT_VLLM=8500 PORT_MCP=9465
export EST_PALIER_MIN=3 EST_QUALITE_MIN=4 MARGE_FIN_MIN=2 CORRIGE_IDS="50;51;100,45518,107,101"
mkdir -p "$DEST_RACINE" "$BASE/distillation/entrainement" "$BASE/incomplet"
echo "Répétition à sec de la mise au point v9 · sortie $BASE"
AD="$BASE/distillation/entrainement"
head -c 4096 /dev/urandom > "$AD/adaptateur.safetensors"
echo '{"rang": 32, "alpha": 32, "cibles": ["model.language_model.layers.0.self_attn.q_proj"]}' > "$AD/adaptateur.json"
python3 -c "import json; json.dump({'simule': True, 'adaptateur': json.load(open('$AD/adaptateur.json'))}, open('$BASE/distillation/fusion.json', 'w'))"
SHA=$(shasum -a 256 "$AD/adaptateur.safetensors" | cut -c1-64)
cp "$AD/adaptateur.json" "$BASE/incomplet/"
P0="$DEPOT/banc/PROTOCOLE.md"
for x in a q t refus; do cp "$P0" "$BASE/protocole-$x.md"; done
sed -e 's/`L_FINALE = A_REMPLIR`/`L_FINALE = 400`/' "$P0" > "$BASE/protocole-deja.md"
sed -e 's/`ADAPTATEUR_26_SHA256 = A_REMPLIR`/`ADAPTATEUR_26_SHA256 = aucun`/' "$P0" > "$BASE/protocole-aucun.md"
map() { bash "$DEPOT/pod/mise-au-point-26b-mac.sh" "$@"; }

echo "== trois refus côté Mac"
PROTOCOLE="$BASE/protocole-refus.md" map --a-sec "$BASE/jamais" --nom refus-1 --adaptateur "$BASE/incomplet" > "$BASE/refus-1.log" 2>&1; echo "code $?" >> "$BASE/refus-1.log"
PROTOCOLE="$BASE/protocole-deja.md" map --a-sec "$BASE/jamais" --nom refus-2 > "$BASE/refus-2.log" 2>&1; echo "code $?" >> "$BASE/refus-2.log"
PROTOCOLE="$BASE/protocole-aucun.md" map --a-sec "$BASE/jamais" --nom refus-3 --adaptateur "$AD" > "$BASE/refus-3.log" 2>&1; echo "code $?" >> "$BASE/refus-3.log"

echo "== cinq arrêts côté machine (avant tout service)"
arret() {   # arret <n> <variables pour la machine> [arguments]
  local n="$1" v="$2"; shift 2; machine "$BASE/machine-m$n"
  PROTOCOLE="$BASE/protocole-refus.md" VARS_EN_PLUS="$v" map --a-sec "$BASE/machine-m$n" --nom "m$n" --periode 5 --sans-inscrire "$@" \
    > "$BASE/m$n.log" 2>&1; echo "code $?" >> "$BASE/m$n.log"
}
arret 1 "GRAINE_ENREG=2026"
arret 2 "GRAINE_ENREG=7300101"
arret 3 "GRAINE_ENREG=$(python3 -c "import json; print(json.load(open('$DEPOT/banc/graine-officielle.json'))['graine'])")"
arret 4 "PARTIE=test"
arret 5 "ADAPTATEUR_SHA256=$(printf '0%.0s' $(seq 64))" --adaptateur "$AD"

echo "== le temps : aucun palier ne tient (26B d'origine)"
machine "$BASE/machine-t"
PROTOCOLE="$BASE/protocole-t.md" VARS_EN_PLUS="EST_PALIER_MIN=999" map --a-sec "$BASE/machine-t" --nom t --periode 5 > "$BASE/t.log" 2>&1
echo "code $?" >> "$BASE/t.log"

echo "== la séance A (poids distillés)"
WA="$BASE/machine-a"; machine "$WA"
PROTOCOLE="$BASE/protocole-a.md" PROVENANCE="$BASE/provenance-a.json" map --a-sec "$WA" --nom a --periode 5 --adaptateur "$AD" > "$BASE/a.log" 2>&1
code_a=$?

echo "== la séance Q : reprise de A, grille du bras corrigé forgée (validé, validé)"
WQ="$BASE/machine-q"; cp -R "$WA" "$WQ"
rm -f "$WQ/seance/minuterie-suppression" "$WQ/seance/FIN" "$WQ/seance/COPIE_OK" "$WQ/seance.pid" "$WQ/minuterie.pid" \
      "$WQ/seance/mise-au-point.json" "$WQ/seance/l-finale.json" "$WQ/seance/L_FINALE.txt" "$WQ/seance/resume.json" "$WQ/seance/resume.txt"
rm -f "$WQ/seance/etapes/corrige-qualite".* "$WQ/seance/etapes/corrige-montee".*
"$VTAU/bin/python" - "$WQ/seance" <<'EOF'
import json, os, sys
sys.path.insert(0, os.environ["FAUX_DEPOT"])
from charge.mise_au_point import chaine_corrige
s = sys.argv[1]
g = json.load(open(os.path.join(s, "genou-temoin.json")))["genou"]
if not g:
    sys.exit("séance A sans genou : la séance Q ne peut pas être forgée")
c = chaine_corrige(g, float(os.environ["PAS_AFFINAGE"]))
open(os.path.join(s, "corrige", "grille.txt"), "w").write(f"{c[0]} p{c[0]} valide\n{c[1]} p{c[1]} valide\n")
open(os.path.join(s, "grille-forgee.txt"), "w").write(f"répétition à sec : bras corrigé forgé à {c[0]} et {c[1]} validés\n")
EOF
PROTOCOLE="$BASE/protocole-q.md" PROVENANCE="$BASE/provenance-q.json" map --a-sec "$WQ" --nom q --periode 5 --adaptateur "$AD" > "$BASE/q.log" 2>&1
code_q=$?
tuer_arbre_a_sec() { local p; for p in $(pgrep -P "$1" 2>/dev/null); do tuer_arbre_a_sec "$p"; done; kill "$1" 2>/dev/null; }
for x in a q t m1 m2 m3 m4 m5; do for f in minuterie.pid mcp.pid routeur.pid; do [ -f "$BASE/machine-$x/$f" ] && tuer_arbre_a_sec "$(cat "$BASE/machine-$x/$f")"; done; done

"$VTAU/bin/python" - "$BASE" "$SHA" "$code_a" "$code_q" <<'CONTROLE'
import json, os, re, sys
sys.path.insert(0, os.environ["FAUX_DEPOT"])
from charge import mise_au_point as m
from charge.campagne_v9 import lire_gabarit, lire_l_finale
base, SHA, code_a, code_q = sys.argv[1], sys.argv[2], int(sys.argv[3]), int(sys.argv[4])
M = os.path.join(base, "mac"); P0 = os.path.join(os.environ["FAUX_DEPOT"], "banc", "PROTOCOLE.md")
lire = lambda *p: open(os.path.join(*p), errors="replace").read() if os.path.exists(os.path.join(*p)) else ""
existe = lambda *p: os.path.exists(os.path.join(*p))
args = lire(base, "faux-args.log").splitlines()
MONTEE = [int(x) for x in os.environ["DEBITS_MONTEE"].split(",")]; PAS = float(os.environ["PAS_AFFINAGE"])
ok = []
def c(v, t): ok.append(bool(v)); print(("  OK    " if v else "  ÉCHEC ") + t)
def tete(p):
    for l in open(p):
        d = json.loads(l)
        if d.get("type") == "seance":
            return d
def services(x):
    r = []
    for i, l in enumerate(args):
        if l.startswith("vllm serve ") and not l.startswith("vllm serve (") and f"/machine-{x}/" in l:
            r.append((l, " ".join(args[i + 1:i + 3])))
    return r
def dernier(l, opt):
    v = re.findall(re.escape(opt) + r" (\S+)", l)
    return v[-1] if v else None
def spec(l): return json.loads(l.split("--speculative-config ")[1].split(" --")[0])
def conforme(l, suite, distille, gabarit):
    return (("/gemma-4-26B-A4B-distille " in l and dernier(l, "--served-model-name") == "gemma-4-26B-A4B-distille") if distille
            else (l.startswith("vllm serve google/gemma-4-26B-A4B-it ") and "--revision 4d7ae4984b7db7de8f8457170b3f1a419ee76d52" in l)) \
        and "--quantization fp8" in l and dernier(l, "--chat-template").endswith("/" + os.path.basename(m.GABARITS[gabarit][0])) \
        and dernier(l, "--chat-template-content-format") == "string" \
        and spec(l) == {"method": "mtp", "model": "google/gemma-4-26B-A4B-it-assistant", "revision": "6e5aaaf4c42b98394530b8fda2e95cadd65c151c",
                        "num_speculative_tokens": 3, "disable_eagle_block_drop": True} \
        and dernier(l, "--prefix-cache-retention-interval") == "32" and dernier(l, "--kv-offloading-size") == "200" \
        and dernier(l, "--gpu-memory-utilization") == "0.47" and dernier(l, "--max-num-batched-tokens") == "4096" \
        and dernier(l, "--max-num-seqs") == "64" and dernier(l, "--stream-interval") == "4" \
        and dernier(l, "--prefix-caching-hash-algo") == "xxhash" and '"video":0' in l and "--enable-prompt-tokens-details" in l \
        and "--kv-cache-dtype" not in l and "AGENT_OFFLOAD_PRIO=normale" in suite and "VLLM_USE_SIMPLE_KV_OFFLOAD=1" in suite
def calme_convs(d):
    return [x for x in map(json.loads, open(os.path.join(d, "journal.jsonl"))) if x.get("type") == "conversation"]
print("\nCONTRÔLE DE LA RÉPÉTITION À SEC DE LA MISE AU POINT V9")
# ---------------------------------------------------------------- 1. refus côté Mac
def refus(n, motif): t = lire(base, f"refus-{n}.log"); return motif in t and "code 3" in t and not existe(M, f"refus-{n}")
c(refus(1, "REFUS : --adaptateur"), "refus : adaptateur sans adaptateur.safetensors")
c(refus(2, "REFUS : L_FINALE vaut déjà « 400 »"), "refus : L_FINALE déjà inscrit dans le protocole (pas d'écrasement silencieux)")
c(refus(3, "REFUS : le protocole dit « ADAPTATEUR_26_SHA256 = aucun »"), "refus : protocole « aucun » et un adaptateur donné")
# ---------------------------------------------------------------- 2. arrêts côté machine
for n, motif, quoi in [(1, "GRAINE_ENREG=2026 refusée : 2026", "graine 2026"),
                       (2, "GRAINE_ENREG=7300101 refusée : la graine des données de la distillation", "graine de la distillation"),
                       (3, "refusée : la graine officielle v8 (révélée)", "graine v8 révélée"),
                       (4, "PARTIE=test : la mise au point ne joue que le développement", "partie « test »"),
                       (5, "adaptateur distillé absent ou d'une autre empreinte", "adaptateur d'une autre empreinte")]:
    j = lire(base, f"machine-m{n}", "seance", "seance.log")
    c("séance : ARRÊT : " in j and motif in j and not existe(base, f"machine-m{n}", "seance", "etapes", "installation.fait") and not services(f"m{n}")
      and "destruction SIMULÉE" in lire(M, f"m{n}.log"), f"arrêt avant l'installation et tout service : {quoi} ; machine copiée puis détruite")
# ---------------------------------------------------------------- 3. le temps
ST = os.path.join(M, "t"); dt = json.load(open(os.path.join(ST, "mise-au-point.json"))) if existe(ST, "mise-au-point.json") else {}
jt = lire(ST, "seance.log")
c(dt and dt.get("L_FINALE") is None and "NON JOUÉ faute de temps" in jt and not [q for q in os.listdir(os.path.join(ST, "temoin")) if q.startswith("p")]
  and "inscription REFUSÉE" in lire(M, "t.log") and lire(base, "protocole-t.md") == lire(P0),
  "aucun palier ne tient dans le temps : pas de L_FINALE, inscription refusée, protocole intact")
sv = services("t")
c(len(sv) == 2 and all(conforme(l, s, False, "actuel") for l, s in sv), "t : le 26B d'origine servi en deux instances, exactement comme la campagne")
# ---------------------------------------------------------------- 4. la séance A
SA = os.path.join(M, "a"); ja = lire(SA, "seance.log"); la = lire(M, "a.log")
c(code_a == 0 and existe(M, "a-copie-verifiee.json") and "destruction SIMULÉE" in la, f"A finie (code {code_a}), copie vérifiée, destruction")
c("minuterie lancée (150 min)" in ja, "A : minuterie de 2 h 30")
c(f"poids : distillés (adaptateur {SHA}" in lire(M, "a.log") or f"poids : distillés (adaptateur {SHA}" in lire(base, "a.log"), "A : poids distillés (adaptateur envoyé)")
c("fusion : identique à la séance de distillation" in ja and "finale servie avec les poids : distillés" in ja, "A : adaptateur refondu sur la machine (voie A), fusion identique")
sa = services("a")
c(len(sa) >= 2 and all(conforme(l, s, True, "actuel") for l, s in sa[:2]) and sorted(int(dernier(l, "--port")) for l, _ in sa[:2]) == [8501, 8502],
  "A : deux instances comme la campagne (poids distillés, FP8, MTP 3, gabarit actuel, rétention 32, 4 096 × 64, 0,47, hôte 200 Gio, xxhash)")
E = os.path.join(SA, "rejeu", "conversations.jsonl")
eh = json.loads(open(E).readline())
te = tete(os.path.join(SA, "enregistrement", "journal.jsonl")); cf = te["config"]
convs_e = calme_convs(os.path.join(SA, "enregistrement"))
textes = lire(SA, "rejeu", "conversations-texte.jsonl").splitlines()
c(eh["partie"] == "dev" and eh["graine"] == 7301117 and eh["variante"] == "maxi" and eh["gabarit_sha256"] == m.GABARITS["actuel"][1]
  and cf["partie"] == "dev" and str(cf["graine"]) == "7301117" and te["banc"]["variante"] == ["calcule", "court", "parallele", "rigueur"]
  and len(convs_e) == 12 and len(textes) == 12 and cf["robots_ia"] == 0,
  f"A : enregistrement de 12 conversations de développement, graine 7301117, agent maxi, textes complets ({len(textes)}), en-tête du gabarit actuel")
T = os.path.join(SA, "temoin"); joues = m.lire_grille(os.path.join(T, "grille.txt"))
regle = all(m.suivant(joues[:k], MONTEE, PAS) == joues[k][0] for k in range(len(joues))) and m.suivant(joues, MONTEE, PAS) is None
g = json.load(open(os.path.join(SA, "genou-temoin.json")))
c(joues and regle and g["genou"] == m.genou(joues, MONTEE, PAS)["genou"], f"A : montée puis affinage selon la règle : {joues} ; genou {g['genou']} ({g['forme']})")
emp_t = None
for d, _ in joues:
    t = tete(os.path.join(T, f"p{d}", "journal.jsonl")); emp_t = emp_t or t["robot"]["empreinte"]
    bon = t["robot"]["type"] == "rejeu" and t["robot"]["empreinte"] == emp_t and str(t["config"]["graine"]) == "7301117" \
        and t["config"]["chauffe_max_s"] == float(os.environ["CHAUFFE_MAX_S"]) and t["config"]["fenetre_s"] == float(os.environ["FENETRE_S"]) \
        and t["config"]["paliers"] == [d]
    if not bon:
        break
c(joues and bon, "A : chaque palier du témoin est un rejeu sans robots du même enregistrement, même calendrier (graine 7301117)")
C = os.path.join(SA, "corrige"); b = json.load(open(os.path.join(C, "bilan-ids.json"))) if existe(C, "bilan-ids.json") else {}
jc = m.lire_grille(os.path.join(C, "grille.txt"))
attendu = m.chaine_corrige(g["genou"], PAS)[:2] if g["genou"] else []
ordre_ok = bool(jc) and jc[0][0] == attendu[0] and (len(jc) == 1 and jc[0][1] != "valide" or [d for d, _ in jc[:2]] == attendu)
emp_c = tete(os.path.join(C, f"p{jc[0][0]}", "journal.jsonl"))["robot"]["empreinte"] if jc else None
c(b.get("remplacements", 0) > 0 and ordre_ok and emp_c and emp_c != emp_t
  and str(tete(os.path.join(C, f"p{jc[0][0]}", "journal.jsonl"))["config"]["graine"]) == "7301117",
  f"A : bras corrigé : {b.get('remplacements')} réécritures, rejoué au genou puis à + 5 % ({jc}), autre enregistrement, même calendrier")
da = json.load(open(os.path.join(SA, "mise-au-point.json")))
re_a = m.decision_seance(SA, 6)
c(da["gabarit"] == re_a["gabarit"] and da["L_FINALE"] == re_a["L_FINALE"] and da["L_FINALE"] == m.arrondi(da["genou_retenu"] * 0.95),
  f"A : décision recalculée sur la copie : gabarit « {da['gabarit']} », L_FINALE {da['L_FINALE']} = genou retenu {da['genou_retenu']} × 0,95")
lf = json.load(open(os.path.join(SA, "l-finale.json")))
c(lf["L_FINALE"] == da["L_FINALE"] and lire(SA, "L_FINALE.txt").strip() == str(da["L_FINALE"]) and existe(SA, "resume.json") and existe(SA, "resume.txt"),
  "A : L_FINALE lisible par le Mac (l-finale.json, L_FINALE.txt), résumé")
pa = lire(base, "protocole-a.md")
c(lire_l_finale(os.path.join(base, "protocole-a.md")) == str(da["L_FINALE"]) and lire_gabarit(os.path.join(base, "protocole-a.md")) == da["gabarit"]
  and pa.replace(f"`L_FINALE = {da['L_FINALE']}`", "`L_FINALE = A_REMPLIR`").replace(f"`GABARIT_26 = {da['gabarit']}`", "`GABARIT_26 = A_REMPLIR`") == lire(P0)
  and existe(base, "provenance-a.json") and lire(P0).count("`L_FINALE = A_REMPLIR`") == 1,
  "A : L_FINALE et GABARIT_26 inscrits dans le protocole (copie), rien d'autre ne change ; provenance écrite ; le protocole du dépôt intact")
# ---------------------------------------------------------------- 5. la séance Q (reprise, chemin de la qualité)
SQ = os.path.join(M, "q"); jq = lire(SQ, "seance.log")
c(code_q == 0 and existe(M, "q-copie-verifiee.json") and "relus dans" in jq, f"Q finie (code {code_q}) en reprise (réglages relus)")
c(jq.count("enregistrement : 12 conversations de développement") == 1 and jq.count("bras témoin : rejeu sans robots") == 1
  and m.lire_grille(os.path.join(SQ, "temoin", "grille.txt")) == joues, "Q : rien n'est rejoué (enregistrement, témoin)")
sq = services("q")
c(len(sq) == 2 and all(conforme(l, s, True, "corrige") for l, s in sq),
  "Q : service redémarré au gabarit corrigé (fichier à part, empreinte vérifiée), le reste identique")
ctl = json.load(open(os.path.join(SQ, "corrige", "controle-gabarit.json")))
c(ctl.get("actif") is True and "SIMULÉ" in ctl.get("note", ""), f"Q : contrôle du gabarit servi (à sec : {ctl.get('note')})")
cq = calme_convs(os.path.join(SQ, "corrige", "qualite"))
premiers = [x["conv"] for x in sorted(convs_e, key=lambda x: x["numero"])[:6]]
dq = json.load(open(os.path.join(SQ, "mise-au-point.json")))
c(sorted(x["conv"] for x in cq) == sorted(premiers) and dq["qualite"]["communs"] == 6,
  "Q : qualité du gabarit corrigé sur les 6 premiers passages de l'enregistrement, appariée passage par passage")
re_q = m.decision_seance(SQ, 6)
jcq = m.lire_grille(os.path.join(SQ, "corrige", "grille.txt"))
c(dq["gabarit"] == re_q["gabarit"] and dq["L_FINALE"] == re_q["L_FINALE"]
  and (dq["gabarit"] != "corrige" or (len(jcq) > 2 or "NON JOUÉ" in jq) and dq["L_FINALE"] == m.arrondi(dq["genou_corrige"] * 0.95)),
  f"Q : décision « {dq['gabarit']} » ({dq['pourquoi_pas_corrige'] or 'gain et qualité tenus'}), montée du corrigé {jcq}, L_FINALE {dq['L_FINALE']}")
c(lire_l_finale(os.path.join(base, "protocole-q.md")) == str(dq["L_FINALE"]) and lire_gabarit(os.path.join(base, "protocole-q.md")) == dq["gabarit"],
  f"Q : inscrit : L_FINALE = {dq['L_FINALE']}, GABARIT_26 = {dq['gabarit']}")
print("RÉSULTAT :", "réussi" if all(ok) else "ÉCHEC", f"({sum(ok)}/{len(ok)})", "·", base)
sys.exit(0 if all(ok) else 1)
CONTROLE
