# Page de dépense : la séance de clôture RÉDUITE de la v9 (une H100, rejeu sans robots, 8 $ tout compris)

> Écrite le 17/11/2026 par une session de travail pour l'orchestrateur (mode automatique, CLAUDE.md). Plan : la dernière
> ligne droite (`banc/plan-ligne-droite-17-11.md`, § 2 et § 3, étapes 3 et 4 ; avis de Fable § 3 et de Sol § 5), oui
> écrit d'Amir le 17/11 au soir pour 6 $, porté à **8 $ tout compris** le 18/11 (« Go for 8 » : le temps du bras MPS et de
> l'instance seule ; un seul réglage, `pod/budget-cloture.env`, arrêt dur au budget moins 1 $). Relectures intégrées : contre-expertise de Sol, revue de Codex,
> relecture de Sol des commits 64ad34b et 9ede152. **Rien d'officiel** : développement seulement, le protocole gelé
> (`banc/PROTOCOLE.md`) n'est pas touché. Rien n'est loué tant que les cases du § 6 ne sont pas cochées, ni sans le feu
> vert de Sol sur le commit lancé (étape 3 du plan) et un dépôt Vast fait par Amir.

## 1. Ce qu'on achète
**Une** H100 SXM chez Vast (au moins 500 Gio de mémoire de conteneur) pour `pod/cloture-26b.sh`, en **rejeu sans robots**
du trafic naturel de la mise au point (`mise-au-point-26b-20261117-0503/rejeu/`, 400 conversations de développement,
vérifié par empreinte). La finale v9 servie à l'identique : 26B distillé en deux instances (adaptateur `3ffd0058…` refondu
sur la machine), routeur, agent maxi, gabarit actuel, MTP 3, 4 096 × 64, hôte 400 Gio, **vidage 900 s**. Le générateur :
`charge/moteur_multi.py`, 4 travailleurs, uvloop, tas gelés. Ce qu'on en tire : le plafond exploratoire mesuré, le contenu
des ≈ 12,9 ms fixes d'un pas, et la réponse à « MPS aide-t-il ? ».

| Étape | Contenu | Coût |
|---|---|---|
| **D. Diagnostic** | 328/min **sans profilage**, puis **profilé** (coût de la collecte : > 2 % ⇒ alléger, puis le témoin refait ainsi) ; la **montée** en rejeu 378 → 438 → 500, puis +10 % tant que ça tient, jusqu'au premier échec (le plafond de référence), en gardant le temps de nsys ; les **deux** instances sous nsys, deux captures de 25 s (328/min et le dernier débit tenu) exportées en SQLite ; le CPU **par fil** (moteur, frontal, routeur) ; py-spy `--native` sur les cœurs moteurs | ≈ 3,5 à 4 $ (installation comprise) |
| **M. Bras MPS** (si l'échéance le permet) | les deux instances arrêtées (mémoire de la carte libérée), le démon MPS démarré (`nvidia-cuda-mps-control -d`, répertoires dans `/tmp`), les instances relancées à l'identique et **vérifiées clientes MPS** (`nvidia-smi` : « M+C ») ; le même 328/min et la même montée ; une capture nsys. Sans droits dans le conteneur : « MPS indisponible », fin sans échec | le reste, jusqu'à 7 $ de location |
| **U. Une instance seule** (en dernier, si l'échéance le permet) | une instance, la même place mémoire (0,47 de la carte, 200 Gio d'hôte), à 164/min (la moitié) : la durée de ses pas contre celle des deux instances à 328 = ce que coûte le partage de la carte | ≈ 0,7 $ |
| ~~C. Criblage~~, ~~A. Comparaison~~ | **supprimés** (leur code reste, ils ne partent jamais) | 0 |

**Les sept mesures de l'analyse v9** (`mesures/analyse-v9-17-11.md`, § 8), par ordre de priorité si l'échéance serre :
(2) la durée de chaque pas des deux instances (`--enable-logging-iteration-details`, `--cudagraph-metrics`), horodatée à
la microseconde par un crochet chargé dans vLLM (`charge/crochets_vllm.py`), demandée sur tous les bras dès le premier
palier ; (4) l'état de la carte avant tout (`nvidia-smi -q` : mode de calcul, processus « C » ou « M+C », MPS de l'hôte) ;
(1) nsys des deux instances, horloge commune (la montée s'arrête avant de manger le temps des captures) ; (5) le CPU par
fil et `py-spy dump --native` du frontal et du moteur ; (7) DCGM si `dcgmi` est là (le moteur d'hôte lancé s'il manque,
arrêté par son pid) ; (6) le premier token requête par requête (les heures du routeur jointes aux temps de vLLM par un
`X-Request-Id`) ; (3) l'instance seule (étape U). **Le coût de (2) et (6)** : ils n'écrivent que pendant la collecte, donc
le palier sans profilage se joue sans eux et la comparaison sans/avec profilage compte leur coût avec celui de la collecte.

La collecte continue (`charge/collecte.py`) tourne toute la séance, hors du générateur : chaque processus de vLLM et son
CPU par fil, le routeur et ses temps (`--mesures`), le `/metrics` brut de chaque instance toutes les 5 s (compressé),
nvidia-smi à 100 ms, DCGM s'il est là, le quota CPU, py-spy, et son propre coût ; un export par palier pour un tableau de bord.

## 2. Ce qui est déjà su (analyse gratuite) et ce que la séance tranche
- **Un pas coûte ≈ 12,9 ms fixes + 0,044 ms par token** (Fable, données v9) : 65 % du temps ne dépend pas de la charge.
  nsys des deux moteurs et py-spy `--native` diront ce qu'il y a dans ces 12,9 ms.
- **Suspect numéro un : les deux instances alternent sur la carte** (cause supposée, non prouvée : l'absence de MPS).
  La séance **mesure l'alternance** (un constat) ; seul le bras MPS teste la cause : nsys exporté
  en SQLite donne les vraies bornes de chaque capture et le début de chaque session en heure UTC ; sur la fenêtre commune,
  on lit la part du temps où un seul moteur calcule (alternance) et où les deux calculent ensemble (recouvrement). Le bras
  MPS rejoue la même montée avec le démon allumé.
- **Le générateur** : ses retards de la v9 venaient du ramasse-miettes ; le générateur en 4 processus tient p99 < 10 ms à
  328 et 400/min sur le Mac (banc du 17/11). La séance le revérifie au premier palier (arrêt au-delà de 50 ms).
- « Où va le temps » est une approximation (moyennes de populations différentes) ; « Python du cœur moteur » n'est dit
  que si py-spy le confirme (fil actif, peu d'attente native, feuilles surtout en Python avec `--native`).

## 3. Le budget, protégé dès la location, et aucune donnée perdue
(relectures de Sol, `banc/relecture-cloture2-sol-17-11.md` et `banc/relecture-cloture3-sol-17-11.md` ; exigence d'Amir du
17/11 au soir : « destruction automatique ok, mais careful not to miss logs if you're disconnected, be very very careful »)
- **L'heure de la location est notée AVANT la création** (`louer_vast.py --seance cloture`). **La réserve est déduite des
  8 $** : le trafic au pire d'après l'offre (`inet_down_cost`, `inet_up_cost` : 90 Go descendants et **trois fois le plafond
  montant**, 30 Go ; une offre dont ce pire cas dépasse **0,40 $** est écartée) et le disque d'une instance arrêtée pendant
  48 h (`storage_cost` × 180 Go × 48 / 720 : ≈ 1,60 $ à 0,133 $/Go/mois). 180 Go : la mise au point v9, au plus juste
  mesuré. Exemple : 8 $ − 0,29 $ − 1,60 $ ≈ 6,1 $ de location, ≈ 3 h à 1,94 $/h (l'arrêt dur à 7 $ de location ne mord pas).
- **Un seul propriétaire de la fin : la machine** (`charge/pod/fin_machine.sh`), armée par le script **onstart de la
  création**, donc dès le démarrage, avant tout SSH. À l'échéance (moins sa marge), à la fin normale, ou 5 min après la
  mort de la séance : elle arrête tous les producteurs (séance, générateur, vLLM, collecte, routeur, processus de la carte)
  et vérifie qu'ils sont morts ; elle écrit l'archive (`/workspace/seance-finale.tar.zst`) dans un fichier temporaire,
  contrôle chaque code de retour, calcule l'empreinte, puis publie archive, empreinte et `fin/archive.json` (instance,
  exécution, empreinte) par renommages atomiques ; **ensuite seulement : preuve de copie liée à (instance, exécution,
  empreinte de CETTE archive) déposée par le Mac ⇒ elle se détruit ; sinon ⇒ elle s'ARRÊTE, jamais détruite. Un producteur
  qui survit à l'arrêt ⇒ l'archive est faite quand même (pour la copie), mais la destruction est interdite : arrêt.**
- **Le Mac ne fait que copier et prouver** : copie continue toutes les 90 s (la file `a-copier.txt` des artefacts lourds
  d'abord, tailles comparées, empreintes à la fin), `seance.log` en flux continu, un résumé compact par palier ; à la fin,
  il copie l'archive, vérifie l'empreinte, l'extrait, et dépose la preuve liée. **Il ne détruit ni ne redémarre rien.**
  Chaque exécution (une reprise comprise) a son identifiant : une reprise efface l'archive et la preuve précédentes, et la
  machine refuse toute preuve d'une autre exécution ou d'une autre archive.
- **La garde du Mac ne détruit jamais** : lancée par `louer_vast.py` dès l'identifiant (détachée, pid et journal à côté du
  fichier de la location), elle se termine quand l'instance est absente ou arrêtée ; à l'échéance + 10 min, une instance
  qui tourne encore et ne répond pas au SSH est ARRÊTÉE (et + 30 min même si elle répond), avec une alerte.
- **La récupération d'une instance arrêtée est manuelle** : `bash pod/recuperer-cloture.sh --location <fichier>` (démarrer ;
  la machine rouvre une fenêtre de 45 min ; copier l'archive, vérifier, extraire, prouver ; la machine se détruit ; à la
  sortie, quoi qu'il arrive, une instance encore en marche est arrêtée). Rien d'automatique, un seul suivi. **Son coût**
  (prix × 45 min, ≈ 1,45 $) est affiché avant le redémarrage et comparé à ce qui reste sous les 8 $ (la réserve du disque
  moins le stockage déjà écoulé) : refus au-delà, sauf `--hors-budget` après un oui écrit d'Amir. **Les 8 $ ne couvrent
  donc pas toujours une récupération.**
- **Le trafic montant, plafond effectif de 10 Go, borné par construction** (cinquième relecture de Sol) : chaque
  tentative d'envoi part avec un débit **B** et une durée maximale **T** imposée (rsync `--bwlimit`, groupe de processus
  tué à T + 5 s) au travers d'un transport plafonné (`charge/pod/limiteur.py` : jamais plus de B × T octets arrivés, même
  si un fichier grossit pendant l'envoi) ; le compte du Mac réserve **B × T AVANT** la tentative, débité en entier,
  réussite ou échec ; la tentative ne part que si B × T tient dans le reste du plafond, la taille de la séance réservée
  pour l'archive ; sinon plus rien ne part, les données restent sur la machine. **B = 5 Mo/s ; T ajusté à ce qui est
  attendu (tailles relevées + 1 Mo), entre 2 et 30 s** : un tour de copie (toutes les 90 s : la file, le dossier figé des
  lourds s'il a changé, le reste) réserve ≈ 20 à 30 Mo, soit ≈ 3 Go pour 2 h 30 ; les captures nsys (≈ 1,2 Go) passent en
  tentatives de 150 Mo au plus ; **l'archive finale : B = 20 Mo/s, T = taille / B + 20 s**, soit sa taille + 0,4 Go
  réservés (≈ 3,4 Go pour 3 Go) ; **total prévu ≈ 7,5 Go sous les 10 Go**. Les artefacts lourds ne partent que depuis un
  **instantané figé** (`seance/envoi/`, une copie faite une fois l'artefact produit, exclue de l'archive) ; la machine
  réserve deux fois la taille maximale de chaque capture (copie, archive) et la refuse avant de la prendre si elle ne tient
  pas ; le suivi des journaux est borné (16 Ko de `seance.log` par minute, compté), les flux continus sont coupés ;
  **rien n'est élagué**.
- **Arrêt immédiat** : le générateur au-delà de 50 ms au premier palier ; l'installation au-delà de 50 min depuis la
  location, ou un téléchargement des poids qui n'avance plus depuis 5 min ; des profils inexploitables (aucune capture nsys
  exploitable et aucun py-spy) ; 7 $ de location atteints (arrêt dur, le budget moins 1 $). Chaque arrêt passe par la même fin (archive, preuve, sinon arrêt).
- **Ce qui peut être perdu, dit honnêtement** : si le Mac est coupé, au pire les dernières minutes non encore copiées —
  **conservées sur la machine arrêtée** (dans son archive), récupérables à la main. **Les limites résiduelles** : (a) l'API de
  Vast indisponible à l'échéance pour la machine et pour la garde : l'instance reste en marche et facturée (≈ 2 $/h) jusqu'à
  son retour ; (b) une instance arrêtée sans preuve : son disque reste facturé (≈ 0,8 $ par jour) au-delà des 48 h
  réservées, tant que la récupération n'est pas faite — c'est voulu (ne rien perdre) ; (c) la carte reprise par un autre
  locataire : l'instance ne redémarre pas, les données restent sur son disque (la doc de Vast décrit `vastai copy` depuis
  une instance arrêtée ; la CLI n'est pas installée ici, rien n'est automatisé) ; (d) `caffeinate` garde le Mac éveillé
  (pid noté) mais **ne couvre pas le couvercle fermé** sur batterie : garder le couvercle ouvert et le secteur branché ; un
  Mac éteint arrête la garde (au retour : `python3 pod/louer_vast.py --garder <fichier de la location>`).

| Poste | Prévu |
|---|---|
| Démarrage, installation, poids (52 Go), tête MTP, fusion | 30 min |
| D : service, 2 paliers à 328, montée (2 à 4 paliers de 13 min), service nsys et 2 captures | 75 à 100 min |
| M : arrêt, démon, service, 328 et la montée, capture nsys | ≈ 45 à 55 min (le temps gagné par les 8 $) |
| U : service d'une instance, un palier à 164/min | 21 min |
| **Total, carte** | **≈ 6,1 $ (≈ 3 h à 1,94 $/h) ; arrêt dur à 7 $ ; 8 $ tout compris avec les réserves** |
| Robots | **aucun** (rejeu) |

## 4. Les leçons appliquées
- **Contrôle thermique avant lancement** : une carte au-delà de 55 °C au repos, ou bridée par le matériel, arrête la séance.
- `HF_HUB_DISABLE_XET=1` (le téléchargement des poids).
- `louer_vast.py --seance cloture` imprime l'adresse de la machine (`vast <id> root@<ip> <port>`) et le fichier de la
  location (`--location …-machine.json`), à passer tel quel au Mac ; prix borné à 2,0 $/h.
- **MPS** (secondes relectures de Sol) : le démon est lancé dans le shell principal (ses variables servent aux
  instances), arrêté sur toute sortie et son arrêt vérifié ; un arrêt d'instances qui échoue marque la carte « non
  libérée » : plus aucun service ensuite (ni MPS, ni instance seule). La répétition à sec détecte maintenant un démon
  lancé sans ses variables (le faux MPS suit le répertoire de tubes de chaque processus).
- **Tuer par pid**, jamais par motif ; **ports libérés** vérifiés avant chaque mise en service ; mémoire de la carte libérée
  vérifiée avant le démon MPS ; **vidage 900 s** (120 s coupait des conversations saines).
- Le générateur multi-processus : tubes non bloquants, travailleur mort = palier invalidé, journal fusionné en flux.

## 5. Ce qui est vérifié dans le code de vLLM 0.32 et ce qui reste inconnu
`--cudagraph-metrics`, `--enable-mfu-metrics`, `--api-server-count`, `--moe-backend`, `--cudagraph-capture-sizes`,
`--async-scheduling` existent. MPS ne demande aucune option de vLLM : les processus clients trouvent le démon par
`CUDA_MPS_PIPE_DIRECTORY`. **Non vérifié avant la location** : que le conteneur Vast laisse démarrer le démon MPS (droits),
que nsys trace des clients MPS, que le crochet des traces se pose sur la version exacte de vLLM de l'image (sinon : pas de détail par requête, rien d'autre ne change ; erreurs dans `crochets-<pid>.err`), les noms exacts des tables de l'export SQLite de la version de nsys de l'image
(`ANALYSIS_DETAILS`, `TARGET_INFO_SESSION_START_TIME` ; sinon « horloge commune inconnue », rien n'est recoupé).

## 6. Conditions avant de louer (l'orchestrateur coche)
- [ ] Feu vert de Sol sur le commit lancé (étape 3 du plan) ; oui écrit d'Amir et dépôt Vast fait par lui.
- [ ] Répétition à sec passée sur ce commit : `bash pod/cloture-26b-a-sec.sh` (code 0, tous les contrôles ; MPS présent
      puis absent ; Mac coupé au démarrage, en plein palier, à l'échéance ; fin normale ⇒ destruction après preuve liée ;
      reprise ⇒ ancienne preuve refusée ; elle valide l'enchaînement et les chemins d'échec, pas la justesse du diagnostic).
- [ ] Tests verts (`charge/tests`, `outils`).
- [ ] La location faite par `louer_vast.py --seance cloture` (heure d'avant la création, réserve déduite, fin de la
      machine dans l'onstart, garde du Mac lancée : tout est dans son journal) ; le Mac refuse une vraie machine sans `--location`.
- [ ] Sur le Mac : l'adaptateur (`distillation-26b-20261117-0057/entrainement/`) et son `fusion.json` ; l'enregistrement
      `conversations.jsonl` (`da184db3…`) et `journal-enregistrement.jsonl` (`46724421…`).
- [ ] Aucune autre machine louée qui tourne ; dépense relevée ; après : machine détruite et vérifiée, `resume.txt`,
      `diagnostic.txt`, `mps.json` et `seule.json` relus ; ticket, carte et reprise à jour.

Commandes : `python3 pod/louer_vast.py --seance cloture --chercher-seulement`, puis `python3 pod/louer_vast.py --seance
cloture --nom cloture-26b-<date>`, puis `bash pod/cloture-26b-mac.sh --nom cloture-26b-<date> --cle ~/.ssh/runpod_ed25519
--location ~/.cache/agent-sous-charge/seances/cloture-26b-<date>-machine.json` (étapes `D,M,U` par défaut).

## Relevé avant location (orchestrateur, 18/11/2026 01:25)
- Dépensé avant : **≈ 291 $** (projet) ; plafond de cette séance 8 $ tout compris (oui écrit d'Amir, « Go for 8 ») ⇒ projet ≈ 299 $ au plus.
- Crédit Vast : 35,75 $. Aucune de nos instances ne tourne (liste v1 vérifiée).
- Offre retenue par `--chercher-seulement` : 59816247 (Japon, 1,77 $/h, machine 155838, même classe que la v9) ; 216 min de location au plus, réserve 1,65 $.
- Commit lancé : 4c92b80 ; répétition à sec complète 39/39 (b8c6c28), tests unitaires verts après le passage à 8 $.
