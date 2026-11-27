# Page de dépense commune : la porte 0 du moonshot, puis l'épinglage de la jonction (une H100, une seule location)

> Préparée le 20/11/2026 par une session de travail, **rien n'est loué**. Oui d'Amir (CLAUDE.md, 20/11) : la porte 0 (« ok
> go », ≈ 2 $) puis « Oui, même location » pour l'épinglage de la jonction : **une seule location, ≈ 7 $ attendus, projet
> ≈ 355 $**. Ordre : la porte 0 d'abord, puis l'épinglage, en séquence dans la même séance (`pod/atelier/porte0-epinglage.sh`).
> Exploratoire de bout en bout : le rejeu impose les trajectoires du professeur (la porte 0 peut écarter un candidat lent,
> jamais valider un élève) ; l'épinglage donne deux à trois paires T/E (p = 0,125 au mieux), jamais une capacité.
> Rien ne se loue sans cette page relue et les répétitions à sec vertes sur le commit lancé (§ 7).
> Épinglage : sa grille `pod/atelier/grilles/epinglage-jonction.yaml`, son rapport `banc/epinglage-jonction-20-11.md` § 7-8
> (essai, arrêts écrits avant, contrôles, minutes par passage), sa relecture `banc/relecture-epinglage-sol-20-11.md`. Cette
> page reprend ses chiffres et y ajoute la porte 0 et le plafond commun ; elle ne refait pas sa description.

## 1. Ce qu'on achète : la porte 0
Une H100 SXM chez Vast, la séance de l'atelier (`pod/x30-26b.sh`, sa protection, sa fin par la machine), pour mesurer le
**plafond** (clients par minute tenus, mêmes seuils que nos séances ×30 : tour p95 < 10 s, premier token p99 < 2 s,
générateur sain) de deux petits MoE **bruts**, servis par vLLM 0.32 sur leur propre gabarit, sur **notre trafic de
développement converti sur la machine**, contre le plafond du 26B (535/min tenu le 20/11, ×23,2 : deux FP8 sous MPS, MTP 3) :

| Candidat | Dépôt (révision épinglée) | Paramètres | Poids BF16 |
|---|---|---|---|
| Granite 4.0 H-Tiny | `ibm-granite/granite-4.0-h-tiny` @ `791e0d3d28c86e106c9b6e0b4cecdee0375b6124` | 6,94 G (≈ 1 G actifs, fiche) | 12,93 Gio |
| LFM2-8B-A1B | `LiquidAI/LFM2-8B-A1B` @ `7ed1404fdf502a5446c1b67d4fe1533158d6f2ad` | 8,34 G (1,5 G actifs, fiche) | 15,53 Gio |

**Critère, écrit avant** (`charge.x30.verdict_porte0`) : un candidat **passe** à ≥ ×1,8 du 26B, soit **≥ 963/min tenu**,
contrôle du texte passé ; un saturé à 963 ou en dessous le fait **échouer** ; en BF16, un échec avec un tenu ≥ ×1,4
(749/min) est **indécis** (hypothèse exploratoire : le FP8 en ligne, non joué, pourrait le relever ; à rejouer avant
d'écarter). Le 26B est rejoué en **témoin d'ouverture** sur la même machine ; s'il **sature lui-même** à 535/min, la machine
n'est pas celle de la référence et **aucun échec n'est prononcé** (« indécis, machine » ; un passe reste un passe). Grille : `pod/atelier/grilles/porte0-moonshot.yaml` (ordre, durées et coût en tête,
vérifiés par `charge/tests/test_porte0.py`).

**BF16 plutôt que FP8 en ligne** : c'est le format des poids du dépôt, le chemin le plus sûr pour des couches Mamba2 et de
convolution courte (le FP8 en ligne de vLLM 0.32 quantifie les linéaires et le MoE, pas les convolutions : un chemin de
plus à risquer pour un premier service) ; la mémoire ne limite pas (13 et 16 Gio de poids). Aucun gain du FP8 n'est garanti
(la séance sglang-w4 a montré qu'une carte limitée par le calcul ne gagne pas toujours à lire moins d'octets) : la règle
de l'indécis à ×1,4 en BF16 est une hypothèse exploratoire, écrite avant. Le FP8 reste outillé (`POIDS: fp8` →
`--quantization fp8_per_tensor`).

## 2. vLLM 0.32 et les deux architectures : vérifié contre hypothèse
Sources lues (rien téléchargé) : vLLM `v0.32.0` (commit 5df63a7, `~/.cache/agent-sous-charge/sources/vllm-v0.32.0/`),
transformers 5.22.2 (venv local), l'API de métadonnées de Hugging Face (`/api/models/<dépôt>?blobs=true` : « sha »,
fichiers et tailles, paramètres, `config.chat_template_jinja`). Chemins relatifs à `vllm/`.

**Vérifié**
- **Registre et moteur** : `GraniteMoeHybridForCausalLM` (`model_executor/models/registry.py` l. 127, `granitemoehybrid.py`)
  et `Lfm2MoeForCausalLM` (l. 147, `lfm2_moe.py`), servis par le moteur V1 (le seul de 0.32 : `engine/` n'enveloppe plus que
  `v1`). Tous deux `IsHybrid` et `HasInnerState` (`granitemoehybrid.py` l. 583-591, `lfm2_moe.py` l. 500-508) ; Granite
  déclare aussi `SupportsMambaPrefixCaching`, LFM2 non, mais ce drapeau n'est lu nulle part dans 0.32 (seulement défini :
  `config/model.py` l. 2042, `registry.py` l. 913) : même traitement.
- **Cache de préfixe : OUI pour les deux**, par défaut pour un hybride génératif (`config/model.py` l. 2258-2260 :
  « Generative hybrid models support prefix caching ») ; avec `--enable-prefix-caching`, le cache de Mamba passe de
  « none » à « align » et le journal le dit : « Mamba cache mode is set to 'align' for <arch> by default when prefix caching
  is enabled » (`model_executor/models/config.py` l. 684-692) ; le préremplissage par morceaux est alors exigé (assert,
  l. 694). En « align », l'état de Mamba (ou de convolution) n'est gardé qu'à la fin d'un pas, à une position multiple du
  bloc (`config/cache.py`, `mamba_cache_mode`) ; une conversation neuve ne retrouve un état qu'à une frontière de bloc ;
  le point de jonction du préfixe partagé est retenu (`prefix_cache_retention_interval` 0 : « the latest replay boundary
  and shared-prefix junctions », `config/cache.py` l. 159-165). Le bloc d'attention est agrandi pour couvrir la page de
  Mamba (`platforms/interface.py`, journal « Setting attention block size to N tokens », lu par `charge.x30.place_reelle`).
- **`--prefix-cache-retention-interval 32` ferait refuser le démarrage** : avec un groupe Mamba, la valeur doit être un
  multiple du bloc de l'ordonnanceur (`v1/core/kv_cache_coordinator.py` l. 58-63, ValueError). D'où `RETENTION: 0`
  imposé aux candidats (`charge.x30.valider_candidat`), qui garde les points de reprise utiles.
- **Pas de MTP** : aucun fichier MTP pour ces architectures dans `model_executor/models/` : `MTP_K: 0` imposé.
- **Graphes CUDA** : mode par défaut FULL_AND_PIECEWISE, `mamba_mixer2` et `short_conv` en points de découpe
  (`config/compilation.py` l. 771-773), aucun mode « eager » forcé.
- **L'ancien runner** (`VLLM_USE_V2_MODEL_RUNNER=0`, exigé sous MPS : mémoire « Limites de Vast et de MPS ») gère le mode
  « align » (`v1/worker/gpu_model_runner.py` l. 1006-1030) ; le nouveau a un état dédié aux hybrides.
- **Le vidage du cache** entre deux essais (`POST /reset_prefix_cache`) vide le pool de blocs commun, états de Mamba
  compris (`v1/core/kv_cache_coordinator.py` l. 393-398, `block_pool.py` l. 827-856).
- **FP8 en ligne** : `--quantization fp8_per_tensor` est un raccourci de 0.32 (`config/quantization.py` l. 192-195) :
  linéaires et MoE, pas les convolutions.
- **`trust_remote_code` inutile** : les configurations viennent de transformers (`GraniteMoeHybridConfig`, `Lfm2MoeConfig`,
  présentes dans 5.22.2).
- **Les dépôts** (API, 20/11) : les révisions ci-dessus sont les « sha » de `main` ; Granite `apache-2.0`, LFM2 « LFM Open
  License v1.0 » (à relire avant tout usage hors expérience) ; les gabarits de discussion de ces révisions sont ceux des
  tests (`charge/tests/donnees/`, empreintes dans `charge.x30.CANDIDATS`) ; la machine refuse un `chat_template.jinja`
  d'une autre empreinte, une autre architecture, une autre taille de poids.

**Hypothèses (la séance les tranche ; à lire dans `vllm.log` et l'essai)**
- **Le cache de préfixe des hybrides est moins bon que celui du 26B**, et c'est un point clé de la comparaison : (a) le
  préfixe commun (≈ 6 500 à 6 800 jetons chez les candidats, 6 123 chez Gemma) n'est retrouvé qu'à une frontière de
  bloc, soit au plus ≈ 6 400 jetons pour Granite si son bloc est de 400 (hypothèse de configuration) et quasi tout pour
  LFM2 (bloc de 16) ; (b) **d'un tour à l'autre d'une même conversation**, seuls la fin du prompt précédent (arrondie au
  bloc) et les jonctions sont gardés pour Mamba, jamais l'état après la réponse générée : chaque tour recalcule la réponse
  du tour d'avant et jusqu'à un bloc de prompt, quand le 26B relit tout de son cache. Le plafond mesuré l'intègre ;
  `prompt_tokens_details.cached_tokens` dans le journal de l'essai le chiffre.
- Le bloc d'attention réel (400 pour Granite, 16 pour LFM2 : calculs de l'agent de lecture sur des valeurs de configuration
  supposées, `config.json` n'étant pas téléchargé sur le Mac) ; il est journalisé.
- La place d'un candidat : poids du dépôt + hors-torch du 26B (0,81 Gio) + activation **2,0 Gio** et graphes **0,5 Gio**
  supposés (le balayage parallèle de Mamba2 sur des morceaux de 4 096 jetons) ; à deux instances sous MPS, ≈ 21 Gio de cache
  pour Granite, ≈ 18 pour LFM2 ; à une instance, ≈ 58 et 55 ; la place réelle est relue dans `vllm.log`.
- Le temps de démarrage d'une instance (compilation et graphes d'une architecture neuve) : ≈ 2 min supposées.
- Les options génériques (`--prefix-caching-hash-algo xxhash`, `--kv-cache-metrics`, `--cudagraph-metrics`,
  `--enable-logging-iteration-details`, `--enable-prompt-tokens-details`) : aucune garde propre aux hybrides trouvée.
- Le contrôle du texte (quatre réponses connues, dont un contexte long) passé par de petits modèles bruts : adapté sans
  l'affaiblir (une réponse numérique peut redire l'opération de la question, « 2 + 3 = 5 » ; rien d'autre en plus :
  `charge.x30.reponse_juste`, `ENONCES`) ; il reste bloquant.

## 3. La conversion du rejeu, sur la machine
Le rejeu envoie des jetons Gemma : `pod/atelier/candidats.sh` (lancé en fond par `installer.sh` après la fusion du 26B)
fait, pour chaque candidat : le téléchargement à la révision épinglée (`HF_HUB_DISABLE_XET=1`, borné à 20 min, disque
contrôlé), la vérification du dépôt (architecture, gabarit, taille des poids), la conversion (`charge/convertir_rejeu.py` :
le texte de Gemma relu en messages et outils, rendu par le gabarit du candidat, retokenisé ; **le bloc `<session>` en
second message système**, sans quoi Granite et LFM2 écriraient les outils après lui et le préfixe commun perdrait les
outils ; les réflexions jamais fermées de Gemma réparées ; le sel du candidat), le **recoupement par le vrai
`apply_chat_template` de transformers** (`pod/atelier/recouper_gabarit.py`, 40 appels répartis : rendu et jetons
identiques), puis le **contrôle bloquant** (`python -m charge.x30 controle_conversion`) : rapports de jetons des réponses et
des prompts dans [0,6 ; 2,5], préfixe commun ≥ 0,8 fois celui de Gemma, au plus 3 % d'appels à balisage non lu,
aller-retour du texte à 100 % sur ≈ 200 appels, recoupement à 100 %, sel connu. Échec : le candidat est déclaré
indisponible (`candidat-<nom>.incompatible`, la raison), ses configurations refusées, **la séance continue**. Le manifeste,
le recoupement et le contrôle sont gardés dans la séance (`seance/atelier/candidats/<nom>/`, archivés).
Mesuré sur le Mac (enregistrement complet de la mise au point, 2 609 appels, 400 conversations, tokenizers factices aux
formats des deux candidats) : ≈ 40 s par candidat ; préfixe commun 6 800 et 6 499 jetons contre 6 123 ; 10 réponses sur
2 609 (0,4 %) à balisage illisible après réparation (45 avant). Les vrais tokenizers changeront les rapports (hypothèse :
× 1,1 à × 1,5, le vocabulaire de Gemma étant le plus grand).

## 4. Le budget commun : ≈ 5,5 à 7 $ attendus, un seul plafond mécanique
- **Crédit Vast 13,42 $, projet ≈ 348 $** dépensés. Location : `python3 pod/louer_vast.py --seance x30 --plafond-seance 11.2
  --exclure-machines 154066`. Le plafond de la séance est **tout compris** : location + réserve que `--seance x30` déduit
  d'office (trafic au pire 0 à 0,6 $, disque arrêté 48 h ≈ 1,6 $, robots 1,5 $ **non dépensés** ici). La fin absolue
  (destruction au plus tard) tombe donc à 11,2 $ moins la réserve, **≈ 7,5 à 8,1 $ de location** selon l'offre
  (`louer_vast.py` l'imprime avant de louer) ; et **l'atelier ferme à 7 $ de location** (`ARRET_DUR_USD=7`, moins 5 min
  de fermeture) : la machine finie vers 7,3 à 7,5 $ au plus dans les faits.
- **Le tableau, à 1,75 $/h** (0,029 $/min) ; « au pire » entre crochets ; vérifié par `charge/tests/test_porte0.py` :

```
0. location, image, poids du 26B, tête MTP, fusion, outils (mesuré le 20/11) ....................... [30] 20 min [0,88] 0,58 $
1. porte 0 : témoin du 26B à 535/min (service 8, essai 6) ............................................... 14 min   0,41 $
   porte 0 : candidats en fond (29 Go, conversion, recoupement, contrôle ; attente au pire) ........... [10] 0 min [0,29] 0 $
2. porte 0 : Granite et LFM2, deux instances sous MPS, 2 essais chacun (2 × 20) ........................ 40 min   1,17 $
3. passage à l'épinglage : moteurs arrêtés et vérifiés, carte libre et ≤ 70 °C ........................ [6] 1 min [0,18] 0,03 $
4. épinglage : T E E T, 4 passages de 25 min (chauffe 360 s, fenêtre 300 s) ............................. 100 min   2,92 $
5. épinglage : T E, seulement si le mécanisme est observable ......................................... [50] 0 min [1,46] 0 $
6. tableau et fermeture de l'atelier ...................................................................... 5 min   0,15 $
7. archive, copie vérifiée par le Mac, destruction ................................................... [20] 10 min [0,58] 0,29 $
```
  **Attendu ≈ 3 h 10 ≈ 5,5 $** sans la suite T E ; **≈ 4 h ≈ 7,0 $ avec elle** (le chiffre accordé par Amir) ; au pire
  ≈ 4 h 35 ≈ 8,0 $ de travail prévu, **coupé** : l'atelier ferme à 7 $ (le balayage refuse un passage de 25 min qui ne
  finirait pas avant), l'échéance absolue détruit la machine avant le plafond moins la réserve.
- **La porte 0 en coûte ≈ 2,2 $** (ouverture comprise ; ≈ 1,6 $ hors ouverture, partagée avec l'épinglage), un peu au-dessus
  des ≈ 2 $ dits : le témoin du 26B (0,41 $) et deux essais par candidat sont gardés (même machine, mêmes réglages pour le
  rapport ; une borne par candidat). Sans eux : ≈ 1,4 $. Les configurations à une instance sont outillées, pas jouées.
- **Projet après la location : ≈ 353,6 $** sans la suite T E, **≈ 355 $** avec ; **≈ 356 $ au plus** de location (7,5 à
  8,1 $) ; **≈ 357,7 $ au pire tout compris** (le disque arrêté 48 h et le trafic au pire, si la copie de l'archive échoue ;
  les 1,5 $ de robots jamais dépensés). Crédit Vast après : ≈ 6,4 à 7,9 $.
- Aucun A/B/B/A (`X30_ABAB_MAX=0`), aucune qualité (`ROBOTS_PLAFOND_USD=0`, `AUTO_QUALITE=0`), ni SGLang (`SANS_SGLANG=1`),
  ni llm-compressor (`SANS_VENV_LC=1`).
- Disque (180 Go) : image 30 + 26B 52 + fusion 52 au plus haut (l'origine effacée après), puis les candidats 29 Go (après la
  fusion) : ≈ 112 Go ensuite ; seuil de 24 Gio libres avant chaque candidat. Le trafic descendant réservé par
  `louer_vast.py` pour x30 est porté de 110 à **140 Go** (les candidats compris) ; la conversion de chaque candidat est
  bornée à 10 min (`CONVERSION_MAX_MIN`), son téléchargement à 20 min.
- **L'enchaînement** (`pod/atelier/porte0-epinglage.sh`, une seule commande, aussi celle du pilote automatique par
  `AUTO_SCRIPT`) : la grille de la porte 0 ajoutée puis jouée jusqu'au bout (chauffe adaptative par défaut) ; la grille de
  l'épinglage ajoutée **seulement ensuite** (jamais jouée avant la fin de la porte 0), jouée avec sa chauffe de 360 s et sa
  fenêtre de 300 s, **posées par l'essai alterné lui-même** (`charge/jonction_essai.py`, `durees_essai` : une relance par
  n'importe quel `balayer.py tourner` les garde ; seconde relecture de Sol) ;
  `charge/jonction_essai.py` arrête d'abord les moteurs (vérifié), attend la carte libre et ≤ 70 °C (5 min au plus) ;
  chaque essai refait l'état de départ et la garde thermique. Jamais deux charges en même temps.

## 4 bis. La fin de la machine
Comme l'atelier SGLang et 4 bits (`pod/page-depense-sglang-w4.md` § 4 bis), inchangée : **destruction après la preuve** de
la copie vérifiée (archive en flux parallèles, `charge/pod/archive_flux.py`), pas de `FIN_ARRET_CONSERVE` ; **sans
preuve**, l'arrêt sans destruction, puis la **récupération automatique bornée** par la garde du Mac (`recuperer_auto` :
5 min après l'arrêt constaté, un seul essai de `pod/recuperer-cloture.sh`, 45 min au plus, ≈ 1,3 $ au plus, dans la
réserve) ; si elle échoue, l'instance reste arrêtée, une ALERTE visible (`<nom>-ALERTE.txt`) avec le coût du disque
(≈ 0,8 $ par jour au-delà des 48 h de réserve) ; la suite remonte à Amir (« ne jamais perdre les journaux »).
L'installation des candidats en fond est un producteur comme les autres : `charge/pod/fin_machine.sh` l'arrête et le
vérifie (`seance/etapes/candidats.pid`) avant l'archive.

**L'engagement résiduel, dit honnêtement** (relecture de Sol du 20/11) : les 11,2 $ ne sont une borne mécanique que tant que
la copie de l'archive réussit, sur la machine ou par la récupération automatique. Si les deux échouent, le disque arrêté
reste facturé **sans échéance automatique** au-delà des 48 h réservées, ≈ 0,8 $ par jour (180 Go), jusqu'à ce que
l'orchestrateur récupère l'archive à la main puis fasse détruire la machine : c'est voulu (aucune destruction sans copie
vérifiée), surveillé chaque jour par l'orchestrateur, et remonté à Amir avec son coût, comme pour sglang-w4. Avec le crédit
de 13,42 $, le plafond tout compris (11,2 $) laisse 2,22 $, soit **≈ 2,7 jours** de disque arrêté de plus avant que le
crédit Vast ne s'épuise (Vast arrête alors l'instance d'elle-même, au risque des journaux) : la récupération à la main se
fait dans ce délai.

## 5. Ce qui saute, sans arrêter la séance
- **Un candidat** : téléchargement raté ou au-delà de 20 min, dépôt non conforme (architecture, gabarit, taille), conversion
  ratée, recoupement ou contrôle bloquant ratés ⇒ `candidat-<nom>.incompatible`, ses configurations refusées ; l'autre
  candidat et le témoin continuent. Un job d'installation mort sans marque ⇒ refus (jamais une attente sans fin).
- **Le balayage attend** les candidats encore en installation (`attendre_prerequis` de la grille), jamais au-delà du temps
  utile ; le témoin d'ouverture du 26B se joue pendant ce temps.
- **Le service d'un candidat** : place qui ne tient pas, démarrage raté, contrôle du texte raté (réponses exactes, seules
  puis en concurrence, contexte long compris) ⇒ configuration refusée, la suivante est jouée.
- **Le témoin du 26B** joué seulement en témoin (`temoin_seul`), jamais en recherche ; son témoin de clôture seulement s'il
  reste le temps d'un service et d'un essai (`cloture: si_temps`).
- **Les essais** : vidage du cache exigé, longueurs rendues vérifiées par appel, état de départ, garde thermique, comme
  l'atelier ; un saturé arrête le service (relancé seulement si un essai suit).
- **Le rejeu** : le trafic converti du candidat (`$W/rejeu-<candidat>`, son empreinte dans `trafic.json` de l'essai), les
  jetons de son sel passés au générateur (`--sel-chiffres` du manifeste).

## 6. Les commandes exactes (orchestrateur, sur le Mac)
```
python3 pod/louer_vast.py --seance x30 --plafond-seance 11.2 --exclure-machines 154066 --nom porte0-epinglage-$(date +%Y%m%d-%H%M)
# elle imprime « vast <id> root@<ip> <port> », « --location <fichier> » et la commande suivante, lancée ainsi :
VARS_EN_PLUS="CANDIDATS=granite-4.0-h-tiny,lfm2-8b-a1b ARRET_DUR_USD=7 SANS_SGLANG=1 SANS_VENV_LC=1 AUTO_QUALITE=0 \
ROBOTS_PLAFOND_USD=0 X30_ABAB_MAX=0 AUTO_SCRIPT=pod/atelier/porte0-epinglage.sh AUTO_APRES_MIN=5" \
  bash pod/x30-26b-mac.sh --nom <nom> --cle ~/.ssh/runpod_ed25519 --location <fichier> &
L=<fichier> ; sm() { bash pod/atelier/sur-machine.sh --location "$L" "$@"; }   # une fonction : zsh ne découpe pas « $SM »
sm -- 'bash pod/atelier/porte0-epinglage.sh'       # porte 0 (témoin, attente des candidats, candidats), puis épinglage, tableau
sm --attendre 30 -- '$VTAU/bin/python pod/atelier/balayer.py etat'    # suivre ; seance/atelier/candidats/<nom>/controle.json
sm --fin seance/seance.log                          # « location commune : … », « PORTE 0 », passages de l'épinglage
sm --fermer "fin"
```
Le pilote automatique (Mac muet 5 min après l'ouverture) lance la même commande (`AUTO_SCRIPT`). L'épinglage n'est ajouté
qu'après une porte 0 finie (balayage sorti sans erreur et chaque configuration close : `charge/porte0_close.py`) ; sinon
le script s'arrête (code 3) et se relance pour reprendre la porte 0. Les verdicts :
`seance/resume.txt` (partie « PORTE 0 ») et la ligne « alterne » de `seance/atelier/resultats.jsonl` (bilan de l'épinglage).

## 7. Avant de louer
- Suite complète verte (`charge/tests/test_*.py`) et les trois répétitions à sec, une à la fois :
  `/bin/bash pod/x30-26b-a-sec.sh`, `X30_A_SEC_SGLANG=1 /bin/bash pod/x30-26b-a-sec.sh` et
  `X30_A_SEC_PORTE0=1 /bin/bash pod/x30-26b-a-sec.sh` (la location commune de bout en bout : tranche du vrai enregistrement,
  vrai tokenizer de Gemma, faux dépôts aux gabarits réels, conversion et contrôle réels, candidats servis par le faux vLLM,
  puis la grille de l'épinglage ajoutée après la porte 0 et arrêtée sur un contrôle écrit avant : ses passages ne se
  répètent pas à sec, ni crochet de la jonction dans le faux vLLM ni température dans le faux nvidia-smi).
- Le crédit Vast (≥ 11,2 $ ; 13,42 $ le 20/11).

## 8. Risques premiers
1. **Le démarrage de vLLM sur ces hybrides** (jamais servis ici) : MPS avec l'ancien runner et Mamba, graphes, mémoire ;
   un échec saute la configuration, le reste continue (≈ 4 min perdues).
2. **Le recoupement par transformers** peut révéler un écart de rendu jinja2 (espaces, `tojson`) : le candidat est alors
   déclaré indisponible ; à corriger hors séance (le Mac n'a pas transformers).
3. **Le cache de préfixe des hybrides** (§ 2) peut rendre la comparaison défavorable aux candidats pour une raison
   d'infrastructure, pas de modèle ; le journal de l'essai le chiffre (jetons relus du cache).
4. **La machine** : une H100 plus lente que celle du 20/11 (le témoin du 26B le dit) ; l'ouverture plus longue que 20 min
   (téléchargements) mange le temps de la suite T E de l'épinglage d'abord, la fermeture à 7 $ protège le budget.
5. **L'épinglage** : ses propres risques et arrêts sont dans `banc/epinglage-jonction-20-11.md` § 7-8 (premier témoin sans
   falaise : arrêt après un passage, ≈ 25 min ; crochet en panne ou contrôle raté : arrêt).
