# L'atelier ×30 : mode d'emploi (orchestrateur)

Séance exploratoire, une H100, **20 $ tout compris** (règle : `banc/regle-x30-18-11.md` ; page : `pod/page-depense-x30-26b.md`).
Rejeu sans robots du trafic de développement ; les robots servent seulement à la qualité au calme (1,50 $ au plus).
Règles : `charge/x30.py` (tests : `python -m unittest charge.tests.test_x30`). Répétition : `bash pod/x30-26b-a-sec.sh`.

## 1. Louer et lancer (Mac)
```
# 1. la page de dépense relue, puis la location (20 $ ; heure notée avant la création ; fin de la machine armée par onstart ;
#    garde du Mac lancée) : elle imprime « vast <id> root@<ip> <port> » puis « --location <fichier> » et la commande suivante
python3 pod/louer_vast.py --seance x30 --nom x30-26b-$(date +%Y%m%d-%H%M)
# 2. le suivi de la séance (envoie le dépôt, l'adaptateur, la fusion de référence, l'enregistrement ; copie continue bornée ;
#    archive, preuve liée, destruction par la machine) : à laisser tourner en fond jusqu'à la fin
bash pod/x30-26b-mac.sh --nom <nom> --cle ~/.ssh/runpod_ed25519 --location ~/.cache/agent-sous-charge/seances/<nom>-machine.json &
```
La machine installe (≈ 35 min : image, poids, tête MTP, fusion vérifiée, outils, carte avant tout) puis écrit
« ATELIER OUVERT » dans `seance.log` (le fichier `seance/atelier/PRET` existe).

## 2. Piloter (Mac → machine)
`L=~/.cache/agent-sous-charge/seances/<nom>-machine.json ; SM="bash pod/atelier/sur-machine.sh --location $L"`
Chaque commande tourne dans le dépôt de la machine, enfant de la séance (sortie : `seance/atelier/commandes/<id>.log`).
L'environnement de la séance est là (`$VTAU`, `$SEANCE`, `$W`).

Ordre recommandé (c'est aussi celui du pilote automatique, qui part seul si aucune commande n'arrive 15 min après
l'ouverture : le Mac peut perdre le réseau) :
```
$SM --attendre 60 -- '$VTAU/bin/python pod/atelier/balayer.py ajouter pod/atelier/grilles/x30-initiale.yaml'
$SM -- '$VTAU/bin/python pod/atelier/balayer.py tourner'          # le FP8 d'abord ; les configurations 4 bits attendent
$SM --attendre 3000 -- 'bash pod/atelier/qualite_calme.sh pod/atelier/configs/qualite-fp8.env'   # 360 passages, robots
$SM --attendre 9000 -- 'bash pod/atelier/installer.sh'           # la quantification 4 bits (≤ 120 min ; arrête le service)
$SM -- '$VTAU/bin/python pod/atelier/balayer.py tourner'          # le 4 bits et le reste de la grille
$SM --attendre 3000 -- 'bash pod/atelier/qualite_calme.sh pod/atelier/configs/qualite-w4a16.env' # puis la comparaison
$SM --attendre 3000 -- 'M=$($VTAU/bin/python pod/atelier/balayer.py meilleure) && bash pod/atelier/qualite_calme.sh "$M"'  # la qualité du meilleur, avec SA configuration
$SM --attendre 120 -- '$VTAU/bin/python pod/atelier/balayer.py tableau'
$SM --fermer "fin"
```
Suivre : `$SM --attendre 30 -- '$VTAU/bin/python pod/atelier/balayer.py etat'` ; `$SM --lire seance/atelier/resultats.jsonl` ;
`$SM --fin seance/seance.log` (la FIN du journal : 16 Kio, `--kio 64` au plus ; `--lire` rend le DÉBUT, 64 Kio au plus) ;
lectures comptées dans le trafic montant. `--lire` et `--fin` ne sont pas des commandes : elles ne remettent jamais à zéro
l'inactivité de l'atelier (une surveillance par `tail` en commande empêchait la fermeture automatique, 19/11).

En direct :
- **ajouter une grille en cours** : l'écrire sur le Mac, `$SM --envoyer grille.yaml=seance/atelier/ma-grille.yaml`, puis
  `$SM --attendre 60 -- '$VTAU/bin/python pod/atelier/balayer.py ajouter $SEANCE/atelier/ma-grille.yaml'` ; le balayage en
  cours la jouera après la configuration courante (il relit les grilles après chacune). Un NOM déjà connu avec d'autres
  réglages est refusé.
- **une configuration seule** : `$SM --envoyer c.env=seance/atelier/c.env` puis
  `$SM --attendre 900 -- 'bash pod/atelier/servir.sh demarrer $SEANCE/atelier/c.env'`, puis un essai :
  `$SM --attendre 900 -- '$VTAU/bin/python pod/atelier/banc_moteur.py --debit 400 --dossier $SEANCE/atelier/essais/main-400'`
  (`--mode agent` : la confirmation de 3 min ; `--nsys-s 10` si la configuration a `NSYS=1`).
- **les piles Python sans ptrace** : lire `$SM --lire seance/atelier/ptrace.json` ; si « etranger » est faux et « parent »
  vrai, ajouter `PYSPY_PARENT: 1` à la configuration à profiler (py-spy lance l'instance ; échantillons dans
  `service-k/pyspy-parent.raw` à l'arrêt ; son coût se mesure contre la même sans).
- **arrêter le balayage** entre deux essais : `$SM -- 'touch $SEANCE/atelier/ARRET_BALAYAGE'` (l'enlever pour reprendre).
- **corriger le code** : commit sur le Mac, `$SM --synchroniser` (le dépôt renvoyé ; `pod/x30-26b.sh` en cours n'est jamais remplacé).

## 3. Les règles qui décident (charge/x30.py, écrites avant)
- Un essai (mode moteur : chauffe 60 s, fenêtre 150 s, puis le vidage jusqu’à la fin des conversations de la fenêtre, ≈ 4 à 6 min) est **tenu** : tour p95 < 10 s, premier token p99 < 2 s, aucune panne, générateur sain (retard d'envoi p99 ≤ 50 ms,
  débit offert à −1 % au plus). Raté par le seul générateur : « instrument », rejoué une fois, deux fois ⇒ configuration arrêtée.
- La recherche : depuis la **base confirmée**, × 1,15 tant que ça tient, puis bissection jusqu’à 3 % ; quatre classes d’essai (tenu, saturé, chauffe insuffisante, observation interrompue : les deux dernières rejouées une fois plus long) ; un meilleur provisoire ne devient base qu’après un A/B/A/B confirmé (page de dépense § 4 bis).
  La base est remplacée dès qu'un essai valide la bat ; chaque essai garde la base d'avant lui et son rapport à elle.
- La place mémoire de chaque instance est calculée et journalisée AVANT le démarrage ; refus si le cache tombe sous 2 Gio.
  (Trois instances FP8 : refusées, la place ne tient pas. Trois en 4 bits : ≈ 6 Gio de cache chacune.)
- Qualité au calme : développement × 4, graine 2026 ; **le 4 bits ne perd pas plus de 3 points** contre le FP8 sur la même
  machine. Robots : 1,50 $ au plus pour tout l'atelier, relevés dans nos journaux (refus avant, arrêt pendant).
- **Le rejeu ne valide jamais la qualité.** Tout est exploratoire : rien d'officiel, le protocole gelé n'est pas touché.

- **Aucun essai n'est conditionné à un profil** (constat de la clôture du 18/11 : le bras MPS y a été sauté sur des
  « profils inexploitables ») : py-spy et nsys ratés se journalisent dans l'essai (`profils`), l'essai garde sa classe.
  MPS est le premier candidat de la grille, juste après le témoin (qui sert de base). L'analyse nsys de l'atelier
  (`charge.x30.nsys_traces`) corrige le défaut de la clôture : les bornes de la collecte n'étaient pas sur la base de
  temps des noyaux ; elle garde les exports SQLite et rend chaque trace exploitable seule si le recoupement est impossible.

- **Une qualité ne vaut que pour SA configuration** (clé : empreinte de la configuration, modèle servi, commit) ; « ×30
  atteignable » demande le débit CONFIRMÉ (référence initiale ou A/B/A/B gagné) ET la qualité tenue de cette même
  configuration (≥ référence − 3 points et ≥ 85 % ; « invalide » si le calme n'est pas complet et sain).
- **Le verrou de la carte** est un flock noyau (`seance/atelier/carte.verrou`) : une commande refusée (« la carte est
  prise par … ») attend la fin de l'autre ; rien à nettoyer si un détenteur meurt.

## 4. Reprendre
- La séance reprend seule si on relance `pod/x30-26b-mac.sh` avec les mêmes arguments (étapes marquées ; l'échéance
  absolue est relue, jamais repoussée).
- Le balayage reprend où il s'est arrêté : relancer `balayer.py tourner` (les essais faits sont dans `resultats.jsonl`, les
  configurations finies dans `seance/atelier/balayage/<NOM>/etat`).
- `installer.sh` est reprenable (étapes marquées) ; un 4 bits déclaré indisponible (`seance/etapes/quantification.incompatible`)
  fait refuser les configurations w4a16 : l'atelier continue en FP8.
- Carte non libérée par un arrêt (`seance/atelier/carte-non-liberee`) : plus aucun démarrage ; fermer l'atelier.

## 5. La fin
Fermeture (commande, échéance moins 5 min, ou 30 min sans commande en cours) : commandes arrêtées, service arrêté et
vérifié, collecte arrêtée, `seance/resume.{json,txt}` écrits (par configuration : plus haut débit tenu, ×N sur 1 385/h,
coût de carte par 1 000 conversations, qualité, conclusion « ×30 atteignable ou non en exploratoire »). Puis la fin de la
machine : archive, copie vérifiée par le Mac, preuve liée, destruction ; sans preuve, ARRÊT (récupération :
`pod/recuperer-cloture.sh --location <fichier>`).

### La copie de l'archive à la main (si la copie finale du Mac échoue)
La machine attend la preuve jusqu'à `preuve_jusqu_a` (`/workspace/fin/archive.json`), puis s'ARRÊTE (jamais détruite sans
preuve). Depuis le 18/11, la place de l'archive est réservée dès le début (`ARCHIVE_RESERVE_OCTETS`, 4 Go par défaut : les
copies continues ont le plafond moins cette réserve, l'archive le plafond entier). **Jamais de `scp` ni de `rsync` libre**
(relecture de Sol du 18/11, P0-1) : toute copie de l'archive passe par `charge/pod/archive_flux.py` (19/11 ; avant :
`archive_bornee.py`) : par plages d'octets en 6 connexions SSH parallèles au plus, chaque morceau repris à l'octet près,
le compteur persistant de la séance (`<nom>-trafic.json`), le transport plafonné (`limiteur.py`), la TAILLE RÉELLE de ce
qui manque réservée AVANT (chaque reprise à son tour ; plus B × T), refus (code 3) si elle ne tient pas sous le plafond de
10 Go ; rien après `preuve_jusqu_a`. Ses octets reçus comptent comme un progrès pour la garde du Mac.
Machine encore allumée (dans la fenêtre de preuve), depuis le dépôt sur le Mac :
```
L=~/.cache/agent-sous-charge/seances/<nom>-machine.json; N="${L%-machine.json}"; K=~/.ssh/runpod_ed25519; mkdir -p "$N.archive-main"
eval "$(python3 pod/atelier/lire_location.py "$L")"; set -- $MACHINE                     # vast <id> root@<ip> <port>
AJ=$(bash pod/atelier/sur-machine.sh --location "$L" --lire fin/archive.json)             # lecture comptée
read -r OCT LIM SHA INST EXEC <<< "$(printf '%s' "$AJ" | python3 -c "import json, sys; a = json.load(sys.stdin); print(a['octets'], a['preuve_jusqu_a'], a['empreinte'], a['instance'], a['execution'])")"
python3 charge/pod/archive_flux.py --dest "$N.archive-main/seance-finale.tar.zst" --octets "$OCT" --empreinte "$SHA" --flux 6 \
  --compteur "$N-trafic.json" --plafond-octets 10000000000 --limite-epoch $(( LIM - 60 )) -- \
  ssh -p "$4" -i "$K" -o BatchMode=yes -o ServerAliveInterval=15 "$3" "tail -c +{debut1} /workspace/seance-finale.tar.zst | head -c {longueur}"
echo "code $?"   # 0 : copiée, taille et empreinte vérifiées ; 1 : relancer (les morceaux reçus sont gardés, la suite
                 # réservée à son tour) ; 3 : PLAFOND : ne plus rien copier, l'archive reste sur l'instance (elle s'arrêtera)
[ "$(shasum -a 256 "$N.archive-main/seance-finale.tar.zst" | cut -c1-64)" = "$SHA" ] \
  && ssh -p "$4" -i "$K" "$3" "printf '%s\n' '$INST $EXEC $SHA' > /workspace/fin/preuve.txt.tmp && mv -f /workspace/fin/preuve.txt.tmp /workspace/fin/preuve.txt"
```
La preuve n'est déposée que si l'empreinte est égale ; la machine écrit « preuve reconnue » dans `/workspace/fin/fin.log`,
puis se détruit ; une preuve fausse est refusée (`preuve-refusee.txt`). Machine déjà ARRÊTÉE (fenêtre passée) :
`bash pod/recuperer-cloture.sh --location "$L"` (redémarrage chiffré avant, même compteur, mêmes tentatives bornées,
preuve liée, arrêt à la sortie ; refus au-delà de la réserve du disque sans le oui écrit d'Amir).

## 6. La séance debug-mps (5 $ tout compris, page : `pod/page-depense-debug-mps.md`)
Le même atelier (même lanceur, même protection, même pilotage), pour trouver pourquoi MPS plante (analyse de Sol :
`banc/analyse-mps-sol-18-11.md` ; traces : `banc/traces-mps-18-11/`). Ni quantification, ni qualité (plafond des robots à
0 : `qualite_calme.sh` refuse), ni venv de llm-compressor ; le pilote automatique part après 2 min sans commande sur
`pod/atelier/grilles/debug-mps.yaml` (mode **endurance** : un essai de 15 min par configuration, à 465/min).
```
python3 pod/louer_vast.py --seance debug-mps --nom debug-mps-$(date +%Y%m%d-%H%M)        # 5 $, ≤ 2,0 $/h, offre tenue 3 h, 160 Go
bash pod/x30-26b-mac.sh --debug-mps --nom <nom> --cle ~/.ssh/runpod_ed25519 --location <fichier> &   # imprimée par la location
$SM -- '$VTAU/bin/python pod/atelier/balayer.py etat'                                    # où en est la grille
$SM -- '$VTAU/bin/python pod/atelier/balayer.py clore mps-mtp1 "une piste tient déjà"'    # sauter une configuration (relu avant son essai)
$SM --envoyer témoin.yaml=seance/atelier/temoin.yaml                                     # un autre contournement gagnant :
$SM -- '$VTAU/bin/python pod/atelier/balayer.py ajouter $SEANCE/atelier/temoin.yaml'      #   son témoin SANS MPS (une ligne, mode endurance)
$SM -- '$VTAU/bin/python pod/atelier/balayer.py tableau'                                 # la partie « endurance » du résumé
```
Ce que dit chaque essai (`essais/<id>/essai.json`, `endurance` et `plantage`) : « plante » (minute, noyau ou opération,
erreur, extrait du `vllm.log` de chaque instance), ou « tient 15 min (renforce la piste, ne prouve pas la stabilité) »,
ou « ne plante pas en 15 min mais ne tient pas les critères ». Dans le dossier de l'essai : `mps-control.log`,
`mps-server.log` (CUDA_MPS_LOG_DIRECTORY), `smi-q-apres.txt` (nvidia-smi -q), `dmesg-nvrm.txt` (Xid, si dmesg est lisible).
Après un plantage : service, clients et démon MPS arrêtés et vérifiés ; la configuration suivante repart de zéro.
Clés nouvelles (`charge/x30.py`) : `HOTE_GIO_TOTAL: 0` (aucun connecteur : ni `--kv-offloading-*`, ni
`VLLM_USE_SIMPLE_KV_OFFLOAD` ; vérifié dans `vllm.log`, `services/<…>/connecteur.json`), `ASYNC: non`
(`--no-async-scheduling`), `ENV_EN_PLUS: "CUDA_LAUNCH_BLOCKING=1"` (liste blanche `ENV_PERMISES`), et dans une grille
`si_plante: <NOM>` / `si_tient: <NOM>` (jouée seulement si la configuration nommée, plus haut, a planté ou tenu).
Répétition : `X30_A_SEC_DEBUG=1 /bin/bash pod/x30-26b-a-sec.sh`.

**mps-marlin** (page `pod/page-depense-mps-marlin.md`) : la même location et le même lanceur, une autre grille :
`VARS_EN_PLUS="AUTO_GRILLE=pod/atelier/grilles/mps-marlin.yaml X30_ABAB_MAX=0" bash pod/x30-26b-mac.sh --debug-mps …`.
Une condition (`si_tient`, `si_plante`) vise une configuration d'endurance ; la conditionnelle peut être en mode moteur.
`ARGS_EN_PLUS` accepte `--quantization-config` (jamais `--quantization`) ; `VLLM_MARLIN_INPUT_DTYPE` n'atteint jamais
une instance ; le moteur MoE de chaque instance est dans `seance.log` (« moteur MoE : ») et `essai.json` (`moe`).

## 7. L'outillage du protocole v10 (19/11, `banc/protocole-atelier-v10.md` § 7 ; relecture de Sol : `banc/relecture-protocole-v10-sol-19-11.md`)
Testé à sec (`charge/tests/test_atelier_v10.py`, `X30_A_SEC_DEBUG=1 /bin/bash pod/x30-26b-a-sec.sh`), jamais encore sur la carte.
- **Identité complète** : `servir.sh` calcule une fois par service `charge.x30.identite_complete` (SHA-256 du CONTENU des
  poids, du tokenizer, de l'adaptateur, de l'assistant MTP, du gabarit, de l'enregistrement rejoué, du code : commit, diff
  s'il y a un dépôt, arbre réel de charge/, pod/, mcp_banque/ ; versions de tout le venv de vLLM ; pilote et CUDA). Le
  détail : `services/<…>/identite.json` ; le SHA-256 de chaque fichier en cache (`$W/empreintes-cache.json`, par chemin,
  taille et date) : les ≈ 50 Go de poids ne sont lus qu'une fois. `qualite_calme.sh` (cle_qualite) calcule la même.
- **Vidage du cache** avant chaque essai (`banc_moteur.py`) : drainage (aucune requête en cours ni en attente), puis
  `POST /reset_prefix_cache?reset_external=true` sur chaque instance, réessayé tant que vLLM répond `success: false`, exigé
  partout (sinon l'essai est « observation interrompue », rien n'est mesuré). Les instances tournent sous
  `VLLM_SERVER_DEV_MODE=1` et n'écoutent que `127.0.0.1` (`--host` ; refusé dans ARGS_EN_PLUS). Dans l'essai :
  `vidage-cache.json`. `X30_VIDAGE_CACHE=0` : sans (dit dans l'essai). Essayé dès le démarrage du service (journal).
- **Trafic** : `trafic.json` dans chaque essai (la liste exacte des conversations rejouées : numéro, conversation
  enregistrée, heure prévue, scénario ; graine, débit, empreinte de l'enregistrement). La confirmation suit l'ordre
  **A/B/B/A** ; chaque paire a sa graine et son trafic est comparé (`charge.x30.meme_trafic`) : différent ⇒ « indécis ».
- **État de départ** (19/11, l'effet d'ordre de l'A/B/B/A : le second essai de chaque paire saturait plus fort) : avant
  chaque essai, `banc_moteur.py` vérifie et écrit (`etat-depart.json`, `essai.json` « etat_depart ») : aucun processus de
  charge d'un essai précédent (générateur, robots, autre banc ; lus par `ps`, jamais tués par motif ; le générateur
  précédent, noté par son groupe dans `atelier/generateur.json`, est arrêté par son groupe), aucune requête en cours ni en
  file sur chaque instance après le vidage, la mémoire de l'hôte revenue (au service prêt, et carte libre contre le premier
  repos de la séance : `atelier/memoire-hote.jsonl`, écart de plus de 4 Gio `X30_HOTE_TOLERANCE_GIO` ; non mesurable sur
  le Mac, dit) ; sinon « observation interrompue », rien n'est mesuré. Chaque générateur fini, son groupe est arrêté et
  vérifié. **Un essai saturé (ou au départ non propre) arrête le service** : le suivant part d'un service neuf
  (`X30_REDEMARRER_APRES_SATURE=0` : non) ; les témoins aussi.
- **Paires A/A** : `paires_aa: N` dans la grille (ou `X30_PAIRES_AA=N`) les joue avant chaque A/B/B/A (base et candidat,
  ordre équilibré A A, B B, B B, A A ; une graine par paire, le même trafic vérifié, un service relancé à chaque passage) ;
  seules : `balayer.py aa NOM[,NOM2] DEBIT --paires N`. Ligne `aa` dans `resultats.jsonl` : par paire « second_pire »,
  « premier_pire » ou « egaux » (le tour p95 du second plus haut de 25 % à classe égale, ou une classe pire), verdict
  « suspect » si chaque paire lisible a son second pire ; « suspect » rend une confirmation A/B/B/A « indécise ».
- **Garde thermique** : `nvidia-smi -q -d PERFORMANCE,CLOCK,POWER,TEMPERATURE` toutes les 5 s (`X30_THERMIQUE_S`) pendant
  l'essai (`thermique.jsonl`) ; un bridage thermique ou matériel (HW Slowdown, HW Thermal Slowdown, HW Power Brake, SW
  Thermal Slowdown, ou leurs compteurs qui montent) dans la fenêtre ⇒ classe `bridage_thermique`, rejoué une fois à la même
  durée ; `SW Power Cap` noté (part du temps), jamais rejeté ; un champ « N/A » écrit tel quel. La chauffe du générateur
  attend aussi la carte stable (température et fréquence SM, deux moitiés des 60 s à 2 °C et 3 % près :
  `stabilite-carte.json`) ; pas stable au début de la fenêtre ⇒ « chauffe insuffisante ».
- **Témoins** : une grille nomme son témoin, `temoin: {config: <NOM de la grille>, debit: 465, reference: {tokens_par_ms:
  …, tour_p95_s: …, premier_token_p99_s: …}}` (la référence : sa dernière mesure, facultative). `balayer.py tourner` joue
  l'ouverture avant tout (même graine `X30_GRAINE_TEMOIN`, donc même trafic) ; le temps d'un service et d'un essai est
  RÉSERVÉ pour la clôture, jouée quand il arrive, ou par `tourner --cloture` (fin des grilles), ou par
  `balayer.py temoin cloture`. Écart de plus de 5 % sur les tokens émis par ms de calcul, le tour p95 ou le premier token
  p99 : « ALERTE : TÉMOIN … » dans `seance.log`, ligne `temoin` dans `resultats.jsonl`, et dans le tableau.
- **Fin par arrêt avec disque conservé** : `FIN_ARRET_CONSERVE=1 bash pod/x30-26b-mac.sh …` (la séance l'écrit dans
  `$W/fin/arret-conserve`, lu par `charge/pod/fin_machine.sh`). Après la copie vérifiée et la preuve liée : `PUT
  /instances/{id}/ {"state": "stopped"}`, état réel vérifié, comme l'arrêt d'avant ; le Mac note le coût du disque
  (`<nom>-disque-conserve.json`, tarif de l'offre noté par `louer_vast.py` : `stockage_go_mois`, `disque_go`) ; à relire :
  `python3 -m charge.x30 cout_disque <location> --depuis <heure>` (« a_detruire » au-delà d'une réinstallation, ≈ 1 $).
  Sans preuve : l'arrêt de toujours. Sans l'option : la destruction de toujours. Redémarrée après un arrêt conservé,
  l'ancienne preuve est mise de côté (jamais de destruction sur elle) ; **la reprise d'une séance sur une machine
  conservée (nouvelle échéance, nouveau budget) n'est pas encore outillée.**
- **Observabilité** : `--kv-cache-metrics` toujours, `--per-request-spec-decode-metrics summary` avec le MTP (vLLM 0.32 le
  refuse sans) ; clé `OBS_VLLM: 0` pour s'en passer. Dans `essai.json` : `tokens_par_ms` (par instance et en tout : tokens
  émis par ms de calcul, tokens par pas, par requête et par pas), `mtp_par_position`, `mtp_tokens_par_pas`, `thermique`,
  `stabilisation`, `vidage_cache`, `trafic`. La collecte ajoute à `gpu-smi.csv`, après les colonnes d'avant : fréquence
  mémoire, limite de puissance, température mémoire, raisons de ralentissement (essayées au lancement ; refusées par le
  pilote : les colonnes d'avant seules).

## 8. L'atelier SGLang et 4 bits (préparé le 19/11, page : `pod/page-depense-sglang-w4.md`, 15 $ tout compris)
Grille : `pod/atelier/grilles/atelier-sglang-w4.yaml` (ordre, durée et coût de chaque étape en tête). Testé à sec
(`charge/tests/test_sglang_w4.py`, `X30_A_SEC_SGLANG=1 /bin/bash pod/x30-26b-a-sec.sh`), jamais encore sur la carte.
```
python3 pod/louer_vast.py --seance x30 --plafond-seance 15 --nom sglang-w4-$(date +%Y%m%d-%H%M)
# SANS FIN_ARRET_CONSERVE : la destruction après la preuve de la copie vérifiée (archive en flux parallèles) ; sans
# preuve, l'arrêt (disque conservé, à récupérer : recuperer-cloture.sh). Le plafond (15 $) et l'arrêt dur (14 $) viennent
# du fichier de la location (x30-26b-mac.sh le lit ; à sec : --location aussi)
VARS_EN_PLUS="AUTO_GRILLE=pod/atelier/grilles/atelier-sglang-w4.yaml ROBOTS_PLAFOND_USD=0 X30_ABAB_MAX=0 X30_REPLI_MAX_ESSAIS=3 X30_MOTEUR_CHAUFFE_S=240 X30_MOTEUR_CHAUFFE_MAX_S=240 EST_ESSAI_MIN=9" \
  bash pod/x30-26b-mac.sh --nom <nom> --cle ~/.ssh/runpod_ed25519 --location <fichier> &
$SM --envoyer pod/atelier/grilles/atelier-sglang-w4.yaml=seance/atelier/sglang-w4.yaml
$SM --attendre 60 -- '$VTAU/bin/python pod/atelier/balayer.py ajouter $SEANCE/atelier/sglang-w4.yaml'
$SM -- '$VTAU/bin/python pod/atelier/balayer.py tourner'            # témoin, 2 paires A/A à 615, référence, SGLang (et son plafond si marge)
$SM --attendre 9000 -- 'bash pod/atelier/installer.sh'             # la quantification 4 bits (≤ 120 min)
$SM -- '$VTAU/bin/python pod/atelier/balayer.py tourner --cloture'  # le 4 bits, ses plafonds, le témoin de clôture
$SM --attendre 120 -- '$VTAU/bin/python pod/atelier/balayer.py tableau' ; $SM --fermer "fin"
```
- **MOTEUR=sglang** (clé de `charge/x30.py`, défaut vllm, hors de l'empreinte quand il vaut vllm) : `servir.sh` lance
  chaque instance par `pod/atelier/servir_sglang.sh` (même modèle fusionné, même nom servi, même gabarit, FP8 en ligne,
  MTP k en NEXTN avec la tête épinglée, `--mem-fraction-static` calculée sur la mémoire libre au démarrage de
  l'instance pour sa part statique en Gio). Arguments : `charge.x30.args_sglang` ; place : `place_sglang` (deux instances
  refusées : le FP8 en ligne charge d'abord ≈ 48 Gio de BF16). HOTE_GIO_TOTAL explicite exigé (0 : sans cache
  hiérarchique). POIDS fp8 seulement.
- **Le venv** : `installer.sh` installe `sglang==0.5.23` dans `$W/venv-sglang` en fond dès le début (≤ 25 min,
  `SGLANG_MAX_MIN`), le vérifie (`pod/atelier/verifier_sglang.py`), et l'installation ne finit qu'une fois SGLang
  tranché : `etapes/venv-sglang.fait` ou `etapes/sglang.incompatible` (la raison ; configurations refusées, la séance
  continue). `SANS_SGLANG=1` : sauté.
- **Le banc** rejoue contre SGLang sans changement du générateur (jetons par `/v1/completions`, `min_tokens`,
  `ignore_eos`) ; le cache est vidé par `/flush_cache` (vidé seulement au repos : le serveur vérifie le drainage) ; le
  MTP lu dans `sglang:spec_accept_length` ; pas de jetons par ms de calcul (pas de crochets par pas) : SGLang se classe
  sur le plafond, le tour p95 et le premier token p99.
- **si_marge: NOM** (grille) : la configuration n'est jouée que si NOM, plus haut et en mode moteur, a tenu un essai
  avec de la marge (tour p95 ≤ 6,0 s, premier token p99 ≤ 1,2 s : `charge.x30.marge_suffisante`) ; elle attend tant que
  NOM n'est pas jouée (le 4 bits attend sa quantification).
- **aa_ouverture: {config: NOM, debit: N, paires: 2}** (grille) : juste après le témoin d'ouverture, les paires A/A de
  NOM (`paires_aa` : chaque passage sur un service neuf, une graine par paire, même trafic vérifié), une seule fois par
  séance (ligne `aa_ouverture` de `resultats.jsonl`) ; l'effet d'ordre (`charge.x30.effet_ordre`) est dit dans
  `seance.log`. La grille SGLang et 4 bits en joue deux de la référence à 615/min.
- **Relecture de Sol (19/11)** : contrôle du texte EXACT et bloquant partout (contexte long compris : `reponse_juste`) ;
  repli SGLang sans MTP ajouté d'office si le service avec MTP ne démarre pas ou rate le texte ; longueur rendue
  vérifiée par appel (`longueurs_rejeu` : au-delà de 0,2 % d'écarts, l'essai n'est pas mesuré) ; `X30_VIDAGE_CACHE=0`
  refusé hors répétition à sec ; seuils de disque avant fusion (58 Gio), quantification (24), venv (12 et 24, en fond
  pendant la fusion seulement si tout tient, sinon après) et archive (poids et venv effacés d'abord si besoin), échecs
  nettoyés ; la borne de 25 min couvre installation et vérification de SGLang ; A/A « suspect » ou « inexploitable » :
  toutes les comparaisons du résumé dites indécises ; les commandes complètes de SGLang analysées par son analyseur.
- Le pilote automatique (Mac muet) joue la même suite : AUTO_QUALITE par défaut, les qualités au calme refusées d'emblée
  (ROBOTS_PLAFOND_USD=0), la quantification, la grille, le témoin de clôture.

## 9. La porte 0 du moonshot, puis l'épinglage, dans une seule location (20/11, page commune : `pod/page-depense-porte0-epinglage.md`, ≈ 5,5 à 7 $, plafond 11,2 $ tout compris)
Grille : `pod/atelier/grilles/porte0-moonshot.yaml` (ordre, durées et coût en tête, vérifiés par `charge/tests/test_porte0.py`).
Testée à sec (`X30_A_SEC_PORTE0=1 /bin/bash pod/x30-26b-a-sec.sh`), jamais encore sur la carte. Commandes exactes : page § 6.
- **La location commune** : `bash pod/atelier/porte0-epinglage.sh` (une commande ; aussi le pilote automatique par
  `AUTO_SCRIPT`) : la grille de la porte 0 jouée jusqu'au bout, puis seulement la grille de l'épinglage ajoutée et jouée avec
  sa chauffe (360 s, fenêtre 300 s, pour cette commande seule), puis le tableau.
- **MODELE** (clé de `charge/x30.py`, défaut `gemma26`, hors de l'empreinte au défaut) : un candidat BRUT de `CANDIDATS`
  (dépôt, révision épinglée, architecture, empreinte du gabarit, octets des poids : relus par l'API de métadonnées de
  Hugging Face le 20/11). Imposé : `MOTEUR` vllm, `POIDS` bf16 ou fp8 (`--quantization fp8_per_tensor`), `MTP_K` 0,
  `RETENTION` 0 (vLLM 0.32 refuse une rétention qui n'est pas multiple du bloc agrandi par Mamba), `HOTE_GIO_TOTAL` 0.
  Servi par `pod/atelier/servir_candidat.sh` (son instantané, son gabarit, `--enable-prefix-caching`, 32 768 jetons) ;
  sa place calculée avant (`consomme_candidat`, activation et graphes supposés) ; le contrôle du texte adapté (`--souple` :
  une réponse peut redire l'opération, rien d'autre) ; son rejeu : `$W/rejeu-<candidat>` (`dossier_rejeu`), son sel au
  manifeste de la conversion ; son identité : son gabarit et son rejeu (`X30_GABARIT`, `X30_REJEU_DOSSIER`).
- **CANDIDATS** (`VARS_EN_PLUS`, séparés par des virgules) : `installer.sh` lance `pod/atelier/candidats.sh` en fond après la
  fusion : téléchargement (`hf download` à la révision, 20 min au plus), dépôt vérifié, conversion du rejeu
  (`charge/convertir_rejeu.py --session-a-part --echantillon-texte 200 --repli-sel`), recoupement par transformers
  (`pod/atelier/recouper_gabarit.py`), contrôle bloquant (`python -m charge.x30 controle_conversion`) ; marque
  `candidat-<nom>.fait` ou `.incompatible` (la raison) ; manifeste, recoupement, contrôle dans `seance/atelier/candidats/<nom>/`.
  `charge.x30.prerequis` fait attendre ou refuser ses configurations (job mort sans marque : refus).
- **Grille** : `attendre_prerequis: true` (le balayage attend les candidats en installation, jamais au-delà du temps utile) ;
  `temoin_seul: true` (une configuration jouée seulement en témoin, jamais en recherche) ; `temoin: {…, cloture: si_temps}`
  (rien de réservé pour le témoin de clôture, joué à la fin s'il reste un service et un essai).
- **Le verdict** (`charge.x30.verdict_porte0`, dans `resume.txt`) : passe à ≥ ×1,8 du 26B (963/min tenu), échoue sur un
  saturé à 963 ou en dessous, indécis en BF16 entre ×1,4 et ×1,8 (le FP8 à rejouer), indécis (machine) si le témoin du
  26B sature lui-même à 535/min.

## 10. Le plafond épinglé puis son A/B/B/A (21/11, page : `pod/page-depense-plafond-epinglage.md`, ≈ 4,3 $ attendus, 6,50 $ au plus tout compris)
Grille : `pod/atelier/grilles/plafond-epinglage.yaml` (ordre, durées et coût en tête, vérifiés par
`charge/tests/test_plafond_epinglage.py`) ; règles écrites avant : `charge/plafond_epinglage.py`. Testée à sec
(`X30_A_SEC_PLAFOND=1 /bin/bash pod/x30-26b-a-sec.sh` : la vraie grille, débits × 0,1, pilote automatique), jamais encore
sur la carte. Commandes exactes : page § 6.
- **plafond_epingle** (champ de grille, joué d'un bloc par `balayer.py tourner`) : la recherche du bras E seul (707, puis
  813 ou 659), puis l'A/B/B/A au plus haut palier tenu (A = T, compteurs seuls ; B = E), arrêté dès que le verdict est
  acquis ; chaque passage par `charge/jonction_essai.py passage` (service neuf, chauffe connue, `jonctions_verifiees`
  avant ET après) ; aucune condition (`si_tient` et les autres refusées dans cette grille). Reprise : les lignes
  `plafond_epingle_passage` de `resultats.jsonl` sont relues, la suite repart du passage suivant ; la configuration
  `plafond-<grille>` n'est close qu'au verdict (jamais sur « temps » ni sur un arrêt demandé).
- **`pod/atelier/plafond-epinglage.sh`** (une commande ; aussi le pilote automatique par `AUTO_SCRIPT`) : la grille, le
  tableau, puis `seance/atelier/FERMER` dès que la ligne `plafond_epingle` est écrite (sinon 30 min d'attente).
- **`louer_vast.py --sans-robots`** (x30 seulement) : la réserve sans les 1,50 $ des robots ; le fichier de la location le
  dit (`sans_robots`), `lire_location.py` le rend (`LOC_SANS_ROBOTS`) et `pod/x30-26b-mac.sh` impose
  `ROBOTS_PLAFOND_USD=0 AUTO_QUALITE=0` après `VARS_EN_PLUS`.
- **À sec seulement** : `X30_PLAFOND_ECHELLE` (débits multipliés, refusée sans `A_SEC=1`) ; le crochet de la jonction imité
  par le faux agent (`charge/faux_agent.py`, `FausseJonction`), le pid du cœur moteur écrit par le faux vLLM, le faux
  nvidia-smi qui rend mémoire et température ; `FAUX_LENT_SI_ENV=NOM=VALEUR` (une carte lente pour une variable
  d'environnement de l'instance).
