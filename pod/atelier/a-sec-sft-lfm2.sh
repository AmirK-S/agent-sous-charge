# La répétition à sec de la location 1 du plan du 22/11 (contrôle technique de LFM2, SFT, qualité, vitesse du LFM2 entraîné),
# lue par pod/x30-26b-a-sec.sh quand X30_A_SEC_SFT=1 (après les refus du Mac et les tests de l'atelier ; mêmes faux outils) :
#   /bin/bash pod/sft-lfm2-a-sec.sh            # ≈ 25 min ; code 0 = tout passe
# Le chemin RÉEL du lancement : pod/sft-lfm2-mac.sh (corpus vérifié, compressé, envoyé ; VARS_EN_PLUS de la page § 6) →
# pod/x30-26b-mac.sh → pod/x30-26b.sh, puis le PILOTE AUTOMATIQUE (aucune commande du Mac : AUTO_SCRIPT, 1 min après
# l'ouverture) qui lance pod/atelier/sft-lfm2.sh. Le vrai corpus (224 Mo, 1,4 Mo compressé) voyage et son sha256 est
# revérifié sur la « machine » ; le trafic : une tranche du vrai enregistrement (30 conversations, converti par le vrai
# convertisseur pour un faux dépôt LFM2 au gabarit réel) ; LFM2 servi par servir_candidat.sh sur le faux vLLM.
# Ce qui est simulé, et seulement cela : arctic-inference (marqué installé), l'entraînement et la fusion (pod/sft_lfm2.py
# --simuler : vrai corpus lu et vérifié, vraie règle de durée, pertes inventées ; la fusion recopie le faux dépôt) ; les
# grilles réduites (60/min, mêmes configurations que les vraies, un essai chacune ; palier_dessus joué si 60 tient) ; la
# qualité au calme sur 6 passages, robots scriptés, porte à 0/6 (SFT_SEUIL_QUALITE=0 : le faux vLLM ne calcule pas ; la
# vraie porte, 310/360, est celle des tests) ; chauffe 30 s au lieu de 300.
# (relance du 22/11) la « machine » tourne avec un PATH sans les binaires absents de l'image (zstd, xz…) ; par défaut le
# chemin de la relance : phase 2 sautée (SFT_SANS_CONTROLE=1), phase 5 sans spéculation ni arctic-inference
# (SFT_SANS_SUFFIX=1) ; A_SEC_SFT_CONTROLE=1 rejoue le chemin de la location 1.
# (location 2 du 22/11, le défaut depuis) en plus : corpus v2, 3 époques, adaptateur par époque, qualités de LFM2 brut, de
# l'époque 3 puis de l'époque 2, ouverture sans le 26B, avec les réglages exacts de pod/page-depense-sft-lfm2-v2.md § 7 ;
# A_SEC_SFT_L2=0 rejoue la relance seule.
# (location 3 du 22/11, pod/page-depense-sft-lfm2-v3.md) A_SEC_SFT_L3=1 : corpus v3 (le vrai, son empreinte et sa porte de
# 24 contrôles), 5 époques, un adaptateur par époque, qualités après les époques 5, 4 puis 3 (pas de LFM2 brut), ouverture
# sans le 26B, phase 5 hors chemin (SFT_SANS_VITESSE=1) ; la location 2 reste le défaut ici.
echo "== SFT de LFM2 (location $( [ "${A_SEC_SFT_L3:-0}" = 1 ] && echo 3 || { [ "${A_SEC_SFT_L2:-1}" = 0 ] || [ "${A_SEC_SFT_CONTROLE:-0}" = 1 ] && echo 1 || echo 2; }) du 22/11) : les tests, puis la séance (sft-lfm2-mac.sh), pilote automatique"
( cd "$DEPOT" && PYTHONPATH="$DEPOT" "$PY" -W ignore -m unittest charge.tests.test_sft_lfm2 charge.tests.test_porte0 ) > "$BASE/tests-sft.log" 2>&1
echo "code $?" >> "$BASE/tests-sft.log"
REEL="${ENREGISTREMENT_REEL:-$HOME/.cache/agent-sous-charge/seances/mise-au-point-26b-20261117-0503/rejeu}"
GTOK="${GEMMA_TOKENIZER_MAC:-$HOME/.cache/agent-sous-charge/tokenizers/gemma-4-26b-a4b}"
[ -f "$REEL/conversations.jsonl" ] && [ -f "$GTOK/tokenizer.json" ] || { echo "ÉCHEC : enregistrement réel ($REEL) ou tokenizer de Gemma ($GTOK) absent"; exit 1; }
"$PY" "$DEPOT/pod/a-sec-h100/tranche_rejeu.py" "$REEL" "$BASE/enreg-reel" --conversations 30 > "$BASE/tranche.log" 2>&1 || { echo "ÉCHEC : tranche"; exit 1; }
# le lanceur refuse un corpus d'une autre empreinte (avant toute location)
head -c 1000 "$HOME/.cache/agent-sous-charge/corpus-lfm2/21-11/corpus.jsonl" > "$BASE/faux-corpus.jsonl"
CORPUS_LFM2="$BASE/faux-corpus.jsonl" bash "$DEPOT/pod/sft-lfm2-mac.sh" --a-sec "$BASE/jamais-s" --nom refus-sft --enregistrement "$BASE/enreg-reel" > "$BASE/refus-sft.log" 2>&1; echo "code $?" >> "$BASE/refus-sft.log"
WS="$BASE/machine-s"; machine "$WS"
GC="$BASE/sft-controle-court.yaml"; GV="$BASE/sft-vitesse-court.yaml"
sed -e 's/depart: 963/depart: 60/g' -e 's/essai_min: 19/essai_min: 3/g' "$DEPOT/pod/atelier/grilles/sft-lfm2-controle.yaml" > "$GC"
# la relance du 22/11 (le défaut ici) : phase 2 sautée (SFT_SANS_CONTROLE=1), phase 5 sans spéculation et sans
# arctic-inference (SFT_SANS_SUFFIX=1, sft-lfm2-vitesse-brut.yaml) ; A_SEC_SFT_CONTROLE=1 rejoue le chemin de la location 1
SANS_C=1; [ "${A_SEC_SFT_CONTROLE:-0}" = 1 ] && SANS_C=0
# (location 2 du 22/11, le défaut ici) le chemin de la relance plus : corpus v2 (le vrai, 228 Mo, son empreinte et sa porte),
# 3 époques, un adaptateur par époque, qualité de LFM2 brut puis après les époques 2 et 3, ouverture SANS le 26B (le faux
# `hf` recopie le tokenizer local de Gemma dans l'instantané, comme le vrai télécharge ses fichiers sans poids ; GEMMA_TOKENIZER
# n'est PAS posé : le chemin réel de installer.sh est joué) ; 7 s par pas simulés (7,13 mesurées à la location 1) et la borne
# de 150 min de la page ; A_SEC_SFT_L2=0 rejoue la relance seule
L2=1; { [ "${A_SEC_SFT_L2:-1}" = 0 ] || [ "$SANS_C" = 0 ]; } && L2=0
L3=0; [ "${A_SEC_SFT_L3:-0}" = 1 ] && [ "$SANS_C" = 1 ] && { L3=1; L2=1; }
if [ "$L3" = 1 ]; then
  # les réglages exacts de pod/page-depense-sft-lfm2-v3.md § 7 (7 s par pas simulés : 1 465 pas = 171 min sous la borne de 190)
  export SFT_CORPUS=v3 SFT_EPOQUES=5 SFT_QUALITE_EPOQUES="3 4 5" SFT_QUALITE_BRUT=0 SFT_SANS_26B=1 SFT_SANS_VITESSE=1 SFT_DUREE_MIN=190 SFT_QUALITE_RESERVE_MIN=20 FAUX_HF_GEMMA_TOKENIZER="$GTOK"
  EN_PLUS_A_SEC="SFT_S_PAR_PAS_SIMULE=7"
elif [ "$L2" = 1 ]; then
  export SFT_CORPUS=v2 SFT_EPOQUES=3 SFT_QUALITE_EPOQUES="2 3" SFT_QUALITE_BRUT=1 SFT_SANS_26B=1 SFT_DUREE_MIN=150 SFT_QUALITE_RESERVE_MIN=20 FAUX_HF_GEMMA_TOKENIZER="$GTOK"
  EN_PLUS_A_SEC="SFT_S_PAR_PAS_SIMULE=7"
else EN_PLUS_A_SEC="GEMMA_TOKENIZER=$GTOK SFT_S_PAR_PAS_SIMULE=20"; fi
GV_SRC="$DEPOT/pod/atelier/grilles/sft-lfm2-vitesse.yaml"; [ "$SANS_C" = 1 ] && GV_SRC="$DEPOT/pod/atelier/grilles/sft-lfm2-vitesse-brut.yaml"
sed -e 's/depart: 963/depart: 60/g' -e 's/essai_min: 19/essai_min: 3/g' "$GV_SRC" > "$GV"
: > "$FAUX_ARGS"
python3 -c "import json, time; json.dump({'id': 11, 'fin_absolue': int(time.time()) + 60000, 'debut_facturation': int(time.time()), 'prix_h': 1.75, 'reserve_trafic_usd': 3.15, 'plafond_usd': 14, 'hote': 'root@192.0.2.1', 'port_ssh': 22}, open('$BASE/loc-14.json', 'w'))"
# (incident du 22/11 : « zstd: command not found » sur la machine, invisible ici où zstd existe) la « machine » tourne avec un
# PATH sans les binaires absents de l'image (docker/Dockerfile) : chaque dossier du PATH qui en contient un est remplacé par
# un dossier de liens vers tout le reste ; essai-h100-mac.sh l'applique à tout ce qui tourne « sur la machine »
HORS_IMAGE="zstd unzstd zstdcat zstdmt pzstd xz unxz xzcat xzdec lzma unlzma lzcat lzmainfo pigz jq bc wget pv parallel gawk"
PM="$BASE/path-machine"; mkdir -p "$PM"; np_=""; i_=0
IFS=: read -r -a ds_ <<< "$PATH"
for d_ in "${ds_[@]}"; do
  [ -d "$d_" ] || continue
  t_=0; for b_ in $HORS_IMAGE; do [ -e "$d_/$b_" ] && t_=1; done
  if [ "$t_" = 1 ]; then
    i_=$((i_ + 1)); mkdir -p "$PM/$i_"
    for f_ in "$d_"/*; do n_="${f_##*/}"; case " $HORS_IMAGE " in *" $n_ "*) continue ;; esac; ln -s "$f_" "$PM/$i_/$n_"; done
    np_="$np_:$PM/$i_"
  else np_="$np_:$d_"; fi
done
export PATH_MACHINE_A_SEC="${np_#:}"
for b_ in $HORS_IMAGE; do PATH="$PATH_MACHINE_A_SEC" command -v "$b_" > /dev/null 2>&1 && echo "$b_" >> "$BASE/path-machine-fuites.txt"; done
echo "   (PATH de la machine sans : $HORS_IMAGE ; $(if [ "$L3" = 1 ]; then echo "location 3 : corpus v3, 5 époques, qualités 5, 4 et 3, sans le 26B, sans LFM2 brut, phase 5 hors chemin"; elif [ "$L2" = 1 ]; then echo "location 2 : corpus v2, 3 époques, qualités brut, 2 et 3, sans le 26B, phase 5 sans suffix"; elif [ "$SANS_C" = 1 ]; then echo "relance : phase 2 sautée, phase 5 sans suffix"; else echo "chemin de la location 1 : phase 2 jouée, suffix"; fi)"
SFT_SANS_CONTROLE=$SANS_C SFT_SANS_SUFFIX=$SANS_C VARS_EN_PLUS="$EN_PLUS_A_SEC X30_MOTEUR_CHAUFFE_S=30 SFT_GRILLE_CONTROLE=$GC SFT_GRILLE_VITESSE=$GV SFT_SEUIL_QUALITE=0 SFT_PERIODE_S=2 X30_LIBRE_GO_FORCE=200" \
  bash "$DEPOT/pod/sft-lfm2-mac.sh" --adaptateur "$AD" --a-sec "$WS" --nom s --periode 20 --enregistrement "$BASE/enreg-reel" --location "$BASE/loc-14.json" > "$BASE/s.log" 2>&1
code_s=$?
unset PATH_MACHINE_A_SEC
tuer() { local p; for p in $(pgrep -P "$1" 2>/dev/null); do tuer "$p"; done; kill "$1" 2>/dev/null; }
for f in mcp.pid routeur.pid collecte.pid vllm.pid; do [ -f "$WS/$f" ] && tuer "$(cat "$WS/$f")"; done

unset SFT_CORPUS SFT_EPOQUES SFT_QUALITE_EPOQUES SFT_QUALITE_BRUT SFT_SANS_26B SFT_SANS_VITESSE SFT_DUREE_MIN SFT_QUALITE_RESERVE_MIN FAUX_HF_GEMMA_TOKENIZER
"$PY" - "$BASE" "$code_s" "$SANS_C" "$HORS_IMAGE" "$( [ "$L3" = 1 ] && echo 3 || echo "$L2" )" <<'CONTROLE_S'
import glob, json, os, re, sys
base, code_s, sans_c, hors_image = sys.argv[1], int(sys.argv[2]), sys.argv[3] == "1", sys.argv[4].split()
l2 = sys.argv[5] in ("1", "3")
l3 = sys.argv[5] == "3"      # (location 3) corpus v3, 5 époques, qualités 5, 4, 3, ni LFM2 brut ni phase 5
M = os.path.join(base, "mac"); WS = os.path.join(base, "machine-s"); F = os.path.join(M, "s.finale", "seance")
AT = os.path.join(WS, "seance", "atelier"); ET = os.path.join(WS, "seance", "etapes")
lire = lambda *p: open(os.path.join(*p), errors="replace").read() if os.path.exists(os.path.join(*p)) else ""
existe = lambda *p: os.path.exists(os.path.join(*p))
jl = lambda *p: [json.loads(l) for l in open(os.path.join(*p)) if l.strip()] if existe(*p) else []
args = lire(base, "faux-args.log").splitlines()
ok = []
def v(x, t): ok.append(bool(x)); print(("  OK    " if x else "  ÉCHEC ") + t)
print("\nCONTRÔLE DE LA RÉPÉTITION À SEC DE LA LOCATION " + ("3" if l3 else "2" if l2 else "1") + " (SFT DE LFM2)")
v("code 0" in lire(base, "tests.log") and "code 0" in lire(base, "tests-sft.log") and "OK" in lire(base, "tests-sft.log"),
  "tests : charge.tests.test_x30, test_fin_machine, test_sft_lfm2, test_porte0")
v("code 3" in lire(base, "refus-sft.log") and "sha256" in lire(base, "refus-sft.log"), "refus côté Mac : un corpus d'une autre empreinte n'est jamais envoyé (code 3)")
sl = lire(F, "seance.log") or lire(WS, "seance", "seance.log")
ech = json.load(open(os.path.join(WS, "seance", "echeance.json"))) if existe(WS, "seance", "echeance.json") else {}
v(ech.get("plafond_usd") == 14 and ech.get("arret_dur_usd") == 13, f"budget : plafond du fichier de la location 14 $, arrêt dur 13 $ ({ech.get('plafond_usd')}, {ech.get('arret_dur_usd')})")
v("PILOTE AUTOMATIQUE" in sl and "pod/atelier/sft-lfm2.sh" in sl and "sft-lfm2 : début" in sl, "le pilote automatique lance pod/atelier/sft-lfm2.sh, sans commande du Mac")
v(existe(WS, "corpus-lfm2", "corpus.jsonl.xz") and not existe(WS, "corpus-lfm2", "corpus.jsonl.zst") and "SFT : corpus décompressé par Python (lzma)" in sl
  and f"SFT : corpus vérifié (sha256 {'6da9163b5beb' if l3 else '723d017a89f1' if l2 else 'f4ba6191a136'}" in sl,
  f"corpus {'v3' if l3 else 'v2' if l2 else 'v1'} envoyé en xz, décompressé par Python et revérifié sur la machine (sha256 de la porte)")
if l2:   # (location 2) l'ouverture sans le 26B : ni ses poids, ni sa tête MTP, ni sa fusion ; ses fichiers sans poids seulement
    hf_ = [l for l in args if l.startswith("hf download google/gemma-4-26B-A4B-it")]
    v(hf_ == ["hf download google/gemma-4-26B-A4B-it --revision 4d7ae4984b7db7de8f8457170b3f1a419ee76d52 --exclude *.safetensors"]
      and not any(l.startswith("hf download google/gemma-4-26B-A4B-it-assistant") for l in args)
      and "téléchargement de google/gemma-4-26B-A4B-it @" not in sl and "fusion de l'adaptateur distillé (" not in sl
      and "tête MTP et fusion de l'adaptateur distillé SAUTÉES" in sl and "sans le 26B : tokenizer de Gemma prêt" in sl
      and not existe(ET, "poids-gemma26.fait") and not existe(ET, "fusion.fait") and existe(ET, "tokenizer-gemma26.fait")
      and "SFT_SANS_26B=1" in lire(WS, "seance", "reglages.env"),
      f"ouverture sans le 26B : seuls ses fichiers sans poids téléchargés ({hf_}), ni MTP ni fusion")
    cv_ = json.loads(lire(AT, "candidats", "lfm2-8b-a1b", "manifeste-conversion.json") or "{}")
    v(existe(ET, "candidat-lfm2-8b-a1b.fait") and "/models--google--gemma-4-26B-A4B-it/snapshots/4d7ae4984b7d" in str(cv_.get("tokenizer_source"))
      and existe(WS, "rejeu-lfm2-8b-a1b", "conversations.jsonl"),
      f"rejeu converti pour LFM2 avec le tokenizer de Gemma téléchargé sans poids ({cv_.get('tokenizer_source')}) : la mesure de vitesse reste possible")
    pb_ = json.loads(lire(AT, "sft", "porte-qualite-brut.json") or "{}")
    i_b, i_s = sl.find("QUALITÉ DE LFM2 BRUT (lecture seule"), sl.find("sft-lfm2 : 2. SFT LoRA")
    qb_ = [l for l in args if l.startswith("vllm serve ") and "models--LiquidAI--LFM2-8B-A1B" in l and "--tool-call-parser lfm2" in l]
    if l3:   # (location 3) pas de qualité de LFM2 brut (déjà mesurée : 8/360)
        v(not pb_ and i_b < 0 and "QUALITÉ DE LFM2 BRUT" not in lire(AT, "sft", "bilan.txt") and not qb_,
          "aucune qualité de LFM2 brut (SFT_QUALITE_BRUT=0 : déjà mesurée à la location 2, 8/360)")
    else:
        v(pb_.get("passages") == 6 and pb_.get("verdict") in ("passe", "echoue") and 0 <= i_b < i_s and qb_,
          f"qualité de LFM2 brut AVANT le SFT, servi avec l'analyseur lfm2, sans porte ({pb_.get('reussies')}/{pb_.get('passages')})")
# (incident du 22/11) la machine n'a vu aucun binaire absent de l'image : PATH filtré, aucun « command not found » pour eux
fuites = lire(base, "path-machine-fuites.txt").split()
cnf = []
for r_, _, fs_ in os.walk(WS):
    for f_ in fs_:
        if f_.endswith((".log", ".err", ".txt")):
            t_ = lire(r_, f_)
            cnf += [f"{f_}: {b_}" for b_ in hors_image if re.search(rf"\b{re.escape(b_)}: (command )?not found", t_)]
v(not fuites and not cnf, f"binaires hors image (PATH de la machine sans {len(hors_image)} binaires) : aucun appelé (fuites {fuites}, appels {cnf[:5]})")
res = jl(AT, "resultats.jsonl")
ess = [l for l in res if l.get("type") == "essai"]
par = {}
for e in ess:
    par.setdefault(e["config"], []).append(e)
et = lambda n: lire(AT, "balayage", n, "etat").strip()
sx = [l for l in args if l.startswith("vllm serve ") and "--speculative-config" in l]
br = [l for l in args if l.startswith("vllm serve ") and "lfm2" in l and "--speculative-config" not in l]
if sans_c:   # le chemin de la relance : phase 2 sautée, phase 5 sans spéculation, pas d'arctic-inference
    v(not existe(ET, "suffix.fait") and "non demandé (SFT_SANS_SUFFIX=1" in lire(ET, "suffix.incompatible") and "arctic-inference NON installé" in sl
      and not any(e["config"].startswith("s2") for e in ess) and "contrôle technique SAUTÉ (SFT_SANS_CONTROLE=1" in sl
      and "sft-lfm2 : LFM2 brut : prêt" in sl and "sauté" in lire(AT, "sft", "bilan-controle.txt"),
      f"phase 2 sautée (SFT_SANS_CONTROLE=1), arctic-inference non installé (SFT_SANS_SUFFIX=1) : aucun essai s2, LFM2 brut attendu prêt ({[e['config'] for e in ess if e['config'].startswith('s2')]})")
    v(not sx and br and all("--per-request-spec-decode-metrics" not in l for l in br),
      f"aucune spéculation passée à vLLM ({len(sx)} instances avec, {len(br)} sans)")
    cti = glob.glob(os.path.join(AT, "services", "s5-lfm2-sft-x3-*", "controle-texte-instances.json"))
else:
    v(existe(ET, "suffix.fait") and par.get("s2-lfm2-x3-brut") and par.get("s2-lfm2-x3-suffix4") and et("s2-lfm2-x3-brut") == "fini" and et("s2-lfm2-x3-suffix4") == "fini",
      f"phase 2 : témoin sans spéculation puis suffix k = 4, tous deux joués ({[(e['config'], e['debit'], e['etat']) for e in ess if e['config'].startswith('s2')]})")
    v(sx and all('{"method":"suffix","num_speculative_tokens":4}' in l and "--per-request-spec-decode-metrics summary" in l for l in sx)
      and br and all("--per-request-spec-decode-metrics" not in l for l in br),
      f"suffix k = 4 passé à vLLM ({len(sx)} instances), le témoin sans aucune spéculation ({len(br)} instances)")
    cti = glob.glob(os.path.join(AT, "services", "s2-lfm2-x3-suffix4-*", "controle-texte-instances.json"))
if l3:   # (location 3) la phase 5 est hors chemin : aucun service de vitesse, donc pas de contrôle du texte par instance
    v(not cti and "phase 5 hors chemin (SFT_SANS_VITESSE=1)" in sl and "sft-lfm2 : 4. vitesse" not in sl and not any(e["config"].startswith("s5") for e in ess),
      "phase 5 hors chemin par réglage (SFT_SANS_VITESSE=1) : aucune grille de vitesse, aucun service de vitesse")
else:
    v(cti and "contrôle du texte par instance" in sl, f"justesse : le contrôle du texte par instance joué ({len(cti)} services)")
L = jl(AT, "sft", "entrainement", "entrainement.jsonl")
pr = [x for x in L if x.get("evenement") == "projection"]
don_ = [x for x in L if x.get("evenement") == "donnees"]
v(pr and pr[-1]["decision"] == "plan" and any(x.get("sequences") == (4827 if l3 else 5021 if l2 else 4951) for x in don_)
  and (not l2 or (don_ and pr[-1]["pas"] == (5 if l3 else 3) * don_[0]["pas_par_epoque"])),
  f"phase 3 : le vrai corpus lu ({'4 827' if l3 else '5 021' if l2 else '4 951'} séquences), la règle de durée appliquée au 4e pas ({pr[-1] if pr else None})")
v(existe(ET, "candidat-lfm2-8b-a1b-sft.fait") and existe(WS, "lfm2-8b-a1b-sft", "config.json") and "LFM2 entraîné PRÊT" in sl,
  "fusion : $W/lfm2-8b-a1b-sft écrit, gabarit vérifié, candidat marqué")
if l3:   # (location 3) un adaptateur par époque (1 à 5) ; tout dans $W/lfm2-8b-a1b-sft : 5, puis 4, puis 3 ; la 5 n'est PAS remise
    ad_ = {e: json.loads(lire(AT, "sft", "entrainement", f"epoque-{e}", "adaptateur.json") or "{}") for e in (1, 2, 3, 4, 5)}
    fus_fin = json.loads(lire(WS, "lfm2-8b-a1b-sft", "fusion.json") or "{}").get("adaptateur", {})
    fus_e = {e: json.loads(lire(AT, "sft", f"fusion-e{e}.json") or "{}").get("adaptateur", {}) for e in (3, 4, 5)}
    ordre_ = [l.split("époque ")[1].split(" ")[0] for l in sl.splitlines() if "SFT : LFM2 entraîné PRÊT, époque " in l]
    v(all(ad_[e].get("epoque") == e for e in ad_) and all(fus_e[e].get("epoque") == e for e in fus_e)
      and fus_fin.get("epoque") == 3 and lire(AT, "sft", "fusion-courante").strip() == "3" and ordre_ == ["5", "4", "3"]
      and not glob.glob(os.path.join(WS, "lfm2-8b-a1b-sft-e*")) and "--sauver-par-epoque" in sl,
      f"un adaptateur par époque (1 à 5) ; fusions dans $W/lfm2-8b-a1b-sft dans l'ordre {ordre_} (la 5, la 4, la 3 ; aucune remise : phase 5 hors chemin)")
elif l2:   # (location 2) un adaptateur par époque ; tout dans $W/lfm2-8b-a1b-sft : 3, puis 2 refusionnée, puis 3 remise (phase 5)
    ad_ = {e: json.loads(lire(AT, "sft", "entrainement", f"epoque-{e}", "adaptateur.json") or "{}") for e in (1, 2, 3)}
    fus_fin = json.loads(lire(WS, "lfm2-8b-a1b-sft", "fusion.json") or "{}").get("adaptateur", {})
    fus_e = {e: json.loads(lire(AT, "sft", f"fusion-e{e}.json") or "{}").get("adaptateur", {}) for e in (2, 3)}
    ordre_ = [l.split("époque ")[1].split(" ")[0] for l in sl.splitlines() if "SFT : LFM2 entraîné PRÊT, époque " in l]
    v(all(ad_[e].get("epoque") == e for e in ad_) and fus_e[2].get("epoque") == 2 and fus_e[3].get("epoque") == 3
      and fus_fin.get("epoque") == 3 and lire(AT, "sft", "fusion-courante").strip() == "3" and ordre_ == ["3", "2", "3"]
      and not glob.glob(os.path.join(WS, "lfm2-8b-a1b-sft-e*")) and "--sauver-par-epoque" in sl,
      f"un adaptateur par époque (1, 2, 3) ; fusions dans $W/lfm2-8b-a1b-sft dans l'ordre {ordre_} (la 3, la 2 pour sa qualité, la 3 remise pour la phase 5)")
pq = json.loads(lire(AT, "sft", "porte-qualite.json") or "{}")
dq = glob.glob(os.path.join(AT, "qualite", "*", "rapport-calme.json"))
qa = [l for l in args if l.startswith("vllm serve ") and "lfm2-8b-a1b-sft" in l and "--tool-call-parser lfm2" in l]
v(pq.get("verdict") == "passe" and pq.get("passages") == 6 and dq and qa,
  f"phase 4 : qualité au calme du LFM2 entraîné servi avec l'analyseur lfm2 ({pq.get('reussies')}/{pq.get('passages')}), porte écrite")
if l3:   # (location 3) la qualité de l'époque 5 (la porte) AVANT celles des époques 4 puis 3 ; trois calmes en tout, chacun sous son nom
    p4_, p3_ = (json.loads(lire(AT, "sft", f"porte-qualite-e{e}.json") or "{}") for e in (4, 3))
    noms_ = sorted(json.loads(lire(os.path.dirname(x), "cle.json") or "{}").get("nom", "?") for x in dq)
    i5p, i4, i3, ib = sl.find("PORTE DE POURSUITE"), sl.find("QUALITÉ DE L'ÉPOQUE 4"), sl.find("QUALITÉ DE L'ÉPOQUE 3"), sl.find("sft-lfm2 : 5. fini")
    cles_ = {json.loads(lire(os.path.dirname(x), "cle.json") or "{}").get("nom"): os.path.basename(os.path.dirname(x)) for x in dq}
    bl_ = lire(AT, "sft", "bilan.txt")
    v(p4_.get("passages") == 6 and p3_.get("passages") == 6 and 0 <= i5p < i4 < i3 < ib
      and noms_ == ["q-lfm2-sft", "q-lfm2-sft-e3", "q-lfm2-sft-e4"] and len(set(cles_.values())) == 3
      and "== qualité par époque" in bl_ and "époque 4 (q-lfm2-sft-e4)" in bl_ and "époque 3 (q-lfm2-sft-e3)" in bl_
      and "== qualité de LFM2 brut" not in bl_,
      f"qualités : l'époque 5 (porte), puis 4, puis 3, chacune sous sa clé, ni LFM2 brut ni phase 5 ({cles_})")
elif l2:   # (location 2) la qualité de l'époque 3 (la porte) AVANT celle de l'époque 2 ; trois calmes en tout (brut, 2, 3), chacun sous son nom
    p2_ = json.loads(lire(AT, "sft", "porte-qualite-e2.json") or "{}")
    noms_ = sorted(json.loads(lire(os.path.dirname(x), "cle.json") or "{}").get("nom", "?") for x in dq)
    i2, i3 = sl.find("QUALITÉ DE L'ÉPOQUE 2"), sl.find("PORTE DE POURSUITE")
    i5 = sl.find("sft-lfm2 : 4. vitesse")
    cles_ = {json.loads(lire(os.path.dirname(x), "cle.json") or "{}").get("nom"): os.path.basename(os.path.dirname(x)) for x in dq}
    bl_ = lire(AT, "sft", "bilan.txt")
    v(p2_.get("passages") == 6 and 0 <= i3 < i2 < i5 and noms_ == ["q-lfm2-brut", "q-lfm2-sft", "q-lfm2-sft-e2"]
      and len(set(cles_.values())) == 3
      and "== qualité par époque" in bl_ and "== qualité de LFM2 brut" in bl_ and "époque 2 (q-lfm2-sft-e2)" in bl_,
      f"qualités : LFM2 brut, puis l'époque 3 (porte), puis l'époque 2, chacune sous sa clé, avant la phase 5 ({cles_})")
# (relance du 22/11) la qualité parle à un serveur MCP DÉDIÉ de la variante du client (maxi), sondé : la précision
# « rigueur » dans les descriptions d'outils
import socket
mv_ = [json.loads(lire(os.path.dirname(x), "mcp-variante.json") or "{}") for x in dq]
port_mq = int(os.environ.get("PORT_MCP", "9665")) + 10
with socket.socket() as so_:
    so_.settimeout(2); mq_ouvert = so_.connect_ex(("127.0.0.1", port_mq)) == 0
i_arret, i_v5 = sl.find("serveur MCP dédié arrêté"), sl.find("sft-lfm2 : 4. vitesse")
if i_v5 < 0 and l3:   # (location 3) pas de phase 5 : l'arrêt du serveur dédié se lit avant la fermeture
    i_v5 = sl.find("sft-lfm2 : 5. fini")
v(mv_ and all(m.get("ok") and m.get("rigueur_vue") and m.get("attendu") == "maxi" for m in mv_)
  and "serveur MCP dédié (variante « maxi »" in sl and not mq_ouvert and 0 <= i_arret < i_v5,
  f"phase 4 : serveur MCP de la qualité dédié, variante maxi sondée, arrêté après le calme ({mv_} ; port {port_mq} ouvert : {mq_ouvert})")
s5 = [e for e in ess if e["config"].startswith("s5")]
if l3:
    pass   # (location 3) phase 5 hors chemin : contrôlé plus haut (aucun essai s5)
elif sans_c:
    v(par.get("s5-lfm2-sft-x3") and not par.get("s5-lfm2-sft-x3-suffix4") and all(e.get("modele") == "lfm2-8b-a1b-sft" for e in s5)
      and "sft-lfm2-vitesse-brut" in sl,
      f"phase 5 : vitesse du LFM2 entraîné sans spéculation seulement ({[(e['config'], e['debit'], e['etat']) for e in s5]})")
else:
    v(par.get("s5-lfm2-sft-x3") and par.get("s5-lfm2-sft-x3-suffix4") and all(e.get("modele") == "lfm2-8b-a1b-sft" for e in s5)
      and any("lfm2-8b-a1b-sft" in l and "--speculative-config" in l for l in args),
      f"phase 5 : vitesse du LFM2 entraîné sans puis avec suffix ({[(e['config'], e['debit'], e['etat']) for e in s5]})")
t60 = [e for e in s5 if e["debit"] == 60 and e["etat"] == "tenu"]
v(all(any(x["debit"] == 69 for x in par[e["config"]]) for e in t60) and all(e["debit"] in (60, 69) for e in s5),
  "palier_dessus : un palier au-dessus (69) joué seulement après un 60 tenu, rien d'autre")
if l3:
    v("BILAN sft-lfm2-vitesse" not in sl and "non jouée" in lire(AT, "sft", "bilan.txt") and existe(F, "atelier", "sft", "bilan.txt"),
      "bilan.txt archivé, vitesse « non jouée » (hors chemin), aucun bilan de grille")
else:
    v((sans_c or "BILAN sft-lfm2-controle" in sl) and "BILAN sft-lfm2-vitesse" in sl and existe(AT, "sft", "bilan.txt") and existe(F, "atelier", "sft", "bilan.txt"),
      "bilans des deux grilles au journal, bilan.txt archivé")
v(existe(F, "atelier", "sft", "entrainement", "adaptateur.safetensors") and existe(F, "atelier", "sft", "entrainement", "entrainement.jsonl")
  and (not l2 or all(existe(F, "atelier", "sft", "entrainement", f"epoque-{e}", "adaptateur.safetensors") for e in ((1, 2, 3, 4, 5) if l3 else (1, 2, 3)))),
  "l'adaptateur et son journal rapatriés sur le Mac (archive finale, ~/.cache)" + (", avec ceux des époques 1 à 5" if l3 else ", avec ceux des époques 1, 2 et 3" if l2 else ""))
fl = lire(WS, "fin", "fin.log")
v(code_s == 0 and lire(WS, "fin", "action").strip() == "destruction" and "preuve reconnue" in fl and existe(AT, "FERMER"),
  f"fin (code {code_s}) : atelier fermé par le script, archive copiée et vérifiée, preuve liée, destruction par la machine")
def vivant(p):
    try:
        os.kill(int(p), 0); return True
    except (OSError, ValueError, TypeError):
        return False
sj = json.load(open(os.path.join(AT, "service.json"))) if existe(AT, "service.json") else {}
v(not existe(AT, "balayer.pid") and not any(vivant(p) for p in (sj.get("pids") or {}).values()) and not vivant(lire(WS, "vllm.pid").strip())
  and not vivant(lire(ET, "suffix.pid").strip()), "aucun processus de la machine simulée ne survit")
print("RÉSULTAT :", "réussi" if all(ok) else "ÉCHEC", f"({sum(ok)}/{len(ok)})", "·", base)
sys.exit(0 if all(ok) else 1)
CONTROLE_S
