# La répétition à sec de la séance debug-mps (18/11/2026), lue par pod/x30-26b-a-sec.sh quand X30_A_SEC_DEBUG=1 (après
# les refus du Mac et les tests ; mêmes faux outils, même enregistrement) :
#   X30_A_SEC_DEBUG=1 /bin/bash pod/x30-26b-a-sec.sh        # ≈ 35 min (19/11 : saturation, paire A/A, copie en flux) ; code 0 = tout passe
# La séance lancée par le lanceur réel (pod/x30-26b-mac.sh --debug-mps : 5 $, arrêt dur 4 $, ni robots ni quantification),
# le PILOTE AUTOMATIQUE (aucune commande) sur une grille d'endurance courte qui remplace debug-mps.yaml (même forme) :
#   d-reference  MPS + MTP 3 + hôte : le faux vLLM plante (FAUX_PLANTE_APRES_S : la trace de l'atelier, AsyncOutput.get_output,
#                illegal memory access) ⇒ « plantage », minute, extrait, journaux MPS, Xid, puis tout arrêté et vérifié ;
#   d-contourne  ASYNC non + HOTE_GIO_TOTAL 0 + CUDA_LAUNCH_BLOCKING=1 : le faux vLLM ne plante pas avec --no-async-scheduling
#                (FAUX_PLANTE_SAUF) ⇒ « tient 15 min (renforce la piste…) » ; aucun connecteur dans vllm.log ;
#   d-eager      si_plante d-contourne ⇒ sautée d'office ;   d-close : close par le pilote PENDANT le balayage (relue) ;
#   d-temoin     sans MPS, si_tient d-contourne ⇒ jouée ;
#   (19/11, l'effet d'ordre de l'A/B/B/A) d-sature : mode moteur, MNS 8, une fausse carte 20 fois plus lente
#   (FAUX_LENT_SI) ⇒ deux essais SATURÉS, chacun suivi de l'arrêt du service, chacun sur un service neuf, sans relance
#   inutile à la fin ; puis le pilote joue une paire A/A (balayer.py aa d-temoin 60 --paires 1 : même graine, même
#   trafic, deux services neufs) et lit la fin du journal par --fin (sans commande : l'inactivité court) ; l'état de départ
#   de chaque essai vérifié et écrit ; l'archive finale en 6 flux par plages d'octets, réservée sur sa taille réelle.
# Durées réduites : chauffe 30 s, stabilité 30 s, fenêtre 120 s, vidage jusqu'à 90 s (le Mac est partagé) ; 60/min.
# Contrôles assouplis : aucun en plus de ceux de la répétition de l'atelier (CONTROLE_TEXTE_BLOQUANT=0, dit là-bas).
# (protocole v10, 19/11) en plus : le faux vLLM répond à /reset_prefix_cache (seulement sous VLLM_SERVER_DEV_MODE=1, comme
# vLLM 0.32) et le faux nvidia-smi à « -q -d PERFORMANCE,CLOCK,POWER,TEMPERATURE » ; cette répétition finit par l'ARRÊT
# avec disque conservé (FIN_ARRET_CONSERVE=1 ; la destruction par défaut reste celle de la répétition de l'atelier).
echo "== debug-mps : la séance (x30-26b-mac.sh --debug-mps), pilote automatique sur une grille d'endurance courte"
# refus : une location d'un autre plafond (20 $, l'atelier) avec --debug-mps (5 $) : l'échéance armée n'est pas la sienne
python3 -c "import json; json.dump({'id': 8, 'fin_absolue': 1794990000, 'debut_facturation': 1794960000, 'prix_h': 1.9, 'reserve_trafic_usd': 1.5, 'plafond_usd': 20.0, 'hote': 'root@192.0.2.1', 'port_ssh': 22}, open('$BASE/loc-20.json', 'w'))"
/bin/bash "$DEPOT/pod/x30-26b-mac.sh" --debug-mps --adaptateur "$AD" --nom refus-4 --enregistrement "$BASE/enreg" --location "$BASE/loc-20.json" > "$BASE/refus-4.log" 2>&1; echo "code $?" >> "$BASE/refus-4.log"
WD="$BASE/machine-d"; machine "$WD"
GD="$BASE/debug-court.yaml"
printf '%s\n' "nom: debug-court" "mode: endurance" "depart: 60" "configs:" \
  "  - {NOM: d-reference, N_INSTANCES: 2, MPS: 1, POIDS: fp8, MTP_K: 3}" \
  "  - {NOM: d-contourne, N_INSTANCES: 2, MPS: 1, POIDS: fp8, MTP_K: 3, ASYNC: non, HOTE_GIO_TOTAL: 0, ENV_EN_PLUS: \"CUDA_LAUNCH_BLOCKING=1\"}" \
  "  - {NOM: d-eager, N_INSTANCES: 2, MPS: 1, POIDS: fp8, MTP_K: 3, ARGS_EN_PLUS: \"--enforce-eager\", si_plante: d-contourne}" \
  "  - {NOM: d-close, N_INSTANCES: 2, MPS: 0, POIDS: fp8, MTP_K: 1}" \
  "  - {NOM: d-temoin, N_INSTANCES: 2, MPS: 0, POIDS: fp8, MTP_K: 3, ASYNC: non, si_tient: d-contourne}" \
  "  - {NOM: d-marlin, N_INSTANCES: 2, MPS: 1, POIDS: fp8, MTP_K: 3, ASYNC: non, ARGS_EN_PLUS: \"--moe-backend marlin --quantization-config '{\\\"moe\\\":\\\"fp8_per_block\\\"}'\", mode: moteur, depart: 60, max_essais: 1, si_tient: d-contourne}" \
  "  - {NOM: d-sature, N_INSTANCES: 2, MPS: 0, POIDS: fp8, MTP_K: 3, MNS: 8, mode: moteur, depart: 60, max_essais: 2}" > "$GD"
# (séance mps-marlin) une variable qui réactiverait les activations quantifiées de Marlin : jamais transmise aux instances
export VLLM_MARLIN_INPUT_DTYPE=fp8
export X30_ENDURANCE_CHAUFFE_S=30 X30_ENDURANCE_CHAUFFE_MAX_S=60 X30_ENDURANCE_STABILITE_S=30 X30_ENDURANCE_FENETRE_S=120 \
       X30_ENDURANCE_VIDAGE_S=90 EST_ESSAI_ENDURANCE_MIN=1 FAUX_PLANTE_APRES_S=110 FAUX_PLANTE_SAUF=--no-async-scheduling \
       FAUX_LENT_SI="--max-num-seqs 8 " FAUX_LENT_VITESSE=0.2
: > "$FAUX_ARGS"
# la grille courte et le pilote automatique après 1 min (le lanceur met 2 min ; VARS_EN_PLUS passe après et l'emporte)
VARS_EN_PLUS="AUTO_GRILLE=$GD AUTO_APRES_MIN=1" FIN_ARRET_CONSERVE=1 x30mac --debug-mps --a-sec "$WD" --nom d --periode 20 --enregistrement "$BASE/enreg" > "$BASE/d.log" 2>&1 &
MAC=$!
for _ in $(seq 600); do [ -f "$WD/seance/atelier/PRET" ] && break; kill -0 "$MAC" 2>/dev/null || break; sleep 1; done
SM=(bash "$DEPOT/pod/atelier/sur-machine.sh" --a-sec "$WD")
{
  # le pilote ne fait RIEN avant le pilote automatique ; puis, pendant le balayage, il clôt d-close (relue avant son essai)
  for _ in $(seq 600); do [ -d "$WD/seance/atelier/essais" ] && break; sleep 1; done
  "${SM[@]}" --attendre 120 -- '$VTAU/bin/python pod/atelier/balayer.py clore d-close "répétition : le pilote saute une configuration"'; echo "clore d-close : code $?"
  # la qualité au calme refusée (plafond des robots à 0 : une séance sans robots), quel que soit le robot
  "${SM[@]}" --attendre 120 -- 'bash pod/atelier/qualite_calme.sh pod/atelier/configs/qualite-fp8.env'; echo "qualité (sans robots) : code $?"
  for _ in $(seq 2400); do ls "$WD/seance/atelier/commandes/"auto-*.code > /dev/null 2>&1 && break; sleep 1; done
  echo "pilote automatique fini : code $(cat "$WD/seance/atelier/commandes/"auto-*.code 2>/dev/null)"
  # (19/11) une paire A/A seule, puis la fin du journal lue sans commande
  "${SM[@]}" --attendre 1800 -- '$VTAU/bin/python pod/atelier/balayer.py aa d-temoin 60 --paires 1'; echo "paire A/A : code $?"
  n_cmd=$(ls "$WD/seance/atelier/file" "$WD/seance/atelier/commandes" 2>/dev/null | wc -l | tr -d ' ')
  "${SM[@]}" --fin seance/seance.log --kio 4 > "$BASE/fin-journal.txt"; echo "fin du journal : code $?"
  echo "commandes avant et après --fin : $n_cmd $(ls "$WD/seance/atelier/file" "$WD/seance/atelier/commandes" 2>/dev/null | wc -l | tr -d ' ')"
  "${SM[@]}" --fermer "fin de la répétition debug-mps"
} > "$BASE/pilotage-d.log" 2>&1
wait "$MAC"; code_d=$?
tuer() { local p; for p in $(pgrep -P "$1" 2>/dev/null); do tuer "$p"; done; kill "$1" 2>/dev/null; }
for f in mcp.pid routeur.pid collecte.pid vllm.pid; do [ -f "$WD/$f" ] && tuer "$(cat "$WD/$f")"; done

"$PY" - "$BASE" "$code_d" <<'CONTROLE_D'
import glob, json, os, sys
base, code_d = sys.argv[1], int(sys.argv[2])
M = os.path.join(base, "mac"); WD = os.path.join(base, "machine-d"); F = os.path.join(M, "d.finale", "seance")
AT = os.path.join(WD, "seance", "atelier")
lire = lambda *p: open(os.path.join(*p), errors="replace").read() if os.path.exists(os.path.join(*p)) else ""
existe = lambda *p: os.path.exists(os.path.join(*p))
jl = lambda *p: [json.loads(l) for l in open(os.path.join(*p)) if l.strip()] if existe(*p) else []
args = lire(base, "faux-args.log").splitlines()
ok = []
def v(x, t): ok.append(bool(x)); print(("  OK    " if x else "  ÉCHEC ") + t)
print("\nCONTRÔLE DE LA RÉPÉTITION À SEC DE LA SÉANCE DEBUG-MPS")
v("plafond 20.0 $ ≠ 5 $" in lire(base, "refus-4.log") and "code 3" in lire(base, "refus-4.log") and "garde du budget active" not in lire(base, "refus-4.log"),
  "refus : --debug-mps (5 $) sur une location d'un autre plafond (20 $), avant toute garde ni envoi")
v("code 0" in lire(base, "tests.log"), "tests : charge.tests.test_x30 (dont debug-mps) et test_fin_machine")
sl = lire(F, "seance.log") or lire(WD, "seance", "seance.log")
ech = json.load(open(os.path.join(WD, "seance", "echeance.json"))) if existe(WD, "seance", "echeance.json") else {}
v(ech.get("plafond_usd") == 5 and ech.get("arret_dur_usd") == 4 and abs(ech["fin_absolue"] - ech["debut_facturation"] - (5 - ech["stockage_usd"]) / ech["prix_h"] * 3600) < 2,
  f"budget : 5 $ tout compris, arrêt dur à 4 $ (fin de l'atelier +{(ech.get('fin_seance', 0) - ech.get('debut_facturation', 0)) // 60} min)")
v("PILOTE AUTOMATIQUE" in sl and "seule (ni qualité ni quantification)" in sl and not existe(WD, "seance", "etapes", "quantification.fait"),
  "pilote automatique (aucune commande du pilote avant lui) : la grille debug seule, ni quantification ni qualité")
v("qualité (sans robots) : code 3" in lire(base, "pilotage-d.log") and "plafond des robots à 0" in sl,
  "qualité au calme refusée : plafond des robots à 0 $ (la réserve de debug-mps n'en compte aucun)")
res = jl(AT, "resultats.jsonl")
ess = {e["config"]: e for e in res if e.get("type") == "essai" and "-aa" not in e["id"]}   # (19/11) la paire A/A à part
r_ = ess.get("d-reference") or {}
pl = r_.get("plantage") or {}
v(r_.get("etat") == "plantage" and r_.get("mode") == "endurance" and (r_.get("endurance") or {}).get("verdict") == "plante"
  and "illegal memory access" in (pl.get("erreur") or "") and pl.get("minute") is not None and pl.get("minute") >= 0,
  f"référence MPS : PLANTAGE (pas « service changé ») à la minute {pl.get('minute')} : {(pl.get('erreur') or '')[:80]}")
de = os.path.join(r_.get("dossier") or "/nulle-part")
ej = json.load(open(os.path.join(de, "essai.json"))) if existe(de, "essai.json") else {}
v((ej.get("plantage") or {}).get("instances") and "self.copy_event.synchronize()" in ej["plantage"].get("lignes_de_code", []) and existe(de, "mps-control.log")
  and existe(de, "mps-server.log") and "fatal GPU exception" in lire(de, "mps-server.log") and existe(de, "smi-q-apres.txt") and existe(de, "dmesg-nvrm.txt"),
  "plantage : extrait du vllm.log de chaque instance (pile jusqu'à copy_event.synchronize), journaux MPS (control.log, server.log), nvidia-smi -q, dmesg (Xid)")
# (relecture de Sol, P0-2) les journaux MPS COMPLETS dans la séance : avant et après chaque arrêt du démon, et avant l'archive
av_ = glob.glob(os.path.join(AT, "mps-log", "*-avant-arret", "server.log"))
v(av_ and "fatal GPU exception" in lire(av_[0]) and glob.glob(os.path.join(AT, "mps-log", "*-apres-arret", "control.log"))
  and existe(F, "mps-log-fin", "control.log") and existe(F, "mps-log-fin", "server.log")
  and lire(F, "mps-log-fin", "server.log").count("\n") == lire(base, "mps", "mps-log", "server.log").count("\n"),
  "journaux MPS complets dans la séance : avant et après chaque arrêt du démon, et dans l'archive (mps-log-fin), sans troncature")
# (relecture de Sol, P0-3) le plantage prouvé pour une instance DU SERVICE INITIAL : sa mort et son code de sortie non nul
so_ = "".join(lire(f) for f in glob.glob(os.path.join(AT, "services", "d-reference-*", "sorties")))
jug_ = (ej.get("plantage") or {}).get("jugement") or {}
v(jug_.get("etat") == "plantage" and jug_.get("instances") and any(l.split()[1] != "0" for l in so_.splitlines() if len(l.split()) == 2),
  f"plantage jugé sur le service initial (identité inchangée), instance(s) {jug_.get('instances')} morte(s) avec preuve ; codes de sortie : {so_.split()}")
i_pl = sl.find("PLANTAGE")
i_arr = sl.find("service arrêté (processus, ports, mémoire de la carte et démon MPS vérifiés)", i_pl)
i_mps2 = sl.find("démon MPS lancé", i_arr)
v(i_pl >= 0 and i_arr > i_pl and i_mps2 > i_arr, "après le plantage : service, clients et démon MPS arrêtés et vérifiés, puis un NOUVEAU démon pour la suite")
c_ = ess.get("d-contourne") or {}
v((c_.get("endurance") or {}).get("verdict") == "tient" and "renforce la piste" in (c_.get("endurance") or {}).get("texte", "")
  and not c_.get("plantage"), f"contournement : « {(c_.get('endurance') or {}).get('texte')} » (jamais « stable »)")
sv = [l for l in args if l.startswith("vllm serve ") and not l.startswith("vllm serve (environnement)")]
envl = [l for l in args if l.startswith("vllm serve (environnement)")]
cont = [l for l in sv if "--no-async-scheduling" in l and "--kv-offloading-size" not in l]
v(len(cont) >= 2 and all("--kv-offloading-backend" not in l for l in cont)
  and sum(1 for l in envl if "CUDA_LAUNCH_BLOCKING=1" in l) >= 2
  and "connecteur de déchargement : absent" in sl and "ATTENTION : HOTE_GIO_TOTAL 0" not in sl,
  f"d-contourne : --no-async-scheduling, ni --kv-offloading-size ni backend, CUDA_LAUNCH_BLOCKING=1 reçu par chaque instance, aucun connecteur dans vllm.log ({len(cont)} instances)")
cx = glob.glob(os.path.join(AT, "services", "d-contourne-*", "connecteur.json"))
v(cx and json.load(open(cx[0]))["present"] is False and any("Creating v1 connector" in lire(f) for f in glob.glob(os.path.join(AT, "services", "d-reference-*", "service-*", "vllm.log"))),
  "le connecteur : créé dans la référence (vllm.log), absent sans hôte (connecteur.json)")
et = lambda n: lire(AT, "balayage", n, "etat").strip()
v(et("d-eager") == "saute" and "si_plante d-contourne" in lire(AT, "balayage", "d-eager", "raison") and "d-eager" not in ess,
  f"d-eager (si_plante d-contourne) : sautée d'office ({lire(AT, 'balayage', 'd-eager', 'raison').strip()})")
v(et("d-close") == "saute" and "close par le pilote" in lire(AT, "balayage", "d-close", "raison") and "d-close" not in ess
  and "clore d-close : code 0" in lire(base, "pilotage-d.log"),
  "d-close : close par le pilote pendant le balayage, l'état relu avant son essai : jamais jouée")
t_ = ess.get("d-temoin") or {}
v(t_ and t_.get("mps") == 0 and (t_.get("endurance") or {}).get("verdict") in ("tient", "ne tient pas les critères"),
  f"d-temoin sans MPS (si_tient d-contourne) : jouée : {(t_.get('endurance') or {}).get('verdict')}")
# (séance mps-marlin) une configuration en mode MOTEUR conditionnée par une ENDURANCE ; Marlin et --quantization-config
# transmis ; VLLM_MARLIN_INPUT_DTYPE retirée ; le moteur MoE journalisé dans l'essai
m_ = ess.get("d-marlin") or {}
em_ = json.load(open(os.path.join(m_["dossier"], "essai.json"))) if m_.get("dossier") and existe(m_["dossier"], "essai.json") else {}
svm = [l for l in sv if "--moe-backend marlin" in l]
v(m_.get("mode") == "moteur" and len(svm) >= 2 and all('--quantization-config {"moe":"fp8_per_block"}' in l and "--quantization fp8" in l for l in svm)
  and not [l for l in envl if "VLLM_MARLIN_INPUT_DTYPE" in l] and set((em_.get("moe") or {}).values()) == {"MARLIN"}
  and "moteur MoE : MARLIN MARLIN" in sl,
  f"d-marlin (mode moteur, si_tient d-contourne) : --moe-backend marlin et --quantization-config transmis, VLLM_MARLIN_INPUT_DTYPE jamais reçue, moteur MoE {em_.get('moe')} dans l'essai")
rt = lire(F, "resume.txt")
v("-- endurance" in rt and "plante à la minute" in rt and "tient 15 min (renforce la piste" in rt,
  "sortie : resume.txt porte la partie endurance (plante à la minute…, tient 15 min (renforce la piste…))")
dl = lire(M, "d.log")
v("réservés dès le début à l'archive finale" in dl and 'copie de l\'archive : {"ok": true' in dl,
  "archive : sa place réservée dès le début (copies continues sous le plafond moins la réserve), copiée et vérifiée")
fl = lire(WD, "fin", "fin.log")
# (protocole v10, § 5) FIN_ARRET_CONSERVE=1 : après la copie vérifiée et la preuve, l'ARRÊT avec disque conservé, l'état
# réel vérifié par le Mac, le coût du disque noté (à sec : tarif inconnu, pas de fichier de la location)
dc_ = os.path.join(M, "d-disque-conserve.json")
v(code_d == 0 and lire(WD, "fin", "action").strip() == "arret-conserve" and "preuve reconnue" in fl
  and fl.index("preuve reconnue") < fl.index("ARRÊT AVEC DISQUE CONSERVÉ") and "DESTRUCTION" not in fl
  and lire(WD, "fin", "arret-conserve").strip() == "1" and existe(WD, "fin", "conservee")
  and "ARRÊTÉE avec son disque conservé" in lire(M, "d.log") and existe(dc_),
  f"fin (code {code_d}) : archive, preuve liée, puis ARRÊT avec disque conservé (FIN_ARRET_CONSERVE=1), coût du disque noté ({lire(dc_).strip()[:80]})")
# (protocole v10, § 2 et § 4) le vidage du cache, la garde thermique, le manifeste du trafic, l'identité complète, les
# mesures de vLLM en plus
ds_ = [e["dossier"] for e in res if e.get("type") == "essai"]
ejs = {d_: json.load(open(os.path.join(d_, "essai.json"))) for d_ in ds_ if existe(d_, "essai.json")}
v(ejs and all((e_.get("vidage_cache") or {}).get("ok") is True for e_ in ejs.values())
  and all(all(x_.get("succes") and x_.get("drainage_s") is not None for x_ in e_["vidage_cache"]["instances"].values()) for e_ in ejs.values())
  and "vidage du cache des préfixes : possible sur chaque instance" in sl,
  f"vidage du cache : drainage puis /reset_prefix_cache?reset_external=true réussi sur chaque instance, avant chacun des {len(ejs)} essais")
th_ = [e_.get("thermique") or {} for e_ in ejs.values()]
v(th_ and all(t_.get("etat") == "sain" and t_.get("echantillons", 0) >= 2 and (t_.get("champs_indisponibles") or {}).get("HW Power Brake Slowdown") == "N/A"
              and (t_.get("sw_power_cap") or {}).get("note") for t_ in th_)
  and all(existe(d_, "thermique.jsonl") and existe(d_, "smi-q-thermique-premier.txt") and existe(d_, "stabilite-carte.json") for d_ in ejs)
  and all((e_.get("stabilisation") or {}).get("stable") is not False for e_ in ejs.values())
  and all((e_.get("stabilisation") or {}).get("stable") is True for e_ in ejs.values() if e_.get("etat") != "plantage"),
  f"garde thermique : nvidia-smi -q -d … échantillonné pendant chaque essai, fenêtre saine, champ N/A écrit tel quel, carte stabilisée avant la fenêtre ({[t_.get('echantillons') for t_ in th_]} échantillons)")
tr_ = [json.load(open(os.path.join(d_, "trafic.json"))) if existe(d_, "trafic.json") else {} for d_, e_ in ejs.items() if e_.get("etat") != "plantage"]
v(tr_ and all(t_.get("sha_sequence") and t_.get("n", 0) > 0 and t_.get("graine") is not None and t_.get("source_sha") for t_ in tr_)
  and all((l_.get("trafic") or {}).get("sha_sequence") for l_ in res if l_.get("type") == "essai" and l_.get("etat") != "plantage"),
  f"trafic : un manifeste par essai (liste exacte des conversations rejouées, graine, débit, enregistrement) : {[t_.get('n') for t_ in tr_]}")
ids_ = [json.load(open(f_)) for f_ in glob.glob(os.path.join(AT, "services", "*", "identite.json"))]
sjs_ = [json.load(open(f_)) for f_ in glob.glob(os.path.join(AT, "services", "*", "service.json"))]
v(ids_ and all(set(i_["composants"]) == {"poids", "tokenizer", "adaptateur", "assistant_mtp", "gabarit", "trafic", "code", "dependances", "pilote"}
               and i_["detail"]["poids"].get("sha") and i_["detail"]["pilote"].get("pilote") for i_ in ids_)
  and len({i_["empreinte"] for i_ in ids_}) == 1 and sjs_ and all(s_.get("modele_empreinte") == ids_[0]["empreinte"] for s_ in sjs_)
  and any(i_["cache"]["relus"] > 0 for i_ in ids_) and "identité complète" in sl,
  f"identité complète sur le contenu (poids, tokenizer, adaptateur, MTP, gabarit, trafic, code, dépendances, pilote), la même pour chaque service, cache relu ({len(ids_)} services)")
mtp_ = [l for l in sv if "--speculative-config" in l]
v(sv and all("--host 127.0.0.1" in l and "--kv-cache-metrics" in l for l in sv) and mtp_ and all("--per-request-spec-decode-metrics summary" in l for l in mtp_)
  and sum(1 for l in envl if "VLLM_SERVER_DEV_MODE=1" in l) == len(sv),
  f"instances : 127.0.0.1 seulement, VLLM_SERVER_DEV_MODE=1, --kv-cache-metrics, --per-request-spec-decode-metrics summary avec le MTP ({len(sv)} instances)")
mp_ = [e_.get("mtp_par_position") or {} for e_ in ejs.values() if (e_.get("tokens_par_ms") or {}).get("total")]
v(ejs and all(((e_.get("tokens_par_ms") or {}).get("total") or {}).get("tokens_par_ms") for e_ in ejs.values() if e_.get("etat") != "plantage")
  and any(any(x_ for x_ in m_.values()) for m_ in mp_),
  "mesures : tokens émis par ms de calcul et par pas, acceptation du MTP par position, dans essai.json")
def vivant(p):
    try:
        os.kill(int(p), 0); return True
    except (OSError, ValueError, TypeError):
        return False
sj = json.load(open(os.path.join(AT, "service.json"))) if existe(AT, "service.json") else {}
v(not existe(AT, "balayer.pid") and not any(vivant(p) for p in (sj.get("pids") or {}).values()) and not vivant(lire(WD, "vllm.pid").strip()),
  "aucun processus de la machine simulée ne survit (balayeur, servir.sh parent, instances)")
# (19/11, l'effet d'ordre) l'état de départ de chaque essai, le redémarrage après saturation, la paire A/A, --fin, la copie en flux
v(ejs and all((e_.get("etat_depart") or {}).get("ok") is True and "processus" in e_["etat_depart"] and "requetes" in e_["etat_depart"]
              and "generateur_restes_arretes" in e_ for e_ in ejs.values())
  and json.load(open(os.path.join(AT, "generateur.json"))).get("fini") is True
  and [l_ for l_ in jl(AT, "memoire-hote.jsonl") if str(l_.get("etiquette", "")).startswith("repos")],
  f"état de départ de chacun des {len(ejs)} essais vérifié et écrit (aucun processus de charge, aucune requête en cours ni en file, mémoire de l'hôte : {sorted({str((e_.get('etat_depart') or {}).get('notes'))[:40] for e_ in ejs.values()})}) ; le générateur fini, son groupe vérifié")
es_ = [e for e in res if e.get("type") == "essai" and e.get("config") == "d-sature"]
sv_s = glob.glob(os.path.join(AT, "services", "d-sature-*"))
v(len(es_) == 2 and all(e["etat"] == "sature" and e.get("redemarre_apres") for e in es_)
  and len({e["service_mesure"]["pret"] for e in es_}) == 2 and len(sv_s) == 2
  and "d-sature déjà servi" not in sl and sl.count("saturé : service arrêté, l'essai suivant part d'un service neuf") >= 2,
  f"d-sature : deux essais SATURÉS ({[(e['debit'], e['etat']) for e in es_]}), le service arrêté après chacun, chacun sur un service neuf ({len(sv_s)} services, jamais « déjà servi »), aucune relance pour rien à la fin")
aa_ = [l_ for l_ in res if l_.get("type") == "aa"]
pa_ = (aa_[0]["paires"] if aa_ else [{}])[0]
ea_ = [e for e in res if e.get("type") == "essai" and "-aa1A" in e["id"]]
v("paire A/A : code 0" in lire(base, "pilotage-d.log") and len(aa_) == 1 and len(pa_.get("passages") or []) == 2 and (pa_.get("trafic") or {}).get("identique")
  and len(ea_) == 2 and ea_[0]["graine"] == ea_[1]["graine"] and ea_[0]["service_mesure"]["pret"] != ea_[1]["service_mesure"]["pret"]
  and aa_[0]["effet_ordre"]["verdict"] in ("suspect", "absent", "mixte", "inexploitable") and "paires A/A" in lire(F, "resume.txt"),
  f"paire A/A (balayer.py aa) : même configuration deux fois, même graine, même trafic vérifié, deux services neufs ; effet d'ordre {(aa_[0]['effet_ordre'] if aa_ else {}).get('verdict')}")
pf_ = lire(base, "pilotage-d.log")
import re as _re
nc_ = _re.search(r"commandes avant et après --fin : (\d+) (\d+)", pf_)
v("fin du journal : code 0" in pf_ and 0 < len(lire(base, "fin-journal.txt")) <= 4096 and "balayage" in lire(base, "fin-journal.txt")
  and nc_ and nc_.group(1) == nc_.group(2),
  "sur-machine.sh --fin : la fin du journal (4 Kio), lue sans commande dans la file (l'inactivité de l'atelier court)")
ca_ = next((l_ for l_ in dl.splitlines() if "copie de l'archive :" in l_), "")
oc_, rs_ = _re.search(r'"octets": (\d+)', ca_), _re.search(r'"reserve": (\d+)', ca_)
v('"flux": 6' in ca_ and oc_ and rs_ and oc_.group(1) == rs_.group(1) and '"morceaux": ' in ca_,
  f"archive finale en 6 flux par plages d'octets (charge/pod/archive_flux.py), la réservation = la taille réelle ({oc_.group(1) if oc_ else '?'} octets)")
print("RÉSULTAT :", "réussi" if all(ok) else "ÉCHEC", f"({sum(ok)}/{len(ok)})", "·", base)
sys.exit(0 if all(ok) else 1)
CONTROLE_D
