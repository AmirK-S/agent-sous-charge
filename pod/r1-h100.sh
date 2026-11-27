#!/usr/bin/env bash
# Séance R1 (banc/plan-optimisation.md § 1.3 et § 4), côté machine louée : une des deux machines, jouées en parallèle
# (pod/r1-h100-mac.sh les lance ; à sec : pod/r1-h100-a-sec.sh). Rien d'officiel : un palier rejoué sert à choisir.
# Partout : gabarit, hôte 400 Gio, connecteur simple, 4 096 × 64, « video » 0 (cache AOT vidé), sans FP8 ; les paliers
# rejoués sans robots (charge.moteur --rejeu) avec la chauffe (240 à 600 s) et la fenêtre (600 s) des paliers robots.
#
# Au début de chaque machine (carte libre) : le lien de l'hôte (pod/lien_hote.py : nvbandwidth s'il est là, sinon copies
# épinglées en torch dans les deux sens, 1 et 8 flux), /dev/shm et la mémoire. Autour de chaque palier rejoué : le cache
# du GPU et de l'hôte, et les histogrammes de vLLM (file, préremplissage, décodage, premier token, e2e), confrontés au
# même appel vu du client (le temps hors du moteur). Les réglages gratuits du brainstorm de Fable
# (banc/fable-hyper-optimisations.md), en recalage court de la finale (177 et 197/min, fenêtre de 300 s), chacun publié
# à part par rapport à la finale. Priorités d'E3 (plan § 8, le genou du lien de l'hôte) : A, 42,57 Gio de cache sur la
# carte (--kv-cache-memory-bytes 45708258816, la valeur que vLLM propose ; elle l'emporte sur --gpu-memory-utilization)
# et --max-num-seqs 32 ; B, le FP8 du cache tel quel sous le MTP (--kv-cache-dtype fp8, avec la qualité au calme sur 90
# conversations), le connecteur natif si /dev/shm a 420 Gio libres (sans VLLM_USE_SIMPLE_KV_OFFLOAD), et en dernier,
# contrôle court sans priorité, --api-server-count 2. Pas d'ordonnanceur à échéance (--priorite) : E3 et Fable le
# donnent perdant (plan § 8, 4a) ; il reste dans le code. L'ordonnancement asynchrone n'est pas essayé : en 0.32 il est
# déjà actif par défaut avec le MTP (config/vllm.py, async_scheduling None → actif pour les méthodes EAGLE et MTP).
# Par palier rejoué : le débit effectif du lien vers la carte (compteurs du connecteur) et les octets par séquence
# (cache occupé / séquences en cours).
#
# ROLE=r, la R1 réduite, une seule machine (environ 5 h 20, minuterie 6 h : au plus 16,80 $ à 2,80 $/h), dans l'ordre de
# priorité de l'orchestrateur (11/11) :
#   1. le lien de l'hôte, /dev/shm et la mémoire (au début) ; les octets par séquence et le lien à chaque palier rejoué ;
#   2. la finale : recalage, 177 et 197/min rejoués ;  3. 42,57 Gio de cache (recalage court) ;
#   4. le FP8 du cache sous le MTP (recalage court, qualité au calme sur 90 conversations) ;
#   5. f1 : accords du moteur et du moteur avec la rétention, rejeu forcé (marges) ;  6. nsys et ncu sur la finale ;
#   7. le connecteur natif, si /dev/shm a 420 Gio libres.
#   Chaque étape a une durée estimée (minutes, R1R_ECHELLE la met à l'échelle à sec) ; avant chacune, le temps qui reste
#   avant la minuterie, moins la marge de fin (copie finale vérifiée, destruction : MARGE_FIN_MIN, 30), doit la contenir :
#   sinon elle est sautée, et toutes les suivantes aussi (la séance coupe dans l'ordre inverse des priorités ;
#   sautees.txt). Tout le reste attend la R1 complète.
#
# ROLE=folie, la séance « folie » (11/11, une seule machine, minuterie de 6 h : au plus 16,80 $ à 2,80 $/h), dans
# l'ordre de priorité de l'orchestrateur, coupée par la fin si le temps manque :
#   1. le lien de l'hôte, /dev/shm et la mémoire : 5 minutes au plus ;
#   2. Gemma 4 26B-A4B (google/gemma-4-26B-A4B-it, MoE, 3,8 milliards de paramètres actifs) avec sa tête MTP
#      (google/gemma-4-26B-A4B-it-assistant), gabarit, hôte, rétention de 32, disable_eagle_block_drop :
#      2a. qualité au calme sur 360 conversations, robots IA, appariée tâche par tâche contre les 331/360 de la finale
#          du 31B (mêmes tâches, mêmes graines), et la forme naturelle de son travail ;
#      2b. place du cache maximale (lue à son démarrage) : paliers rejoués sans robots à partir de 190/min, en montant
#          (× 1,4) jusqu'au premier rejeté (ou en descendant si 190 l'est), chaque palier sous le temps restant ;
#          acceptation du MTP par position ;  2c. la même avec le FP8 du cache : recalage court autour de sa limite ;
#      2d. si la limite dépasse 300/min, ou si le serveur d'API sature son cœur au meilleur palier : le meilleur palier
#          et le suivant rejoués avec --api-server-count 2 ;
#      au démarrage de chaque service du 26B, les lignes « Quantizing » du FP8 à la volée (les experts doivent y être) ;
#      par palier : /metrics au début et à la fin de la fenêtre, lignes « Deferred » et « KV fetch » de vllm.log, CPU du
#      serveur d'API, du moteur, du générateur et du serveur d'outils, retard d'envoi p99, forme du travail ;
#      même tokenizer, même gabarit que le 31B (Hugging Face, 11/11) : l'enregistrement d'avant gel se rejoue tel quel ;
#   3. Gemma 4 31B, finale + 42,57 Gio + FP8 du cache sous le MTP : recalage court, qualité au calme sur 90 ;
#   4. f1 (accords du moteur et du moteur avec la rétention, rejeu forcé), puis nsys sur la meilleure configuration.
#   Les poids du 26B au démarrage ; ceux du 31B à l'étape 3.
#
# ROLE=folie2, la séance « folie 2 » (11/11, après la relecture d'E3 : plan § 12 ; une seule machine, environ 5 $ prévus,
# plafond de 7 $ : la minuterie vient du prix, pod/louer_vast.py --seance folie2, 145 min par défaut), dans l'ordre :
#   0. le lien de l'hôte, /dev/shm et la mémoire ; l'hôte choisi selon la mémoire mesurée du conteneur (400 Gio à partir de
#      500), jamais selon l'annonce de Vast ; les poids du 26B se téléchargent en fond pendant l'étape 1 ;
#   1. le 31B, chiffre officiel : finale (MTP, bloc gardé) + place du cache mesurée par vLLM (--gpu-memory-utilization
#      0.97, environ 40 Gio) + cache BF16 + f1 (rétention de 32) : choix de l'orchestrateur (11/11) ; sous le FP8 du cache,
#      vLLM passe à des blocs de 128 tokens et refuse une rétention de 32, et l'arrondi au bloc recalcule environ 4 fois
#      plus de tokens ; rejeu sans robots à 177, 197 et 220/min (fenêtre de 600 s, chauffe de 240 à 600 s), règle d'arrêt
#      au premier rejeté ; prédit 12 974 clients/h ; qualité au calme sur 90 (F2_KV=fp8 : le FP8 en principal) ;
#   2. nsys en trace CUDA seule (--trace=cuda,nvtx ; --sample=none --cpuctxsw=none) sur ce 31B à 177/min ;
#   2b. en second, le FP8 du cache + rétention 128, recalage court sur la fourchette trouvée par le BF16, qualité au
#      calme sur 90 : seulement s'il reste ensuite le temps du 26B (le FP8 se coupe avant le 26B) ;
#   3. le 26B, étude à part (famille 2) : deux instances de vLLM sur la même carte (chacune --gpu-memory-utilization
#      0.47 et la moitié de l'hôte), derrière charge/routeur.py qui garde chaque conversation sur la même instance ;
#      --stream-interval 4, --prefix-caching-hash-algo xxhash si le paquet xxhash s'importe (ou s'installe) ; paliers
#      rejoués à partir de 296/min, × 1,25 jusqu'au premier rejeté, chacun sous le temps restant ; prédit 26 000 à 31 000.
#
# ROLE=cumul : voir pod/cumul-h100-commun.sh ; micro-bancs, leviers isolés, cumul 31B, pas 3/8, GEMM FP8, 26B ×2.
# ROLE=a (environ 4 h 40, minuterie 6 h) :
#   1. moteur sans MTP : accord glouton (la référence du rejeu forcé de f1) ; recalage, paliers rejoués 95, 104,
#      114/min (robots : 6 455) ;
#   2. finale (MTP + disable_eagle_block_drop) : recalage, 177, 197/min (robots : 10 798), acceptation du MTP ;
#   3. moteur avec --prefix-cache-retention-interval 32 (f1, banc/f1-recalcul-frontieres.md) : accord glouton ;
#   3 bis. hors ligne, service arrêté : le banc des pas d'E3 sur la finale (outils/banc_des_pas.py mesurer, puis caler
#      --f1) et le chronométrage de la cascade du préfixe (kernel/cascade_prefixe/banc_cascade.py, écart BF16 < 2e-2) ;
#   4. finale sous nsys : chronologie de 15 s au palier rejoué de 177/min (décodage et préremplissage mêlés) ;
#   5. ncu sur un pas de préremplissage et un pas de décodage de la finale, hors ligne (pod/ncu_pas.py), non bloquant ;
#   6. rejeu forcé de f1 (service arrêté) : les tokens du moteur avec la rétention rejoués sous le moteur, marges contre
#      l'accord du moteur (règle du § 8).
# ROLE=b (environ 4 h 20, minuterie 5 h 30) :
#   1. MTP seul : recalage, 154, 171/min (robots : 10 150), acceptation ;
#   2. finale avec l'agent allégé : enregistrement de 200 conversations au calme (robots IA, environ 0,10 $), puis le
#      recalage du cumul sur ce nouvel enregistrement, 196, 218/min (robots : 12 523), acceptation ; sur ce service,
#      sans la variante, l'enregistrement de 200 conversations du robot « hors scénario » d'E1 (plan § 7.4, environ
#      0,10 $ ; sauté si la configuration ROBOT_HORS_SCENARIO_JSON n'est pas reconnue) ;
#   3. finale + --prefix-cache-retention-interval 32 (f1) : 177, 197/min rejoués, acceptation, cache de l'hôte.
# Chaque palier rejoué relève le cache du GPU et de l'hôte (charge.marches_outils cache_hote : part servie, blocs
# rechargés, décisions de stockage, préemptions ; le connecteur simple ne compte pas ses évictions).
# Puis recalage.json (charge.recalage, critères écrits d'avance), resume.txt, FIN ; le Mac réunit les deux machines.
set -uo pipefail

ICI="$(cd "$(dirname "$0")" && pwd)"
DEPOT="$(cd "$ICI/.." && pwd)"
W="${W:-/workspace}"
SEANCE="${SEANCE:-$W/seance}"
ETAPES="$SEANCE/etapes"
VTAU="${VTAU:-$W/venv-tau}"
MODELES=gemma
ROLE="${ROLE:-a}"
NOM_SEANCE="${NOM_SEANCE:-r1-$ROLE}"
case "$ROLE" in a) DUREE_DEFAUT=360 ;; b) DUREE_DEFAUT=330 ;; r|folie) DUREE_DEFAUT=360 ;; ultime) DUREE_DEFAUT=0 ;; cumul) DUREE_DEFAUT=598 ;; folie2) DUREE_DEFAUT=145 ;; *) echo "ROLE=$ROLE : a, b, r, folie ou folie2"; exit 2 ;; esac
[ "$ROLE" = folie ] && MODELES=gemma26   # le 31B se télécharge à l'étape 3
DUREE_MAX_MIN="${DUREE_MAX_MIN:-$DUREE_DEFAUT}"
A_SEC="${A_SEC:-0}"
if [ "$ROLE" = ultime ] && [ "$DUREE_MAX_MIN" -le 0 ]; then
  echo "REFUS : ultime exige la durée calculée par louer_vast.py depuis le prix"; exit 2
fi
MODELE_TEST="${MODELE_TEST:-}"
MANIFESTE_BLOQUANT="${MANIFESTE_BLOQUANT:-1}"
ATTENTE_COPIE_MIN="${ATTENTE_COPIE_MIN:-20}"
PORT_VLLM="${PORT_VLLM:-8000}"; PORT_MCP="${PORT_MCP:-8765}"
CARTE="${CARTE:-nvidia-smi}"
MBT="${MBT:-4096}"; MNS="${MNS:-64}"; PREFIXE_BLOQUANT="${PREFIXE_BLOQUANT:-1}"; PREFIXE_ATTENDU="${PREFIXE_ATTENDU:-5568}"
# L'hôte selon la mémoire du conteneur, mesurée ici (HOTE_GIO=auto, défaut de la folie) : l'offre de Vast ne la dit pas
# (11/11 : « 252 Go » annoncés, 684 Gio de conteneur) ; MEMOIRE_OCTETS la remplace à sec
case "$ROLE" in folie|folie2|cumul|ultime) HOTE_GIO="${HOTE_GIO:-auto}" ;; esac
if [ "${HOTE_GIO:-}" = auto ]; then
  _m="${MEMOIRE_OCTETS:-}"
  if [ -z "$_m" ]; then
    for _f in /sys/fs/cgroup/memory.max /sys/fs/cgroup/memory/memory.limit_in_bytes; do [ -r "$_f" ] && { _m=$(cat "$_f"); break; }; done
    case "$_m" in ''|max|*[!0-9]*) _m=$(awk '/MemTotal/ {print $2 * 1024}' /proc/meminfo 2>/dev/null) ;; esac
    [ -n "$_m" ] && [ "$_m" -gt $((1 << 50)) ] 2>/dev/null && _m=$(awk '/MemTotal/ {print $2 * 1024}' /proc/meminfo 2>/dev/null)
  fi
  HOTE_AUTO=$(cd "$DEPOT" && "${VTAU}/bin/python" -m charge.marches_outils hote_selon_memoire "${_m:-0}" 2>/dev/null || echo '{"hote_gio": 0}')
  HOTE_GIO=$(printf '%s' "$HOTE_AUTO" | "${VTAU}/bin/python" -c "import json, sys; print(json.load(sys.stdin)['hote_gio'])")
  MEMOIRE_MIN_GIO=$(printf '%s' "$HOTE_AUTO" | "${VTAU}/bin/python" -c "import json, sys; print(json.load(sys.stdin).get('memoire_min_gio', 240))")
fi
HOTE_GIO="${HOTE_GIO:-400}"; HOTE_CONNECTEUR=simple; SHM_MIN_GIO="${SHM_MIN_GIO:-420}"; MEMOIRE_MIN_GIO="${MEMOIRE_MIN_GIO:-500}"
# La place du cache d'une configuration dont le cache est en FP8 : jamais une taille fixe en octets calculée pour une
# autre (11/11 : 48,83 Gio calculés pour le 26B en BF16, réutilisés avec --kv-cache-dtype fp8, dont le chargement monte à
# 48,25 Gio : OOM ; de même pour le 31B) ; vLLM la mesure lui-même après le chargement, sous --gpu-memory-utilization
U_PLACE_FP8="${U_PLACE_FP8:-0.97}"
# Sous le FP8 du cache, les blocs passent à 128 tokens (11/11, « lcm block sizes 128 », 26B comme 31B) et vLLM refuse
# au démarrage une rétention qui n'en est pas multiple (m3 : « prefix_cache_retention_interval (32) must be … a multiple
# of scheduler_block_size (128) ») : f1 y prend le plus petit multiple accepté
RETENTION_FP8="${RETENTION_FP8:-128}"
HOTE_GIO_RAISON="hôte figé à $HOTE_GIO Gio, connecteur simple (la base des paliers robots du 10/11)${HOTE_AUTO:+ ; choisi selon la mémoire mesurée : $HOTE_AUTO}"
# Plan B de la folie (machine d'environ 252 Gio, pod/folie-252-h100-mac.sh : HOTE_GIO=150, MEMOIRE_MIN_GIO=240) : le 31B
# y est joué en descriptif (FOLIE_31B=descriptif : marche nommée avec son hôte, notée « hôte non comparable à la finale »)
# ou sauté (FOLIE_31B=saute) ; le 26B, au cache par token quatre fois plus petit, dépend moins de l'hôte
FOLIE_31B="${FOLIE_31B:-descriptif}"
[ "$HOTE_GIO" != 400 ] && HOTE_GIO_RAISON="hôte réduit à $HOTE_GIO Gio, connecteur simple (plan B, machine d'environ $MEMOIRE_MIN_GIO Gio et plus) : non comparable à la finale (400 Gio)"
NOM_31B="finale-place-fp8$( [ "$HOTE_GIO" != 400 ] && echo "-hote$HOTE_GIO")"
# les débits des paliers robots à recaler (banc/recalage-robots.json)
DEBITS_MOTEUR="${DEBITS_MOTEUR:-95,104,114}"; DEBITS_MTP="${DEBITS_MTP:-154,171}"
DEBITS_FINALE="${DEBITS_FINALE:-177,197}"; DEBITS_CUMUL="${DEBITS_CUMUL:-196,218}"
CHAUFFE_MIN_S="${CHAUFFE_MIN_S:-240}"; CHAUFFE_MAX_S="${CHAUFFE_MAX_S:-600}"; STABILITE_S="${STABILITE_S:-120}"
FENETRE_S="${FENETRE_S:-600}"; VIDAGE_MAX_S="${VIDAGE_MAX_S:-900}"; FACTEUR_REFLEXION="${FACTEUR_REFLEXION:-1}"
ARRET_P95_S="${ARRET_P95_S:-30}"
ROBOT="${ROBOT:-ia}"; ROBOTS_IA="${ROBOTS_IA:-0}"; BENCH_S="${BENCH_S:-180}"; N_CALME="${N_CALME:-20}"; CONCURRENCE="${CONCURRENCE:-2}"
N_ENREGISTRE="${N_ENREGISTRE:-200}"; CONCURRENCE_CALME="${CONCURRENCE_CALME:-16}"; VARIANTE_ALLEGE="${VARIANTE_ALLEGE:-allege}"
GRAINE="${GRAINE:-2026}"
N_ACCORD="${N_ACCORD:-1600}"; RETENTION="${RETENTION:-32}"
# le recalage court des réglages gratuits (Fable) : les deux débits de la finale, fenêtre de 300 s
DEBITS_COURT="${DEBITS_COURT:-177,197}"; FENETRE_COURT_S="${FENETRE_COURT_S:-300}"; CHAUFFE_MAX_COURT_S="${CHAUFFE_MAX_COURT_S:-300}"
KV_MARGE_GIO="${KV_MARGE_GIO:-1.0}"; SHM_NATIF_GIO="${SHM_NATIF_GIO:-420}"
KV_CACHE_OCTETS="${KV_CACHE_OCTETS:-45708258816}"
# la R1 réduite : durées estimées des étapes (minutes) et marge de fin
R1R_ECHELLE="${R1R_ECHELLE:-1}"; MARGE_FIN_MIN="${MARGE_FIN_MIN:-$( [ "$ROLE" = folie2 ] && echo 12 || echo 30)}"   # folie 2 : flux continus, copie finale courte
EST_FINALE="${EST_FINALE:-45}"; EST_KV="${EST_KV:-32}"; EST_FP8="${EST_FP8:-45}"; EST_F1="${EST_F1:-65}"; EST_PROFIL="${EST_PROFIL:-70}"; EST_NATIF="${EST_NATIF:-32}"   # 42,57 Gio, proposé par vLLM (« to fully utilize gpu memory »)
N_QUALITE_FP8="${N_QUALITE_FP8:-90}"
# le robot « hors scénario » d'E1 (plan § 7.4) : sa configuration (champs de charge.robots.ConfigRobotIA) ; si elle
# n'est pas reconnue par le code de la machine, l'enregistrement est sauté et noté au journal
# (pas de défaut entre accolades dans ${X-…} : bash couperait à la première « } » et l'ajouterait à une valeur donnée)
_hors_scenario_defaut='{"fournisseur": "openai,azure,amazon-bedrock", "profil": "hors_scenario"}'
ROBOT_HORS_SCENARIO_JSON="${ROBOT_HORS_SCENARIO_JSON-$_hors_scenario_defaut}"
N_HORS_SCENARIO="${N_HORS_SCENARIO:-200}"
REJEU_OUTIL="${REJEU_OUTIL:-$DEPOT/outils/rejeu_force.py}"; REJEU_MAX_S="${REJEU_MAX_S:-2400}"; REJEU_PYTHON="${REJEU_PYTHON:-$W/venv/bin/python}"
REJEU_CMD=(env "PATH=$W/venv/bin:$PATH" "$REJEU_PYTHON" "$REJEU_OUTIL")
# l'enregistrement d'avant gel (200 conversations, 1 482 appels) et le journal de sa séance, envoyés par le Mac
ENREG="${ENREG:-$SEANCE/rejeu/conversations.jsonl}"; ENREG_JOURNAL="${ENREG_JOURNAL:-$SEANCE/rejeu/journal-enregistrement.jsonl}"
SEL_CHIFFRES="${SEL_CHIFFRES:-}"   # vide : lus par le /tokenize du service
# le profileur (ROLE a)
NSYS_DEBIT="${NSYS_DEBIT:-177}"; NSYS_TRACE="${NSYS_TRACE:-cuda,nvtx,osrt}"; NSYS_ATTENTE_S="${NSYS_ATTENTE_S:-240}"; NSYS_DUREE_S="${NSYS_DUREE_S:-15}"
NCU_MAX_S="${NCU_MAX_S:-1500}"; NCU_NOYAUX="${NCU_NOYAUX:-40}"
MTP_DEPOT="google/gemma-4-31B-it-assistant"; MTP_REVISION="627c5ec1458b9086b841a91e0512fd31fd2fbbf1"
MTP26_DEPOT="google/gemma-4-26B-A4B-it-assistant"; MTP26_REVISION="6e5aaaf4c42b98394530b8fda2e95cadd65c151c"
SPEC_26="{\"method\":\"mtp\",\"model\":\"$MTP26_DEPOT\",\"revision\":\"$MTP26_REVISION\",\"num_speculative_tokens\":3,\"disable_eagle_block_drop\":true}"
# la folie : durées estimées (minutes), la montée du 26B, la qualité
EST_G26_QUALITE="${EST_G26_QUALITE:-40}"; EST_G26_PALIER="${EST_G26_PALIER:-17}"; EST_G26_FP8="${EST_G26_FP8:-30}"
EST_COMBO="${EST_COMBO:-52}"; EST_F1_FOLIE="${EST_F1_FOLIE:-60}"; EST_NSYS="${EST_NSYS:-20}"
# E3 (plan § 11) prédit le 26B à 44 000 clients/h (730/min) si le frontal suit, 18 000 à 30 000 sinon : pas de × 1,4
DEBIT_26_DEPART="${DEBIT_26_DEPART:-$( [ "$ROLE" = folie2 ] && echo 296 || echo 190)}"; PAS_26="${PAS_26:-$( [ "$ROLE" = folie2 ] && echo 1.25 || echo 1.4)}"; MAX_PALIERS_26="${MAX_PALIERS_26:-6}"
# la folie 2 : le 31B officiel (cache, débits, durées estimées), le 26B en deux instances
F2_KV="${F2_KV:-bf16}"; DEBITS_31_F2="${DEBITS_31_F2:-177,197,220}"; EST_F2_31="${EST_F2_31:-68}"; EST_F2_PALIER="${EST_F2_PALIER:-17}"
EST_F2_FP8="${EST_F2_FP8:-38}"   # le FP8 + rétention 128 en second : service, recalage court sur la fourchette du BF16, qualité
N_INSTANCES_26="${N_INSTANCES_26:-2}"; U_DEUX_26="${U_DEUX_26:-0.47}"; STREAM_INTERVAL="${STREAM_INTERVAL:-4}"; EST_F2_26="${EST_F2_26:-27}"
SEUIL_API_MIN="${SEUIL_API_MIN:-300}"; EST_G26_API2="${EST_G26_API2:-30}"
N_QUALITE_26="${N_QUALITE_26:-360}"; LIEN_MAX_S="${LIEN_MAX_S:-$(case "$ROLE" in (folie*|cumul|ultime) echo 300 ;; (*) echo 900 ;; esac)}"
ARGS_MOTEUR=(--limit-mm-per-prompt '{"image":0,"audio":0,"video":0}')
SPEC_MTP="{\"method\":\"mtp\",\"model\":\"$MTP_DEPOT\",\"revision\":\"$MTP_REVISION\",\"num_speculative_tokens\":3}"
SPEC_FINALE="{\"method\":\"mtp\",\"model\":\"$MTP_DEPOT\",\"revision\":\"$MTP_REVISION\",\"num_speculative_tokens\":3,\"disable_eagle_block_drop\":true}"
REGLAGES_NOMS="FRACTION_HOTE DEBIT_ULTIME_31 DEBIT_ULTIME_26 DEBITS_ULTIME_LIMITE N_QUALITE_ULTIME DEBITS_31_CUMUL DEBIT_26_CUMUL N_QUALITE_CUMUL ROLE DUREE_MAX_MIN MBT MNS HOTE_GIO PREFIXE_ATTENDU CHAUFFE_MIN_S CHAUFFE_MAX_S STABILITE_S FENETRE_S VIDAGE_MAX_S FACTEUR_REFLEXION DEBITS_MOTEUR DEBITS_MTP DEBITS_FINALE DEBITS_CUMUL N_ENREGISTRE GRAINE NSYS_DEBIT NSYS_DUREE_S CARTE N_ACCORD RETENTION ROBOT_HORS_SCENARIO_JSON N_HORS_SCENARIO DEBITS_COURT FENETRE_COURT_S CHAUFFE_MAX_COURT_S KV_MARGE_GIO SHM_NATIF_GIO KV_CACHE_OCTETS N_QUALITE_FP8 EST_G26_QUALITE EST_G26_PALIER EST_G26_FP8 EST_G26_API2 SEUIL_API_MIN EST_COMBO EST_F1_FOLIE EST_NSYS DEBIT_26_DEPART PAS_26 MAX_PALIERS_26 N_QUALITE_26 R1R_ECHELLE MARGE_FIN_MIN EST_FINALE EST_KV EST_FP8 EST_F1 EST_PROFIL EST_NATIF U_PLACE_FP8 RETENTION_FP8 F2_KV DEBITS_31_F2 EST_F2_31 EST_F2_PALIER N_INSTANCES_26 U_DEUX_26 STREAM_INTERVAL EST_F2_26 EST_F2_FP8 NSYS_TRACE"
# shellcheck source=reglages-seance.sh
source "$ICI/reglages-seance.sh"
REGLAGE=(--max-num-batched-tokens "$MBT" --max-num-seqs "$MNS")
export FICHIER_ACTIVITE="${FICHIER_ACTIVITE:-$W/activite}"
mkdir -p "$ETAPES"
rm -f "$SEANCE/FIN" "$SEANCE/COPIE_OK"
# shellcheck source=marches-commun.sh
source "$ICI/marches-commun.sh"
journal "R1, machine $ROLE ; $HOTE_GIO_RAISON"
# l'heure de départ de la minuterie (gardée à la reprise) : le budget de la R1 réduite se compte d'elle
[ -s "$SEANCE/debut-minuterie.txt" ] || date +%s > "$SEANCE/debut-minuterie.txt"
if [ "$HOTE_MODE" != simple ]; then
  journal "ARRÊT : machine non conforme ($HOTE_RAISON) : il faut au moins $MEMOIRE_MIN_GIO Gio de mémoire de conteneur"
  terminer_seance "machine non conforme"; exit 1
fi
[ -s "$ENREG" ] || { journal "ARRÊT : l'enregistrement est absent ($ENREG)"; terminer_seance "enregistrement absent"; exit 1; }
journal "enregistrement : $(py -c "import json, sys; from charge import rejeu; print(json.dumps(rejeu.Reservoir(sys.argv[1], sys.argv[2]).resume(), ensure_ascii=False))" "$ENREG" "$ENREG_JOURNAL")"

# le lien de l'hôte, /dev/shm et la mémoire, carte libre
if [ "$ROLE" != cumul ] && ! fait lien-hote; then
  timeout "$LIEN_MAX_S" "$W/venv/bin/python" "$ICI/lien_hote.py" --sortie "$SEANCE/lien-hote.json" \
    $(case "$ROLE" in (folie*) echo "--passages 3" ;; esac) > "$SEANCE/lien-hote.log" 2>&1
  journal "lien de l'hôte et mémoire : $(tail -1 "$SEANCE/lien-hote.log" | cut -c1-400)"
  marquer lien-hote
fi
if [ "$ROLE" = folie ] && ! fait poids-mtp26; then
  journal "téléchargement de la tête MTP du 26B, $MTP26_DEPOT @ $MTP26_REVISION"
  if "$W/venv/bin/hf" download "$MTP26_DEPOT" --revision "$MTP26_REVISION" > "$SEANCE/hf-mtp26.log" 2>&1; then marquer poids-mtp26
  else echouer poids-mtp26 "téléchargement (voir hf-mtp26.log)"; fi
fi
# folie 2 : les poids du 26B et de sa tête MTP en fond, pendant l'étape 1 (attendus à l'étape 3)
POIDS26_PID=""
if [[ "$ROLE" = folie2 || "$ROLE" = cumul || "$ROLE" = ultime ]] && ! { fait poids-gemma26 && fait poids-mtp26; }; then
  journal "téléchargement en fond de google/gemma-4-26B-A4B-it @ $(revision gemma26) et de $MTP26_DEPOT @ $MTP26_REVISION"
  ( "$W/venv/bin/hf" download google/gemma-4-26B-A4B-it --revision "$(revision gemma26)" > "$SEANCE/hf-gemma26.log" 2>&1 \
      && marquer poids-gemma26 || echouer poids-gemma26 "téléchargement (voir hf-gemma26.log)"
    "$W/venv/bin/hf" download "$MTP26_DEPOT" --revision "$MTP26_REVISION" > "$SEANCE/hf-mtp26.log" 2>&1 \
      && marquer poids-mtp26 || echouer poids-mtp26 "téléchargement (voir hf-mtp26.log)" ) &
  POIDS26_PID=$!
fi
if ! fait poids-mtp; then
  journal "téléchargement de la tête MTP $MTP_DEPOT @ $MTP_REVISION"
  if "$W/venv/bin/hf" download "$MTP_DEPOT" --revision "$MTP_REVISION" > "$SEANCE/hf-mtp.log" 2>&1; then marquer poids-mtp
  else echouer poids-mtp "téléchargement (voir hf-mtp.log)"; fi
fi

# ------------------------------------------------------------------------------------------- outils de R1
# Le cache de compilation AOT de vLLM vidé avant chaque service (le 09/11, un graphe périmé rechargé a planté un service)
CACHE_VLLM="${VLLM_CACHE_ROOT:-$( [ "$A_SEC" = 1 ] && echo "$W/vllm-cache" || echo "$HOME/.cache/vllm")}"
vider_cache_compilation() { rm -rf "$CACHE_VLLM/torch_compile_cache/torch_aot_compile"; journal "cache de compilation AOT vidé avant $1"; }
# rejouer_palier <dossier> <débit> <enregistrement> <journal de l'enregistrement> : un palier rejoué, son analyse, son état
rejouer_palier() {
  local d="$1" deb="$2" e="$3" je="$4"
  mkdir -p "$d"; actif
  curl -s "http://127.0.0.1:$PORT_VLLM/metrics" > "$d/metrics-avant.prom"; local t0; t0=$(date +%s)
  local journal_vllm="$(dirname "$d")/service/vllm.log" l0; l0=$(wc -l < "$journal_vllm" 2>/dev/null || echo 0)
  # le CPU de chaque processus : le service entier, le serveur d'API, le moteur (EngineCore), le serveur d'outils
  # (folie 2 : SERVICES_EN_PLUS, les autres instances, en modele_2, moteur_2, api_2… ; ROUTEUR_PID, le routeur)
  local pids pids_defaut="{\"modele\": $SERVICE}"; pids=$(py - "$SERVICE" "$(cat "$W/mcp.pid" 2>/dev/null || echo 0)" "${SERVICES_EN_PLUS:-}" "${ROUTEUR_PID:-0}" <<'EOF2'
import json, sys
import psutil
d = {}
for k, pid in enumerate([sys.argv[1]] + sys.argv[3].split()):
    suffixe = "" if k == 0 else f"_{k + 1}"
    d["modele" + suffixe] = int(pid)
    try:
        for c in psutil.Process(int(pid)).children(recursive=True):
            t = " ".join(c.cmdline()) + " " + c.name()
            if "EngineCore" in t:
                d.setdefault("moteur" + suffixe, c.pid)
            elif "vllm serve" in t or "ApiServer" in t or "api_server" in t:
                d.setdefault("api" + suffixe, c.pid)
    except psutil.Error:
        pass
if int(sys.argv[2]) > 0:
    d["outils"] = int(sys.argv[2])
if int(sys.argv[4]) > 0:
    d["routeur"] = int(sys.argv[4])
print(json.dumps(d))
EOF2
)
  py -m charge.moteur --rejeu "$e" --rejeu-journal "$je" ${SEL_CHIFFRES:+--sel-chiffres "$SEL_CHIFFRES"} ${SEL_BASE_ULTIME:+--sel-base "$SEL_BASE_ULTIME"} \
    --url "http://127.0.0.1:$PORT_VLLM" --modele "$ID" --graine "$GRAINE" --paliers "$deb" --carte "$CARTE" \
    --chauffe-min-s "$CHAUFFE_MIN_S" --chauffe-max-s "$CHAUFFE_MAX_S" --stabilite-s "$STABILITE_S" --fenetre-s "$FENETRE_S" \
    --vidage-max-s "$VIDAGE_MAX_S" --facteur-reflexion "$FACTEUR_REFLEXION" --traces non --pids "${pids:-$pids_defaut}" \
    --sortie "$d" > "$d/moteur.log" 2>&1 || journal "$(basename "$(dirname "$d")") : palier rejoué à $deb/min : charge.moteur en erreur"
  # les lignes « Deferred » et « KV fetch » de vllm.log pendant le palier (plan § 11)
  tail -n +"$((l0 + 1))" "$journal_vllm" 2>/dev/null | grep -E "Deferred|KV fetch" > "$d/vllm-releves.log"
  journal "$(basename "$(dirname "$d")") : vllm.log pendant le palier à $deb/min : $(wc -l < "$d/vllm-releves.log" | tr -d ' ') lignes « Deferred » ou « KV fetch »"
  curl -s "http://127.0.0.1:$PORT_VLLM/metrics" > "$d/metrics-apres.prom"
  # la fenêtre seule (relevés de charge.moteur au début et à la fin de la fenêtre) ; sinon tout le passage
  local ma="$d/metrics-avant.prom" mb="$d/metrics-apres.prom" duree=$(( $(date +%s) - t0 ))
  if [ -s "$d/metrics-fenetre-0-debut.prom" ] && [ -s "$d/metrics-fenetre-0-fin.prom" ]; then
    ma="$d/metrics-fenetre-0-debut.prom"; mb="$d/metrics-fenetre-0-fin.prom"; duree="$FENETRE_S"
  fi
  py -m charge.marches_outils cpu_palier "$d/journal.jsonl" > "$d/cpu.json" 2>/dev/null \
    && journal "$(basename "$(dirname "$d")") : CPU et forme à $deb/min : $(cut -c1-350 < "$d/cpu.json")"
  py -m charge.marches_outils cache_hote "$ma" "$mb" "$duree" "$HOTE_GIO" > "$d/cache.json" 2>/dev/null \
    && journal "$(basename "$(dirname "$d")") : cache pendant le palier rejoué à $deb/min : $(cut -c1-300 < "$d/cache.json")"
  py -m charge.marches_outils octets_par_sequence "$d/journal.jsonl" "$(dirname "$d")/service/vllm.log" > "$d/octets.json" 2>/dev/null \
    && journal "$(basename "$(dirname "$d")") : cache par séquence à $deb/min : $(cut -c1-250 < "$d/octets.json")"
  py -m charge.marches_outils temps_service "$ma" "$mb" "$d/journal.jsonl" > "$d/temps.json" 2>/dev/null \
    && journal "$(basename "$(dirname "$d")") : temps dans vLLM et hors du moteur à $deb/min : $(py -c "
import json, sys; t = json.load(open(sys.argv[1]))
g = lambda k: (t.get(k) or {}).get('moyenne_s')
print(f\"file {g('file')} s, préremplissage {g('preremplissage')} s, premier token {g('premier_token')} s, e2e {g('e2e')} s (moyennes) ; hors du moteur {t.get('hors_moteur_par_appel_s')} s par appel\")" "$d/temps.json" 2>/dev/null)"
  [ -f "$d/journal.jsonl" ] && py -m charge.analyse "$d/journal.jsonl" > "$d/analyse.txt" 2>&1
  py -m charge.marches_outils palier_etat "$d" 2>/dev/null || echo rejete
}
# recaler <dossier de la marche> <débits> <enregistrement> <journal> : chaque débit rejoué (un palier rejoué gêné par
# l'instrument, le générateur seul ici, se rejoue une fois), puis le rapport de la marche, sa limite (règle du § 6)
recaler() {
  local D="$1" debits="$2" e="$3" je="$4" deb etat
  : > "$D/grille.txt"
  for deb in ${debits//,/ }; do
    etat=$(rejouer_palier "$D/p$deb" "$deb" "$e" "$je" | tail -1)
    echo "$deb p$deb $etat" >> "$D/grille.txt"
    journal "$(basename "$D") : palier rejoué à $deb/min : $etat ($(py -m charge.marches_outils palier_ligne "$D/p$deb" 2>/dev/null))"
    if [ "$etat" = instrument ]; then
      etat=$(rejouer_palier "$D/p$deb-r1" "$deb" "$e" "$je" | tail -1)
      echo "$deb p$deb-r1 $etat" >> "$D/grille.txt"
      journal "$(basename "$D") : palier à $deb/min rejoué pour l'instrument : $etat"
    fi
  done
  journal "$(basename "$D") : $(py -m charge.marches_outils fusion_grille "$D")"
  journal "$(basename "$D") : $(py -m charge.reperage_outils limite "$D" 2>&1 | tail -1)"
}
action_spec_avant() { curl -s "http://127.0.0.1:$PORT_VLLM/metrics" > "$1/metrics-avant.prom"; }
spec_apres() {
  curl -s "http://127.0.0.1:$PORT_VLLM/metrics" > "$1/metrics-apres.prom"
  py -m charge.marches_outils spec "$1/metrics-avant.prom" "$1/metrics-apres.prom" > "$1/spec.json"
  journal "$(basename "$1") : acceptation du MTP pendant les paliers rejoués : $(tr -d '\n' < "$1/spec.json" | cut -c1-200)"
}
action_recaler() { recaler "$1" "$DEBITS_COURANTS" "$ENREG_COURANT" "$JOURNAL_COURANT"; }
# le recalage court d'un réglage gratuit : les débits de la finale, fenêtre de 300 s, sur l'enregistrement d'avant gel
action_recaler_court() {
  ( FENETRE_S="$FENETRE_COURT_S" CHAUFFE_MAX_S="$CHAUFFE_MAX_COURT_S"; recaler "$1" "$DEBITS_COURT" "$ENREG" "$ENREG_JOURNAL" )
}
# la qualité au calme d'un réglage qui change les nombres (le FP8 du cache) : N_QUALITE_FP8 conversations de développement
action_qualite_reglage() {
  calme "$1/qualite" "$N_QUALITE_FP8" "$CONCURRENCE_CALME" || return 1
  journal "$(basename "$1") : qualité au calme ($N_QUALITE_FP8 conversations) : $(py -m charge.marches_outils calme "$1/qualite")"
}
# reglage_gratuit <n°> <nom> [+qualite] <arguments en plus du service de la finale> : le service, le recalage court
reglage_gratuit() {
  local n="$1" nom="$2" qualite=""; shift 2
  [ "${1:-}" = "+qualite" ] && { qualite=qualite_reglage; shift; }
  ARGS_EN_PLUS=("${ARGS_MOTEUR[@]}" --speculative-config "$SPEC_FINALE" "$@")
  fait "m$n" || vider_cache_compilation "la finale, $nom"
  journal "réglage gratuit « $nom » (Fable) : finale + $*, recalage court ($DEBITS_COURT/min, fenêtre de $FENETRE_COURT_S s)"
  marche "$n" "finale-$nom" gemma-figes 1 "-" prefixe spec_avant recaler_court $qualite -paliers
}
# le serveur MCP du banc avec (ou sans) la variante d'E1, pour l'enregistrement de l'agent allégé
mcp_variante() {
  local v="$1"
  [ "$(cat "$W/mcp.variante" 2>/dev/null)" = "$v" ] && vivant "$W/mcp.pid" && return 0
  [ -f "$W/mcp.pid" ] && tuer_arbre "$(cat "$W/mcp.pid")"
  for _ in $(seq 30); do curl -s -o /dev/null "http://127.0.0.1:$PORT_MCP/mcp" || break; sleep 1; done
  (cd "$DEPOT" && PYTHONPATH="$DEPOT" BANQUE_VARIANTE="$v" detache nohup "$VTAU/bin/python" -m mcp_banque.serveur --domaine banque \
     --port "$PORT_MCP" --delai-outil 0.3 > "$SEANCE/mcp-${v:-reference}.log" 2>&1 & echo $! > "$W/mcp.pid")
  for _ in $(seq 60); do curl -s -o /dev/null "http://127.0.0.1:$PORT_MCP/mcp" && break; sleep 1; done
  curl -s -o /dev/null "http://127.0.0.1:$PORT_MCP/mcp" || { journal "ÉCHEC : le serveur MCP (variante « ${v:-aucune} ») ne répond pas"; return 1; }
  echo "$v" > "$W/mcp.variante"; journal "serveur MCP relancé avec la variante « ${v:-aucune} »"
}
# l'enregistrement de l'agent allégé : 200 conversations au calme, robots IA, tokens de chaque appel (format d'E3)
action_enregistrer_allege() {
  local d="$1" R="$SEANCE/rejeu-allege"
  mkdir -p "$R"; rm -f "$R/conversations.jsonl"
  mcp_variante "$VARIANTE_ALLEGE" || return 1
  py - "$R/conversations.jsonl" "$ICI/tool_chat_template_gemma4_outils_figes.jinja" "$(script_service gemma-figes)" \
     --enable-prompt-tokens-details "${REGLAGE[@]}" "${ARGS_HOTE[@]}" "${ARGS_EN_PLUS[@]}" <<'EOF2'
import hashlib, json, sys, time
from charge import calendrier as cal
sortie, gabarit, *service = sys.argv[1:]
json.dump({"type": "entete", "modele": "google/gemma-4-31B-it", "revision": "842da3794eaa0b77d5f08bae87a17459d91ff475",
           "vllm": "0.32.0", "service": service, "gabarit_sha256": hashlib.sha256(open(gabarit, "rb").read()).hexdigest(),
           "partie": "dev", "graine": cal.GRAINE_DEV, "variante": "allege", "date": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime())},
          open(sortie, "w"), ensure_ascii=False)
open(sortie, "a").write("\n")
EOF2
  ( export BANQUE_VARIANTE="$VARIANTE_ALLEGE"; calme "$d/enregistrement" "$N_ENREGISTRE" "$CONCURRENCE_CALME" --tokens "$R/conversations.jsonl" ) || return 1
  cp "$d/enregistrement/journal.jsonl" "$R/journal-enregistrement.jsonl"
  mcp_variante "" || true
  journal "agent allégé : enregistrement de $(grep -c '"type": "appel"' "$R/conversations.jsonl") appels ($N_ENREGISTRE conversations) ; $(py -m charge.marches_outils calme "$d/enregistrement")"
}
# l'accord glouton sur l'enregistrement, au lot de 32 (la référence et le candidat du rejeu forcé de f1)
action_accord() {
  py -m charge.accord_glouton jouer --enregistrement "$ENREG" --url "http://127.0.0.1:$PORT_VLLM" --modele "$ID" \
    --sortie "$1/accord.jsonl" --max-appels "$N_ACCORD" --concurrence 32 > "$1/accord.log" 2>&1 || return 1
  journal "$(basename "$1") : accord glouton : $(tail -1 "$1/accord.log" | cut -c1-200)"
}
# l'enregistrement du robot « hors scénario » (plan § 7.4) : 200 conversations au calme, sans la variante
action_enregistrer_hors_scenario() {
  local d="$1" R="$SEANCE/rejeu-hors-scenario"
  if ! py -c "import json, sys; from charge.robots import ConfigRobotIA; ConfigRobotIA(**json.loads(sys.argv[1]))" "$ROBOT_HORS_SCENARIO_JSON" 2> "$SEANCE/hors-scenario-refus.log"; then
    journal "robot hors scénario : configuration non reconnue ($ROBOT_HORS_SCENARIO_JSON ; $(tail -1 "$SEANCE/hors-scenario-refus.log" | cut -c1-150)) : enregistrement sauté (le robot d'E1 n'est pas dans ce commit)"
    return 0
  fi
  mkdir -p "$R"; rm -f "$R/conversations.jsonl"
  mcp_variante "" || return 1
  py - "$R/conversations.jsonl" "$ROBOT_HORS_SCENARIO_JSON" <<'EOF2'
import json, sys, time
json.dump({"type": "entete", "modele": "google/gemma-4-31B-it", "partie": "dev", "robot": json.loads(sys.argv[2]),
           "population": "hors scénario (plan § 7.4)", "date": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime())}, open(sys.argv[1], "w"))
open(sys.argv[1], "a").write("\n")
EOF2
  ( unset BANQUE_VARIANTE; ROBOT_IA_JSON="$ROBOT_HORS_SCENARIO_JSON" calme "$d/hors-scenario" "$N_HORS_SCENARIO" "$CONCURRENCE_CALME" \
      --tokens "$R/conversations.jsonl" ) || return 1
  cp "$d/hors-scenario/journal.jsonl" "$R/journal-enregistrement.jsonl"
  journal "robot hors scénario : enregistrement de $(grep -c '"type": "appel"' "$R/conversations.jsonl") appels ($N_HORS_SCENARIO conversations) ; $(py -m charge.marches_outils calme "$d/hors-scenario")"
}
# le rejeu forcé de f1 (service arrêté) : les tokens du moteur avec la rétention, rejoués sous le moteur ; marges contre
# l'accord du moteur (outils/rejeu_force.py, règle du § 8 : « arrondis » ou « comme la référence »)
rejeu_retention() {
  local Rr="$SEANCE/rejeu" ref="${REF_ACCORD:-$SEANCE/m1-moteur/accord.jsonl}" cand="${CAND_ACCORD:-$SEANCE/m3-moteur-retention$RETENTION/accord.jsonl}"
  fait rejeu-retention && return 0
  [ -s "$ref" ] && [ -s "$cand" ] || { echouer rejeu-retention "accords absents ($ref, $cand)"; return 1; }
  PATH="$W/venv/bin:$PATH" command -v ninja > /dev/null 2>&1 || { echouer rejeu-retention "ninja introuvable dans le venv de vLLM"; return 1; }
  actif; ( while true; do actif; sleep 60; done ) & local veille=$!
  journal "rejeu forcé de f1 : vers-rejeu, rejouer --config moteur, marges contre l'accord du moteur"
  if "${REJEU_CMD[@]}" vers-rejeu --enregistrement "$ENREG" --accord "$cand" --sortie "$Rr/retention-tokens.jsonl" >> "$Rr/rejeu.log" 2>&1 \
     && timeout "$REJEU_MAX_S" "${REJEU_CMD[@]}" rejouer --entree "$Rr/retention-tokens.jsonl" --config moteur --lot 32 \
          --sortie "$Rr/moteur-sur-retention.jsonl" >> "$Rr/rejeu.log" 2>&1 && [ -s "$Rr/moteur-sur-retention.jsonl" ] \
     && "${REJEU_CMD[@]}" marges --rejeu "$Rr/moteur-sur-retention.jsonl" --reference "$ref" --candidat "$cand" \
          --sortie "$Rr/marges-retention$RETENTION.json" >> "$Rr/rejeu.log" 2>&1; then
    marquer rejeu-retention; journal "rejeu forcé de f1 : $(head -c 400 "$Rr/marges-retention$RETENTION.json" | tr -d '\n')"
  else
    echouer rejeu-retention "voir rejeu/rejeu.log ($(tail -1 "$Rr/rejeu.log" | cut -c1-160))"
  fi
  kill "$veille" 2>/dev/null
}
# le banc des pas d'E3 (plan § 3.2, banc/r0-e3.md § 2), hors ligne, service arrêté : « mesurer » sur la finale (pas de
# décodage aux lots de 1 à 96, préremplissage de 128 à 4 096 tokens neufs à contexte réel), puis « caler --f1 » (le
# modèle v15 calé sur ces mesures, avec f1)
banc_des_pas() {
  local d="$SEANCE/pas"
  fait banc-des-pas && return 0
  mkdir -p "$d"; actif; ( while true; do actif; sleep 60; done ) & local veille=$!
  py - "$d/config.json" "$SPEC_FINALE" "$MBT" <<'EOF2'
import json, sys
json.dump({"model": "google/gemma-4-31B-it", "revision": "842da3794eaa0b77d5f08bae87a17459d91ff475", "quantization": "fp8",
           "max_model_len": 32768, "gpu_memory_utilization": 0.92, "enable_prefix_caching": True,
           "max_num_batched_tokens": int(sys.argv[3]), "max_num_seqs": 96,
           "limit_mm_per_prompt": {"image": 0, "audio": 0, "video": 0}, "speculative_config": json.loads(sys.argv[2])},
          open(sys.argv[1], "w"), indent=1)
EOF2
  local vocab
  vocab=$("$W/venv/bin/python" -c "from huggingface_hub import hf_hub_download; print(hf_hub_download('google/gemma-4-31B-it', 'tokenizer.json', revision='842da3794eaa0b77d5f08bae87a17459d91ff475'))" 2> "$d/vocab.log")
  if [ -s "$vocab" ] && timeout 2400 env "PATH=$W/venv/bin:$PATH" "$W/venv/bin/python" "$DEPOT/outils/banc_des_pas.py" mesurer \
       --conversations "$ENREG" --config "$d/config.json" --vocab "$vocab" --sortie "$d/pas.json" > "$d/mesurer.log" 2>&1; then
    py "$DEPOT/outils/banc_des_pas.py" caler --entree "$d/pas.json" --f1 > "$d/caler.json" 2> "$d/caler.log"
    marquer banc-des-pas; journal "banc des pas de la finale (caler --f1) : $(tr -d '\n ' < "$d/caler.json" | cut -c1-400)"
  else
    echouer banc-des-pas "voir pas/mesurer.log ($(tail -1 "$d/mesurer.log" 2>/dev/null | cut -c1-160))"
  fi
  kill "$veille" 2>/dev/null
}
# la cascade d'E3 (le préfixe lu une fois, banc/r0-e3.md § 3) : justesse en BF16 contre l'appel d'origine (écart sous
# 2e-2, critère écrit d'avance) et temps des deux chemins, de 1 à 64 séquences ; hors ligne, environ 5 min
banc_cascade() {
  local d="$SEANCE/cascade"
  fait cascade && return 0
  mkdir -p "$d"; actif
  if timeout 1200 env "PATH=$W/venv/bin:$PATH" "$W/venv/bin/python" "$DEPOT/kernel/cascade_prefixe/banc_cascade.py" \
       --sortie "$d/cascade.json" > "$d/cascade.log" 2>&1; then
    marquer cascade; journal "cascade du préfixe : écart BF16 sous 2e-2 à tous les lots ; $(py -c "
import json; r = json.load(open('$d/cascade.json'))
print(' ; '.join(f\"{x['lot']} : {x['origine_ms']:.3f} → {x['cascade_ms']:.3f} ms\" for x in r))")"
  else
    [ -s "$d/cascade.json" ] && journal "cascade du préfixe : critère NON tenu (écart BF16 ≥ 2e-2 ou plan faux), voir cascade/cascade.json" \
      || journal "cascade du préfixe : banc en erreur (voir cascade/cascade.log)"
    marquer cascade
  fi
}

# ------------------------------------------------------------------------------------------- les étapes (rôles r et folie)
# etape : jouée si sa durée estimée tient dans le temps qui reste avant la minuterie, moins la marge de fin ; sinon elle
# et toutes les suivantes sont sautées (la séance coupe dans l'ordre inverse des priorités)
ETIQUETTE_ETAPES="$(case "$ROLE" in (folie) echo folie ;; (folie2) echo 'folie 2' ;; (*) echo 'R1 réduite' ;; esac)"
COUPE=0
temps_restant_s() { echo $(( DUREE_MAX_MIN * 60 - ($(date +%s) - $(cat "$SEANCE/debut-minuterie.txt")) - MARGE_FIN_MIN * 60 )); }
etape() {   # etape <priorité> <nom> <minutes estimées> <fonction> : jouée si elle tient dans le temps restant
  local p="$1" nom="$2" est r; est=$(py -c "print(int($3 * $R1R_ECHELLE * 60))"); shift 3
  fait "etape-$p" && { journal "$ETIQUETTE_ETAPES : ($p) « $nom » déjà faite"; return 0; }
  r=$(temps_restant_s)
  if [ "$COUPE" = 1 ] || [ "$r" -lt "$est" ]; then
    COUPE=1; echo "$p $nom" >> "$SEANCE/sautees.txt"
    journal "$ETIQUETTE_ETAPES : ($p) « $nom » SAUTÉE : $((r / 60)) min restantes avant la marge de fin, $((est / 60)) estimées (la séance coupe par la fin des priorités)"
    return 0
  fi
  journal "$ETIQUETTE_ETAPES : ($p) « $nom » : $((est / 60)) min estimées, $((r / 60)) restantes"
  declare -F "$1" > /dev/null || { echouer "etape-$p" "fonction $1 absente (défaut du script)"; return 1; }
  "$@"; marquer "etape-$p"
}

# ------------------------------------------------------------------------------------------- le profileur
# profil_nsys : la finale sous nsys, chronologie au palier rejoué ; profil_ncu : ncu hors ligne sur ses deux phases
profil_nsys() {
  export PATH="$PATH:$W/venv/bin"   # nsys et ncu : ceux du système d'abord (à sec, les faux du venv)
  N="$SEANCE/nsys"; mkdir -p "$N"
  if ! fait nsys; then
    if ! command -v nsys > /dev/null 2>&1; then journal "nsys absent de l'image : pas de chronologie"; echo absent > "$N/etat.txt"; marquer nsys
    elif ! nsys status -e > "$N/status.txt" 2>&1 && [ "${NSYS_ECHANTILLONS:-oui}" = oui ]; then journal "nsys : environnement refusé (voir nsys/status.txt)"; echo refuse > "$N/etat.txt"; marquer nsys
    else
      journal "nsys : la finale sous nsys, chronologie de $NSYS_DUREE_S s au palier rejoué de $NSYS_DEBIT/min (trace $NSYS_TRACE$( [ "${NSYS_ECHANTILLONS:-oui}" = oui ] || echo ", sans échantillonnage du CPU ni changements de contexte"))"
      vider_cache_compilation "la finale sous nsys"
      if [ -n "${PROFIL_ARGS+x}" ]; then args=("${REGLAGE[@]}" "${PROFIL_ARGS[@]}" "${ARGS_HOTE[@]}")
      else args=("${REGLAGE[@]}" "${ARGS_MOTEUR[@]}" --speculative-config "$SPEC_FINALE" "${ARGS_HOTE[@]}"); fi
      [ "$PORT_VLLM" != 8000 ] && args+=(--port "$PORT_VLLM")
      VLLM_USE_SIMPLE_KV_OFFLOAD=1 VLLM_LOG="$N/vllm.log" detache nohup nsys launch --session-new=r1 --trace="$NSYS_TRACE" \
        --cuda-graph-trace=node --trace-fork-before-exec=true bash "$(script_service "${PROFIL_SERVICE:-gemma-figes}")" --enable-prompt-tokens-details \
        "${args[@]}" > "$N/service.log" 2>&1 < /dev/null &
      SERVICE=$!
      for _ in $(seq 480); do curl -sf "http://127.0.0.1:$PORT_VLLM/health" > /dev/null && break; kill -0 "$SERVICE" 2>/dev/null || break; actif; sleep 5; done
      if curl -sf "http://127.0.0.1:$PORT_VLLM/health" > /dev/null; then
        ID=$(curl -s "http://127.0.0.1:$PORT_VLLM/v1/models" | "$VTAU/bin/python" -c "import json,sys; print(json.load(sys.stdin)['data'][0]['id'])")
        ( CHAUFFE_MIN_S="$NSYS_ATTENTE_S" CHAUFFE_MAX_S="$NSYS_ATTENTE_S" FENETRE_S=$((NSYS_DUREE_S + 30)) VIDAGE_MAX_S=60 \
          rejouer_palier "$N/charge" "$NSYS_DEBIT" "$ENREG" "$ENREG_JOURNAL" > /dev/null ) &
        charge=$!
        sleep "$NSYS_ATTENTE_S"; actif
        # perf_event_open interdit dans le conteneur de Vast (11/11, « Paranoid Level = 4 ») : la trace CUDA seule
        nsys start --session=r1 $( [ "${NSYS_ECHANTILLONS:-oui}" = oui ] || echo "--sample=none --cpuctxsw=none" ) --output="$N/finale-$NSYS_DEBIT" > "$N/start.log" 2>&1
        sleep "$NSYS_DUREE_S"
        nsys stop --session=r1 > "$N/stop.log" 2>&1
        wait "$charge"
        if ls "$N"/finale-* > /dev/null 2>&1; then
          marquer nsys; echo pris > "$N/etat.txt"; journal "nsys : chronologie prise : $(ls "$N"/finale-* | head -1)"
          for r in cuda_gpu_kern_sum cuda_api_sum nvtx_sum; do
            timeout 900 nsys stats --report "$r" --format csv --output "$N/$r" "$(ls "$N"/finale-*.nsys-rep | head -1)" > /dev/null 2>&1 || true
          done
        else
          echouer nsys "pas de fichier de chronologie (voir nsys/start.log, stop.log)"; echo echec > "$N/etat.txt"
        fi
      else
        echouer nsys "la finale sous nsys ne démarre pas (voir nsys/vllm.log)"; echo echec > "$N/etat.txt"
      fi
      servir_arreter
    fi
  fi
}
profil_ncu() {
  export PATH="$PATH:$W/venv/bin"
  # ncu : hors ligne, un pas de préremplissage puis un pas de décodage de la finale (plages NVTX), kernels sérialisés ;
  # jamais sur le serveur en charge (charge/NSIGHT.md) ; non bloquant
  C="$SEANCE/ncu"; mkdir -p "$C"
  if ! fait ncu; then
    if ! command -v ncu > /dev/null 2>&1; then journal "ncu absent de l'image : pas de profil des kernels"; echo absent > "$C/etat.txt"; marquer ncu
    else
      for phase in preremplissage decodage; do
        actif
        journal "ncu : $NCU_NOYAUX kernels de la plage « $phase » de la finale (pod/ncu_pas.py)"
        timeout "$NCU_MAX_S" ncu --target-processes all --nvtx --nvtx-include "$phase/" --launch-count "$NCU_NOYAUX" \
          --set full -o "$C/finale-$phase" "$W/venv/bin/python" "$ICI/ncu_pas.py" --enregistrement "$ENREG" \
          --speculative-config "$SPEC_FINALE" --phase "$phase" > "$C/$phase.log" 2>&1 \
          && journal "ncu : $phase : $(ls "$C"/finale-$phase* 2>/dev/null | head -1)" \
          || journal "ncu : $phase en échec ou trop long (voir ncu/$phase.log ; compteurs refusés : ERR_NVGPUCTRPERM)"
      done
      ls "$C"/finale-* > /dev/null 2>&1 && echo pris > "$C/etat.txt" || echo echec > "$C/etat.txt"
      marquer ncu
    fi
  fi
}
# ------------------------------------------------------------------------------------------- les marches
apres_moteur() { :; }
apres_mtp() { spec_apres "$1"; }
apres_finale() { spec_apres "$1"; }
apres_cumul() { spec_apres "$1"; }
apres_retention() { spec_apres "$1"; }
for _r in kvmax mns32 api2 natif fp8; do eval "apres_finale-$_r() { spec_apres \"\$1\"; }"; done
REGLAGE=(--max-num-batched-tokens "$MBT" --max-num-seqs "$MNS")
if [ "$ROLE" = a ]; then
  ENREG_COURANT="$ENREG"; JOURNAL_COURANT="$ENREG_JOURNAL"
  DEBITS_COURANTS="$DEBITS_MOTEUR"; ARGS_EN_PLUS=("${ARGS_MOTEUR[@]}")
  fait m1 || vider_cache_compilation "le moteur"
  marche 1 moteur gemma-figes 1 "-" prefixe accord recaler -paliers
  DEBITS_COURANTS="$DEBITS_FINALE"; ARGS_EN_PLUS=("${ARGS_MOTEUR[@]}" --speculative-config "$SPEC_FINALE")
  fait m2 || vider_cache_compilation "la finale"
  marche 2 finale gemma-figes 1 "-" prefixe spec_avant recaler -paliers
  ARGS_EN_PLUS=("${ARGS_MOTEUR[@]}" --prefix-cache-retention-interval "$RETENTION")
  fait m3 || vider_cache_compilation "le moteur avec la rétention"
  marche 3 "moteur-retention$RETENTION" gemma-figes 1 "-" prefixe accord -paliers
  # réglages gratuits de Fable, sur cette machine : le cache KV au maximum sûr (lu au démarrage de la finale), 32 séquences
  kv=$(py -m charge.marches_outils kv_max_sur "$SEANCE/m2-finale/service/vllm.log" "$KV_MARGE_GIO" 2> "$SEANCE/kvmax.log") \
    && journal "cache KV : la mémoire au démarrage de la finale laisse $kv ; palier joué à la valeur proposée par vLLM, $KV_CACHE_OCTETS octets"
  reglage_gratuit 4 kvmax --kv-cache-memory-bytes "$KV_CACHE_OCTETS"
  reglage_gratuit 5 mns32 --max-num-seqs 32
elif [ "$ROLE" = r ]; then
  # --------------------------------------------------------------------------------------- la R1 réduite
  r_finale() {
    ENREG_COURANT="$ENREG"; JOURNAL_COURANT="$ENREG_JOURNAL"; DEBITS_COURANTS="$DEBITS_FINALE"
    ARGS_EN_PLUS=("${ARGS_MOTEUR[@]}" --speculative-config "$SPEC_FINALE")
    fait m1 || vider_cache_compilation "la finale"
    marche 1 finale gemma-figes 1 "-" prefixe spec_avant recaler -paliers
  }
  r_kv() {
    kv=$(py -m charge.marches_outils kv_max_sur "$SEANCE/m1-finale/service/vllm.log" "$KV_MARGE_GIO" 2> "$SEANCE/kvmax.log") \
      && journal "cache KV : la mémoire au démarrage de la finale laisse $kv ; palier joué à la valeur proposée par vLLM, $KV_CACHE_OCTETS octets"
    reglage_gratuit 2 kvmax --kv-cache-memory-bytes "$KV_CACHE_OCTETS"
  }
  r_fp8() { reglage_gratuit 3 fp8 +qualite --kv-cache-dtype fp8; }
  r_f1() {
    ARGS_EN_PLUS=("${ARGS_MOTEUR[@]}")
    fait m4 || vider_cache_compilation "le moteur"
    marche 4 moteur gemma-figes 1 "-" prefixe accord -paliers
    ARGS_EN_PLUS=("${ARGS_MOTEUR[@]}" --prefix-cache-retention-interval "$RETENTION")
    fait m5 || vider_cache_compilation "le moteur avec la rétention"
    marche 5 "moteur-retention$RETENTION" gemma-figes 1 "-" prefixe accord -paliers
    REF_ACCORD="$SEANCE/m4-moteur/accord.jsonl" CAND_ACCORD="$SEANCE/m5-moteur-retention$RETENTION/accord.jsonl" rejeu_retention
  }
  r_profil() { profil_nsys; profil_ncu; }
  r_natif() {
    local shm_libre; shm_libre=$(py -c "import json; print(int(json.load(open('$SEANCE/hote.json'))['shm_libre_octets']) >> 30)")
    if [ "${AGENT_OFFLOAD_PRIVE:-0}" = 1 ] || [ "$shm_libre" -ge "$SHM_NATIF_GIO" ]; then
      HOTE_MODE_AVANT="$HOTE_MODE"; HOTE_MODE=natif
      journal "connecteur natif : /dev/shm $shm_libre Gio libres ≥ $SHM_NATIF_GIO : la finale avec --kv-offloading-backend native, sans le connecteur simple"
      reglage_gratuit 7 natif
      HOTE_MODE="$HOTE_MODE_AVANT"
    else
      journal "connecteur natif : /dev/shm $shm_libre Gio libres < $SHM_NATIF_GIO : réglage sauté (machine louée sans l'hôte entier)"
    fi
  }
  journal "R1 réduite : $(( $(temps_restant_s) / 60 )) min avant la marge de fin ($MARGE_FIN_MIN min) ; estimations × $R1R_ECHELLE"
  etape 2 "recalage de la finale" "$EST_FINALE" r_finale
  etape 3 "42,57 Gio de cache" "$EST_KV" r_kv
  etape 4 "FP8 du cache sous le MTP, qualité au calme" "$EST_FP8" r_fp8
  etape 5 "f1 : accords et rejeu forcé" "$EST_F1" r_f1
  etape 6 "nsys et ncu sur la finale" "$EST_PROFIL" r_profil
  etape 7 "connecteur natif" "$EST_NATIF" r_natif
  [ -s "$SEANCE/sautees.txt" ] && journal "R1 réduite : étapes sautées faute de temps : $(tr '\n' ';' < "$SEANCE/sautees.txt")"
elif [[ "$ROLE" = folie || "$ROLE" = folie2 || "$ROLE" = cumul || "$ROLE" = ultime ]]; then
  # --------------------------------------------------------------------------------------- les séances « folie »
  ARGS_26=("${ARGS_MOTEUR[@]}" --speculative-config "$SPEC_26" --prefix-cache-retention-interval "$RETENTION")
  ARGS_G26_PLACE=("${ARGS_26[@]}")   # remplacé par la place maximale à l'étape 2b
  apres_g26() { spec_apres "$1"; }; apres_g26-place() { spec_apres "$1"; }; apres_g26-fp8() { spec_apres "$1"; }
  apres_finale-place-fp8() { spec_apres "$1"; }
  # marche_26 <n°> <nom> <actions…> : le 26B ; si le service ne démarre pas en FP8 en ligne, relancé en BF16 (MoE)
  marche_26() {
    local n="$1" nom="$2"; shift 2
    fait "m$n" || vider_cache_compilation "le 26B, $nom"
    marche "$n" "$nom" gemma26-figes 1 "-" "$@" -paliers
    # remarque d'E1 : le FP8 à la volée doit couvrir les experts du MoE (sinon ils restent en BF16)
    local q; q=$(grep -iE "quantiz" "$SEANCE/m$n-$nom/service/vllm.log" 2>/dev/null | grep -iE "layer|expert|moe" | head -3 | cut -c1-300 | tr '\n' ' ')
    journal "26B, $nom : place du cache : $(grep -hoE "Model loading took [0-9.]+ GiB|Available KV cache memory: [0-9.]+ GiB|GPU KV cache size: [0-9,]+ tokens|Tried to allocate [0-9.]+ GiB" "$SEANCE/m$n-$nom/service/vllm.log" 2>/dev/null | sort -u | tr '\n' ';')"
    journal "26B, $nom : FP8 à la volée : ${q:-aucune ligne « Quantizing » au journal de vLLM}$(printf '%s' "$q" | grep -qiE "expert|moe" && echo " (experts compris)" || echo " (EXPERTS NON VUS : à vérifier)")"
    if [ -f "$ETAPES/m$n.echec" ] && grep -q "ne démarre pas" "$ETAPES/m$n.echec" && [ "${QUANTIFICATION_26:-fp8}" = fp8 ]; then
      journal "26B : le service ne démarre pas en FP8 en ligne ; relance en BF16 (QUANTIFICATION_26=aucune)"
      rm -f "$ETAPES/m$n.echec"; mv "$SEANCE/m$n-$nom/service" "$SEANCE/m$n-$nom/service-fp8-echec" 2>/dev/null
      ( export QUANTIFICATION_26=aucune; marche "$n" "$nom" gemma26-figes 1 "-" "$@" -paliers )   # le repli ne fuit pas dans la suite (11/11 : nsys en avait hérité)
    fi
  }
  # la qualité du 26B au calme, appariée contre la finale du 31B (331/360, repérage d'avant gel, envoyée par le Mac)
  action_qualite_g26() {
    ( unset BANQUE_VARIANTE; calme "$1/qualite" "$N_QUALITE_26" "$CONCURRENCE_CALME" ) || return 1
    journal "26B : qualité au calme ($N_QUALITE_26 conversations) : $(py -m charge.marches_outils calme "$1/qualite")"
    if [ -s "$SEANCE/reference-qualite/rapport-calme.json" ]; then
      py - "$SEANCE/reference-qualite" "$1/qualite" "$SEANCE/qualite-g26.json" <<'EOF2'
import json, sys
from charge.marches_outils import calme, comparer_calmes
import collections, os
from charge.journal import lire
ref, g = calme(sys.argv[1]), calme(sys.argv[2])
a = comparer_calmes(ref, g) or {}
a = {{"reference": "reference", "gabarit": "g26", "gagnees_par_le_gabarit": "gagnees_par_le_26b",
      "perdues_par_le_gabarit": "perdues_par_le_26b"}.get(k, k): v for k, v in a.items()}
# tâche par tâche (mêmes tâches de développement, mêmes graines que la finale du 31B) : réussites sur les passages
def par(dossier):
    d = collections.defaultdict(lambda: [0, 0])
    for l in lire(os.path.join(dossier, "journal.jsonl")):
        if l.get("type") == "conversation":
            d[l["tache"]][1] += 1
            d[l["tache"]][0] += bool(l.get("reussie")) and l["resultat"] == "finie"
    return d
r, c = par(sys.argv[1]), par(sys.argv[2])
a["par_tache"] = {t: {"finale_31b": f"{r[t][0]}/{r[t][1]}", "g26": f"{c[t][0]}/{c[t][1]}"} for t in sorted(set(r) | set(c))}
a["taches_moins_bien"] = sorted(t for t in r if t in c and c[t][1] and r[t][1] and c[t][0] / c[t][1] < r[t][0] / r[t][1])
# la forme naturelle du travail du 26B (sans longueur imposée) : appels par tour, tokens générés et d'entrée par appel
J = lire(os.path.join(sys.argv[2], "journal.jsonl"))
ap = [l for l in J if l.get("type") == "appel" and l.get("statut") == "ok"]
to = [l for l in J if l.get("type") == "tour" and l.get("resultat") == "ok"]
a["forme_26b"] = {"appels_par_tour": round(sum(t["appels"] for t in to) / len(to), 3) if to else None,
                  "generes_par_appel": round(sum(l["generes"] or 0 for l in ap) / len(ap), 1) if ap else None,
                  "entree_par_appel": round(sum(l["tokens_entree"] or 0 for l in ap) / len(ap), 1) if ap else None}
json.dump(a, open(sys.argv[3], "w"), ensure_ascii=False, indent=1)
EOF2
      journal "26B contre la finale du 31B (mêmes tâches et graines) : $(py - "$SEANCE/qualite-g26.json" <<'EOF2'
import json, sys
a = json.load(open(sys.argv[1]))
print(f"{a.get('g26')} contre {a.get('reference')} ({a.get('ecart_points')} points) ; "
      f"{len(a.get('taches_moins_bien', []))} tâches moins bien ; forme {a.get('forme_26b')}")
EOF2
)"
    fi
    # l'analyseur des appels d'outils du 26B : les pannes « format » au calme
    journal "26B : pannes de format au calme : $(py -c "
import json, sys; n = sum(1 for l in open(sys.argv[1]) if '\"resultat\": \"format\"' in l or '\"resultat\":\"format\"' in l)
print(n)" "$1/qualite/journal.jsonl")"
  }
  # la montée du 26B : 190/min, puis × 1,15 jusqu'au premier palier rejeté (ou ÷ 1,15 si 190 l'est, jusqu'au premier
  # validé) ; chaque palier sous le temps restant ; la fourchette (plus haut validé, premier rejeté) pour le FP8
  action_monter() {
    local D="$1" deb="$DEBIT_26_DEPART" etat n=0 sens=0 est
    est=$(py -c "print(int($EST_G26_PALIER * $R1R_ECHELLE * 60))")
    : > "$D/grille.txt"
    while [ "$n" -lt "$MAX_PALIERS_26" ]; do
      if [ "$(temps_restant_s)" -lt "$est" ]; then journal "26B : palier à $deb/min SAUTÉ faute de temps ($(( $(temps_restant_s) / 60 )) min restantes)"; break; fi
      etat=$(rejouer_palier "$D/p$deb" "$deb" "$ENREG" "$ENREG_JOURNAL" | tail -1)
      [ "$etat" = instrument ] && etat=$(rejouer_palier "$D/p$deb-r1" "$deb" "$ENREG" "$ENREG_JOURNAL" | tail -1)
      echo "$deb p$deb $etat" >> "$D/grille.txt"; n=$((n + 1))
      journal "26B : palier rejoué à $deb/min : $etat ($(py -m charge.marches_outils palier_ligne "$D/p$deb" 2>/dev/null))"
      if [[ "$ROLE" = cumul || "$ROLE" = ultime ]] && [ "$etat" != valide ]; then break; fi
      if [ "$etat" = valide ]; then
        [ "$sens" = -1 ] && break
        sens=1; deb=$(py -c "print(round($deb * $PAS_26))")
      else
        [ "$sens" = 1 ] && break
        sens=-1; deb=$(py -c "print(round($deb / $PAS_26))")
      fi
    done
    journal "$(basename "$D") : $(py -m charge.marches_outils fusion_grille "$D")"
    journal "$(basename "$D") : $(py -m charge.reperage_outils limite "$D" 2>&1 | tail -1)"
    py - "$D/grille.txt" "$PAS_26" > "$SEANCE/fourchette-g26.txt" <<'EOF2'
import sys
g = [l.split() for l in open(sys.argv[1]) if l.strip()]; f = float(sys.argv[2])
v = [int(float(x[0])) for x in g if x[2] == "valide"]; r = [int(float(x[0])) for x in g if x[2] != "valide"]
haut = max(v) if v else None
au_dessus = min([x for x in r if haut is None or x > haut], default=None)
if haut is None:
    haut = round(au_dessus / f)
if au_dessus is None:
    au_dessus = round(haut * f)
print(f"{haut},{au_dessus}")
EOF2
    journal "26B : fourchette de la limite (pour le FP8 du cache) : $(cat "$SEANCE/fourchette-g26.txt")"
  }
  f_qualite() { ARGS_EN_PLUS=("${ARGS_26[@]}"); marche_26 1 g26 prefixe spec_avant qualite_g26; }
  f_monter() {
    local kv; kv=$(py -m charge.marches_outils kv_max_sur "$SEANCE/m1-g26/service/vllm.log" "$KV_MARGE_GIO" 2> "$SEANCE/kvmax-g26.log") \
      && journal "26B : place du cache maximale : $kv" || journal "26B : place du cache non lue ($(tail -1 "$SEANCE/kvmax-g26.log" | cut -c1-120)) : place par défaut"
    ARGS_EN_PLUS=("${ARGS_26[@]}")
    [ -n "$kv" ] && ARGS_EN_PLUS+=(--kv-cache-memory-bytes "$(py -c "import json, sys; print(json.loads(sys.argv[1])['octets'])" "$kv")")
    ARGS_G26_PLACE=("${ARGS_EN_PLUS[@]}")
    marche_26 2 g26-place prefixe spec_avant monter
  }
  f_fp8_26() {
    # la place mesurée par vLLM ; la rétention à un multiple des blocs de 128 du FP8
    ARGS_EN_PLUS=("${ARGS_MOTEUR[@]}" --speculative-config "$SPEC_26" --prefix-cache-retention-interval "$RETENTION_FP8"
                  --kv-cache-dtype fp8 --gpu-memory-utilization "$U_PLACE_FP8")
    DEBITS_COURT="$(cat "$SEANCE/fourchette-g26.txt" 2>/dev/null || echo "$DEBIT_26_DEPART,$(py -c "print(round($DEBIT_26_DEPART * $PAS_26))")")"
    journal "26B + FP8 du cache : recalage court à $DEBITS_COURT/min"
    marche_26 3 g26-fp8 prefixe spec_avant recaler_court
  }
  f_api2_26() {   # le meilleur palier et le suivant, avec deux serveurs d'API, si le frontal peut borner
    local besoin; besoin=$(py - "$SEANCE" "$SEUIL_API_MIN" <<'EOF2'
import json, os, sys
s, seuil = sys.argv[1], float(sys.argv[2])
p = os.path.join(s, "m2-g26-place", "limite.json")
lim = ((json.load(open(p)).get("limite_tour_p95_10s") or {}).get("limite") or 0) / 60 if os.path.exists(p) else 0
f = open(os.path.join(s, "fourchette-g26.txt")).read().strip().split(",") if os.path.exists(os.path.join(s, "fourchette-g26.txt")) else []
cpu = 0
if f:
    c = os.path.join(s, "m2-g26-place", f"p{f[0]}", "cpu.json")
    cpu = (json.load(open(c)).get("api_seule_moyen") or 0) if os.path.exists(c) else 0
print("oui" if lim > seuil or cpu >= 90 else "non", round(lim), cpu)
EOF2
)
    set -- $besoin
    if [ "$1" != oui ]; then journal "26B : API × 2 non rejouée (limite $2/min sous $SEUIL_API_MIN/min, API seule à $3 % d'un cœur)"; return 0; fi
    journal "26B : limite $2/min, API seule à $3 % d'un cœur : le meilleur palier et le suivant avec --api-server-count 2"
    ARGS_EN_PLUS=("${ARGS_G26_PLACE[@]}" --api-server-count 2)
    DEBITS_COURT="$(cat "$SEANCE/fourchette-g26.txt")"
    marche_26 7 g26-api2 prefixe spec_avant recaler_court
  }
  apres_g26-api2() { spec_apres "$1"; }
  f_combo() {
    if ! fait poids-gemma; then
      journal "téléchargement de google/gemma-4-31B-it @ $(revision gemma)"
      ( while true; do actif; sleep 60; done ) & local veille=$!
      "$W/venv/bin/hf" download google/gemma-4-31B-it --revision "$(revision gemma)" > "$SEANCE/hf-gemma.log" 2>&1 && marquer poids-gemma \
        || echouer poids-gemma "téléchargement (voir hf-gemma.log)"
      kill "$veille" 2>/dev/null
    fi
    fait poids-gemma || return 1
    if [ "$HOTE_GIO" != 400 ]; then
      [ "$FOLIE_31B" = saute ] && { journal "31B : sauté (FOLIE_31B=saute : hôte de $HOTE_GIO Gio, non comparable à la finale)"; return 0; }
      journal "31B : joué en descriptif, hôte de $HOTE_GIO Gio : NON COMPARABLE à la finale (400 Gio) ; marche $NOM_31B"
    fi
    DEBITS_COURT="${DEBITS_COURT_31:-177,197}"
    ARGS_EN_PLUS=("${ARGS_MOTEUR[@]}" --speculative-config "$SPEC_FINALE" --kv-cache-dtype fp8 --gpu-memory-utilization "$U_PLACE_FP8")
    fait m4 || vider_cache_compilation "la finale + place + FP8"
    marche 4 "$NOM_31B" gemma-figes 1 "-" prefixe spec_avant recaler_court qualite_reglage -paliers
  }
  eval "apres_$NOM_31B() { spec_apres \"\$1\"; }"
  f_f1() {
    fait poids-gemma || { journal "f1 : poids du 31B absents (étape 3 sautée) : sauté"; return 0; }
    ARGS_EN_PLUS=("${ARGS_MOTEUR[@]}")
    fait m5 || vider_cache_compilation "le moteur"
    marche 5 moteur gemma-figes 1 "-" prefixe accord -paliers
    ARGS_EN_PLUS=("${ARGS_MOTEUR[@]}" --prefix-cache-retention-interval "$RETENTION")
    fait m6 || vider_cache_compilation "le moteur avec la rétention"
    marche 6 "moteur-retention$RETENTION" gemma-figes 1 "-" prefixe accord -paliers
    REF_ACCORD="$SEANCE/m5-moteur/accord.jsonl" CAND_ACCORD="$SEANCE/m6-moteur-retention$RETENTION/accord.jsonl" rejeu_retention
  }
  f_nsys() {   # nsys sur la meilleure configuration : le 26B (place maximale) ou le 31B (place + FP8), au plus haut validé
    local choix; choix=$(py - "$SEANCE" "m4-$NOM_31B" <<'EOF2'
import json, os, sys
s, m31 = sys.argv[1], sys.argv[2]
def lim(m):
    p = os.path.join(s, m, "limite.json")
    return ((json.load(open(p)).get("limite_tour_p95_10s") or {}).get("limite") or 0) if os.path.exists(p) else 0
def haut(m):
    p = os.path.join(s, m, "grille.txt")
    v = [int(float(l.split()[0])) for l in open(p) if l.strip() and l.split()[2] == "valide"] if os.path.exists(p) else []
    return max(v) if v else None
a, b = lim("m2-g26-place"), lim(m31)
m = "m2-g26-place" if a >= b else m31
print(m, haut(m) or (190 if m.startswith("m2") else 177), a, b)
EOF2
)
    set -- $choix
    journal "nsys : la meilleure configuration est $1 (limites rejouées : 26B $3, 31B place + FP8 $4), chronologie à $2/min"
    NSYS_DEBIT="$2"
    if [ "$1" = m2-g26-place ]; then PROFIL_SERVICE=gemma26-figes; PROFIL_ARGS=("${ARGS_G26_PLACE[@]}")
    else PROFIL_SERVICE=gemma-figes; PROFIL_ARGS=("${ARGS_MOTEUR[@]}" --speculative-config "$SPEC_FINALE" --kv-cache-dtype fp8 --gpu-memory-utilization "$U_PLACE_FP8"); fi
    profil_nsys
  }
  if [ "$ROLE" = folie ]; then
  journal "folie : $(( $(temps_restant_s) / 60 )) min avant la marge de fin ($MARGE_FIN_MIN min) ; estimations × $R1R_ECHELLE"
  etape 2a "26B : qualité au calme ($N_QUALITE_26)" "$EST_G26_QUALITE" f_qualite
  etape 2b "26B : paliers rejoués jusqu'à la limite" "$(py -c "print(6 + 2 * $EST_G26_PALIER)")" f_monter
  etape 2c "26B : FP8 du cache" "$EST_G26_FP8" f_fp8_26
  etape 2d "26B : deux serveurs d'API" "$EST_G26_API2" f_api2_26
  etape 3 "31B : finale + place + FP8 du cache, qualité" "$EST_COMBO" f_combo
  etape 4a "f1 : accords et rejeu forcé" "$EST_F1_FOLIE" f_f1
  etape 4b "nsys sur la meilleure configuration" "$EST_NSYS" f_nsys
  [ -s "$SEANCE/sautees.txt" ] && journal "folie : étapes sautées faute de temps : $(tr '\n' ';' < "$SEANCE/sautees.txt")"
  else
    # ------------------------------------------------------------------------------------- la séance « folie 2 »
    # 1. le 31B officiel : finale + place mesurée par vLLM + FP8 du cache + f1 (rétention multiple des blocs du FP8)
    case "$F2_KV" in
      bf16) ARGS_F2_31=("${ARGS_MOTEUR[@]}" --speculative-config "$SPEC_FINALE" --prefix-cache-retention-interval "$RETENTION"
                        --gpu-memory-utilization "$U_PLACE_FP8"); RET_F2="$RETENTION" ;;
      *) ARGS_F2_31=("${ARGS_MOTEUR[@]}" --speculative-config "$SPEC_FINALE" --prefix-cache-retention-interval "$RETENTION_FP8"
                     --kv-cache-dtype fp8 --gpu-memory-utilization "$U_PLACE_FP8"); RET_F2="$RETENTION_FP8" ;;
    esac
    NOM_F2_31="officiel-$F2_KV-f1$( [ "$HOTE_GIO" != 400 ] && echo "-hote$HOTE_GIO")"
    eval "apres_$NOM_F2_31() { spec_apres \"\$1\"; }"
    # les paliers rejoués du 31B, règle d'arrêt : on monte tant que le palier est validé (un palier tombé pour
    # l'instrument se rejoue une fois) ; chacun sous le temps restant
    action_paliers_arret() {
      local D="$1" deb etat est; est=$(py -c "print(int($EST_F2_PALIER * $R1R_ECHELLE * 60))")
      : > "$D/grille.txt"
      for deb in ${DEBITS_31_F2//,/ }; do
        if [ "$(temps_restant_s)" -lt "$est" ]; then
          journal "$(basename "$D") : palier à $deb/min SAUTÉ faute de temps ($(( $(temps_restant_s) / 60 )) min restantes)"; break
        fi
        etat=$(rejouer_palier "$D/p$deb" "$deb" "$ENREG" "$ENREG_JOURNAL" | tail -1)
        echo "$deb p$deb $etat" >> "$D/grille.txt"
        journal "$(basename "$D") : palier rejoué à $deb/min : $etat ($(py -m charge.marches_outils palier_ligne "$D/p$deb" 2>/dev/null))"
        if [ "$etat" = instrument ]; then
          etat=$(rejouer_palier "$D/p$deb-r1" "$deb" "$ENREG" "$ENREG_JOURNAL" | tail -1)
          echo "$deb p$deb-r1 $etat" >> "$D/grille.txt"
          journal "$(basename "$D") : palier à $deb/min rejoué pour l'instrument : $etat"
        fi
        # règle corrigée le 16/11 (mesures/limite512-h100-16-11.md § 5) : on ne s'arrête que sur un effondrement (tour p95
        # ≥ 10 s ou infini, ou une panne) ; un refus sur une condition non chiffrée, avec de la marge, laisse monter
        if [ "$etat" != valide ]; then
          if py -c "
import json, math, sys
p = json.load(open(sys.argv[1]))['paliers'][0]
v = p['tours'].get('p95_s'); v = math.inf if v in (None, 'inf') else float(v)
sys.exit(0 if v < 10 and (p.get('pannes') or {}).get('nombre', 1) == 0 else 1)" "$D/p$deb/rapport.json" 2>/dev/null; then
            journal "$(basename "$D") : $deb/min refusé sans effondrement (tour p95 sous 10 s, aucune panne) : on monte encore"
          else
            journal "$(basename "$D") : règle d'arrêt : $deb/min effondré, les débits suivants ne sont pas joués"; break
          fi
        fi
      done
      journal "$(basename "$D") : $(py -m charge.marches_outils fusion_grille "$D")"
      journal "$(basename "$D") : $(py -m charge.reperage_outils limite "$D" 2>&1 | tail -1)"
    }
    f2_31() {
      [ "$HOTE_GIO" != 400 ] && journal "31B : hôte de $HOTE_GIO Gio (mémoire mesurée du conteneur sous 500 Gio) : NON COMPARABLE à la finale (400 Gio) ; marche $NOM_F2_31"
      journal "31B officiel : finale + place mesurée par vLLM (--gpu-memory-utilization $U_PLACE_FP8) + cache $F2_KV + rétention $RET_F2 ; $DEBITS_31_F2/min rejoués, fenêtre de $FENETRE_S s ; qualité au calme sur $N_QUALITE_FP8"
      ARGS_EN_PLUS=("${ARGS_F2_31[@]}")
      fait m1 || vider_cache_compilation "le 31B officiel"
      marche 1 "$NOM_F2_31" gemma-figes 1 "-" prefixe spec_avant paliers_arret qualite_reglage -paliers
      journal "31B, $NOM_F2_31 : place du cache : $(grep -hoE "Model loading took [0-9.]+ GiB|Available KV cache memory: [0-9.]+ GiB|GPU KV cache size: [0-9,]+ tokens|Tried to allocate [0-9.]+ GiB|scheduler_block_size \(?[0-9]+|lcm block sizes [0-9]+" "$SEANCE/m1-$NOM_F2_31/service/vllm.log" 2>/dev/null | sort -u | tr '\n' ';')"
    }
    # 2. nsys en trace CUDA seule, sur ce 31B à 177/min
    f2_nsys() {
      NSYS_DEBIT="${NSYS_DEBIT_F2:-177}"; NSYS_TRACE=cuda,nvtx; NSYS_ECHANTILLONS=non
      PROFIL_SERVICE=gemma-figes; PROFIL_ARGS=("${ARGS_F2_31[@]}")
      profil_nsys
    }
    # 2b. le FP8 du cache + rétention 128, en second (choix de l'orchestrateur, 11/11) : recalage court sur la fourchette du
    # BF16 (plus haut validé, premier non validé), qualité au calme ; coupé avant le 26B si le temps manque
    apres_fp8-retention128() { spec_apres "$1"; }
    f2_fp8() {
      local f; f=$(py - "$SEANCE/m1-$NOM_F2_31/grille.txt" <<'EOF2'
import sys
try:
    g = [l.split() for l in open(sys.argv[1]) if l.strip()]
except OSError:
    g = []
d = lambda x: int(float(x[0]))
v = [d(x) for x in g if x[2] == "valide"]; r = [d(x) for x in g if x[2] != "valide"]
haut = max(v) if v else None
dessus = min([x for x in r if haut is None or x > haut], default=None)
if haut is None and dessus is None:
    haut, dessus = 177, 197
elif haut is None:
    haut = round(dessus / 1.11)
elif dessus is None:
    dessus = round(haut * 1.11)
print(f"{haut},{dessus}")
EOF2
)
      ARGS_EN_PLUS=("${ARGS_MOTEUR[@]}" --speculative-config "$SPEC_FINALE" --prefix-cache-retention-interval "$RETENTION_FP8"
                    --kv-cache-dtype fp8 --gpu-memory-utilization "$U_PLACE_FP8")
      DEBITS_COURT="$f"
      journal "31B + FP8 du cache + rétention $RETENTION_FP8 (en second) : recalage court à $f/min (fourchette du BF16), fenêtre de $FENETRE_COURT_S s, qualité au calme sur $N_QUALITE_FP8"
      fait m2 || vider_cache_compilation "le 31B + FP8"
      marche 2 fp8-retention128 gemma-figes 1 "-" prefixe spec_avant recaler_court qualite_reglage -paliers
    }
    # 3. le 26B en deux instances sur la même carte, derrière le routeur
    attendre_poids_26() {
      if [ -n "$POIDS26_PID" ]; then
        journal "26B : attente des poids téléchargés en fond"
        while kill -0 "$POIDS26_PID" 2>/dev/null; do actif; sleep 10; done
      fi
      for m in gemma26 mtp26; do
        fait "poids-$m" && continue
        local depot rev; [ "$m" = gemma26 ] && { depot=google/gemma-4-26B-A4B-it; rev=$(revision gemma26); } || { depot="$MTP26_DEPOT"; rev="$MTP26_REVISION"; }
        journal "téléchargement de $depot @ $rev"
        "$W/venv/bin/hf" download "$depot" --revision "$rev" > "$SEANCE/hf-$m.log" 2>&1 && marquer "poids-$m" || echouer "poids-$m" "téléchargement (voir hf-$m.log)"
      done
      fait poids-gemma26 && fait poids-mtp26
    }
    arreter_deux() {
      # Arrêter les deux moteurs et le routeur avant de mesurer la mémoire libre.
      # Les listes ne contiennent que les PID enregistrés au démarrage.
      arreter_arbre ${PIDS_26:-} ${ROUTEUR_PID:-} || return 1
      local k ports="$PORT_VLLM"
      for k in $(seq "${N_INSTANCES_26:-2}"); do ports="$ports $((PORT_VLLM + k))"; done
      attendre_ports_arretes $ports || return 1
      PIDS_26=""; ROUTEUR_PID=""; SERVICES_EN_PLUS=""; SERVICE=""; rm -f "$W/routeur.pid"
      return 0
    }
    apres_g26-deux() { spec_apres "$1"; }
    f2_deux_26() {
      local D="$SEANCE/m3-g26-deux" k amonts="" hachage=()
      fait m3 && { journal "marche 3 (g26-deux) : déjà faite"; return 0; }
      attendre_poids_26 || { echouer m3 "poids du 26B absents"; return 1; }
      mkdir -p "$D"
      # le hachage du cache du préfixe : xxhash existe en 0.32 (--prefix-caching-hash-algo), avec le paquet xxhash
      if "$W/venv/bin/python" -c "import xxhash" 2>/dev/null; then hachage=(--prefix-caching-hash-algo xxhash)
      elif [ "$A_SEC" != 1 ] && { VIRTUAL_ENV="$W/venv" "${UV:-/opt/uv/bin/uv}" pip install -q xxhash > "$SEANCE/xxhash.log" 2>&1 \
             || "$W/venv/bin/python" -m pip install -q xxhash >> "$SEANCE/xxhash.log" 2>&1; } && "$W/venv/bin/python" -c "import xxhash" 2>/dev/null; then
        hachage=(--prefix-caching-hash-algo xxhash)
      fi
      if [ "$ROLE" = cumul ] && [ ${#hachage[@]} = 0 ]; then echouer m3 "xxhash absent"; return 1; fi
      journal "26B en $N_INSTANCES_26 instances : --gpu-memory-utilization $U_DEUX_26 chacune, hôte de $((HOTE_GIO / N_INSTANCES_26)) Gio chacune, --stream-interval $STREAM_INTERVAL, $( [ ${#hachage[@]} -gt 0 ] && echo "hachage xxhash" || echo "hachage par défaut (paquet xxhash absent : voir xxhash.log)") ; routeur par conversation sur le port $PORT_VLLM"
      vider_cache_compilation "le 26B en deux instances"
      local hote_avant=("${ARGS_HOTE[@]}") port_avant="$PORT_VLLM"
      ARGS_HOTE=(--kv-offloading-size "$((HOTE_GIO / N_INSTANCES_26))" --kv-offloading-backend native)
      ARGS_EN_PLUS=("${ARGS_26[@]}" --gpu-memory-utilization "$U_DEUX_26" --stream-interval "$STREAM_INTERVAL" ${hachage[@]+"${hachage[@]}"})
      PIDS_26=""
      journal "marche 3 (g26-deux) : $N_INSTANCES_26 services, l'un après l'autre (chacun mesure sa place sur la mémoire laissée libre)"
      for k in $(seq "$N_INSTANCES_26"); do
        PORT_VLLM=$((port_avant + k))
        if ! servir "$D/service$( [ "$k" = 1 ] || echo "-$k")" gemma26-figes 1; then
          PORT_VLLM="$port_avant"; ARGS_HOTE=("${hote_avant[@]}"); PIDS_26="$PIDS_26 $SERVICE"
          echouer m3 "l'instance $k ne démarre pas (voir $D/service$( [ "$k" = 1 ] || echo "-$k")/vllm.log)"; arreter_deux; return 1
        fi
        PIDS_26="$PIDS_26 $SERVICE"; amonts="$amonts${amonts:+,}http://127.0.0.1:$PORT_VLLM"
        journal "26B, instance $k (port $PORT_VLLM) : place du cache : $(grep -hoE "Model loading took [0-9.]+ GiB|Available KV cache memory: [0-9.]+ GiB|GPU KV cache size: [0-9,]+ tokens|Free memory on device \([0-9./]+ GiB\)" "$D/service$( [ "$k" = 1 ] || echo "-$k")/vllm.log" 2>/dev/null | sort -u | tr '\n' ';')"
      done
      PORT_VLLM="$port_avant"; ARGS_HOTE=("${hote_avant[@]}")
      (cd "$DEPOT" && PYTHONPATH="$DEPOT" detache nohup "$VTAU/bin/python" -m charge.routeur --port "$PORT_VLLM" --amont "$amonts" \
         > "$D/routeur.log" 2>&1 < /dev/null & echo $! > "$W/routeur.pid")
      ROUTEUR_PID=$(cat "$W/routeur.pid")
      for _ in $(seq 60); do curl -sf "http://127.0.0.1:$PORT_VLLM/health" > /dev/null && break; sleep 1; done
      if ! curl -sf "http://127.0.0.1:$PORT_VLLM/health" > /dev/null; then echouer m3 "le routeur ne répond pas (voir $D/routeur.log)"; arreter_deux; return 1; fi
      ID=$(curl -s "http://127.0.0.1:$PORT_VLLM/v1/models" | "$VTAU/bin/python" -c "import json,sys; print(json.load(sys.stdin)['data'][0]['id'])")
      set -- $PIDS_26; SERVICE="$1"; shift; SERVICES_EN_PLUS="$*"
      journal "marche 3 (g26-deux) : routeur prêt (processus $ROUTEUR_PID) devant $amonts ; servi sous le nom $ID"
      if ! fait m3-prefixe; then
        if prefixe "$D"; then marquer m3-prefixe
        elif [ "${PREFIXE_BLOQUANT:-1}" = 1 ]; then echouer m3 "GABARIT INACTIF : préfixe partagé sous $PREFIXE_ATTENDU tokens"; arreter_deux; return 1
        else marquer m3-prefixe; fi
      fi
      action_spec_avant "$D"
      action_monter "$D"
      spec_apres "$D"
      curl -s "http://127.0.0.1:$PORT_VLLM/routeur" > "$D/routeur.json"
      journal "26B en deux instances : répartition du routeur : $(tr -d '\n' < "$D/routeur.json" | cut -c1-300)"
      arreter_deux || { echouer m3 "arrêt incomplet, démarrage suivant interdit"; return 1; }
      marquer m3
    }
    if [ "$ROLE" = ultime ]; then
      source "$ICI/ultime-h100-commun.sh" || { terminer_seance "ultime en échec"; exit 1; }
    elif [ "$ROLE" = cumul ]; then
      source "$ICI/cumul-h100-commun.sh"
    else
    journal "folie 2 : $(( $(temps_restant_s) / 60 )) min avant la marge de fin ($MARGE_FIN_MIN min) ; estimations × $R1R_ECHELLE ; $HOTE_GIO_RAISON"
    etape 1 "31B officiel : $F2_KV, f1, place mesurée, $DEBITS_31_F2/min, qualité" "$EST_F2_31" f2_31
    etape 2 "nsys en trace CUDA seule sur le 31B" "$EST_NSYS" f2_nsys
    # 2b : joué seulement s'il laisse ensuite le temps du 26B ; sinon sauté seul (la séance ne coupe pas le 26B pour lui)
    if [ "$F2_KV" = bf16 ] && ! fait etape-2b; then
      _e=$(py -c "print(int(($EST_F2_FP8 + $EST_F2_26) * $R1R_ECHELLE * 60))"); _r=$(temps_restant_s)
      if [ "$COUPE" = 0 ] && [ "$_r" -ge "$_e" ]; then
        journal "folie 2 : (2b) « 31B + FP8 du cache, rétention 128 » : $(py -c "print(int($EST_F2_FP8 * $R1R_ECHELLE))") min estimées, $((_r / 60)) restantes (le 26B ensuite)"
        f2_fp8; marquer etape-2b
      else
        echo "2b 31B + FP8 du cache, rétention 128" >> "$SEANCE/sautees.txt"
        journal "folie 2 : (2b) « 31B + FP8 du cache, rétention 128 » SAUTÉE : $((_r / 60)) min restantes, $((_e / 60)) pour lui et le 26B (le FP8 se coupe avant le 26B)"
      fi
    fi
    etape 3 "26B en deux instances, routeur, paliers dès $DEBIT_26_DEPART/min" "$EST_F2_26" f2_deux_26
    [ -s "$SEANCE/sautees.txt" ] && journal "folie 2 : étapes sautées faute de temps : $(tr '\n' ';' < "$SEANCE/sautees.txt")"
    fi
  fi
else
  ENREG_COURANT="$ENREG"; JOURNAL_COURANT="$ENREG_JOURNAL"
  DEBITS_COURANTS="$DEBITS_MTP"; ARGS_EN_PLUS=("${ARGS_MOTEUR[@]}" --speculative-config "$SPEC_MTP")
  fait m1 || vider_cache_compilation "le MTP seul"
  marche 1 mtp gemma-figes 1 "-" prefixe spec_avant recaler -paliers
  ENREG_COURANT="$SEANCE/rejeu-allege/conversations.jsonl"; JOURNAL_COURANT="$SEANCE/rejeu-allege/journal-enregistrement.jsonl"
  DEBITS_COURANTS="$DEBITS_CUMUL"; ARGS_EN_PLUS=("${ARGS_MOTEUR[@]}" --speculative-config "$SPEC_FINALE")
  fait m2 || vider_cache_compilation "le cumul"
  marche 2 cumul gemma-figes 1 "-" prefixe enregistrer_allege enregistrer_hors_scenario spec_avant recaler -paliers
  ENREG_COURANT="$ENREG"; JOURNAL_COURANT="$ENREG_JOURNAL"
  DEBITS_COURANTS="$DEBITS_FINALE"
  ARGS_EN_PLUS=("${ARGS_MOTEUR[@]}" --speculative-config "$SPEC_FINALE" --prefix-cache-retention-interval "$RETENTION")
  fait m3 || vider_cache_compilation "la finale avec la rétention"
  marche 3 retention gemma-figes 1 "-" prefixe spec_avant recaler -paliers
  # réglages gratuits de Fable, sur cette machine : deux serveurs d'API, et le connecteur natif si /dev/shm le permet
  reglage_gratuit 4 fp8 +qualite --kv-cache-dtype fp8   # le FP8 de vLLM tel quel, sous le MTP (plan § 8 : ×1,15 prédit)
  shm_libre=$(py -c "import json; print(int(json.load(open('$SEANCE/hote.json'))['shm_libre_octets']) >> 30)")
  if [ "${AGENT_OFFLOAD_PRIVE:-0}" = 1 ] || [ "$shm_libre" -ge "$SHM_NATIF_GIO" ]; then
    HOTE_MODE_AVANT="$HOTE_MODE"; HOTE_MODE=natif   # servir() n'exporte pas VLLM_USE_SIMPLE_KV_OFFLOAD
    journal "connecteur natif : /dev/shm $shm_libre Gio libres ≥ $SHM_NATIF_GIO : la finale avec --kv-offloading-backend native, sans le connecteur simple"
    reglage_gratuit 5 natif
    HOTE_MODE="$HOTE_MODE_AVANT"
  else
    journal "connecteur natif : /dev/shm $shm_libre Gio libres < $SHM_NATIF_GIO : réglage sauté (machine louée sans l'hôte entier)"
  fi
  reglage_gratuit 6 api2 --api-server-count 2   # contrôle court, sans priorité (E3 : ×1,01 à ×1,03)
fi
if [ "$ROLE" = a ]; then
  banc_des_pas
  banc_cascade
  profil_nsys
  profil_ncu
  rejeu_retention
fi

# ------------------------------------------------------------------------------------------- fin
py -m charge.recalage "$SEANCE" --sortie "$SEANCE/recalage.json" > "$SEANCE/recalage.txt" 2>&1
journal "$(cut -c1-700 < "$SEANCE/recalage.txt")"
cp "$SEANCE/recalage.txt" "$SEANCE/resume.txt"
terminer_seance "recalage dans $SEANCE/recalage.json"
