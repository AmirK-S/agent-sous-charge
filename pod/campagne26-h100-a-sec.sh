#!/usr/bin/env bash
# Répétition à sec de la campagne officielle v9 (banc/PROTOCOLE.md, bloc v9) sur le Mac, avec les commandes exactes
# (pod/campagne26-h100-mac.sh → deux pod/essai-h100-mac.sh → pod/campagne26-h100.sh) : faux vLLM (deux instances du 26B
# qui se partagent la mémoire de la carte), vrai routeur, vrai banc d'E1 avec l'agent maxi, robots scriptés, faux point
# d'API pour la capacité des robots, un faux adaptateur distillé (fusion simulée), une graine v9 tirée dans un dossier de
# la répétition, la vraie graine v8 (révélée) pour le calme, et les vrais journaux v8 de la référence sur ce Mac.
# Protocole rempli pour l'occasion (copie) : L_FINALE = 40 (grille 34 à 46/min, à la portée du faux agent).
# 1. Dix refus côté Mac, avant toute machine : L_FINALE non fixé, gabarit non fixé, adaptateur manquant ou d'une autre empreinte,
#    référence v8 changée ou absente, graine absente, d'une autre empreinte, trop vieille, ou égale à la graine v8.
# 2. Côté machine : machine de 300 Gio (C) ; grille différente de celle de L (D) ; robots en panne : la rampe s'arrête au
#    premier palier, centre hors de portée, arrêt propre sans palier (E) ; B sans feu vert : la capacité, qui tient une
#    machine, ne tient pas les deux, arrêt propre (F).
# 3. La campagne : A (capacité imposée à 4,3 appels/s : plafond de l'instrument à 42/min) puis B au feu vert (rampe
#    calculée jusqu'à 1,3 × le besoin de 46/min), poids distillés refondus, qualité appariée aux deux calmes v8.
#   bash pod/campagne26-h100-a-sec.sh          # environ 40 minutes ; code 0 = tout passe
#   ROBOTS_IA_A_SEC=0 bash pod/campagne26-h100-a-sec.sh   # sans aucun appel au robot IA (aucune API payante)
set -uo pipefail
DEPOT="$(cd "$(dirname "$0")/.." && pwd)"
# shellcheck source=verrou-a-sec.sh
source "$DEPOT/pod/verrou-a-sec.sh"; prendre_verrou_a_sec campagne26-h100-a-sec
BASE="$HOME/.cache/agent-sous-charge/a-sec-campagne26/$(date +%Y%m%d-%H%M%S)"
machine() {   # machine <dossier> : une machine simulée (faux vllm, hf, nsys)
  mkdir -p "$1/venv/bin"
  for o in vllm hf nsys; do ln -sf "$DEPOT/pod/a-sec-h100/$o" "$1/venv/bin/$o"; done
  printf 'export PATH="%s/venv/bin:$PATH"\n' "$1" > "$1/venv/bin/activate"
}
GIO=1073741824
VTAU="$HOME/.cache/agent-sous-charge/venv-tau"
export A_SEC=1 VTAU ROBOT=scripte ROBOTS_IA="${ROBOTS_IA_A_SEC:-1}" CARTE=simulee BENCH_S=5 PY_MAC=python3 ATTENTE_PAS_S=5 PY_TAU="$VTAU/bin/python"
export FAUX_DEPOT="$DEPOT" FAUX_ARGS="$BASE/faux-args.log" VLLM_CACHE_ROOT="$BASE/vllm-cache"
export DEST_RACINE="$BASE/mac" SHM_LIBRE_OCTETS=$((300 * GIO)) MEMOIRE_OCTETS=$((684 * GIO))
export N_CALME=6 CONCURRENCE=3
export CHAUFFE_MIN_S=45 CHAUFFE_MAX_S=60 STABILITE_S=20 FENETRE_S=90 VIDAGE_MAX_S=120 FACTEUR_REFLEXION=0.12
export CAPACITE_DUREE_S=5 CAPACITE_URL="http://127.0.0.1:8399/v1/chat/completions"
export PORTS_B="PORT_VLLM=8100 PORT_MCP=8865"
mkdir -p "$DEST_RACINE" "$BASE/distillation/entrainement"
echo "Répétition à sec de la campagne v9 · sortie $BASE"
(cd "$DEPOT" && PYTHONPATH="$DEPOT" exec "$VTAU/bin/python" -m charge.faux_agent --port 8399 --vitesse 20 --max-seqs 512 \
  --nom faux-robot) > "$BASE.faux-robot.log" 2>&1 &
faux_robot=$!
(cd "$DEPOT" && PYTHONPATH="$DEPOT" exec "$VTAU/bin/python" -m charge.faux_agent --port 8398 --erreurs 1.0 \
  --nom faux-robot-en-panne) > "$BASE.faux-robot-panne.log" 2>&1 &
faux_panne=$!

# un faux adaptateur (la fusion est simulée : seul adaptateur.json est lu) et le fusion.json de « sa » séance
AD="$BASE/distillation/entrainement"
head -c 4096 /dev/urandom > "$AD/adaptateur.safetensors"
echo '{"rang": 32, "alpha": 32, "cibles": ["model.language_model.layers.0.self_attn.q_proj"]}' > "$AD/adaptateur.json"
python3 -c "import json; json.dump({'simule': True, 'adaptateur': json.load(open('$AD/adaptateur.json'))}, open('$BASE/distillation/fusion.json', 'w'))"
SHA=$(shasum -a 256 "$AD/adaptateur.safetensors" | cut -c1-64)
mkdir -p "$BASE/autre"; head -c 4096 /dev/urandom > "$BASE/autre/adaptateur.safetensors"; cp "$AD/adaptateur.json" "$BASE/autre/"
# le protocole rempli (copie) : L_FINALE = 40, l'adaptateur de la répétition, le gabarit corrigé
P_OK="$BASE/protocole-rempli.md"
# (quelles que soient les valeurs déjà inscrites dans le protocole du dépôt : 17/11, L_FINALE, gabarit et adaptateur remplis)
sed -e 's/`L_FINALE = [^`]*`/`L_FINALE = 40`/' -e "s/\`ADAPTATEUR_26_SHA256 = [^\`]*\`/\`ADAPTATEUR_26_SHA256 = $SHA\`/" \
  -e 's/`GABARIT_26 = [^`]*`/`GABARIT_26 = corrige`/' \
  "$DEPOT/banc/PROTOCOLE.md" > "$P_OK"
P_SANS_L="$BASE/protocole-sans-l.md"; sed -e 's/`L_FINALE = 40`/`L_FINALE = A_REMPLIR`/' "$P_OK" > "$P_SANS_L"
P_SANS_GABARIT="$BASE/protocole-sans-gabarit.md"; sed -e 's/`GABARIT_26 = corrige`/`GABARIT_26 = A_REMPLIR`/' "$P_OK" > "$P_SANS_GABARIT"
FINALE="grille:34,36,38,40,42,44,46"
python3 -c "import json; a = json.load(open('$DEPOT/banc/reference-v8.json')); a['robot']['empreinte_prompt'] = '0000'; json.dump(a, open('$BASE/reference-v8-changee.json', 'w'))"
campagne() { bash "$DEPOT/pod/campagne26-h100-mac.sh" "$@"; }
refus() {   # refus <n> <variables…> -- <arguments> : une commande du Mac qui doit refuser
  local n="$1"; shift; local vars=(); while [ "$1" != -- ]; do vars+=("$1"); shift; done; shift
  env ${vars[@]+"${vars[@]}"} bash "$DEPOT/pod/campagne26-h100-mac.sh" --a-sec "$BASE/jamais-a" "$BASE/jamais-b" --nom "refus-$n" "$@" > "$BASE/refus-$n.log" 2>&1
  echo "code $?" >> "$BASE/refus-$n.log"
}

echo "== tirage de la graine officielle v9 (dossier de la répétition)"
(cd "$DEPOT" && python3 -m charge.calendrier tirer --nom officielle-v9 --dossier "$BASE/graines") > "$BASE/tirage.log" 2>&1
E=$(sed -n 's/.*: \([0-9a-f]*\)$/\1/p' "$BASE/tirage.log")
E8=$(python3 -c "import json; print(json.load(open('$DEPOT/banc/graine-officielle.json'))['empreinte'])")
mkdir -p "$BASE/graines-vieille" "$BASE/graines-v8"
cp -p "$BASE/graines/officielle-v9.json" "$BASE/graines-vieille/"; touch -t "$(date -v-3d +%Y%m%d%H%M)" "$BASE/graines-vieille/officielle-v9.json"
cp "$DEPOT/banc/graine-officielle.json" "$BASE/graines-v8/officielle-v9.json"
OK=(PROTOCOLE="$P_OK" GRAINES_DIR="$BASE/graines" EMPREINTE_ATTENDUE="$E")
echo "== dix refus côté Mac"
refus 1 PROTOCOLE="$P_SANS_L" GRAINES_DIR="$BASE/graines" EMPREINTE_ATTENDUE="$E" -- --adaptateur "$AD"   # L à remplir
refus 2 "${OK[@]}" --                                                                         # adaptateur retenu, non donné
refus 3 "${OK[@]}" -- --adaptateur "$BASE/autre"
refus 4 "${OK[@]}" ATTENDU_V8="$BASE/reference-v8-changee.json" -- --adaptateur "$AD"
refus 5 "${OK[@]}" REFERENCES_V8="b2=$BASE/vide a4=$BASE/vide" -- --adaptateur "$AD"
refus 6 PROTOCOLE="$P_OK" GRAINES_DIR="$BASE/graines-vide" EMPREINTE_ATTENDUE="$E" -- --adaptateur "$AD"
refus 7 PROTOCOLE="$P_OK" GRAINES_DIR="$BASE/graines" EMPREINTE_ATTENDUE=0000 -- --adaptateur "$AD"
refus 8 PROTOCOLE="$P_OK" GRAINES_DIR="$BASE/graines-vieille" EMPREINTE_ATTENDUE="$E" -- --adaptateur "$AD"
refus 9 PROTOCOLE="$P_OK" GRAINES_DIR="$BASE/graines-v8" EMPREINTE_ATTENDUE="$E8" -- --adaptateur "$AD"
refus 10 PROTOCOLE="$P_SANS_GABARIT" GRAINES_DIR="$BASE/graines" EMPREINTE_ATTENDUE="$E" -- --adaptateur "$AD"

echo "== côté machine : C (300 Gio), D (grille fausse), E (robots en panne), F (B sans feu vert)"
seule() {   # seule <lettre> <variables de la machine> : une machine lancée seule par essai-h100-mac.sh
  local x="$1" W="$BASE/machine-$1"; machine "$W"
  DEST="$DEST_RACINE" bash "$DEPOT/pod/essai-h100-mac.sh" --script pod/campagne26-h100.sh --a-sec "$W" --nom "machine-$x" --periode 5 \
    --envoyer "$BASE/graines/officielle-v9.json=graines/officielle-v9.json" --env "L_FINALE=40 DEBITS_FINALE=$FINALE $2" > "$BASE/machine-$x.log" 2>&1
  echo "code $?" >> "$BASE/machine-$x.log"
}
seule c "PORT_VLLM=8400 PORT_MCP=9165 MEMOIRE_OCTETS=$((300 * GIO))"
seule d "PORT_VLLM=8400 PORT_MCP=9165 DEBITS_FINALE=grille:30,40,240,250,260,270,280"
seule e "PORT_VLLM=8200 PORT_MCP=8965 CAPACITE_URL=http://127.0.0.1:8398/v1/chat/completions" &
pe=$!
seule f "PORT_VLLM=8300 PORT_MCP=9065 ROLE=b FEU_MAX_MIN=1 CAPACITE_PALIERS=2:5,5:5" &
pf=$!
wait "$pe" "$pf"

echo "== la campagne : A puis B au feu vert, poids distillés"
WA="$BASE/machine-a"; WB="$BASE/machine-b"; machine "$WA"; machine "$WB"
env "${OK[@]}" VARS_A_EN_PLUS="CAPACITE_PALIERS=1:5,2:5,4.3:5" \
  bash "$DEPOT/pod/campagne26-h100-mac.sh" --a-sec "$WA" "$WB" --nom campagne --periode 5 --adaptateur "$AD"
code=$?
kill "$faux_robot" "$faux_panne" 2>/dev/null
tuer_arbre_a_sec() { local p; for p in $(pgrep -P "$1" 2>/dev/null); do tuer_arbre_a_sec "$p"; done; kill "$1" 2>/dev/null; }
for x in a b c d e f; do for f in minuterie.pid mcp.pid routeur.pid; do [ -f "$BASE/machine-$x/$f" ] && tuer_arbre_a_sec "$(cat "$BASE/machine-$x/$f")"; done; done

"$VTAU/bin/python" - "$BASE" "$E" "$E8" "$code" "$FINALE" "$SHA" <<'CONTROLE'
import json, os, re, sys
sys.path.insert(0, os.environ["FAUX_DEPOT"])
base, E, E8, code, FIN, SHA = sys.argv[1], sys.argv[2], sys.argv[3], int(sys.argv[4]), sys.argv[5], sys.argv[6]
M = os.path.join(base, "mac")
lire = lambda *p: open(os.path.join(*p), errors="replace").read() if os.path.exists(os.path.join(*p)) else ""
existe = lambda *p: os.path.exists(os.path.join(*p))
args = lire(base, "faux-args.log").splitlines()
ok = []
def c(v, t): ok.append(bool(v)); print(("  OK    " if v else "  ÉCHEC ") + t)
def refus(n, motif): t = lire(base, f"refus-{n}.log"); return motif in t and "code 3" in t and not existe(M, f"refus-{n}-a")
def tete(p):
    for l in open(p):
        d = json.loads(l)
        if d.get("type") == "seance":
            return d
def services(x):   # les lignes « vllm serve » d'une machine, avec la ligne des greffons et l'environnement qui suivent
    r = []
    for i, l in enumerate(args):
        if l.startswith("vllm serve ") and not l.startswith("vllm serve (") and f"/machine-{x}/" in l:
            suite = args[i + 1:i + 3]
            r.append((l, " ".join(suite)))
    return r
def dernier(l, opt):
    v = re.findall(re.escape(opt) + r" (\S+)", l)
    return v[-1] if v else None
def spec(l): return json.loads(l.split("--speculative-config ")[1].split(" --")[0])
print("\nCONTRÔLE DE LA RÉPÉTITION À SEC DE LA CAMPAGNE V9")
# ---------------------------------------------------------------- 1. refus côté Mac
c(refus(1, "REFUS : L_FINALE n'est pas fixé dans le protocole (« A_REMPLIR »"), "refus : L_FINALE pas encore fixé dans le protocole du dépôt")
c(refus(2, "REFUS : le protocole retient les poids distillés"), "refus : poids distillés retenus, adaptateur non donné")
c(refus(3, "REFUS : adaptateur d'empreinte"), "refus : adaptateur d'une autre empreinte que celle du protocole")
c(refus(4, "REFUS : la référence v8 n'est plus celle que rendrait ce code") and "robot empreinte_prompt" in lire(base, "refus-4.log"),
  "refus : identité de la référence v8 changée (empreinte du robot) : la référence n'est plus comparable")
c(refus(5, "REFUS : la référence v8 n'est plus celle") and "calme v8 absent" in lire(base, "refus-5.log"), "refus : journaux v8 de la référence absents")
c(refus(6, "REFUS : pas de graine officielle"), "refus : sans graine officielle v9")
c(refus(7, "REFUS : la graine ("), "refus : graine d'une autre empreinte que celle commitée")
c(refus(8, "REFUS : la graine a été tirée il y a"), "refus : graine tirée il y a trois jours (48 h au plus)")
c(refus(9, "REFUS : la graine v9 est la graine v8"), "refus : la graine v9 est la graine v8 révélée")
c(refus(10, "REFUS : GABARIT_26 n'est pas fixé dans le protocole"), "refus : GABARIT_26 pas encore inscrit par la mise au point")
# ---------------------------------------------------------------- 2. côté machine
jc = lire(base, "machine-c", "seance", "seance.log")
c("ARRÊT : machine non conforme pour la campagne" in jc and not existe(base, "machine-c", "seance", "m2-finale")
  and not services("c"), "machine de 300 Gio : arrêt avant tout service")
jd = lire(base, "machine-d", "seance", "seance.log")
c("ARRÊT : DEBITS_FINALE=grille:30,40,240" in jd and "n'est pas la grille v9 de L_FINALE=40 (grille:34,36,38,40,42,44,46)" in jd
  and not existe(base, "machine-d", "seance", "etapes", "installation.fait") and not services("d"),
  "grille différente de celle de L_FINALE : arrêt avant l'installation et les poids")
SE = os.path.join(base, "machine-e", "seance"); je = lire(SE, "seance.log")
ce = json.load(open(os.path.join(SE, "m2-finale", "capacite-robots.json"))) if existe(SE, "m2-finale", "capacite-robots.json") else {"paliers": []}
pe = json.load(open(os.path.join(SE, "m2-finale", "plafond.json"))) if existe(SE, "m2-finale", "plafond.json") else {}
c(len(ce["paliers"]) == 1 and "rampe arrêtée" in lire(SE, "m2-finale", "capacite-robots.log") and pe.get("centre_jouable") is False
  and "ARRÊT PROPRE" in je and not any(re.fullmatch(r"p\d+", x) for x in os.listdir(os.path.join(SE, "m2-finale")))
  and existe(SE, "etapes", "m2-capacite.echec"),
  f"E, robots en panne : la rampe s'arrête au premier palier ({len(ce['paliers'])} joué sur 6), centre hors de portée, arrêt propre sans palier")
SF = os.path.join(base, "machine-f", "seance"); jf = lire(SF, "seance.log")
pf = json.load(open(os.path.join(SF, "m2-finale", "plafond.json"))) if existe(SF, "m2-finale", "plafond.json") else {}
c("PAS DE FEU VERT en 1 min" in jf and pf.get("multiplicateur") == 2 and pf.get("tenu_appels_s") == 5 and pf.get("centre_jouable") is False
  and "ARRÊT PROPRE" in jf and not any(re.fullmatch(r"p\d+", x) for x in os.listdir(os.path.join(SF, "m2-finale"))),
  f"F, B sans feu vert : 5 appels/s tiennent une machine (49,5/min) mais pas deux ({pf.get('debit_max_min')}/min < 40) : arrêt propre")
for x in "ef":
    sv = services(x)
    c(len(sv) == 2 and all(l.startswith("vllm serve google/gemma-4-26B-A4B-it ") and "--revision 4d7ae4984b7db7de8f8457170b3f1a419ee76d52" in l
                           and "--served-model-name" not in l for l, _ in sv),
      f"{x} : sans adaptateur, les deux instances servent le 26B d'origine à sa révision épinglée")
# ---------------------------------------------------------------- 3. la campagne
cl = lire(M, "campagne.log")
c(code == 0, f"la campagne finit (code {code})")
c("grille de la finale (L_FINALE = 40/min, 0,85 à 1,15 L) : grille:34,36,38,40,42,44,46" in cl, "grille v9 calculée depuis L_FINALE lu dans le protocole : 34 à 46/min")
c("référence v8 : IDENTIQUE" in cl and "paliers v8 rejugés par HEAD" in cl, "identité de la référence v8 vérifiée, paliers v8 rejugés par le code du commit")
c(f"poids : distillés (adaptateur {SHA}" in cl, "poids distillés retenus par le protocole, adaptateur d'empreinte conforme")
ts = lambda j, motif: next((l[:20] for l in j.splitlines() if motif in l), None)
ja, jb = lire(base, "machine-a", "seance", "seance.log"), lire(base, "machine-b", "seance", "seance.log")
fin_a, rampe_b = ts(ja, "GRILLE FINIE"), ts(jb, "capacité des robots : rampe")
c(fin_a and rampe_b and rampe_b >= fin_a and ("feu vert reçu" in jb or "feu vert déjà posé" in jb) and "feu vert posé sur B" in cl
  and "PAS DE FEU VERT" not in jb,
  f"décalées : B attend le feu vert ; sa capacité puis sa grille commencent ({rampe_b}) après la fin de la grille de A ({fin_a})")
vus_v8 = set()
for l in open(os.path.expanduser("~/.cache/agent-sous-charge/seances/campagne-h100-20261116-1350-b2/m1-reference/calme/journal.jsonl")):
    d = json.loads(l)
    if d.get("type") == "conversation":
        vus_v8.add(d["conv"])
lim = {}
for x in "ab":
    W = os.path.join(base, f"machine-{x}"); S = os.path.join(W, "seance"); j = lire(S, "seance.log"); D = os.path.join(S, "m2-finale")
    c(f"graine officielle « officielle-v9 » (paliers) lue dans {W}/graines, empreinte {E}" in j and f"empreinte {E8})" in j,
      f"{x} : graine v9 des paliers reçue et vérifiée ; graine v8 du calme vérifiée")
    c("fusion : identique à la séance de distillation (adaptateur)" in j and "finale servie avec les poids distillés" in j,
      f"{x} : adaptateur refondu dans les poids d'origine, fusion identique à celle de la séance")
    c("serveur MCP relancé avec la variante « maxi »" in j and "correctif de l'hôte : simulé" in j and "xxhash : simulé" in j,
      f"{x} : serveur MCP avec l'agent maxi, correctif de l'hôte, xxhash")
    sv = services(x)
    ports = sorted(int(dernier(l, "--port")) for l, _ in sv)
    attendu_ports = [8001, 8002] if x == "a" else [8101, 8102]
    bons = []
    for l, suite in sv:
        sp = spec(l)
        bons.append("/gemma-4-26B-A4B-distille " in l and dernier(l, "--served-model-name") == "gemma-4-26B-A4B-distille"
                    and "--quantization fp8" in l and dernier(l, "--chat-template").endswith("/tool_chat_template_gemma4_outils_figes_corrige.jinja")
                    and dernier(l, "--chat-template-content-format") == "string"
                    and sp == {"method": "mtp", "model": "google/gemma-4-26B-A4B-it-assistant", "revision": "6e5aaaf4c42b98394530b8fda2e95cadd65c151c",
                               "num_speculative_tokens": 3, "disable_eagle_block_drop": True}
                    and dernier(l, "--prefix-cache-retention-interval") == "32" and dernier(l, "--kv-offloading-size") == "200"
                    and dernier(l, "--gpu-memory-utilization") == "0.47" and dernier(l, "--max-num-batched-tokens") == "4096"
                    and dernier(l, "--max-num-seqs") == "64" and dernier(l, "--stream-interval") == "4"
                    and dernier(l, "--prefix-caching-hash-algo") == "xxhash" and '"video":0' in l
                    and "--kv-cache-dtype" not in l and "--enable-chunked-prefill" not in l
                    and "AGENT_OFFLOAD_PRIO=normale" in suite and "VLLM_USE_SIMPLE_KV_OFFLOAD=1" in suite)
    c(len(sv) == 2 and ports == attendu_ports and all(bons),
      f"{x} : deux instances (ports {ports}) : poids distillés, FP8 à la volée, MTP du 26B à 3 (bloc gardé), gabarit corrigé (GABARIT_26), rétention 32, "
      "4 096 × 64, place 0,47, hôte 200 Gio en connecteur simple, priorité normale, flux 4, xxhash, « video » 0, cache BF16")
    r = json.load(open(os.path.join(D, "routeur.json")))
    c(len(r["instances"]) == 2 and all(v > 0 for v in r["requetes"].values()), f"{x} : le routeur sert les deux instances : requêtes {r['requetes']}")
    sous = sorted(q for q in os.listdir(D) if re.fullmatch(r"p\d+(-r\d+)?", q))
    for q, cle in ([("calme", "calme")] + [(sous[0], "palier")] if sous else [("calme", "calme")]):
        t = tete(os.path.join(D, q, "journal.jsonl")); cf = t["config"]
        bon_graine = (t.get("nom"), t.get("empreinte")) == (("officielle-v8", E8) if q == "calme" else ("officielle-v9", E))
        c(bon_graine and cf["partie"] == "test" and t["banc"]["variante"] == ["calcule", "court", "parallele", "rigueur"]
          and t["banc"]["empreinte_reglement_outils"] == "e77ce6aa70b99aec" and (cf["robot_ia"] or {}).get("fournisseur") == "openai,azure,amazon-bedrock",
          f"{x}, {q} : graine {'v8' if q == 'calme' else 'v9'}, tâches de test, agent maxi (règlement et outils e77ce6aa…), robots répartis")
    conv = [d["conv"] for d in map(json.loads, open(os.path.join(D, "calme", "journal.jsonl"))) if d.get("type") == "conversation"]
    c(len(conv) == 6 and set(conv) <= vus_v8, f"{x} : les 6 passages du calme sont des passages du calme v8 de la référence (appariables)")
    c(existe(S, "moities-v9.json") and set(json.load(open(os.path.join(S, "moities-v9.json")))) >= {"soeurs", "independantes"},
      f"{x} : réussite au calme publiée par moitié du test (sœurs, indépendantes)")
    cap = json.load(open(os.path.join(D, "capacite-robots.json"))); pl = json.load(open(os.path.join(D, "plafond.json")))
    g = [int(v) for v in FIN[7:].split(",")]
    o = [(int(a), e) for a, _, e in (l.split() for l in open(os.path.join(D, "grille.txt")) if l.strip())]
    premiers = []
    for d, e in o:
        if d in [p for p, _ in premiers]:
            break
        premiers.append((d, e))
    etat = dict(premiers); attendu = [g[3]]
    plafond = pl["plafond"]
    if etat.get(g[3]) == "rejete":
        for d in reversed(g[:3]):
            attendu.append(d)
            if etat.get(d) != "rejete":
                break
    else:
        for d in g[4:]:
            if d > plafond:
                break
            attendu.append(d)
            if etat.get(d) == "rejete":
                break
    lp = json.load(open(os.path.join(S, "limite-v9.json"))); lim[x] = lp
    if x == "a":
        c("paliers imposés" in j and pl["tenu_appels_s"] == 4.3 and plafond == 42 and pl["centre_jouable"] and not pl["tout_jouable"],
          f"a : capacité imposée 4,3 appels/s : l'instrument tient {pl['debit_max_min']}/min, plafond 42, centre jouable")
        monte_jusqu_au_plafond = etat.get(40) == "valide" and etat.get(42) == "valide"
        c([d for d, _ in premiers] == attendu and (not monte_jusqu_au_plafond or (
              44 not in etat and existe(D, "plafond-instrument.txt") and "NON JOUÉ" in j and lp["forme"] == "au moins, limitée par l'instrument")),
          f"a : règle d'arrêt avec le plafond : {o} ; publié : {lp['texte']}")
    else:
        dem = [p["debit_demande_s"] for p in cap["paliers"]]
        c(len(dem) == 6 and abs(dem[-1] - 1.3 * 46 / 60 * 4.66) < 0.02 and pl["tout_jouable"] and "jusqu'à 1.3 × le besoin de 46/min" in j,
          f"b : rampe calculée de 6 paliers jusqu'à 1,3 × le besoin de 46/min ({dem[-1]} appels/s), toute la grille jouable")
        c([d for d, _ in premiers] == attendu and not existe(D, "plafond-instrument.txt"), f"b : règle d'arrêt (départ au centre) : {o} ; publié : {lp['texte']}")
    c(existe(D, "spec.json") and existe(S, "resume.json") and existe(M, f"campagne-{x}-copie-verifiee.json") and "destruction SIMULÉE" in lire(M, f"campagne-{x}.log"),
      f"{x} : acceptation du MTP, résumé, copie finale vérifiée, puis destruction")
res = json.load(open(os.path.join(M, "campagne-resultat.json")))
vals = [l["limite_h"] for l in lim.values() if l.get("limite_h")]
c(res["chiffre"].get("limite_h") == (min(vals) if len(vals) == 2 else None) and res["n0_retenu_h"] == 1384.565
  and (res["gain"] is None or abs(res["gain"] - res["chiffre"]["limite_h"] / 1384.565) < 0.001),
  f"chiffre : le plus bas des deux ({res['chiffre'].get('texte')}), gain sur la plus grande référence v8 : ×{res['gain']}")
q = json.load(open(os.path.join(M, "campagne-qualite.json")))
c(set(q["paires"]) == {"a-contre-b2", "a-contre-a4", "b-contre-b2", "b-contre-a4"} and all(p["total"]["communs"] == 6 for p in q["paires"].values())
  and res["qualite"]["paire_la_plus_defavorable"] in q["paires"],
  f"qualité appariée, quatre paires sur les mêmes passages (6 chacune), la plus défavorable décide : {res['qualite']['paire_la_plus_defavorable']} "
  f"({res['qualite']['ecart_le_plus_defavorable_points']} points ; faux agent)")
print("RÉSULTAT :", "réussi" if all(ok) else "ÉCHEC", f"({sum(ok)}/{len(ok)})", "·", base)
sys.exit(0 if all(ok) else 1)
CONTROLE
