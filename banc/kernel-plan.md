# L'escalier des optimisations et le kernel maison, préparés à fond (ticket E3, version 18)

> Écrit le 08/11/2026 par la session E3, sans rien louer (0 $). À relire de façon adverse avant toute dépense (Fable, `claude-fable-5-1`).
> Chaque chiffre porte une étiquette : **[S]** lu dans une source primaire (lien et version en section 9), **[C]** calculé ici (le calcul est écrit, et refait par `outils/modele_capacite.py`), **[H]** hypothèse (à remplacer par une mesure, et dit où). « Déduit » veut dire [C] à partir de [S].
> Tous les calculs de ce document se refont avec `python3 outils/modele_capacite.py` ; ceux qui sont cités sont vérifiés par `python3 -m unittest outils/test_modele_capacite.py -v`.

## 0. En une page

> **Version 15, 10/11 : protocole v7 proposé au gel, et la voie du kernel (section 2.14).**
> - **Les 75 tokens recalculés par le MTP viennent d'un réglage, pas d'un kernel.** vLLM jette le dernier bloc du cache du préfixe pour les brouillons « à la EAGLE », ce dont la tête MTP de Gemma, qui ne fait que lire le cache de la cible, n'a pas besoin. `"disable_eagle_block_drop": true` le garde : prédit ×1,12, soit environ 13 100 clients/h.
> - **Le kernel maison qui vaut l'enveloppe** : des pages de 32 dans le noyau FA4 SM90 FP8 des têtes de 512, dont les pages de 64 imposent la granularité de 128. Prédit ×1,11 à ×1,13. Plan K0 à K4, environ 19 $, tout sur H100.
>
> **Version 14, 10/11 : MTP et agent allégé mesurés, ce qui reste, et le plan de fin (section 2.13).**
> - **Les 10 désaccords francs du MTP ne sont pas des défauts.** Le moteur servi, sans MTP, s'écarte autant du rejeu hors ligne (6 francs contre 7). Quatre tombent là où le témoin d'ordre bifurque lui aussi. Le seul qui change un fait (un identifiant de plan) donne raison au MTP. La règle est corrigée : on juge contre le bras de référence, et le verdict devient « comme la référence ». Il reste une mesure : les 90 tâches au calme avec le MTP.
> - **L'agent allégé retire des appels, pas du décodage** (autant de tokens générés par conversation). Il déborde donc seul et passe avec le MTP.
> - **À 11 667 clients/h, on est à 29 % de la limite physique (39 852).** Restent la cause des 75 tokens recalculés par le MTP (×1,14) et un « FP8 réparé », kernel de l'enveloppe (×1,10).
> - **Plan de fin** : une séance de repérage (qualité du MTP, bras témoin, W3), le gel, puis la campagne officielle sur deux machines (référence et configuration finale, tâches de test) : environ 5 h et 35 $.
>
> **Version 13, 10/11 : recalage sur la séance « plafond 64 » (section 2.12).** Moteur mesuré 6 455, prédit 6 454. **Le FP8 du cache perd 13 %** pour trois raisons lues dans les journaux : le cache du préfixe passe à des blocs de 128 tokens (+50 tokens recalculés par appel, −7 %), vLLM mélange FA3 et FA4 en FP8 (1,1 fois le temps du BF16 pour deux fois moins d'octets) et le préremplissage des têtes de 256 ralentit. **Le MTP recalcule 121 tokens de plus par appel** et plafonne vers 19 appels par seconde : 185/min ne pouvait pas tenir. **Prédit, sans FP8, à 64 séquences** : MTP 9 674 (×1,50), à jouer à 130, 145, 160/min ; agent allégé 9 737 (×1,51), à 135, 150, 165 ; les deux ensemble 12 706 (×1,97), à 175, 190, 210. Séance suivante : environ 5 h, environ 20 $.
>
> **Version 12, 10/11 : au-delà du plan, l'agent qui travaille moins et les poids en 4 bits (section 2.11).** Mesuré sur nos journaux : 7,25 appels par conversation, presque jamais deux outils à la fois, 367 tokens de résultats d'outils par conversation, dont 38 % pour `lister_operations`. **Le premier levier est l'agent** : le code chaîne la vérification d'identité avec la fiche et la liste du motif, et les réponses d'outils sont raccourcies : **×1,30** après le FP8 et le MTP (environ 16 900 clients/h), et un tour 27 % plus court. La spécification pour E1 est en 2.11 (2). **Les poids en 4 bits** : le W4A16 QAT de Google (`google/gemma-4-31B-it-qat-w4a16-ct`) **perd** après le MTP (×0,80, activations BF16 au préremplissage) ; un W4A8 FP8 ferait ×1,10, mais aucun n'est publié pour Gemma 4. **L'INT4 du cache retombe à ×1,00 à ×1,19** : la marche FP8 a montré que moitié moins d'octets ne fait pas gagner de temps.
>
> **Version 11, 10/11 : recalage sur les marches 5 à 7 (section 2.10).** Base mesurée 5 945 clients/h (ma v9 pour 400 Gio : 6 549 ; l'écart est la file d'attente du lot, qui part dès 24 à 27 séquences sur 32). Le FP8 ne fait gagner que de la place, pas de temps ; le MTP accepte 3,47 tokens par pas, mais son pas coûte 1,9 fois un pas simple. **Prédit sur le plafond relevé à 64** : base 6 545, FP8 6 738, MTP 13 316 (12 315 à 14 943), à jouer à 185, 200, 222/min. **L'accord glouton de 66,5 % est attendu** : la vérification gloutonne de vLLM est exacte, et le FP8 seul ne rend que 64,2 % de réponses identiques au BF16. La preuve se fait par rejeu forcé des tokens du MTP sous le FP8 (`vers-rejeu`, `marges`). **La marche « moteur » a buté sur un cache de compilation périmé, pas sur Gemma** : à rejouer cache vidé ; la marche de remplacement est abandonnée.
>
> **Version 10, 10/11 : compresser le cache de Gemma au-delà du FP8 (section 2.9), préparée à sec.** Après les marches 5 à 7, la carte passe 60 % de son temps à préremplir : le cache n'est plus qu'environ 15 % du temps, et les compressions valent 4 à 18 %. **Classement :**
> - **lever `--max-num-seqs 32` (×1,24, un argument)** ;
> - **`int4_per_token_head`** (×1,16, un argument, mais seulement si Triton préremplit aussi vite que FA3/FA4 ; ×1,06 s'il est 10 % plus lent) ;
> - **INT4 sur les seules couches glissantes, FP8 gardé sur les pleines** (×1,18, petit greffon sans kernel, candidat de l'enveloppe kernel).
>
> Écartés par la source : K = V rangé une fois (exact, mais ×1,04 pour 2 à 4 jours de kernel), TurboQuant (plus lent que le FP8 sur H100, pas de fenêtre glissante, têtes de 512 non prises en charge), l'éviction de tokens (τ²-retail 53,5 → 8,8 à 50,9 selon AgentKV ; SCBench multi-tours 48,7 → 21), le partage entre couches et la compression apprise (entraînement). **Mise en garde pour la marche FP8** : vLLM signale un préremplissage plus lent en FP8 pour les têtes de 256 sous 7 000 tokens, ce qui est notre cas (×1,31 au lieu de ×1,34 si +8 %) ; et sauter les couches glissantes, comme le conseille son blog pour les hybrides, annulerait la marche.
>
> **Version 9, 09/11 au soir : le modèle recalé sur les marches 1 à 4 (section 2.8).** Mesuré : référence 1 657, hôte ×1,72, gabarit au moins ×2,17, cumul (400 Gio) au moins ×2,39. **L'hôte fait moins que prévu surtout par la rotation de son cache à 200 Gio** (238 000 tokens, renouvelés en ~55 s à 53/min pour des écarts de 31,6 s : 8 à 23 % des tours perdus), pas par le PCIe ; le connecteur simple ne coûte que ~7 %. **Le gabarit fait mieux surtout parce que lire le cache coûte moitié moins que supposé** (k_att 0,8) et que l'historique d'un tour fait 800 tokens, pas 1 066. **Base de la séance suivante : 6 041 clients/h (4 803 à 6 737), soit 101/min ; à jouer à 86, 96, 111/min** ; puis moteur 6 346, FP8 9 089, MTP 13 731 (au plafond de 32 séquences). Le connecteur natif n'est pas une marche (+9 % [H]).
>
> **Version 7, 09/11 : les marches suivantes de Gemma préparées à sec (section 2.7)**, sur la base attendue des marches 1 à 4 (4 991 clients/h, préremplissage 12 %). **Ordre : moteur `"video":0` (×1,05, mesuré au banc de santé ; il lève la limite de 2 496 tokens par lot), puis cache FP8 (×1,60 ; FA3 pour les couches glissantes avec requête quantifiée, FA4 SM90 à pages de 64 pour les pleines, échelles à 1,0), puis MTP (×1,78 après le FP8, acceptation supposée [H])** : de 4 991 à 14 930 clients/h. Sans FP8, le MTP fait déborder les 200 Gio du CPU. Prédictions recalables sur la base mesurée (`predire_v7`). Séance : environ 4 h 30, 18 $.
>
> **Version 6, 09/11 au soir : le modèle recalé sur le repérage (section 2.6).** La prédiction de la version 5 était trop haute de 27 %. Presque toute l'erreur vient du cache entre deux tours : vLLM réécrit ses blocs libres en 5,5 s, alors qu'un client revient en 31,6 s. Il garde donc ~2 % des caches, et non 55 %. Le modèle retrouve le palier de 33/min à 3 % près, et décroche à 41/min comme la mesure. **Référence recalée : 1 789 clients/h (1 588 à 2 032)**, à encadrer à 24 et 28 clients/min. **Les deux marches qui attaquent le recalcul : cache sur l'hôte ×2,03 (`--kv-offloading-size 400 --kv-offloading-backend native`), gabarit ×1,91, les deux ×2,79.** Séance ordonnée en 2.6 : environ 3 h 25, 11,50 $. Le tableau 3.0 (version 5) est dépassé pour ces deux marches.
>
> **Version 5, 09/11 : les mesures de l'essai rapide sur H100, et Gemma 4 31B retenu.** k_dec = 1,72 et k_pre = 2,07 mesurés pour Gemma (section 2.5) ; prédiction de la référence de Gemma, écrite avant la séance : **2 461 clients/h** (de 2 277 à 3 024), à jouer à 33, 41 et 49 clients par minute ; l'escalier de Gemma remis en ordre (section 3.0), avec le gabarit (×1,60) et le MTP (×1,61, acceptation supposée) en tête. Le moteur d'attention de Gemma est le composite TRITON_FLASH_ATTN, qui passe le texte à FA4 (section 2.5).
>
> **Version 4, 08/11 tard : la marche n°1 préparée à sec (section 3.2), et la forme remesurée** avec le règlement actuel du dépôt (3 354 tokens chez Mistral) et les gabarits réellement servis, sur 10 conversations rendues par les vrais tokenizers (`pod/verifier_gabarit.py`). Les chiffres de tête ci-dessous sont ceux de la version 4 ; ceux des sous-sections 3.3 à 3.9 restent ceux des versions 2 et 3 (forme `FORMES_BANC_V2`, écart de quelques pour cent).
>
> **Version 3, 08/11 au soir : la relecture adverse de Fable intégrée (section 10), sur le banc mesuré par E1.** La version 1 (hypothèses de E0, commit `a7a097e`) a été relue par Fable ; la version 2 (`735e9a5`) l'a reparamétrée sur la vraie forme ; celle-ci sépare les efficacités du décodage (KB1) et corrige le plan du kernel. Chaque prédiction est donnée **au centre** (lecture des poids k_dec 2,5, lecture du cache k_att 1,6, préremplissage k_pre 3,3) **et sur 8 coins** (k_dec 1,25 ou 2,5 ; k_att 1,2 ou 2,5 ; k_pre 1,5 ou 3,3), sources en section 2.1.

1. **Le vrai règlement est petit : le préfixe partagé fait 3 452 tokens chez Mistral, 3 545 chez Gemma** [S, nos données, version 4]. Tout le reste du premier appel (bloc session, 17 schémas d'outils, premier message : environ 2 700 tokens) est propre à chaque conversation, parce que les gabarits de chat rangent les outils **après** le bloc client.
2. **La plus grosse marche sur le vrai banc est « le gabarit qui fige les outils dans le préfixe »** (proposée par E1) :
   - **Mistral : ×4,03 au centre, ×2,19 à ×4,57 sur les 8 coins** (de 2 677 à 10 792 clients/h au centre). Le pire coin du gabarit bat le meilleur coin de toutes les autres marches : le classement ne dépend pas des efficacités inconnues.
   - Deux effets : le gabarit officiel de Mistral replace les outils avant le dernier message du client et fait **recalculer 2 972 tokens au premier appel de chaque tour suivant, dont 2 943 en plus du neuf** (rendu des 10 conversations ; 29 tokens après la marche, le neuf seul) ; et une fois figés dans le préfixe, les 2 592 tokens d'outils ne sont plus préremplis à chaque conversation. **Préparée et prouvée à sec** (section 3.2) : greffon vLLM pour Mistral, gabarit Jinja pour Gemma, répétition `bash pod/a-sec-gabarit.sh` réussie.
   - **Gemma : ×1,95 (×1,55 à ×2,12)**, devant le cache gardé sur l'hôte (×1,66, de ×1,35 à ×1,77) et le cache FP8 (×1,38). Les fourchettes se recouvrent : chez Gemma, le classement n'est sûr qu'au centre.
   - Sur la sensibilité, chez Mistral, elle reste la plus grosse marche seule jusqu'à 36 000 tokens (×2,3). Chez Gemma à 36 000 tokens, le cache FP8 la rejoint (×1,60 contre ×1,56).
3. **La raison : sur notre forme, la carte passe 40 à 75 % de son temps à préremplir, pas à décoder** [C]. Une conversation génère 330 tokens, mais en fait préremplir 10 568 avec le gabarit officiel de Mistral, et 915 une fois les outils figés (mesuré sur 10 conversations). L'efficacité du préremplissage sur H100 (k_pre) est l'inconnue n°1 : **première mesure à greffer sur la première séance H100.**
4. **Le kernel de préfixe partagé, à 3 000 tokens de règlement, n'a pas de place assurée dans l'escalier** (section 3.8) :
   - seul, il vaut ×1,09 chez Mistral (×1,06 à ×1,23) et ×1,03 chez Gemma ;
   - **après le gabarit**, le préfixe passe à 6 044 tokens et le kernel vaut ×1,65 (×1,42 à ×2,79) si aucune relecture n'est servie par le cache L2, mais seulement ×1,27 (×1,21 au pire coin) si le L2 en sert la moitié. Or ce préfixe pèse 25 Mo par couche en BF16 (12 Mo en FP8) : il **tient** dans les 50 Mo du L2 ;
   - il **retrouve une place solide à partir d'environ 9 500 tokens de règlement** (3 fois le naturel) avec un cache BF16 : le préfixe d'une couche y dépasse 50 Mo et le gain reste au-dessus de ×1,3 même au pire coin avec la moitié des relectures servie par le L2. Avec un cache FP8, il faut environ 21 700 tokens (7 fois) pour déborder du L2 ;
   - chez Gemma, il ne dépasse ×1,3 de façon sûre nulle part dans la sensibilité.
   - Le point d'arrêt n°1 (environ 1,60 $, L4 et H100) tranche ; au règlement naturel, la prédiction écrite d'avance est qu'il arrêtera la ligne du kernel.
5. **Le premier « kernel maison » n'a toujours pas besoin d'un nouveau kernel** : vLLM 0.32.0 a retiré l'attention en cascade le 12/10/2026 (PR #61126) [S], mais FlashAttention 3 rend le log-sum-exp et `merge_attn_states` est livré dans `vllm/v1/attention/ops/` [S]. On commence par un greffon (`register_backend`) qui réassemble ces pièces, avec une stratégie écrite pour les graphes CUDA (section 4.2).
6. **Le kernel géant reste écarté** (gain de 2 à 6 %, rien de publié pour notre taille de modèle), et **le préchargement reste inutile** (11 à 21 ms de rechargement pour 10 s de budget).
7. **La limite physique**, sur la vraie forme : 72 000 clients/h pour Mistral (**corrigé le 11/11 : 95 993** ; 72 000 était la borne haute de la recherche du modèle, voir `modele_capacite.py`, v17), 45 411 pour Gemma, au règlement naturel [C]. La référence prédite est à **3 à 12 %** de la limite selon les coins ; tout l'escalier cumulé mène à environ 30 à 48 % [C]. Repères publiés : 83 à 90 % de la bande passante pour un kernel d'attention seul, et au moins 27 % du calcul crête pour MLPerf Llama-2-70B sur H100 [S, C] (section 2.4).
8. **Le plan du kernel coûte 8,30 $ jusqu'à la marche faite, 21,70 $ avec Triton** (28 $ avec 30 % de marge). La version CUDA (K5) **sort de l'enveloppe** : elle exigerait un nouveau oui écrit d'Amir (KI5).
9. **L'équivalence numérique se prouve au décodage forcé** (`trace_decode_token_ids` de vLLM 0.32.0) pour le kernel. Ce mode refuse le décodage spéculatif, que l'on vérifie donc autrement (accord glouton token par token). Le seuil est le plus grand de trois bruits (section 5). La marche « gabarit », elle, change le prompt : elle passe avec astérisque et rejeu au calme.

## 1. Les chiffres de base

### 1.1 Les cartes [S]

| Carte | Bande passante | Calcul dense BF16 | Calcul dense FP8 | Mémoire | Lien vers le CPU |
|---|---|---|---|---|---|
| H100 SXM | 3,35 To/s (3 352 Go/s) | 989 TFLOPS | 1 979 TFLOPS | 80 Go HBM3 | PCIe Gen5, 128 Go/s dans les deux sens |
| H100 PCIe | 2,0 To/s (2 039 Go/s) | 756 TFLOPS | 1 513 TFLOPS | 80 Go HBM2e | PCIe Gen5 |
| L4 | 300 Go/s | 121 TFLOPS | 242 TFLOPS | 24 Go GDDR6 | PCIe Gen4 x16 |

- **Revérifié** : les 989 TFLOPS BF16 et 1 979 FP8 de la H100 SXM sont bien les valeurs **sans** parcimonie. La page produit affiche 1 979 et 3 958 avec la mention « with sparsity » ; le livre blanc Hopper V1.04 (tableau 3) donne 989,4 / 1 978,9 en dense. Contrôle fait dans les notes : 132 SM × 1,830 GHz × 4 096 FLOP par cycle et par SM = 989,4 TFLOPS ; 5 120 bits × 2 619 MHz × 2 / 8 = 3 352 Go/s.
- **Non lu** : la fiche PDF H100 elle-même (lien NVIDIA en erreur 403 le 08/11). Les valeurs viennent de la page produit, du livre blanc et de la fiche HGX, qui concordent.
- Les 756 TFLOPS BF16 de la H100 PCIe sont la valeur **dense** (fiche produit PB-11133-001_v02).
- **Mémoire vue par `nvidia-smi`** : L40S 46 068 Mio, mesuré le 19/10 (`mesures/manifeste-p1-nebius-2026-10-19.txt`) [S] ; H100 81 559 Mio [H] (valeur courante, à lire au manifeste de la première séance).
- **Débit utile vers le CPU** : 50 Go/s dans un sens entre H100 et CPU, 83,4 Go/s dans les deux sens, mesurés par IBM Research avec le connecteur de déchargement de vLLM (billet vLLM du 08/01/2026) [S] ; soit environ 80 % des 64 Go/s d'un sens du PCIe Gen5 x16. À remesurer sur notre pod, qui n'est pas leur machine.
- **Bande passante réellement atteignable** : aucune mesure primaire de type STREAM sur H100 SXM n'a été trouvée. Les mesures publiées sur Hopper plafonnent vers 89 à 91 % du pic (STREAM sur H800 PCIe : 91 % ; FlashMLA : 3 000 Go/s sur H800 SXM5) [S]. À mesurer sur notre pod (`nvbandwidth` ou une copie simple) : c'est le premier contrôle de santé.

### 1.2 Les deux modèles, lus dans leur `config.json` [S], et ce qu'on en tire [C]

Mistral Small 3.2 24B (`mistralai/Mistral-Small-3.2-24B-Instruct-2506`, révision `95a6d26`) : 40 couches, largeur 5 120, MLP 32 768, 32 têtes de requête, 8 têtes KV de dimension 128, pas de fenêtre glissante, vocabulaire 131 072, embeddings non liés. Total du dépôt : 24 011 361 280 paramètres en BF16.

Gemma 4 31B (`google/gemma-4-31B-it`, révision `842da37`) : **60 couches, dont 50 à fenêtre glissante de 1 024 tokens (16 têtes KV de dimension 256) et 10 à attention pleine (4 têtes KV de dimension 512, `attention_k_eq_v`)**, largeur 5 376, MLP 21 504, 32 têtes de requête, vocabulaire 262 144, embeddings liés. Total : 31 273 088 876 paramètres. Google publie aussi `google/gemma-4-31B-it-assistant` (469 millions de paramètres), une petite tête de prédiction de plusieurs tokens qui lit le cache du grand modèle [S], prise en charge par vLLM 0.32.0 (`gemma4_mtp`) [S].

Ce qu'on en déduit [C] (refait par `test_modele_capacite.py`, classe C) :

- **Poids lus à chaque pas de décodage.** vLLM avec `--quantization fp8` ne quantifie que les couches linéaires ; la tête de sortie reste en BF16 (`quantization/fp8.py`, `get_quant_method`) [S].
  - Mistral : 40 × (5 120 × 4 096 + 2 × 5 120 × 1 024 + 4 096 × 5 120 + 3 × 5 120 × 32 768) = 22 229 811 200 paramètres linéaires, soit 22,23 Go en FP8, plus 131 072 × 5 120 × 2 o = 1,34 Go de tête : **23,57 Go par pas, soit 7,04 ms à 3,35 To/s**.
  - Gemma : 29,29 Go en FP8 + 262 144 × 5 376 × 2 o = 2,82 Go de tête : **32,11 Go par pas, soit 9,6 ms**.
- **Cache KV par token, en BF16.**
  - Mistral : 40 × 2 × 8 × 128 × 2 o = **163 840 o** (160 Kio).
  - Gemma, couches pleines : 10 × 2 × 4 × 512 × 2 o = **81 920 o**. vLLM stocke K et V séparément même quand K = V (`gemma4.py` charge K « dans les deux emplacements ») [S].
  - Gemma, couches glissantes : 50 × 2 × 16 × 256 × 2 o = 819 200 o par token, mais seulement pour les 1 024 derniers tokens : **839 Mo par conversation**, quelle que soit sa longueur.
- **Ce que ça change.** Chez Gemma, le règlement n'est lu que par 10 couches sur 60. Une conversation ouverte garde en plus ses 839 Mo de fenêtre glissante, ce qui remplit la mémoire de la carte bien plus vite que chez Mistral.
- **Place du cache sur H100** [C, avec une hypothèse H] : 0,92 × 81 559 Mio − poids résidents − réserve. La réserve (activations, graphes CUDA) est tirée des mesures L40S : 0,92 × 46 068 Mio − poids − cache annoncé par vLLM, soit 2,64 Go pour Mistral (97 712 tokens, P1.1) et 3,47 Go pour Gemma (7,18 Gio, P0). C'est un calage, pas une validation. Résultat : **50,2 Go pour Mistral, 41,9 Go pour Gemma**.
- **Les moteurs d'attention vLLM** [S]. Sur H100, vLLM prend FlashAttention 3 pour une tête de dimension ≤ 256 (`fa_utils.py`) : c'est le cas de Mistral et des couches glissantes de Gemma. FlashAttention 3 ne dépasse pas 256 ; pour les couches pleines de Gemma (dimension 512), vLLM passe sur Hopper à FlashAttention 4, son chemin « SM90 », avec des blocs de 64 tokens si le cache est en FP8 (`fa_utils.py`) [S]. **À confirmer dans le journal de démarrage** (« Using FlashAttention version… »), car cela change le kernel de référence de Gemma.
- **Ce que la lecture contredit** : le protocole dit « en FP8 natif » (section 2). Les deux dépôts sont en BF16 ; c'est vLLM qui quantifie à la volée (`--quantization fp8`, `pod/servir-*.sh`). Des points de contrôle FP8 tout faits existent pour Mistral (`RedHatAI/Mistral-Small-3.2-24B-Instruct-2506-FP8`) [S], non comparés ici.

### 1.3 Notre forme de conversations [S, nos données]

> **Version 4** : le règlement du dépôt a grossi depuis ce comptage (3 354 tokens chez Mistral, 3 436 chez Gemma, commit `c2fde04` d'E1). Rendu avec les gabarits réellement servis, le préfixe partagé fait **3 452 tokens chez Mistral et 3 545 chez Gemma**, le premier appel 6 174 et 5 729, les outils 2 592 et 2 033, et Mistral recalcule **2 943 tokens en plus du neuf** par tour (section 3.2). Le dialogue ci-dessous (tours, appels, tokens neufs et générés, réflexion) ne change pas.

Sources : `banc/SPEC.md` et `banc/mesures-tokens/tokens.json` (E1, tokenizers seuls) ; l'essai à sec de E1 (Mistral Small 3.2 par API, robot GPT-6 Luna) dans `~/.cache/agent-sous-charge/essai-a-sec/`, fichiers `essai1` et `essai2`, **64 conversations notées** (l'orchestrateur en retient 60 après recomptage ; la forme n'en dépend pas) ; un rendu à deux tours fait en E3 avec les gabarits officiels (`~/.cache/agent-sous-charge/sources/e3-notes/deux_tours.py`, mistral_common 1.13.1, tekken v11). La mesure se refait par `mesurer_forme()` dans `outils/modele_capacite.py`, et un test vérifie qu'elle redonne les constantes du modèle.

**Le préfixe partagé.**
- Le message système contient, dans l'ordre, les consignes (70 tokens), le règlement (3 183 chez Mistral, 3 259 chez Gemma) et le bloc session du client (66 et 65). Les outils viennent ensuite.
- Rendu à deux tours : entre la fin du tour 1 et le début du tour 2, le cache garde **3 345 tokens chez Mistral**, c'est-à-dire le message système et rien d'autre.
- Le préfixe commun à **toutes** les conversations s'arrête avant le bloc session : 3 345 − 66 = **3 279 tokens chez Mistral** ; 3 426 − 65 = **3 361 chez Gemma** [C].

**Ce qui se recalcule.**
- **Mistral** : au tour 2, 2 728 tokens sont à préremplir alors que 45 seulement sont neufs. mistral_common v11 replace `[AVAILABLE_TOOLS]` avant le dernier message du client, donc tout ce qui suit l'ancienne position des outils est recalculé. Sur les 149 tours de l'essai qui suivent un premier tour, ce recalcul vaut **2 957 tokens par tour en moyenne** (médiane 2 878, maximum 4 183), pour 27 tokens vraiment neufs [C sur nos données].
- **Gemma** : les outils restent dans le tour système. Au tour 2, 54 tokens à préremplir : rien n'est recalculé.
- Dans un même tour, les deux gabarits gardent tout le cache d'un appel à l'autre (vérifié au rendu).

**La forme mesurée** (moyennes sur les 64 conversations, Mistral) :
- 3,33 tours du client qui appellent le modèle (médiane 3, p95 5, maximum 9) ;
- 2,29 appels par tour (médiane 2, p95 4, maximum 5 ; répartition : 1 appel 34 fois, 2 appels 114 fois, 3 appels 38 fois, 4 appels 24 fois, 5 appels 3 fois) ;
- premier appel : 5 988 tokens en médiane ;
- après, 132,9 tokens neufs par appel (27 pour un message du client, 190,5 pour un résultat d'outil) ;
- 43,3 tokens générés par appel (35,7 pour un appel d'outil, 53,0 pour un message) ;
- donc 7,6 appels et 330 tokens générés par conversation ; un contexte final de 7 194 tokens en moyenne (p95 8 099, maximum 10 050).
- **Réflexion du client** : la formule de G4 appliquée aux vrais messages (lecture de la réponse à 238 mots/min, frappe à 36 mots/min, pause de 3,5 s) donne **31,7 s entre deux tours** en moyenne (médiane 29,0, p95 63,1), et 48,2 s avant le premier message. Ce dernier temps passe avant l'arrivée de la conversation dans la carte, il ne compte donc pas dans sa durée de séjour.

**Ce qui en découle** [C] : la partie propre au client vaut 2 709 tokens au premier appel (5 988 − 3 279), et 3 381 en moyenne au décodage. Préremplis par conversation : 10 479 tokens avec le gabarit officiel de Mistral (2 709 + 6,6 × 132,9 + 2,33 × 2 957), 3 048 chez Gemma, et 1 017 (Mistral) ou 1 032 (Gemma) une fois les outils figés dans le préfixe.

**Gemma** [H] : on prend le même dialogue que Mistral (l'essai à sec n'a joué que Mistral), avec les comptes de tokens de Gemma pour le système et le premier appel : partie propre initiale de 2 167 tokens.

**Sensibilité du protocole** : le règlement à sa taille naturelle, puis 2 fois (préfixe de 6 462 tokens chez Mistral), 4 fois (12 828) et 36 000 tokens (36 096), en ajoutant de vraies règles. Le reste de la forme ne change pas.

## 2. Le modèle de capacité et la limite physique

### 2.1 Ce que le modèle calcule (I5)

Pour un débit de λ clients par seconde (`regime`, partie B de `outils/modele_capacite.py`) :

1. **Le pas de décodage** : t_pas = k_dec × (poids + préfixe + b × partie propre lue) / 3,35 To/s, ou le calcul s'il est plus long ; puis étiré de 1/(1 − ρ), où ρ est la part du temps de la carte prise par le préremplissage.
   - Sans kernel de préfixe partagé, chaque séquence relit le préfixe ; avec, il est lu une fois pour tout le lot.
   - Le paramètre `part_prefixe_hbm` dit quelle part des relectures va vraiment jusqu'à la mémoire (le reste est servi par le cache L2). Il vaut 1 par défaut, et il est **inconnu**.
2. **Le lot actif b**, par la loi de Little appliquée aux séquences en décodage : b = λ × 330 tokens générés par conversation × t_pas (point fixe).
3. **Le préremplissage par conversation** : la partie propre au premier appel (2 709 tokens chez Mistral : bloc session, outils, premier message), puis 132,9 tokens par appel suivant, plus, à chaque tour après le premier, les 2 957 tokens que le gabarit de Mistral fait recalculer (0 chez Gemma). Chaque tranche est comptée avec son attention face au contexte déjà écrit.
4. **Le tour** : 2,29 × (attente d'un pas + préremplissage du neuf + 43,3 × t_pas) + 1,29 × 300 ms d'outil, plus, en moyenne par tour, le recalcul imposé par le gabarit ou par un cache évincé (ou son rechargement depuis l'hôte).
5. **La mémoire** : conversations ouvertes = λ × durée de séjour (loi de Little), avec durée = 3,33 tours + 2,33 réflexions de 31,7 s ; s'il n'y a pas la place de garder leur cache, la part gardée baisse, et chaque tour perdu recalcule la partie propre.
6. **Le débit retenu** est le plus grand qui garde le tour sous 10 s (recherche par dichotomie), multiplié par un facteur p95/moyenne (1 par défaut, comme Fable ; à mesurer à la répétition à sec de E2).

**Trois efficacités séparées (KB1 de la relecture de Fable).** En version 1 et 2, un seul facteur k_dec multipliait tous les octets du pas, poids et cache confondus. Or il a été calé le 22/10 sur L40S, au lot de 4 et à 15 000 tokens, quand le cache ne faisait que 29 % des octets lus (4 × 15 000 × 163 840 o = 9,8 Go pour 24 Go de poids) [C] : il mesure surtout les petites multiplications de matrices et le coût fixe du pas, pas l'attention. Le pas s'écrit maintenant :

> t_mem = (k_dec × poids + k_att × cache lu) / 3,35 To/s, et le calcul du décodage a son facteur k_calc (par défaut k_pre, ce qui est pessimiste : KM5).

Les fourchettes et leurs sources :
- **k_dec (lecture des poids)** : de **1,25** (SGLang lit déjà environ 80 % de la bande passante pour Llama-2-13B au lot de 1 sur H100, d'après ForgeMegakernel, arXiv 2609.12379, tableau 2) [S] à **2,5** (notre calage L40S, la seule mesure à nous) [D]. Repère intermédiaire : 60 % de la bande passante à une conversation chez Databricks (k ≈ 1,7) [S].
- **k_att (lecture du cache)** : de **1,2** (FlashInfer, 83 à 85 % de la bande passante d'une H100 SXM au décodage, article MLSys 2025, figure 12) [S] à **2,5** (FlashAttention à 28 à 44 % au lot de 16 dans la figure 8 du même article, soit k = 2,3 à 3,6 ; et notre calage) [S, D]. Le centre, **1,6**, est une hypothèse [H] : à mesurer à K1 avec la variante (a), gratuitement.
- **k_pre (préremplissage)** : de **1,5** (FlashAttention 3 à 75 à 85 % du crête BF16 en préremplissage ; les multiplications FP8 un peu en dessous) [S] à **3,3** (l'hypothèse de E0 : 30 % du crête) [H].
- Le **centre** retenu pour les chiffres du plan : k_dec 2,5, k_att 1,6, k_pre 3,3. Les **8 coins** (`COINS` dans le code) donnent les fourchettes.

Rappel de Fable (I5) : le calage de k_dec reste circulaire. Rien ne dit qu'il vaut sur H100 ; d'où les fourchettes.

Les tests retrouvent les chiffres du 22/10 (k_dec = 2,52, contrôle à 120 conversations/h), le tableau 5.4 de la première relecture de Fable (pas de 37, 56, 93 et 169 ms aux lots de 4, 8, 16 et 32 ; 467, 617, 736 et 814 clients/h ; asymptote de 910), et tous les recalculs de l'annexe de sa relecture du plan (classe I : avec la forme de E0, `forme_e0`, et k_att séparé, par exemple 1 068 clients/h et ×1,87 pour k_att = 1,3).

### 2.2 La référence prédite sur H100 [C]

Clients par heure sous le seuil de 10 s, forme mesurée. Au centre (k_dec 2,5, k_att 1,6, k_pre 3,3), puis sur les 8 coins :

| Règlement | Mistral | Gemma |
|---|---|---|
| naturel (préfixe 3 452 / 3 545, version 4) | **2 677** (2 453 à 5 809) | **2 734** (2 509 à 5 371) |
| 2 fois | 2 324 (2 078 à 4 944) | 2 552 (2 321 à 4 920) |
| 4 fois | 1 839 (1 591 à 3 816) | 2 263 (2 029 à 4 223) |
| 36 000 tokens | 1 077 (887 à 2 149) | 1 698 (1 484 à 2 940) |

Les puces qui suivent, et les chiffres détaillés des sections 3.3 à 3.9, sont donnés au coin k_att = k_dec = 2,5 de la version 2 (vérifiés par la classe H des tests). Le centre et les 8 coins sont dans le tableau de classement de la section 3 (classe J).

- Au point central, Mistral au règlement naturel tourne avec un lot de 21 séquences et passe **62 % du temps de la carte à préremplir**. Le tour atteint le seuil parce que les pas de décodage sont étirés par les préremplissages intercalés, pas parce que le cache est gros.
- Chez Gemma, la référence ne garde que 52 % des caches entre deux tours (au naturel) : chaque conversation ouverte retient 839 Mo de fenêtre glissante. La mémoire est un goulot dès la référence.
- Les « environ 600 clients/h » de Fable (I5) supposaient un règlement de 36 000 tokens et 6 tours de 2 appels : ils ne valent plus. À 36 000 tokens, sur la vraie forme, on trouve 887.
- **L'écart du simple au double selon k_pre** (2 474 contre 4 247 chez Mistral, à k_dec fixé) montre que le préremplissage décide. C'est la première chose à mesurer sur H100. k_att, lui, ne fait bouger la référence que de 9 % au naturel (2 474 à 2 696 entre 2,5 et 1,6) : le cache pèse peu quand le règlement est court.

### 2.3 La limite physique de la section 9, en code [C]

Le protocole la définit ainsi : une carte parfaite qui lit poids et règlement une fois par pas, lit le reste du cache une fois par séquence, ne recalcule rien et tourne à 100 % de sa bande passante et de son calcul, avec le plus grand lot qui tient le seuil. `limite_physique` prend cette définition au mot :

- k_dec = k_pre = 1 ;
- préfixe lu une fois par pas ;
- les schémas d'outils, identiques pour tous, comptent comme une partie du préfixe partagé (une carte parfaite ne relit pas deux fois ce qui est identique) ;
- rien de recalculé : ni les outils déplacés par le gabarit, ni un cache perdu ;
- calcul et lecture mémoire qui se recouvrent : t_pas = max(octets / bande passante, calcul / (pic × (1 − ρ))) ;
- caches des conversations qui réfléchissent rangés dans la mémoire du CPU, et revenus à temps ;
- cache en FP8, puisque c'est une marche que le protocole permet (voir le trou n°2).

| | Règlement naturel | 4 fois | 36 000 tokens | Ce qui limite |
|---|---|---|---|---|
| **Mistral, la limite retenue** | **72 000 clients/h** (corrigé le 11/11 : 95 993 ; 72 000 était la borne de la recherche) | 72 000 | 53 149 | le calcul (préremplissage et décodage) |
| Mistral, cache BF16 | 72 000 | 72 000 | 53 149 | idem |
| Mistral, sans la mémoire du CPU | 60 982 | 52 817 | 41 474 | la mémoire de la carte |
| **Gemma, la limite retenue** | **45 419** | 44 984 | 43 960 | la mémoire de la carte : fenêtres glissantes des séquences actives (420 Mo chacune en FP8) |
| Gemma, cache BF16 | 22 590 | 22 154 | 21 130 | idem, 839 Mo par séquence active |

**Rendement de la référence** : 2 474 / 72 000 = **3,4 %** pour Mistral au naturel (jusqu'à 7,6 % avec k_dec et k_pre à 1,5) ; 2 529 / 45 419 = **5,6 %** pour Gemma (jusqu'à 11 %).

**Trois trous dans la définition du protocole**, à fermer avant le gel (proposition dans le ticket E3) :

1. **La mémoire de la carte** n'y figure pas. Or c'est elle qui limite Gemma, et Mistral dès qu'on interdit la mémoire du CPU. Proposition : une carte parfaite a droit à la mémoire du CPU de son pod, au débit du PCIe.
2. **La précision du cache** change la limite (×2 pour Gemma). Calculée en BF16, la limite pourrait être dépassée par une marche en FP8, et le rendement passerait 100 %. Proposition : une seule limite par modèle et par forme de conversations, calculée avec la précision la plus favorable que le protocole permet (cache FP8). La limite en BF16 est publiée à côté.
3. **Le calcul domine à la limite, et ce qu'on compte comme « partagé » doit être dit.** Le protocole parle de bande passante d'abord ; sur notre forme, la carte parfaite bute sur le calcul (Mistral) ou sur la mémoire (Gemma). Il faut publier les deux fractions, mémoire et calcul, comme MLPerf et NanoFlow. Et écrire que les schémas d'outils comptent dans le préfixe partagé de la limite : sinon la marche « gabarit » ferait passer le rendement au-dessus de 100 %.

### 2.4 Ce que les meilleurs atteignent en part de la limite [S, C]

- **Kernel d'attention au décodage, seul.**
  - FlashInfer : 83 à 85 % de la bande passante d'une H100 SXM (article MLSys 2025, figure 12) ; jusqu'à 73 % au lot de 16 (figure 8).
  - FlashMLA : 3 000 Go/s sur H800 SXM5, soit environ 90 % de 3,35 To/s.
- **FlashAttention 3, au préremplissage** : 740 TFLOPS en FP16, soit 75 % du crête (arXiv v2), et 840 TFLOPS en BF16, soit 85 % (version NeurIPS) ; environ 1,2 à 1,3 PFLOPS en FP8, soit 61 à 66 %.
- **De bout en bout, à une conversation** : 60 % de la bande passante sur 2 H100 (Databricks, octobre 2023 ; ni le modèle ni la précision ne sont donnés).
- **De bout en bout, en débit** : NanoFlow atteint 68,5 % du calcul optimal (Llama-2-70B, 8 A100), contre 22 % pour vLLM d'alors et 38 % pour TensorRT-LLM.
- **MLPerf Inference v5.0, Llama-2-70B en FP8 sur 8 H100 SXM (NVIDIA)** :
  - 31 307 tokens/s en mode hors ligne, soit 3 913 par carte ;
  - **27,3 % du calcul FP8 dense** en ne comptant que les tokens générés [C] : 3 913 × 137,95 GFLOP / 1 978,9 TFLOPS ;
  - jusqu'à environ 80 % si l'on compte l'entrée, dont la longueur moyenne n'est pas publiée [C] ;
  - en mode serveur (2 s pour le premier token, 200 ms par token), 99,4 % du hors-ligne : la latence ne coûte presque rien ;
  - en mode interactif (40 ms par token), 45 % du hors-ligne, soit 12 % du calcul.
- **Il n'y a aucun résultat H100 dans MLPerf v6.0 ni v6.1** [S]. Le seul résultat sur une seule H100 est Llama-3.1-8B par Red Hat avec vLLM 0.10.0 (v5.1) : 5 777 tokens/s hors ligne.

**Lecture pour la vidéo** [C] : une référence à 2 à 8 % de la limite, puis environ 30 à 46 % après tout l'escalier (Mistral 29 114 / 72 000 = 40 % au naturel, 16 126 / 53 149 = 30 % à 36 000 tokens ; Gemma 20 932 / 45 419 = 46 %), serait du niveau des systèmes publiés sous contrainte de latence. 100 % est hors d'atteinte : même un kernel seul plafonne vers 85 à 90 % de la bande passante.

### 2.5 Ce que la H100 a mesuré le 09/11, et la prédiction de la référence de Gemma (version 5)

Source : l'essai rapide `essai-h100-20261109-0657` (`mesures/essai-h100-09-11.md` ; données brutes dans `~/.cache/agent-sous-charge/seances/essai-h100-20261109-0657/`). H100 SXM 80 Go à 700 W (81 559 Mio au manifeste), vLLM 0.32.0, poids FP8 quantifiés à la volée, cache BF16, gabarit officiel. **Gemma 4 31B est retenu** (19/20 au calme). Tout ce qui suit est [S, nos données] ou calculé dessus ; les fonctions sont dans `outils/modele_capacite.py` (`MESURES_H100`, `k_pre_depuis_sante`, `k_dec_depuis_palier_zero`, `FORMES_H100`), vérifiées par la classe K des tests.

**k_dec, la lecture des poids au décodage, au palier zéro** (2 conversations à la fois, `gemma/calme/journal.jsonl`) :
- Gemma : 138 appels, lot moyen de 1,42 séquence (chevauchement des décodages), contexte médian de 6 184 tokens ; **17,3 ms par token** au médian.
  - Le temps idéal d'un pas vaut 32,11 Go / 3,35 To/s = 9,58 ms de poids, plus 0,40 ms de cache par séquence.
  - Donc k_dec = (temps par token − k_att × cache lu × lot) / poids idéaux, soit **1,72** au médian (1,74 avec k_att = 1,2, 1,68 avec 2,5 : le cache ne pèse presque rien à ce lot ; quartiles 1,28 à 1,92).
- Mistral, pour contrôle : 145 appels, lot de 1,22, 9,8 ms par token ; **k_dec = 1,31**.
- L'écart entre les deux modèles (1,72 contre 1,31) ne vient pas de l'attention, qui pèse 4 % du pas à ce lot. Il vient du chemin des poids : 60 couches au lieu de 40, et une tête de sortie de 2,8 Go en BF16.

**k_pre, le préremplissage, tiré du banc de santé** (`vllm bench serve`, 1,948 requête/s, 3 013 tokens neufs et 200 générés par requête, temps par token moyen 40,7 ms) :
- Loi de Little : lot = 1,948 × 199 × 0,0407 = **15,8 séquences** en décodage. Le journal de vLLM affiche 16 à 21 requêtes en cours.
- Pas mémoire : (1,72 × 32,11 Go + k_att × 15,8 × 1,094 Go) / 3,35 To/s, où 1,094 Go = 1 024 × 819 200 o de fenêtre glissante + 3 113 × 81 920 o de couches pleines. Cela fait 24,7 ms avec k_att = 1,6.
- Le pas réel est étiré par les préremplissages intercalés : 40,7 = 24,7 / (1 − ρ), donc ρ = 0,393, la part de la carte prise par le préremplissage.
- ρ = λ × k_pre × préremplissage idéal de 3 013 tokens (97,4 ms : 89,2 de couches linéaires, 3,0 d'attention pleine, 5,1 d'attention glissante). Donc **k_pre = 0,393 / (1,948 × 0,0974) = 2,07**.
- Le banc ne fixe que la somme : k_att = 1,2 donne k_pre = 2,34 ; k_att = 2,5 donne 1,47. Mistral, pour contrôle : k_pre = 2,43 (de 2,04 à 2,60).
- k_att ne peut pas être séparé avec ces mesures : c'est l'étape K1 du kernel qui le donnera. On garde son centre à 1,6, avec le k_pre qui lui répond.

**Deux faits que le modèle ignorait** :
1. **Une latence fixe d'environ 0,23 s par appel, hors de la carte.** Le premier token arrive en 262 ms au médian pour 207 tokens neufs, dont environ 30 ms de préremplissage et de pas. Le reste ne dépend pas de la taille du prompt (régression : pente négative) : c'est le rendu du gabarit avec ses 17 outils, la tokenisation et l'aller-retour HTTP. Mistral : 0,39 s. C'est le **serveur d'API (le CPU)** ; sous charge, il peut devenir un goulot à lui seul (à surveiller au palier de rupture, sonde CPU d'E2).
2. **Le tour p95 vaut 2,0 fois le tour moyen** (6,00 s contre 3,00 s côté agent, au calme), parce que le nombre d'appels par tour va de 1 à 5. Le modèle supposait 1 (convention de Fable). Le seuil de 10 s au p95 veut donc dire **5 s de tour moyen**. Mistral : 1,75.

**La mémoire** : vLLM annonce 37,64 Gio de cache pour Gemma (78 093 « tokens » au sens de vLLM) et 45,37 Gio pour Mistral (297 328 tokens = 45,37 Gio / 163 840 o : exact).
- Le modèle de mémoire de Gemma se vérifie sur le banc de santé : 31 requêtes de 3 200 tokens × 1,10 Go (fenêtre glissante de 839 Mo + 3 200 × 81 920 o) = 34 Go, soit 84 % de 37,64 Gio. vLLM affichait 89,3 %.
- **Conséquence** : une séquence active de Gemma occupe environ 1 Go. Pas plus de 38 séquences ne peuvent décoder en même temps, quel que soit `--max-num-seqs` (1 024 par défaut sur H100 dans vLLM 0.32.0, `arg_utils.py`). Le modèle a désormais cette contrainte (`memoire_lot`).

**La forme des conversations de Gemma**, mesurée sur sa propre séance (20 conversations) :
- 3,30 tours, 2,09 appels par tour ;
- 206,6 tokens neufs et 56,8 générés par appel (Gemma est plus bavard que Mistral : 43,3) ;
- premier appel de 5 736 tokens, dont 3 520 servis par le cache (le préfixe partagé de 3 545, arrondi au bloc de 16) ;
- 1,20 outil par tour à 309 ms ;
- réflexion G4 de 35,1 s entre deux tours.
- **Le modèle retrouve le palier zéro** : à faible charge, il donne un tour moyen de 2,93 s et un pas de 16,6 ms, pour 3,00 s et 17,3 ms mesurés.

**Le moteur d'attention de Gemma : TRITON_FLASH_ATTN, et ce que ça veut dire** [S, code de vLLM 0.32.0] :
- **Ce n'est pas Triton pour nos requêtes.** `TRITON_FLASH_ATTN` (`vllm/v1/attention/backends/triton_flash_attn.py`) est un moteur **composite** : les requêtes avec une image (masque bidirectionnel) vont à Triton, les requêtes causales, donc tout notre texte, vont à FlashAttention (`MMPrefixAttentionRouting`). FlashAttention y est en version 4 pour toutes les couches : `Gemma4Config` (`model_executor/models/config.py`) pose `flash_attn_version = 4`, d'où la ligne du journal « Using FA4 for all layers to avoid mixed FA3/FA4 penalty ». Le journal montre la compilation des kernels `flash_fwd_sm90` de FA4 en CuTe DSL.
- **Pourquoi il est choisi.** Gemma 4 a une attention bidirectionnelle pour la vision (`use_bidirectional_attention: vision`). Le mode « préfixe multimodal » n'est coupé que si aucune entrée multimodale n'est possible (`config/model.py`, `_supports_multimodal_for_mm_prefix`, dont le commentaire cite justement « image=0 but video allowed »). Notre `servir-gemma.sh` coupe l'image et l'audio, **pas la vidéo**. Sur SM90 avec ce mode, `platforms/cuda.py` met `TRITON_FLASH_ATTN` en tête de liste.
- **Ce que ça coûte.** Le noyau de calcul est le même (FA4), mais le composite n'accepte les graphes CUDA complets que pour des lots de décodage à **un** token (`UNIFORM_SINGLE_TOKEN_DECODE`, `composite.py`). FlashAttention avec FA4 les accepte pour des lots uniformes de plusieurs tokens (`UNIFORM_BATCH`, `flash_attn.py`), ce que demande le décodage spéculatif. Pour le décodage ordinaire, aucune différence de graphes n'est attendue.
- **Comment en changer.** Il n'y a pas de variable d'environnement : `VLLM_ATTENTION_BACKEND` n'existe pas dans `envs.py` de 0.32.0.
  - `--limit-mm-per-prompt '{"image":0,"audio":0,"video":0}'` coupe le mode préfixe multimodal : vLLM prend alors FLASH_ATTN en FA4 (premier de la liste sans ce mode).
  - `--attention-backend FLASH_ATTN` le force directement (FA4 prend le préfixe multimodal, `supports_mm_prefix`).
  - `--attention-config.flash_attn_version 3` ne passe pas les couches de 512.
  - Avec un **cache FP8**, `Gemma4Config` choisit FA3 pour les couches glissantes (256) et FA4 pour les pleines (512), couche par couche.
- **Risque relevé dans le code** : la tête MTP de Gemma (`v1/spec_decode/gemma4.py`) recopie le moteur de la cible pour ses propres couches, parce que FLASH_ATTN « cannot handle KV-shared cache ». Si l'on passe à FLASH_ATTN et que l'on active MTP ensemble, il faut le vérifier au démarrage, sur le pod.

**La prédiction de la référence de Gemma, écrite avant la séance** [C] (centre : k_dec 1,72, k_att 1,6, k_pre 2,07, facteur p95 2,0, latence fixe 0,23 s, cache de 37,64 Gio ; coins : k_dec ± 10 %, k_att de 1,2 à 2,5 avec son k_pre, facteur p95 de 1,6 à 2,0) :
- **Limite de la référence : 2 461 clients/h** (de 2 277 à 3 024), là où le tour p95 atteint 10 s.
- À ce débit : lot de 8,9 séquences, tour moyen de 5,0 s, 33 % de la carte en préremplissage, et 55 % des caches gardés entre deux tours (la mémoire limite déjà).
- **Les 3 débits à jouer** (protocole §6, interpolation) : **33, 41 et 49 clients par minute** (1 970, 2 460 et 2 950 clients/h), soit 0,8, 1 et 1,2 fois la prédiction. Ils couvrent la fourchette.
- **Part de la limite physique** : 37 451 clients/h (carte parfaite, cache FP8 et mémoire du CPU, section 2.3), donc **6,6 %** ; 13 % de la limite en cache BF16 (18 623).
- **Le petit balayage** (protocole §10), 3 valeurs chacun, écrit d'avance :
  - `--max-num-seqs` ∈ {16, 32, 64} : **aucun effet prédit**. Le lot de la référence (8,9) est sous 16, et la mémoire plafonne de toute façon à environ 38 séquences.
  - `--max-num-batched-tokens` ∈ {2 048, 4 096, 8 192 (défaut)} : le modèle ne le voit pas. Un premier appel de Gemma apporte 2 191 tokens neufs. À 2 048, il est coupé en deux pas, ce qui raccourcit les pas les plus longs pour les autres conversations : on attend un effet sur la queue du tour, de ±5 % sur le débit au plus [H].
  - Neuf combinaisons, 5 minutes chacune au débit central : environ 45 minutes de carte.

### 2.6 Le recalage sur le repérage du 09/11 (version 6)

Source : le repérage `reperage-h100-20261109-0759` (`mesures/reperage-h100-09-11.md`). Escalier joué avec `--max-num-batched-tokens 4096 --max-num-seqs 32`, robot IA, patience de 30 s.
- **Le journal de l'escalier n'est pas perdu.** Il a été copié à 09:08 dans `~/.cache/agent-sous-charge/seances/reperage-h100-20261109-0759/escalier/journal.jsonl` (28 417 lignes, jusqu'à t = 1 864 s).
- Ses fenêtres des paliers 33 et 41 sont **complètes** : 1 095 et 1 143 tours. Le 41/min n'est donc pas « partiel » comme l'écrit la note de mesure.
- Tous les chiffres ci-dessous en sont tirés [S, nos données], par `lire_escalier()` (classe L des tests).

**Ce qui a été mesuré** :
- **33/min** :
  - tour moyen 5,36 s, p95 11,55 s (2,16 fois la moyenne), 2,08 appels par tour ;
  - 23 838 tokens d'entrée par seconde, dont 77,5 % servis par le cache, soit 5 361 neufs par seconde ;
  - lot de 8,4 séquences, cache KV occupé à 25 % (77 % au plus), 98 % de calcul, 575 W.
- **41/min** :
  - tour moyen 14,5 s, p95 30,0 s : c'est la patience des robots, donc un plafond, pas une mesure ;
  - le lot monte de 20,9 à 26,2 pendant la fenêtre, la file de 2,1 à 3,7, le cache de 59 % à 74 % ;
  - **le palier dérive : il n'a pas d'état stationnaire.**
- **Le fait décisif : 99,6 % des tours suivants ont perdu leur cache à 33/min** (99,9 % à 41/min). Ils sont servis par le cache au plus pour le préfixe partagé.
  - Cela fait 2 846 tokens neufs au premier appel d'un tour suivant, contre 253 pour un appel qui en suit un autre dans le même tour.
  - La survie dépend de l'écart : 11 % des caches gardés après moins de 15 s, 4 % entre 15 et 25 s, 1 % au-delà, 0 % après 50 s.
  - L'écart entre la fin d'un tour et l'appel suivant : médiane 31,6 s, p10 17,6 s, p90 48,5 s.
  - Au calme de l'essai (écarts de 2 s), 0 perte sur 46.

**Où la version 5 s'est trompée, chiffré** [C, `fourchette_h100` puis `fourchette_v6`] :

| Correction, dans cet ordre | Référence (clients/h) | Effet |
|---|---|---|
| Prédiction v5 | 2 461 | |
| Survie du cache entre deux tours : 71 % supposés, ~0 % mesuré | 1 712 | **−30 %** |
| k_pre en charge réelle : 1,8 au lieu de 2,07 | 1 888 | +10 % |
| Tour p95 = 2,1 fois le tour moyen au lieu de 2,0 | **1 789** | −5 % |

1. **Le préremplissage recalculé : c'est presque toute l'erreur.**
   - La version 5 supposait qu'un cache restait sur la carte tant que les conversations ouvertes tenaient dans la place : 37,64 Gio pour environ 37 conversations de 1,09 Go, d'où 55 % gardés à la référence (71 % à 33/min).
   - **Ce n'est pas ainsi que vLLM 0.32.0 fonctionne.** Un bloc libéré reste lisible par le cache de préfixe, mais il retourne dans la file des blocs libres. Les nouvelles allocations prennent le plus ancien d'abord (LRU) [S, `v1/core/block_pool.py`].
   - La vraie question est donc : **en combien de temps la place libre est-elle réécrite ?**
     - Place libre à 33/min : 37,64 Gio − préfixe (0,29 Go) − 7,6 séquences actives × 1,09 Go = **31,8 Go** [C].
     - Débit d'allocation : 6 458 tokens neufs par seconde (modèle ; 5 361 mesurés) × 901 120 octets par token, toutes couches comprises (50 glissantes × 16 têtes × 256 × 2 × 2 + 10 pleines × 4 × 512 × 2 × 2), soit **5,8 Go/s**.
     - La place libre est donc réécrite en **5,5 s**, contre **31,6 s** d'écart médian entre deux tours. Un cache survit si l'écart est plus court que la rotation. Avec une loi log-normale (σ = ln(48,5 / 17,6) / 2,56 = 0,40), **0 % survit**, contre ~2 % mesurés.
     - À l'intérieur d'un tour (écart de 2 à 3 s), 93 à 98 % survivent : 99 % mesurés.
   - Chaque tour suivant recalcule ainsi les ~3 100 tokens propres déjà écrits, soit 0,19 s de carte à k_pre 1,8 : environ 7 100 tokens de plus par conversation.
2. **k_pre en charge réelle : 1,8** (le banc de santé disait 2,07). Le préremplissage réel est mieux tranché (4 096 tokens par lot) que le profil fixe du banc. C'est la valeur qui retrouve le tour moyen à 33/min. Cela reste un ajustement, et non une mesure séparée : il pèse +10 %.
3. **La mémoire des conversations ouvertes pendant la réflexion n'est pas « gardée »** : le cache n'est occupé qu'à 25 % à 33/min. Ce qui manque, ce n'est pas la place : les blocs libres sont réécrits avant le retour du client. Le cache FP8 ne règle donc rien à lui seul. Il double la place libre, la rotation passe à ~11 s, encore loin de 31,6 s.
4. **Le facteur p95** passe de 2,0 au calme à 2,16 sous charge ; je prends 2,1.

**Le modèle recalé** (`cache_lru=True`, `RECALAGE_V6`, `regime_v6`, `debit_v6`), comparé aux mesures :
- **Tolérance retenue : 10 % sur le tour moyen et le tour p95 au palier tenu (33/min), et « instable » au palier qui dérive (41/min).** On ne peut pas exiger mieux d'un modèle stationnaire face à une seule fenêtre de 10 minutes. Le 41/min n'a pas de valeur stationnaire à retrouver, puisque son p95 est celui de la patience.
- 33/min : **tour moyen 5,33 s (5,36 mesurées, −0,5 %), p95 11,2 s (11,55, −3 %)** ; caches gardés entre deux tours 0 % (~2 %) ; lot 7,6 (8,4) ; cache touché 75 % (77,5 %).
- Tokens neufs : 6 458 par seconde contre 5 361 mesurés, **+20 %**. C'est le plus gros écart restant : le modèle recalcule toute la partie propre moyenne, alors qu'un tour suivant mesuré n'en recalcule que 2 846. Cet écart est compensé par k_pre, et noté comme tel.
- 41/min : **instable** (le lot en décodage ne tient plus dans le cache), comme le palier mesuré qui dérive. Le modèle décroche dès 35/min.
- Sans la rotation LRU, le même modèle garderait 71 % des caches à 33/min : c'est le test qui fixe l'erreur de la version 5.

**La référence recalée** [C] :
- **1 789 clients/h (29,8 par minute), de 1 588 à 2 032** (k_pre de 1,6 à 2,0, facteur p95 de 2,0 à 2,16).
- À ce débit : lot de 6,0, tour moyen de 4,8 s, 33 % de la carte en préremplissage, aucun cache gardé entre deux tours.
- **Les 2 débits à jouer sous la limite : 24 et 28 clients par minute** (1 440 et 1 680 par heure). Tour p95 prédit : **8,8 s et 9,6 s** (de 8,1 à 9,5 s et de 8,7 à 10,4 s sur les coins).
- Avec le 33/min déjà mesuré (11,6 s), ils encadrent les 10 s. 24 tient à tous les coins ; 28 est le point le plus proche de la limite qui tient au centre.
- Part de la limite physique (37 451) : 4,8 %.

**Les deux marches qui attaquent le recalcul, prédites avant la séance** [C, `gain_v6`, sur les 4 coins] :

| Marche | Gain | Débit sous le seuil | Ce qui change |
|---|---|---|---|
| (a) Cache gardé sur l'hôte (400 Gio) | **×2,03** (×1,96 à ×2,09) | 3 626 (3 308 à 4 069) | 100 % des caches retrouvés, neufs de 6 458 à 2 091 tokens/s à 33/min |
| (b) Gabarit, marche n°0 (préfixe de 3 545 à 5 578) | ×1,91 (×1,86 à ×1,96) | 3 421 (3 121 à 3 815) | 0 % gardés, mais le recalcul d'un tour suivant tombe de 3 100 à 1 070 tokens |
| (a) + (b) | **×2,79** (×2,64 à ×2,94) | 4 997 (4 669 à 5 467) | |

- **La plus forte : le cache sur l'hôte**, à tous les coins, mais de peu : son pire coin (×1,96) touche le meilleur du gabarit (×1,96).
- Le cumul (×2,79) est bien sous le produit (×3,88), parce que les deux marches attaquent le même recalcul. Une fois l'hôte en place, le gabarit n'économise plus que les 2 033 tokens d'outils du premier appel.
- La version 5 donnait l'inverse (gabarit ×1,60, hôte ×1,47), parce qu'elle croyait que la carte gardait déjà la moitié des caches.

**(a) Le cache gardé sur l'hôte dans vLLM 0.32.0, lu à la source** [S, `~/.cache/agent-sous-charge/sources/vllm-v0.32.0`] :
- **Le plus simple : `--kv-offloading-size 400 --kv-offloading-backend native`.**
  - `config/vllm.py` (`_post_init_kv_transfer_config`, l. 1105–1130) en fait `kv_connector = "OffloadingConnector"`, `kv_role = "kv_both"`, `cpu_bytes_to_use = 400 × 2^30`.
  - `native` est le défaut (`config/cache.py`, l. 272).
  - La forme longue, équivalente : `--kv-transfer-config '{"kv_connector":"OffloadingConnector","kv_role":"kv_both","kv_connector_extra_config":{"cpu_bytes_to_use":429496729600,"offload_prompt_only":true,"eviction_policy":"lru"}}'`.
- **Gemma est servi.** `OffloadingConnector` déclare `SupportsHMA` : le gestionnaire hybride reste actif, sans `--disable-hybrid-kv-cache-manager`. Pour les couches glissantes, il ne recharge que la fenêtre (`offloading/scheduler.py`, `load_window_size_in_chunks`).
- **Écriture au fil de l'eau.** Les blocs calculés partent vers le CPU dès qu'ils sont écrits (`_calc_num_offloadable_tokens`), pas à l'éviction.
  - Le lien porte donc les tokens neufs × 901 120 octets : 1,9 Go/s à 33/min, 3,8 Go/s à 66/min, soit 4 à 8 % des ~50 Go/s mesurés par vLLM (section 3.4).
  - Avec les rechargements, le modèle donne 5 à 11 % du lien.
- `offload_prompt_only = true` par défaut (`v1/kv_offload/base.py`, l. 620) : les ~57 tokens générés au dernier appel seront recalculés, ce qui est négligeable.
- L'éviction côté CPU suit `"lru"` par défaut (`cpu/spec.py`, l. 134 ; ou `"arc"`).
- **Le piège : la mémoire du CPU est un fichier de `/dev/shm`** (`v1/kv_offload/cpu/shared_offload_region.py` : `/dev/shm/vllm_offload_{engine_id}.mmap`), épinglé ensuite par `cudaHostRegister`.
  - Un conteneur Docker a souvent un `/dev/shm` de 64 Mo, et la taille de celui de Vast n'a pas été relevée ce matin [H].
  - Il faut donc **lire `df -B1 /dev/shm` avant de lancer**. Si la place est inférieure à 420 Gio, on prend `VLLM_USE_SIMPLE_KV_OFFLOAD=1` avec les mêmes options : `SimpleCPUOffloadConnector`, qui lui aussi déclare `SupportsHMA`, épingle sa mémoire hors de `/dev/shm` (`cuda_mem_ops.py`, sans l'arrondi à la puissance de 2 de PyTorch).
- **Taille.** La machine de ce matin avait 684 Gio de mémoire de conteneur (limite cgroup) et 26,9 vCPU. 400 Gio laissent environ 280 Gio à vLLM, aux robots et au banc.
  - La rotation sur le CPU dure alors 230 s à 33/min et 114 s à 66/min, bien plus que les 31,6 s de réflexion.
  - Prédiction par taille : **200 Gio ×1,92 ; 100 Gio ×1,12 seulement ; 50 Gio ×1,01**. Il faut au moins 200 Gio, sinon la marche ne vaut pas sa séance.
  - L'épinglage de 400 Gio peut allonger le démarrage de quelques minutes [H].
- Le CPU n'est pas attendu en goulot : les copies passent par le moteur DMA de la carte, pas par les vCPU.

**(b) La marche n°0 pour Gemma** : `pod/servir-gemma-outils-figes.sh` (gabarit `tool_chat_template_gemma4_outils_figes.jinja`, préparé à sec en section 3.2). Les 17 schémas d'outils passent entre le règlement et le bloc session, et le préfixe partagé passe de 3 545 à 5 578 tokens. Contrôle au démarrage : le premier appel doit être servi par le cache à 5 568 tokens (5 578 arrondis au bloc de 16).

**La séance, dans l'ordre, pour E2** (une seule location, H100 SXM, même type que ce matin, 2,367 $/h chez Vast) :
- **Partout** : `--max-num-batched-tokens 4096 --max-num-seqs 32 --enable-prompt-tokens-details`, le réglage retenu au balayage de ce matin. Robot IA, patience 30 s, chauffe de 240 à 600 s, stabilité 120 s, fenêtre de 600 s : environ 15 minutes par palier.
- **Arrêt dans une marche** : si un palier dérive ou dépasse 30 s au p95, on saute les paliers plus hauts de cette marche et on passe à la suivante.

| # | Service | Débits (clients/min) | Tour p95 prédit au centre |
|---|---|---|---|
| 0 | Installation, manifeste (`df -B1 /dev/shm` et `memory.max` en plus), poids | | |
| 1 | Référence : `servir-gemma.sh` + réglage ; banc de santé 3 min (comparaison avec ce matin) | **24, 28** | 8,8 s ; 9,6 s |
| 2 | (a) Hôte : idem + `--kv-offloading-size 400 --kv-offloading-backend native` (ou `VLLM_USE_SIMPLE_KV_OFFLOAD=1` si `/dev/shm` < 420 Gio ; marche sautée si la mémoire du conteneur est < 260 Gio) | **41, 53, 66** | 8,2 s ; 9,2 s ; 10,7 s |
| 3 | (b) Gabarit : `servir-gemma-outils-figes.sh` + réglage, sans hôte | **41, 49, 60** | 8,3 s ; 9,0 s ; 10,5 s |
| 4 | (a) + (b) : `servir-gemma-outils-figes.sh` + réglage + hôte | **66, 75, 90** | 8,7 s ; 9,3 s ; 10,7 s |

- **Pourquoi cet ordre** :
  - la référence d'abord, sur le service de ce matin, pour rattacher la nouvelle machine aux mesures ;
  - l'hôte ensuite, parce que c'est la marche la plus forte et la plus risquée au démarrage : un échec se voit tôt ;
  - le cumul en dernier, parce qu'il a besoin des deux.
- **À relever à chaque palier** :
  - la part des tours suivants servis par le cache au-delà du préfixe (attendu ~0 % en 1 et 3, ~100 % en 2 et 4) ;
  - le cache touché, les tokens neufs par seconde, le lot, la file, l'occupation du cache ;
  - en 2 et 4, les lignes du connecteur dans `vllm.log` ;
  - les vCPU et la mémoire de l'hôte (sonde d'E2).
- **Durée** : 15 minutes d'installation, 11 paliers × 15 minutes = 2 h 45, 4 démarrages et la santé, environ 25 minutes. Soit **environ 3 h 25, minuterie à 4 h**.
- **Coût** : Vast 8,10 $ (9,50 $ à la minuterie) ; robots environ 3,30 $ (0,00037 $ par conversation mesurés ce matin, environ 8 900 conversations). **Environ 11,50 $, plafond 13 $.**

### 2.7 Les marches suivantes de Gemma : moteur d'attention, cache FP8, MTP (version 7, préparées à sec)

Écrites pendant la séance des marches 1 à 4, **avant d'en connaître les résultats**. Code : `BASES_V7`, `MARCHES_V7`, `predire_v7`, `k_pre_pour`, `paliers_v7` (classe M des tests). Sources : `~/.cache/agent-sous-charge/sources/vllm-v0.32.0` [S].

**La base** est le cumul attendu de la séance en cours : gabarit, plus cache sur l'hôte à **200 Gio** (la taille jouée), plus `--max-num-batched-tokens 4096 --max-num-seqs 32`. Sur le modèle v6 [C], elle donne :
- **4 991 clients/h** ;
- lot de 17,3, 100 % des caches retrouvés, **12 % de la carte en préremplissage**.

Le préremplissage ne domine plus : c'est le décodage qui reste, et le décodage de Gemma est lourd. Chaque séquence relit 1,09 Go de cache par pas (fenêtres glissantes comprises), à côté de 32 Go de poids : au lot de 17, le cache pèse un tiers du pas.

**Les prédictions sont paramétrées par la base.** Quand la séance aura donné la base mesurée (en clients/h), `predire_v7("cumul", clients_h_mesures=…)` recale k_pre pour que le modèle passe par elle, puis recalcule chaque marche.
- Si la base mesurée dépasse ce que le modèle donne à k_pre = 1, la fonction refuse : on applique alors les gains relatifs ci-dessous.
- Si l'une des marches 1 à 4 a échoué, les bases `"hote"`, `"gabarit"` et `"reference"` sont prêtes. Les gains y changent beaucoup : voir plus bas.

#### (1) Le moteur d'attention : `"video":0`, une marche de réglage

- **Ce que ça change** [S] :
  - `--limit-mm-per-prompt '{"image":0,"audio":0,"video":0}'` met toutes les modalités à 0. vLLM passe en « text-only mode » (`config/model.py`, l. 941–955) : le mode préfixe multimodal est coupé, et `platforms/cuda.py` ne met plus `TRITON_FLASH_ATTN` en tête. vLLM prend `FLASH_ATTN`, en FA4 pour toutes les couches (`Gemma4Config`).
  - Équivalent : `--language-model-only` (`config/multimodal.py`, l. 304).
  - Le kernel des requêtes texte ne change pas : c'était déjà FA4, via le composite. Ce qui change, ce sont les graphes CUDA complets : `UNIFORM_BATCH` au lieu de `UNIFORM_SINGLE_TOKEN_DECODE`. Pour le décodage ordinaire, la différence est nulle ; pour le MTP, elle compte (plus bas).
- **La limite de 2 496 tokens par lot disparaît** [S] : `compute_mm_encoder_budget` (`v1/core/encoder_cache_manager.py`, l. 316–360) rend (0, 0) dès qu'aucune modalité n'est permise. La contrainte `max_tokens_per_mm_item ≤ max_num_batched_tokens` n'est alors plus vérifiée, et **`--max-num-batched-tokens 2048` devient possible**.
- **Gain prédit : ×1,05** (×1,05 à ×1,06 sur les coins), sur une hypothèse [H] : k_dec × 0,95, pour les graphes complets et la fin du routage. Plus, peut-être, un peu de place, si la tour de vision n'est plus chargée [H, non vérifié dans le code].
- Ce gain est **sous le bruit d'un palier** : on le mesure au banc de santé (3 minutes, profil fixe, débit à ±1 %), pas à l'escalier. Le banc se joue aussi avec `--max-num-batched-tokens 2048` contre 4096 : on attend ±5 % au plus sur la queue [H].
- **Équivalence** : le kernel est le même, donc on attend un écart de l'ordre du bruit de la référence au rejeu forcé (niveau 3, section 5). Marche sans astérisque.

#### (2) Le cache KV en FP8 : `--kv-cache-dtype fp8`, avec astérisque

**Ce que vLLM 0.32.0 fait pour Gemma 4** [S] :
- **Le choix du kernel couche par couche.** `Gemma4Config.verify_and_update_config` (`model_executor/models/config.py`, l. 228–290) le fait sur SM90 avec un cache FP8, quand le moteur n'est pas forcé. C'est vrai pour le moteur composite comme pour `FLASH_ATTN`, puisque le composite passe le texte à FlashAttention.
  - **Couches glissantes (tête 256) : FA3 en FP8.** FA3 impose une requête FP8 avec un cache FP8 : vLLM quantifie aussi la requête (`supports_quant_query_input`, `flash_attn.py`, l. 1150–1160).
  - **Couches pleines (tête 512) : FA4, avec un kernel SM90 qui garde la requête en BF16 et déquantifie K et V dans le kernel** (« FA4's SM90 FP8-KV path consumes native FP16/BF16 Q »). Ce kernel impose des pages de **64 tokens** au lieu de 16 (`_get_sm90_fa4_fp8_kv_block_size`, l. 296–322). Le cache du préfixe se coupe alors au multiple de 64 : 5 578 donnent 5 568 tokens servis, comme avant par hasard (87 × 64).
- **Les échelles.** Notre point de contrôle est en BF16, quantifié à la volée (`--quantization fp8`) : il ne porte aucune échelle de cache. vLLM met `k_scale = v_scale = 1,0` (`layers/attention/attention.py`, l. 136–153), et l'option `--calculate-kv-scales` n'existe plus en 0.32.0 [S].
  - Ce n'est pas fatal pour Gemma 4 : K et V sortent d'une RMSNorm (`k_norm`, `v_norm`), donc de l'ordre de 1, loin des ±448 du format e4m3 [C].
  - Mais aucune échelle n'est calibrée : c'est la première chose que le rejeu forcé jugera.
- **`attention_k_eq_v`** (les couches pleines n'ont pas de `v_proj`) ne réduit pas le cache dans vLLM. Les poids de K sont chargés dans les deux places, K et V, de `qkv_proj` (`gemma4.py`, l. 85–125, 421). K (avec `k_norm` et la rotation) et V (avec `v_norm`, sans rotation) sont donc calculés et rangés séparément.
  - Le FP8 s'applique aux deux.
  - Un kernel qui ne rangerait qu'une fois la projection commune gagnerait 40 960 octets par token sur 901 120, soit 4,5 % : à mettre au brouillard, pas maintenant.
- **Repli sans le kernel neuf de 512** : `--kv-cache-dtype-skip-layers` accepte des numéros de couche ou des types d'attention (`config/cache.py`, l. 166).
  - Garder les 10 couches pleines en BF16 laisse en FP8 les couches glissantes, qui font 91 % des octets par token.
  - On passe alors de 901 120 à 491 520 octets (−45 %, contre −50 % en tout FP8) [C]. Le gain est presque le même, sans les pages de 64 ni le kernel SM90 de déquantification.

**Gain prédit** [C, `predire_v7`] :
- **×1,60 seule sur la base (×1,57 à ×1,63 sur les coins)**, ×1,60 après le moteur (de 5 255 à 8 409 clients/h).
- Le mécanisme : la moitié des octets de cache lus à chaque pas ; un lot qui passe de 18 à 29 séquences ; la moitié des octets écrits vers l'hôte, donc une rotation deux fois plus lente sur les 200 Gio du CPU.
- **Sur une autre base, le gain change** :
  - hôte seul, ×1,45 ;
  - gabarit seul, ×1,36 (sans hôte, le FP8 ne sauve pas les caches entre deux tours : la rotation passe de 5,5 à environ 11 s, encore loin de 31,6 s) ;
  - référence, ×1,19.

**L'astérisque, par le rejeu forcé (protocole §8, plan section 5, niveau 3).** Le FP8 change les nombres : il ne passera pas le critère « aux arrondis près », et ce n'est pas ce qu'on lui demande. On mesure l'écart, on le publie, et la qualité tranche au calme.
1. **200 conversations de développement enregistrées au service de base**, avec les identifiants de tokens générés : il faut les enregistrer à la séance, puisqu'aucune conversation de Gemma n'est enregistrée aujourd'hui.
2. Chaque appel est rejoué en décodage forcé (`enable_trace_replay=True` au démarrage, `SamplingParams.trace_decode_token_ids`, `logprobs = 20`) :
   - une fois avec le cache BF16 de la base ;
   - une fois avec le cache FP8.
3. Mesures par token :
   - écart de log-probabilité du token forcé ;
   - divergence de Kullback-Leibler sur l'union des 20 meilleurs ;
   - accord sur le token le plus probable ;
   - premier désaccord en génération gloutonne.
4. Plancher : le bruit de la base elle-même, lot de 1 contre lot de 32, et deux passages.
5. Puis le rejeu au calme sur 90 tâches (descriptif), contre le plafond de perte cumulée de 3 points.

**L'outil de rejeu forcé n'existe pas encore dans le dépôt** : c'est une dépendance pour E2 (ou une session à part), hors de mes droits.

#### (3) Le décodage spéculatif par la tête MTP

**Les arguments exacts** [S, `docs/features/speculative_decoding/mtp.md`, `config/speculative.py`, l. 1019–1027 et 1360–1385] :
```
--speculative-config '{"method":"mtp","model":"google/gemma-4-31B-it-assistant","revision":"627c5ec1458b9086b841a91e0512fd31fd2fbbf1","num_speculative_tokens":3}'
```
- La révision est celle du dépôt Hugging Face au 09/11. Elle n'est pas soumise à accord : 469 518 596 paramètres BF16, un seul `model.safetensors` d'environ 0,94 Go [S, API Hugging Face].
- vLLM transforme `gemma4_assistant` en `gemma4_mtp` (`Gemma4MTPModel`, `n_predict = 1`).
- **La tête n'a pas de cache à elle** : ses 4 couches lisent le cache des dernières couches de la cible (`_setup_gemma4_kv_sharing`), et la place du cache ne change pas.
- Avec `num_speculative_tokens > 1`, vLLM prévient que la même couche tourne plusieurs fois, « which may result in lower acceptance rate ».

**Ce que coûte un brouillon** [C, depuis le `config.json` de la tête : 4 couches (3 glissantes, 1 pleine), largeur 1 024, MLP de 8 192, vocabulaire réduit par 2 048 centroïdes, 32 retenus] :
- environ 0,34 Go de poids lus par passe ;
- plus le cache des 4 couches de la cible : par séquence, 3 × 1 024 × 16 × 256 × 2 × 2 octets glissants + 6 000 × 4 × 512 × 2 × 2 pleins, soit environ 0,1 Go en BF16 et 0,05 Go en FP8.
- Au lot de 32 en FP8, c'est 1,9 Go par passe et 5,7 Go pour 3 tokens proposés, contre environ 70 Go effectifs pour un pas de la cible. Avec les lancements de 4 couches × 3, **le brouillon coûte de 8 à 20 % d'un pas : 12 % au centre** [C].

**L'acceptation sur nos dialogues** :
- **On ne peut pas l'estimer sur le Mac.** La tête prédit à partir des états cachés de la cible et de son cache, à chaque position. Il faut donc faire tourner Gemma 4 31B, soit 62 Go en BF16, sans CUDA. Et aucune conversation de Gemma n'est enregistrée avec ses tokens.
- C'est une **hypothèse [H] : 2,5 tokens par pas de la cible pour 3 proposés** (1,8 à 3,0), en génération gloutonne (température 0).
- Ce que d'autres ont mesuré sur Gemma 4 31B, sans vérification du détail de leurs mesures [S, communauté] :
  - 54,8 % d'acceptation avec 2 proposés sous vLLM (DGX Spark), soit environ 2,1 tokens par pas ;
  - une longueur acceptée médiane d'environ 3,0 pour 4 proposés sous SGLang ;
  - 70 à 85 % annoncés sur un banc communautaire (×3,34) ;
  - la fiche du modèle dit « jusqu'à 3 fois ».
- Nos appels mêlent du JSON d'outils (arguments recopiés du contexte : très prévisibles) et des phrases françaises courtes (56,8 tokens par appel). Le centre de 2,5 reste prudent.
- On le mesure à la séance par les compteurs de `/metrics` (tokens proposés et acceptés, et acceptation par position).

**Gain prédit** [C, `predire_v7`] :
- **×1,85 seul sur la base**, mais seulement si le CPU suit : sans FP8, la rotation des 200 Gio s'accélère, et **59 % des caches sont perdus** (garde de 0,41, tests M).
- **Après le moteur et le FP8 : ×1,78** (de 8 409 à 14 930 clients/h ; **×1,40 à ×1,93** selon l'acceptation et le coût du brouillon, de 11 813 à 16 257). Le lot bute sur `--max-num-seqs 32`.
  - Avec 64 : 16 613 (×1,98), mais le balayage du matin trouvait 64 moins bon que 32 au banc de santé (8,62 contre 9,78 requêtes/s) : on garde 32 et on le note.
- **La part du préremplissage, mesurée dominante ce matin, décide de tout** : le MTP n'accélère que le décodage.
  - Sur la référence, où le préremplissage prend 33 % de la carte : ×1,61.
  - Sur l'hôte seul (préremplissage 23 %, CPU saturé) : ×1,16.
  - Sur le gabarit seul : ×1,83.
  - Si la séance montre que le préremplissage reste au-dessus de 30 %, le MTP passe derrière.
- **Le piège des graphes CUDA** [S, `composite.py`, `flash_attn.py`] :
  - Le composite `TRITON_FLASH_ATTN` n'accepte les graphes complets que pour des lots de décodage à **un** token. Or un pas de vérification en porte 4 par séquence : l'attention retombe en graphes par morceaux (environ 120 lancements de plus par pas).
  - `FLASH_ATTN` en FA4 accepte `UNIFORM_BATCH`. **D'où le moteur avant le MTP.**
  - Le second risque est dans `gemma4.py` (l. 150–170) : le brouillon recopie le moteur **forcé** de la cible. Sans moteur forcé, il choisit le sien, et le commentaire du code dit que FLASH_ATTN « cannot handle KV-shared cache » dans le cas où la cible est en Triton.
  - Si le service refuse de démarrer, on relance avec `--attention-backend FLASH_ATTN` explicite : la cible et le brouillon ont alors le même moteur.
- **Le MTP avec le cache sur l'hôte** : le connecteur sait qu'il y a un brouillon. Sans groupe de cache propre au brouillon, il traite tout comme la cible (`offloading/scheduler.py`, l. 231–250). Au pire, un morceau de cache rechargé périmé baisse l'acceptation, jamais la justesse [S].
- **Équivalence** : exacte par construction, mais le rejeu forcé refuse le décodage spéculatif (`_validate_trace_replay`). On mesure donc l'**accord glouton token par token** : les 200 conversations générées avec et sans MTP, au même lot.

#### (4) L'ordre, et la séance pour E2

**Ordre : moteur, puis FP8, puis MTP.** Le profil prédit de la base (12 % de préremplissage, décodage lourd en lecture du cache) le justifie :
1. **Le moteur d'abord** : il ne coûte qu'un redémarrage, il fixe le moteur sous lequel les deux autres seront mesurés, et le MTP en a besoin pour ses graphes.
2. **Le FP8 ensuite** : c'est le gain le plus sûr (des octets, pas une acceptation supposée). Il est aussi la condition du MTP : sans lui, les 200 Gio du CPU ne suivent plus.
3. **Le MTP en dernier.** Tout l'escalier : **de 4 991 à 14 930 clients/h, ×2,99** (×2,8 à ×3,1 sur les coins k_pre et facteur p95), soit 40 % de la limite physique (37 451).

**La séance** (H100 SXM chez Vast, environ 2,367 $/h ; arguments communs : `servir-gemma-outils-figes.sh --max-num-batched-tokens 4096 --max-num-seqs 32 --enable-prompt-tokens-details --kv-offloading-size 200 --kv-offloading-backend native`, robot IA, patience 30 s, paliers de 15 minutes, arrêt de la marche au premier palier qui dérive) :

| # | Service (en plus des arguments communs) | Ce qu'on joue | Prédit (tour p95 au centre) |
|---|---|---|---|
| 0 | Installation, poids de Gemma et de la tête (0,94 Go), `df -B1 /dev/shm`, `memory.max` | | |
| 1 | Base | santé 3 min ; palier **79/min** ; **200 conversations de développement enregistrées** au calme (16 à la fois) ; rejeu forcé de référence et ses bruits (lot de 1 et lot de 32, deux passages) | 9,6 s à 79/min ; limite 83/min (4 991/h) |
| 2 | + `--limit-mm-per-prompt '{"image":0,"audio":0,"video":0}'` | santé à 4 096 et à 2 048 tokens par lot ; palier **83/min** ; rejeu forcé | santé +5 % [H] ; 9,6 s à 83/min |
| 3 | + `--kv-cache-dtype fp8` | paliers **119, 133, 154/min** ; rejeu forcé ; rejeu au calme de 90 tâches (descriptif) | 8,9 s ; 9,6 s ; instable ; limite 140/min (8 409/h) |
| 4 | + `--speculative-config '{"method":"mtp","model":"google/gemma-4-31B-it-assistant","revision":"627c5ec1458b9086b841a91e0512fd31fd2fbbf1","num_speculative_tokens":3}'` | paliers **212, 236, 274/min** ; acceptance par `/metrics` ; accord glouton sur les 200 conversations | 5,8 s ; 6,4 s ; instable ; limite 249/min (14 930/h), atteinte au plafond du lot, pas au seuil |

- **Prérequis (à E2, hors de mes droits)** :
  - l'enregistrement des conversations avec leurs identifiants de tokens ;
  - l'outil de rejeu forcé (section 5, niveau 3) ;
  - la capacité des robots à 250 conversations par minute (environ 14 appels par seconde au robot IA ; limite de débit d'OpenRouter non vérifiée [H]).
- **Si la base mesurée diffère** : on refait les débits par `paliers_v7(predire_v7("cumul", clients_h_mesures=…))`, avant la séance.
- **Durée** : installation 15 minutes ; base 75 ; moteur 40 ; FP8 75 ; MTP 65. Soit **environ 4 h 30, minuterie à 5 h**.
- **Coût** :
  - Vast 10,70 $ (11,80 $ à la minuterie) ;
  - robots environ 7,30 $ (environ 19 800 conversations à 0,00037 $ ; les paliers du MTP en font plus de la moitié) ;
  - **environ 18 $, plafond 21 $**.

### 2.8 Le recalage sur les marches 1 à 4 du 09/11 (version 9)

Séance `marches-h100-20261109-1405` (mesures : `mesures/marches-h100-09-11.md`). Tout ce qui suit se refait avec `debit_v9`, `fourchette_v9`, `predire_v9` et `lire_marches` de `outils/modele_capacite.py`, et est vérifié par la classe N des tests.

#### (1) Ce que les journaux disent, palier par palier [S, nos données]

Les journaux de la séance, relus palier par palier (`lire_marches`, fenêtres de mesure seules), donnent :

| Palier | Tours suivants qui perdent leur cache | Recalculés par appel | Tokens neufs/s | Lot | Temps par token | Premier token moyen (tours suivants / dans un tour) |
|---|---|---|---|---|---|---|
| Référence 24/min | 92 % | 1 315 | 3 952 | 5,0 | 25,2 ms | 0,67 / 0,47 s |
| Référence 28/min | 98 % | 1 395 | 4 769 | 6,7 | 29,5 ms | 0,75 / 0,50 s |
| Hôte 41/min | 1 % | 497 | 2 295 | 6,9 | 23,2 ms | 0,48 / 0,40 s |
| Hôte 53/min | 8 % (+ succès partiels : 304 recalculés au lieu de ~120) | 644 | 4 052 | 13,0 | 31,8 ms | 0,67 / 0,56 s |
| Hôte 66/min | 23 % | 781 | 5 985 | 23,9 | 47,7 ms | 1,16 / 1,12 s |
| Gabarit 41/min | 77 % | 380 | 1 801 | 6,1 | 20,7 ms | 0,37 / 0,35 s |
| Gabarit 49/min | 89 % | 403 | 2 430 | 8,7 | 23,2 ms | 0,41 / 0,39 s |
| Gabarit 60/min | 97 % | 418 | 2 978 | 11,6 | 25,7 ms | 0,45 / 0,43 s |
| Cumul (400 Gio) 66/min | 0 % | 187 | 1 457 | 11,0 | 22,9 ms | 0,45 / 0,38 s |

La forme des conversations est la même à tous les paliers : 3,50 tours, 2,10 appels par tour, 51,3 tokens générés par appel, et un premier appel de 5 731 tokens. **Mais le contexte ne grandit que de 124,5 tokens par appel**, et 66 tokens de plus sont recalculés à chaque appel (la fin du message précédent, rendue autrement par le gabarit, et le bloc de 16 entamé). La v6 prenait les 206,6 tokens de l'essai à la fois pour le préremplissage et pour la croissance. Un tour suivant porte donc, au-delà du préfixe, **2 856 tokens sans gabarit (v6 : 3 099) et 800 avec (v6 : 1 066)** [S].

Le temps par token, régressé sur les 9 paliers, suit une loi simple [C] :

> 12 ms + 0,48 ms par séquence du lot + 2,9 ms par millier de tokens neufs/s, + 1,5 ms avec le connecteur simple (écart de 0,6 ms au plus).

Le connecteur simple recharge environ 400 blocs de 2,6 Mo par tour suivant sans gabarit (soit ~1 Go), et 185 avec (`vllm:simple_kv_offload_load_blocks_total`). Ce rechargement coûte environ 0,1 s de plus au premier token d'un tour suivant (0,48 s contre 0,40 s dans un tour, à 41/min). Vu par la requête, cela fait environ 10 Go/s.

#### (2) Pourquoi l'hôte fait moins que prévu (×1,72 contre ×2,03)

La prédiction v6 portait sur 400 Gio avec le connecteur natif. On a joué 200 Gio avec le connecteur simple. Sur le modèle recalé, du cas parfait au cas joué [C] :

| Hôte (sans gabarit) | Limite | Gain |
|---|---|---|
| 400 Gio, rechargement à 50 Go/s, éviction nette | 4 322 | ×2,55 |
| 200 Gio | 3 671 | ×2,17 |
| + pertes et succès partiels mesurés | 3 076 | ×1,81 |
| + rechargement à 10 Go/s | 3 052 | ×1,80 |
| + 1,5 ms par pas (connecteur simple) | **2 882** | **×1,70** (mesuré 2 845, ×1,72) |

**La cause n°1 est la rotation du cache de l'hôte à 200 Gio** (−15 % pour la taille, −16 % pour les pertes) :
- Les 200 Gio du connecteur simple sont 81 920 blocs de 2,6 Mo (10 couches par bloc, pages de 262 144 octets). vLLM égalise les pages en doublant le bloc des couches pleines (32 tokens au lieu de 16, `unify_kv_cache_spec_page_size`), sans remplissage : cela fait environ 238 000 tokens. *(Correction de la version 10 : la version 9 parlait de pages pleines à moitié et de 218 000 tokens ; la conclusion ne change pas.)*
- Le connecteur, en mode « eager », y écrit chaque bloc calculé. À 53/min, il en écrit environ 4 400 tokens par seconde, ce qui renouvelle tout l'hôte en environ 50 s. Les écarts entre deux tours font 31,6 s en médiane, avec une queue longue : 8 % des tours suivants reviennent trop tard (23 % à 66/min).
- Chaque tour perdu se recalcule entièrement (2 856 tokens, plus une partie du préfixe), ce qui ajoute encore des écritures.
- Sans gabarit, le premier appel de chaque conversation préremplit en plus 2 211 tokens, soit 48 % des tokens neufs à 53/min. L'hôte n'y peut rien.

**Le connecteur simple lui-même ne coûte que 7 %** (1,5 ms par pas, rechargement lent). **Le débit du PCIe n'est pas en cause** : à 66/min, on recharge 6 Go/s et on en écrit 6, loin des ~50 Go/s du lien [C].

#### (3) Pourquoi le gabarit fait mieux que prévu (au moins ×2,17 contre ×1,91)

Décomposition du gain prédit [C] :
- v6 : ×1,91 ;
- forme mesurée (historique de 800 tokens, pas 1 066) : ×2,08 ;
- place du cache 39,96 Gio au lieu de 37,64 : ×2,07 ;
- survie sur la carte ×1,4 (23 % des tours suivants gardés à 41/min, contre 4 % calculés) : ×2,04 ;
- **coefficients recalés : ×2,56 (×2,18 à ×2,81).**

Le dernier point est le principal. La lecture du cache au décodage coûte moins cher que la v5 ne le supposait :
- calage sur 7 paliers : k_att = 0,8 (v5 : 1,6), k_dec = 1,90, k_pre = 2,25, écart quadratique 2,4 % sur le tour p95 ;
- en clair, environ 0,5 ms par séquence et par pas, mesuré par la régression, contre 0,65 ms supposé.

La montée du tour avec le lot est donc plus douce que prévu (7,16 s à 41/min, 8,72 s à 60/min). Le gabarit, qui vit de lots plus gros, en profite le plus.

Limite prédite du gabarit seul : **4 338 clients/h (3 703 à 4 763)**, au-delà des 3 600 mesurés, comme la séance.

Le creux de l'ajustement est plat entre k_att 0,6 et 1,0. Les coins de la v9 sont :
- k_att 0,6 (k_pre 2,20, k_dec 1,975) ;
- k_att 1,6 (k_pre 2,40, k_dec 1,60, écart 4,6 %) ;
- facteur p95 de 2,09 ou 2,19 (mesuré : 2,09 à 2,19 ; centre 2,15).

#### (4) La base de la séance suivante, et les marches 5 à 7

Le modèle rend les 7 paliers sous 12 s à 7,5 % près. Il donne la marche 2 rejetée à 53/min (11,2 s, mesuré 11,5 s) et la marche 4 à 8,2 s à 66/min (mesuré 7,8 s, donc le modèle est un peu pessimiste) [C].

| Marche (cumulée, gabarit + hôte 200 Gio, 4 096 × 32) | Limite prédite | Débits à jouer (×0,85, ×0,95, ×1,10) | v7 |
|---|---|---|---|
| Base (connecteur simple) | **6 041 (4 803 à 6 737) = 101/min** | 86, 96, 111 | 4 991 |
| Base (connecteur natif [H]) | 6 605 (5 164 à 7 378) = 110/min | 94, 105, 121 | |
| + moteur `"video":0` | 6 346 (5 006 à 7 053) | 90, 100, 116 | 5 255 |
| + cache FP8 | 9 089 (7 788 à 9 303) | 129, 144, 167 | 8 409 |
| + MTP | 13 731 (12 903 à 13 984), au plafond de 32 séquences | 195, 217, 252 | 14 930 |

- **Le palier de 79/min prévu par E2 pour la base est sûr**, mais il est trop bas pour trouver la limite : il tombe au coin bas de la fourchette (80/min). À jouer : **86, 96 et 111/min**, en gardant 79 si on veut un premier point certain.
- **Avec 400 Gio, ce que la marche 4 a servi, la base monte à 6 549 (+8 %).** La machine du 09/11 avait 684 Gio de mémoire pour le conteneur. Si `memory.max` dépasse 460 Gio, jouer `HOTE_GIO=400` rend la base comparable à la marche 4 mesurée.
- **Le FP8 et le MTP butent sur `--max-num-seqs 32`.** Avec 64 séquences : le FP8 passe à 9 218 (+1 %) et le MTP à 15 427 (+12 %). Si le MTP plafonne au lot de 32 à la séance, le relèvement à 64 est la marche suivante, à un redémarrage près.
- **Les robots suivent.** Au plus haut palier du MTP (252/min), il faut environ 15 appels de robot par seconde ; E2 en a mesuré 25.

#### (5) Le connecteur natif vaut-il une marche à part ?

**Non. C'est un réglage de la machine, pas une marche** :
- Le modèle lui donne **+9 % sur la base cumulée** et +12 % sur l'hôte seul [H : 25 Go/s de rechargement, prompts seuls gardés, 0,5 ms par pas]. Ce gain est plus petit que la fourchette du modèle (±15 %).
- Sur la base cumulée, il ne joue que sur les 0,5 Go rechargés par tour et sur la place de l'hôte, où il reste peu à gagner.
- Le seul vrai gain de place est d'aller à 400 Gio, ce que le connecteur simple fait déjà.
- La séance garde le natif dès que `/dev/shm` est assez grand (`marches-commun.sh`). Il suffit alors de noter le connecteur servi à côté de la base.

**Chez Vast, `/dev/shm` ne se règle pas de façon sûre** [S] :
- La page « Docker environment » dit que `/dev/shm` est **attribué automatiquement, au prorata de la part de GPU**, par les cgroups.
- La FAQ technique donne pourtant `--shm-size=32gb` en exemple d'option Docker.
- Ce qu'on peut faire sans dépense de plus : mettre `--shm-size=450g` dans les options Docker à la création, puis lire `df -B1 /dev/shm` au démarrage, ce que la séance fait déjà. Si la place n'y est pas, le connecteur simple reste, sans perte de séance.
- Sinon, choisir une offre qui donne une machine entière à un seul GPU, ou une instance VM.

### 2.9 Compresser le cache de Gemma au-delà du FP8 (version 10, préparée à sec)

Question d'Amir : que reste-t-il à gagner en compressant le cache KV au-delà de la marche FP8, d'abord par ce qui est propre à Gemma 4, puis par des techniques de plus en plus poussées ?

Les calculs se refont avec `gain_v10` et `COMPRESSIONS_V10` (`outils/modele_capacite.py`) et sont vérifiés par la classe O des tests. Ce qui est lu dans vLLM vient de la source de la v0.32.0 (`~/.cache/agent-sous-charge/sources/vllm-v0.32.0`, commit `5df63a7`).

#### (0) Le point de départ : ce que pèse encore le cache après les marches 5 à 7

La base est le cumul après moteur, FP8 et MTP : gabarit, hôte à 400 Gio, 15 270 clients/h au plafond de 32 séquences [C].

- **Le plafond de lot pèse plus que la compression.** Lever `--max-num-seqs 32` donne **18 901 clients/h (×1,24)** sans toucher au cache [C]. Le modèle trouve alors la limite au seuil du tour, avec un lot de 65 séquences, et pas dans la mémoire. Toutes les compressions ci-dessous sont comptées **après** cette levée (« plafond levé »).
- **À ce point, la carte passe environ 60 % de son temps à préremplir** [C]. Le reste se partage entre la lecture des poids (environ 18 ms par pas) et celle du cache (environ 10 ms par pas pour 65 séquences, au k_att central de 0,8).
- **Compresser le cache n'attaque donc qu'environ 15 % du temps de la carte**, plus la place, qui laisse grossir le lot et vivre plus longtemps les caches gardés. C'est pourquoi les gains restent de l'ordre de 4 à 16 %.
- **Le gain dépend de k_att, la moins bien connue des efficacités** : il double entre le coin 0,6 et le coin 1,6.

#### (1) Ce qui est propre à Gemma 4

**`attention_k_eq_v` sur les 10 couches pleines.** Les couches pleines n'ont pas de `v_proj` : vLLM charge les poids de K dans les deux places, K et V, de `qkv_proj` [S : `gemma4.py`, l. 85–125 et 421]. Pourtant, **K et V rangés ne sont pas égaux** [S : `gemma4.py`, l. 536–551] :
- V = u, où u est la projection normalisée (`v_norm` sans poids appris) ;
- K = RoPE(γ_k ⊙ u) : la même projection, multipliée par le poids appris de `k_norm`, puis tournée.

La RoPE des couches pleines est « proportionnelle » et ne tourne que **25 % des 512 dimensions** (`partial_rotary_factor` 0,25, `config.json`) [S]. Un stockage unique est donc exact :
- on range u une seule fois ;
- sur les 384 dimensions non tournées, γ_k passe dans la requête (q·(γ⊙u) = (q⊙γ)·u) ;
- seules les 128 dimensions tournées demandent une rotation par clé, faite à la lecture, dans le kernel.

Le calcul est modeste ; la lecture et la place des couches pleines sont divisées par deux.

- **Gain prédit : ×1,04 (×1,04 à ×1,06), après les marches 5 à 7, plafond levé** [C]. Les couches pleines ne font que 9 % des octets d'un token (40 960 sur 450 560 en FP8). Elles font environ 38 % des lectures de cache d'une séquence au décodage, parce que leur contexte est entier quand les glissantes s'arrêtent à 1 024. Mais le cache n'est plus qu'environ 15 % du temps de la carte.
- **Le travail, dans vLLM 0.32.0** :
  1. une spécification de cache à un seul tenseur pour ces couches. Le gestionnaire de blocs égalise déjà les pages en agrandissant le bloc (`unify_kv_cache_spec_page_size`) : le bloc des couches pleines passerait de 32 à 64 tokens, ce qui rend les succès du cache du préfixe un peu plus grossiers ;
  2. un moteur d'attention greffé (`register_backend`, ou `backend_per_kind` pour ce seul groupe) qui lit u et refait K à la volée. Le plus simple est une copie de `triton_unified_attention`, qui sait déjà les têtes de 512. FA4 (CuTe DSL) serait plus rapide, mais c'est plus de travail ;
  3. Gemma ne range plus K pour ces couches (`gemma4.py`, un greffon de modèle).
- **Le risque sur la qualité est nul en théorie**, puisque le calcul est exact à l'arrondi près. Le contrôle reste le rejeu forcé contre la base (section 5).
- **Le risque de vitesse est réel** : passer les couches pleines de FA4 à Triton peut coûter plus que les 4 % gagnés. Il faut une mesure de santé avant tout palier.
- **Coût** : 2 à 4 jours de code, environ 2 h de carte (4,70 $) pour les tests et le rejeu. **Rapport gain/travail faible** : c'est un candidat pour l'enveloppe kernel seulement si un kernel maison est écrit de toute façon (section 4), car le même kernel peut porter les deux.

**La fenêtre glissante de 1 024 tokens.** Ce que l'hôte garde pour les couches glissantes est déjà presque le minimum :
- vLLM remplace par des pages nulles les blocs sortis de la fenêtre, et le connecteur simple ne les écrit pas, sauf la queue retenue pour le cache du préfixe [S : `simple_kv_offload/manager.py`, l. 860–875] ;
- un succès du cache du préfixe ne demande que les blocs de la dernière fenêtre ;
- nos conversations font environ 1 450 tokens propres à la fin, à peine plus d'une fenêtre.

Ne garder sur l'hôte que la dernière fenêtre de chaque conversation libérerait au plus environ 25 % de la place de l'hôte. **Gain prédit : ×1,02 à ×1,04** [C, `cpu_utile` ×1,25]. Le mode « paresseux » du connecteur simple (`lazy_offload` dans `--kv-transfer-config`, qui n'écrit que les blocs près d'être évincés de la carte [S : `manager.py`, l. 586–620]) en est une version gratuite à essayer, sans gain sûr : il désactive aussi les succès partiels. **Écarté de l'escalier, gardé comme réglage.**

**Pas de partage de cache entre couches dans Gemma 4 31B** : `num_kv_shared_layers` = 0 [S, `config.json`]. vLLM sait partager (`kv_sharing_target_layer_name`, pour les petits Gemma), mais l'activer sur un modèle qui n'a pas été entraîné ainsi change le modèle (voir (3)).

#### (2) Ce que vLLM 0.32.0 sait déjà faire sous 8 bits sur H100 [S, source]

`CacheDType` (`vllm/config/cache.py`, l. 39–59) liste 19 formats. Pour Gemma 4 sur H100, ce qui compte :

| `--kv-cache-dtype` | Format | Moteur d'attention sur H100 | Octets / FP8 (tête 256) | Graphes CUDA (MTP) | Têtes de 512 | Obstacles lus |
|---|---|---|---|---|---|---|
| `fp8_per_token_head`, `int8_per_token_head` | 8 bits, échelle par token et par tête | TRITON_ATTN | 1,0 | toujours | oui (Triton générique) | même taille que le FP8 : utile seulement si le FP8 ne passe pas le rejeu |
| **`int4_per_token_head`** | 4 bits, **rotation de Hadamard** + zéro asymétrique, échelle par token et par tête (`kv_cache_interface.py`, l. 51) | TRITON_ATTN | **0,516** | **toujours** (`AttentionCGSupport.ALWAYS`) | non testé (tests jusqu'à 256), Triton générique | précision testée par vLLM sur Llama-3.2-1B, 4 tokens seulement (`tests/models/quantization/test_per_token_kv_cache.py`) ; le moteur Triton remplace FA3/FA4 |
| **`nvfp4`**, `nvfp4_4over6` | FP4 E2M1 + échelle FP8 par 16 valeurs | FLASHINFER, chemin FA2 sur SM90 (`_nvfp4_kv_on_fa2`) | 0,5625 | **non** pour les lots de plusieurs tokens (`UNIFORM_SINGLE_TOKEN_DECODE` sur SM90) : le MTP perd ses graphes complets | oui (FlashInfer : 64, 128, 256, 512) | prefill FA2 ; pas de puits d'attention (Gemma n'en a pas) |
| `turboquant_k8v4` | K en FP8, V sur 4 bits | TURBOQUANT (Triton + FA2) | 0,758 | lots uniformes seulement ; `supports_spec_as_decode=False` : les tokens du MTP passent par le chemin lent | **non sûr** : TurboQuant force FA2 partout (`arg_utils.py`, l. 2711), et FA2 ne sait pas les têtes de 512 ; la couche 59 (pleine) est une couche de bord gardée en natif | perplexité +1,17 % (docstring de `turboquant/config.py`, modèle non dit) |
| `turboquant_4bit_nc`, `_k3v4_nc`, `_3bit_nc` | 4 ou 3 bits, Hadamard + Lloyd-Max | idem | 0,52 à 0,40 | idem | idem | perplexité +2,71 %, +10,63 %, +20,59 % ; GSM8K −30 points sans couches de bord sur Qwen3-4B (même docstring) |
| `ultraquant_4bit` | FP4 + échelles UE8M0 par 32, Hadamard | ULTRAQUANT (noyaux FlyDSL pour ROCm ; Triton en repli) | ≈ 0,53 | comme TurboQuant | repli Triton prévu « pour Gemma 4 » (`ultraquant_attn.py`, l. 373) | pensé pour AMD ; hérite de la limite FA2 de TurboQuant |

Ce qu'on en tire :
- **Deux candidats sans code : `int4_per_token_head` et `nvfp4`.** Ils se valent en octets. L'INT4 garde les graphes CUDA du MTP, le NVFP4 les perd. **L'INT4 passe devant.**
- **TurboQuant demande un correctif** (garder FA4 pour les couches de 512, ou les sauter) avant même de démarrer, et il ralentit le MTP. Il passe derrière.
- `--kv-cache-dtype-skip-layers` accepte un type d'attention (`sliding_window`) ou des indices. On peut donc ne compresser qu'un type de couches, les autres restant en **BF16**, pas en FP8 : utile pour isoler une perte de qualité au rejeu, pas pour servir.

#### (3) Ce qui est publié sur la perte de qualité [S]

**Google (Research et DeepMind)** :
- **TurboQuant** (Zandieh, Daliri, Hadian, Mirrokni, ICLR 2026, [arXiv 2504.19874](https://arxiv.org/abs/2504.19874)). L'idée : une rotation aléatoire, un quantificateur scalaire optimal par coordonnée, puis 1 bit de QJL sur le reste. Résultats, sur Llama-3.1-8B-Instruct :
  - LongBench-E 50,06 à 3,5 bits, comme le cache entier (50,06) ;
  - 49,44 à 2,5 bits ;
  - aiguille de 4k à 104k tokens : 0,997, comme le cache entier.

  Toutes les mesures sont sur A100. Le billet de Google du 24/03/2026 ([lien](https://research.google/blog/turboquant-redefining-ai-efficiency-with-extreme-compression/)) annonce « zéro perte » à 3 bits, avec Gemma parmi les modèles, mais seulement en graphiques. Son « jusqu'à 8× » ne vaut que pour le calcul des logits d'attention, pas pour le service.
- **PolarQuant** ([2502.02617](https://arxiv.org/abs/2502.02617)) : 3,9 bits, LongBench 49,78 contre 50,06.
- **QJL** ([2406.03482](https://arxiv.org/abs/2406.03482)) : 3 bits.
- **Ce que vLLM en a fait.** vLLM a repris TurboQuant **sans QJL**, qui « amplifie la variance à travers le softmax » ([PR #38479](https://github.com/vllm-project/vllm/pull/38479)). Son étude sur H100 ([billet du 11/05/2026](https://vllm.ai/blog/2026-05-11-turboquant)) mesure :
  - MRCR sur Qwen3-30B-A3B : BF16 45,8 ; FP8 43,1 ; k8v4 43,0 ; 4bit_nc 42,3 ; 3 bits 31,2 à 33,5 ;
  - un débit de **66 à 80 % du BF16** sur H100 ;
  - les fenêtres glissantes « pas encore prises en charge ».

  Les deux PR pour Gemma 4 ont été fermées sans fusion ([#40108](https://github.com/vllm-project/vllm/pull/40108), [#60799](https://github.com/vllm-project/vllm/pull/60799)). **TurboQuant est écarté** : plus lent que le FP8, sans fenêtre glissante, et les têtes de 512 ne passent pas.

**Les méthodes établies** :
- **KIVI** (2 bits, clés par canal, [2402.02750](https://arxiv.org/abs/2402.02750)) : LongBench à −0,3 à −0,7 point. Mais **32,0 contre 48,7 au cache entier sur les tâches à plusieurs tours de SCBench** ([2412.10319](https://arxiv.org/abs/2412.10319)).
- **KVQuant** ([2401.18079](https://arxiv.org/abs/2401.18079)) : moins de 0,1 de perplexité à 3 bits, avec des noyaux maison, et rien dans vLLM.
- **LMDeploy, INT4 par token et par tête, sans rotation** ([doc](https://lmdeploy.readthedocs.io/en/latest/quantization/kv_quant.html), Hopper pris en charge) : GSM8K de −0,2 à −3,3 points sur des modèles de 7B.
- **SAW-INT4** ([2604.19157](https://arxiv.org/abs/2604.19157), avril 2026) : INT4 par token et rotation de Hadamard par blocs, le même principe que `int4_per_token_head`. Il « récupère presque toute » la perte de l'INT4 naïf. Je n'ai lu que le résumé.
- **NVFP4.**
  - Chez NVIDIA ([billet](https://developer.nvidia.com/blog/optimizing-inference-for-long-context-and-large-batch-sizes-with-nvfp4-kv-cache/)), sur Qwen3-480B : MMLU-Pro 78,1 en FP8 contre 77,4 ; RULER-64K 95,5 contre 94,6. C'est sur Blackwell, comme dans TensorRT-LLM (sm100 seulement).
  - **Pour Gemma 4 sur SM100, contre le FP8** ([PR #62117](https://github.com/vllm-project/vllm/pull/62117)) : GPQA 85,20 contre 85,16 ; MMLU-Pro 86,21 contre 86,20 ; AIME25 85,26 contre 87,55.
  - Sur SM90 (déquantification logicielle, [PR #60620](https://github.com/vllm-project/vllm/pull/60620)), Qwen3-4B : GSM8K de 0,844–0,862 à 0,784–0,839. La vitesse n'a pas été mesurée.
- **`int4_per_token_head`** : **aucune table de précision publiée** par vLLM.
- **Un signal d'alarme pour Gemma-4-31B-it** ([issue #50749](https://github.com/vllm-project/vllm/issues/50749), ouverte) : le cache INT8 par token et par tête **corrompt la première clé JSON** dans 6 requêtes sur 48 quand le cache du préfixe est coupé, et dans 0 sur 48 quand il est actif. Nous l'avons actif, mais notre agent émet du JSON d'outils : le contrôle doit compter les appels d'outils mal formés.

**Une mise en garde qui touche la marche FP8 elle-même** ([billet FP8 de vLLM, 22/04/2026](https://vllm.ai/blog/fp8-kvcache)) :
- pour une tête de 256, sous environ 7 000 tokens de contexte et une charge lourde en préremplissage, le blog conseille de rester en BF16 ;
- chez gemma-4-E2B, il mesure un coefficient quadratique du préremplissage environ 1,6 fois pire en FP8.

C'est exactement notre forme : 6 300 tokens, et 60 % du temps passé à préremplir. Si le FP8 ralentit le préremplissage de 8 %, la marche FP8 passe de ×1,34 à ×1,31 [C] : elle reste bonne. Le blog conseille aussi `--kv-cache-dtype-skip-layers sliding_window` pour les modèles hybrides. **Chez nous, ce serait annuler la marche** : FP8 sur les seules couches pleines, ×1,00 [C], puisque les glissantes portent 91 % des octets.

**Éviction et sélection de tokens : écartées par la preuve.** Notre agent relit à chaque tour le même règlement, et chaque règle peut compter :
- **SCBench** (multi-tours, contexte partagé, Llama-3.1-8B) : cache entier 48,7 ; SnapKV 20,9 ; PyramidKV 21,0 ; Quest 22,1 ; StreamingLLM 15,5 (à 1/32). SnapKV tombe de 19,0 au premier tour à 9,7 aux tours suivants.
- **AgentKV** ([2609.14872](https://arxiv.org/html/2609.14872v1)), Qwen3-32B : **τ²-retail, notre famille de banc, 53,5 au cache entier contre 8,8, 42,1 et 50,9 à 2 048, 4 096 et 6 114 tokens gardés.** BFCL multi-tours : 52,0 contre 22,0 et 48,0. Aucun budget ne rejoint le cache entier, alors que nos contextes ne font que 6 300 tokens.
- **« Pitfalls of KV Cache Compression »** ([2510.00231](https://arxiv.org/abs/2510.00231), ACL 2026) : avec H2O, SnapKV, StreamingLLM et d'autres, certaines consignes d'un prompt à plusieurs consignes finissent « complètement ignorées ». C'est le cas du règlement.
- Les méthodes indépendantes de la question (KVzip, [2505.23416](https://arxiv.org/abs/2505.23416)) gardent mieux le contexte partagé, mais n'existent pas dans vLLM.
- Le préfixe partagé est déjà lu une fois et gardé une fois : l'éviction n'y gagnerait que sur la partie propre, environ 800 tokens.

**Partage entre couches et compression apprise : écartés.** Tout demande un entraînement ou une nouvelle architecture (CLA, YOCO, DMC, MHA2MLA, TransMLA), sauf MiniCache ([2405.14366](https://arxiv.org/abs/2405.14366)), qui fusionne des couches voisines sans entraînement. Mais MiniCache change le modèle sans contrôle de qualité publié pour un agent, et rien n'existe dans vLLM. Le partage de Gemma 3n est appris à l'entraînement ; Gemma 4 31B n'en a pas (`num_kv_shared_layers` = 0).

#### (4) Les marches avancées, classées du plus simple au plus technique

Toutes se jouent après les marches 5 à 7. Les gains sont au centre, coins entre parenthèses (k_att 0,6 ou 1,6 ; facteur p95 2,09 ou 2,19), sur 18 901 clients/h, plafond de lot levé [C]. La carte est comptée à 2,367 $/h.

| # | Marche | Gain prédit | Risque sur la qualité, contrôle | Travail | Carte |
|---|---|---|---|---|---|
| 8 | **Lever `--max-num-seqs 32`** (64, puis 128) | **×1,24** (×1,15 à ×1,28), sur 15 270 | nul (ordre des calculs) ; rejeu forcé, bruit du lot | un argument | 1 h (2,40 $) : santé, 3 paliers |
| 9 | **`--kv-cache-dtype int4_per_token_head`** (TRITON_ATTN, Hadamard) | **×1,16 (×1,12 à ×1,24) si Triton préremplit aussi vite que FA3/FA4 ; ×1,06 s'il est 10 % plus lent** | moyen : 4 bits, aucune table pour ce format ; SAW-INT4 et LMDeploy de 0 à −3 points ; bug JSON de l'INT8 chez Gemma-4-31B (sans cache du préfixe). Contrôle : rejeu forcé contre le FP8 (config `int4` de `rejeu_force.py`), 90 tâches au calme, appels d'outils mal formés comptés | un argument ; **santé d'abord** (vitesse de Triton) | 1,75 h (4,10 $) : santé 15 min, rejeu 40 min, 3 paliers |
| 9 bis | **`nvfp4`** (FlashInfer, chemin FA2 sur SM90), si l'INT4 échoue au rejeu | ×1,15 (×1,11 à ×1,21) ; ×1,12 si le MTP perd ses graphes complets (+10 % par pas) | moyen-faible : Gemma 4 à égalité avec le FP8 sur SM100 (GPQA, MMLU-Pro ; AIME −2,3) ; sur SM90, GSM8K de −1 à −6 points sur Qwen3-4B ; corruptions signalées ailleurs (#55673, #46329). Mêmes contrôles | un argument (`backend` FLASHINFER) | 1,75 h (4,10 $) |
| 10 | **INT4 sur les 50 glissantes, FP8 gardé sur les 10 pleines** : un petit greffon pour que `--kv-cache-dtype-skip-layers` garde les couches sautées en FP8 et non en BF16, avec `backend_per_kind` (Triton pour les glissantes, FA4 pour les pleines) | **×1,18 (×1,15 à ×1,19)** ; sans le greffon (pleines en BF16) : ×1,10 | plus faible que l'INT4 partout : les couches pleines, celles qui relisent tout le règlement, gardent le FP8 ; les glissantes ne voient que 1 024 tokens. Mêmes contrôles | 1 à 2 jours de code (configuration et choix du moteur par groupe, pas de kernel) | 2 h (4,70 $) |
| 11 | **K = V rangé une fois** (couches pleines, `attention_k_eq_v`) : **kernel maison** Triton qui refait K = RoPE(γ_k ⊙ V) sur 128 des 512 dimensions | **×1,04 (×1,04 à ×1,06)** ; ×1,00 à ×1,01 de plus sur l'INT4 | nul en théorie (calcul exact) ; rejeu forcé contre la base, au bruit près | 2 à 4 jours (spécification de cache à un tenseur, moteur greffé, greffon de modèle) | L4 2 h (0,90 $) puis H100 2 h (4,70 $) |
| — | ~~TurboQuant~~, ~~éviction~~, ~~partage entre couches~~, ~~compression apprise~~ | — | écartés ci-dessus, par la source | — | — |

**Dans l'enveloppe kernel de 60 $ : la marche 10, pas la 11.** La marche 10 donne quatre fois le gain de la 11 pour moins de travail, et elle réduit le risque sur la qualité de la marche 9. Elle ne demande pas de kernel : seulement que vLLM serve deux formats de cache et deux moteurs dans le même modèle, ce que la source prévoit déjà en partie (`kv_cache_dtype_skip_layers`, `backend_per_kind`, l'égalisation des pages). Le kernel K = V n'a sa place que s'il est porté par le même effort que le kernel de préfixe partagé (section 4), où il ajouterait 1 % au plus.

**Ce qui pèse vraiment après les marches 5 à 7, c'est le préremplissage (60 % du temps), pas le cache.** Cela touche toutes les marches de cette section :
- la vitesse du moteur d'attention au préremplissage décide du gain réel de chaque compression ;
- **elle se mesure avant tout palier**, par le banc de santé (15 minutes de carte).

Une fois le plafond de lot levé, le prochain gros gain est probablement du côté du préremplissage : efficacité de FA4 en FP8, découpage `--max-num-batched-tokens`, et éviter de recalculer, ce que fait déjà l'hôte. C'est hors du champ de cette section.

### 2.10 Le recalage sur les marches 5 à 7 du 09/11 au soir (version 11)

Séance `marches2-h100-20261109-1927` (`mesures/marches2-h100-09-11.md`). Calculs : `regime_v11`, `debit_v11`, `fourchette_v11`, `paliers_v11` de `outils/modele_capacite.py`, classe P des tests ; preuve du MTP : `vers-rejeu` et `marges` de `outils/rejeu_force.py`, classe D de ses tests.

#### (1) Ce que disent les paliers

- **La base (gabarit, hôte 400 Gio, 32 séquences) : 5 945 clients/h.** Ma prédiction pour cette configuration, à 400 Gio, était de **6 549** (−9 %). Les 6 041 cités en v9 étaient ceux de 200 Gio. Le modèle v9 retrouve 86 et 96/min à 2 % près (8,91 et 9,34 s, contre 8,96 et 9,50 mesurés), mais rate 111/min (10,10 s contre 11,93).
- **L'écart est la file d'attente du lot, pas le calcul** [S] :
  - à 111/min, le lot est à 32 pendant 15 % du temps, 4,3 requêtes attendent, et le premier token passe de 0,48 à 0,76 s ;
  - la file part donc **dès un lot moyen de 24 à 27 sur 32**, et non au plafond.
  - En v11, une attente par appel de 0,85 s × u^7,3 / (1 − u), avec u = lot / plafond, calée sur 96 et 111/min. Le modèle rend alors 8,95, 9,52 et 11,90 s, et une limite de 6 083 (mesuré 5 945, +2 %).
- **Le FP8 ne fait pas gagner de temps, seulement de la place** [S, un palier] :
  - à 119/min, 35,8 ms par token avec 30,9 séquences ;
  - c'est la loi du BF16 de la v9 (12 ms + 0,48 ms par séquence + 2,9 ms par millier de tokens neufs/s + 1,5 ms d'hôte) à 2 % près ;
  - la mise en garde du blog FP8 de vLLM (section 2.9) se vérifie : en v11, le FP8 garde le temps de lecture du BF16 (k_att × 2) et double la place.
  - Le service FP8 tournait aussi avec `"video":0` et FLASH_ATTN (voir (3)) : ce calage contient donc le moteur.
- **Le MTP accepte plus que prévu, mais chaque pas coûte cher** [S] :
  - 3,47 tokens par pas (v7 supposait 2,5) ;
  - 25,7 ms par token à 30 séquences, soit un pas de 89 ms, 1,9 fois un pas simple au même lot et au même flux de tokens neufs (calé : `cout_brouillon` 0,9).
  - Le gain par token est donc de ×1,8, pas ×2,3. Les 4 tokens vérifiés par séquence et les trois passes de la tête se paient.

#### (2) Le plafond relevé, puis le FP8 et le MTP dessus (prédits, en visant bas)

| Marche (cumulée) | Limite prédite (clients/h) | Lot à la limite | Débits à jouer (/min) |
|---|---|---|---|
| Base mesurée (32 séquences) | 5 945 (modèle 6 083) | 20 | — |
| **Plafond 64** | **6 545 (6 343 à 6 842)**, ×1,08 | 23 | **92, 100, 110** |
| + moteur `"video":0` (cache de compilation vidé) | 6 545 à 6 942 [H : ×1,00 à ×1,05] | 25 | **95, 104, 114** |
| + FP8 | **6 738 (6 202 à 8 102)** | 24 | **93, 101, 115** |
| + MTP | **13 316 (12 315 à 14 943)**, ×1,98 | 42 | **185, 200, 222** |
| (MTP à 128 séquences) | 13 777 : +3,5 %, dans la fourchette | 47 | — |
| (MTP à 64 sans FP8) | 12 144 : le FP8 vaut +10 % sous le MTP | 40 | — |

- **La base ne remplit pas 64 places** : le tour atteint 10 s à 23 séquences. Le plafond ne paie vraiment que sous le MTP, où il fait ×1,24 (de 10 699 à 13 316).
- **Le FP8 seul vaut ×1,03.** Il paie sous le MTP, quand le lot grossit : les caches gardés passent de 85 à 97 %, soit +10 %. Il reste donc avant le MTP, comme condition de celui-ci.
- **Ce qu'il faut bouger avec le plafond** [S, source de vLLM 0.32.0] :
  - `--max-num-batched-tokens 4096` suffit : 42 séquences × 4 tokens vérifiés = 168 tokens par pas, le reste au préremplissage ;
  - les graphes CUDA sont capturés jusqu'à min(plafond × 4 × 2, 512) tokens (`vllm/config/vllm.py`, `_set_cudagraph_sizes`). C'est 512 à 64 et à 128 séquences : le décodage du MTP tient dans les graphes. **À 256, les pas de 1 024 tokens sortiraient des graphes** : il faudrait `--compilation-config '{"max_cudagraph_capture_size":1024}'`, pour un gain nul. **Jouer 64, et ne pas aller à 256.**
  - La mémoire tient : 42 séquences × 0,36 Go en FP8, plus le préfixe, pour 40 Gio de cache ; en BF16 à 23 séquences, aussi. `--gpu-memory-utilization 0.92` ne change pas.

#### (3) L'accord glouton de 66,5 % du MTP : attendu, pas un défaut

**À la source** (vLLM 0.32.0) :
- `rejection_sample_method` vaut `"standard"` par défaut (`vllm/config/speculative.py`, l. 529). La séance ne l'a pas changé.
- À température 0, toutes les requêtes sont gloutonnes et passent par `rejection_greedy_sample_kernel` (`vllm/v1/sample/rejection_sampler.py`, l. 451–484 et 726–770) :
  - un brouillon est accepté **si et seulement s'il est l'argmax des logits de la cible** ;
  - au premier rejet, c'est l'argmax de la cible qui est émis.
- La vérification est donc exacte. Aucune acceptation approchée n'est active ; le mode `synthetic` n'existe que pour les tests de vitesse.
- La tête `gemma4_mtp` n'a que des projections Q et **lit** le cache de la cible sans y écrire (`gemma4_mtp.py`, l. 5–7 et 149–223) : elle ne peut pas le corrompre.
- **En arithmétique exacte, le MTP rend la même réponse que le décodage glouton.**

**D'où viennent alors les 33,5 % de réponses différentes** :
- **Les nombres eux-mêmes.** Avec le MTP, la cible calcule ses logits sur 4 tokens par séquence et par pas, dans d'autres graphes et d'autres découpages de l'attention et des multiplications. La composition du lot change aussi, à 32 requêtes à la fois. Ces écarts d'arrondi retournent l'argmax là où deux tokens sont presque à égalité. Un seul retournement change toute la suite de la réponse, qui fait 41 à 43 tokens en médiane.
- **La preuve que c'est l'ordre de grandeur normal** (recalculé sur les fichiers de la séance) :
  - le FP8 seul, sans MTP, ne rend que **64,2 %** de réponses identiques à celles enregistrées sous la base BF16, premier désaccord médian au 12e token ;
  - le MTP contre le FP8 en rend **66,5 %**.

  Le MTP s'écarte du FP8 moins que le FP8 ne s'écarte du BF16. L'accord glouton mot pour mot n'est pas une mesure assez fine pour juger une marche.
- **Ce n'est pas un réglage** : rien dans vLLM ne rend le MTP invariant au lot. `VLLM_BATCH_INVARIANT` impose Triton ou FA2 (`arg_utils.py`, l. 2705) ; qu'il couvre le décodage spéculatif n'est pas vérifié [H], et même invariant au lot, le pas de vérification à 4 tokens resterait un autre calcul que le pas à 1 token.

**Comment le prouver par le rejeu forcé** (le rejeu refuse le décodage spéculatif, alors on rejoue ses tokens sous le FP8) :
1. `rejeu_force.py vers-rejeu --enregistrement rejeu/conversations.jsonl --accord m4-mtp/accord.jsonl --sortie rejeu/mtp-tokens.jsonl` : les prompts enregistrés et les tokens choisis par le MTP.
2. Service arrêté : `rejeu_force.py rejouer --entree rejeu/mtp-tokens.jsonl --config fp8 --lot 32 --sortie rejeu/fp8-sur-mtp.jsonl`. Environ 5 min de carte pour 400 appels.
3. Partout : `rejeu_force.py marges --rejeu rejeu/fp8-sur-mtp.jsonl --reference m3-fp8/accord.jsonl --candidat m4-mtp/accord.jsonl`. Pour chaque réponse qui diverge, on lit, sous le FP8, l'écart de log-probabilité entre son premier choix et le token du MTP, à la position du premier désaccord. Avant cette position, les deux contextes sont identiques.
4. **Verdict « arrondis »** si aucun désaccord n'est franc (plus d'un nat d'écart) et si 90 % des écarts sont sous 0,1 nat. Sinon, « à examiner » : un vrai défaut de vérification donnerait des désaccords francs.

Les tests à sec montrent les deux cas sur le faux moteur : des quasi-égalités sont jugées « arrondis », des choix de second rang à plusieurs nats sont jugés « à examiner ».

Un **témoin** coûte 10 minutes de plus : rejouer l'accord du FP8 une seconde fois, sur le même service, dans un autre ordre. Il mesure le bruit glouton sans MTP.

**L'échec du rejeu forcé du 09/11 est réparé** : la séance passait `--config outils/rejeu/fp8.json`, absent du dépôt. L'outil prend maintenant le nom de la configuration dans le chemin (`resoudre_config`, alias `base-8192` → `base-decoupe`).

Au passage, `acceptation_par_position` vaut 0 partout dans `spec.json` : c'est une lecture ratée des métriques par position, à reprendre par E2 ; les totaux, eux, sont justes.

#### (4) La marche « moteur » de remplacement : à abandonner. Le vrai moteur se rejoue.

- **La panne n'est pas dans Gemma.** C'est le cache de compilation [S, journaux] :
  - la marche 2 a rechargé tel quel le graphe AOT compilé pour la base (« Directly load AOT compilation from path …/87a2e959… », la même empreinte que celle sauvée par la base) ;
  - ce graphe attendait d'autres entrées (en mode texte seul, `inputs_embeds` vaut `None`), d'où le `'NoneType' object has no attribute 'size'` ;
  - les marches FP8 et MTP, dont l'empreinte changeait, ont recompilé, et **ont servi avec `"video":0` et FLASH_ATTN sans souci**.
- **Remède** : vider `~/.cache/vllm/torch_compile_cache/torch_aot_compile` avant la marche, ou `VLLM_DISABLE_COMPILE_CACHE=1`, pour 45 secondes de compilation de plus.
- **La marche de remplacement (`--attention-backend FLASH_ATTN` sans `"video":0`) est à abandonner.** Tant que les vidéos sont permises, vLLM garde le mode `mm_prefix`, que FLASH_ATTN ne sait pas. Le journal des marches 3 et 4 dit que c'est `"video":0` qui « désactive mm_prefix » et ouvre les moteurs sans lui.

#### (5) La séance suivante, pour E2

H100 SXM chez Vast, environ 2,23 $/h. Arguments communs : gabarit, hôte 400 Gio, `--max-num-batched-tokens 4096`, robots répartis. L'enregistrement des 200 conversations du 09/11 est réutilisé (`rejeu/conversations.jsonl`, 60 Mo, à envoyer).

| # | Service | Ce qu'on joue | Durée |
|---|---|---|---|
| 0 | installation, poids de Gemma et de la tête | | 15 min |
| 1 | base + **`--max-num-seqs 64`** | santé ; paliers **92, 100, 110** | 60 min |
| 2 | + `"video":0`, **cache AOT vidé** | santé ; paliers **95, 104, 114** | 60 min |
| 3 | + `--kv-cache-dtype fp8` | paliers **93, 101, 115** ; accord glouton deux fois (témoin) ; service arrêté : rejeu forcé (base deux fois, lot de 1, découpage, FP8 ; environ 30 min) | 100 min |
| 4 | + MTP (tête épinglée, 3 tokens) | paliers **185, 200, 222** ; acceptation ; accord glouton ; service arrêté : `vers-rejeu` puis `rejouer --config fp8` sur les tokens du MTP (5 min) | 75 min |

- **Durée** : environ 5 h 10, minuterie à 5 h 40.
- **Coût** : Vast environ 11,50 $ (12,70 $ à la minuterie) ; robots environ 7,50 $ (environ 20 000 conversations à 0,00037 $, dont la moitié au MTP). **Environ 19 $, plafond 22 $.**
- **Si le budget presse**, on peut sauter la marche 2 : le FP8 la contient déjà (même moteur). On économise 60 minutes et environ 3,50 $, mais on ne mesure plus le moteur à part.
- **La règle d'arrêt reste la même**, avec un ajout : un palier qui dépasse 30 s, ou dont la file dépasse le lot, arrête la marche. Les débits visent bas cette fois : le premier sous le coin bas de la fourchette, le deuxième sous le centre, le troisième au centre.

### 2.11 Au-delà du plan : l'agent qui travaille moins, et les poids en 4 bits (version 12, à sec)

Calculs : `forme_agent_v12`, `debit_v12`, `gain_v12`, `AGENT_V12`, `POIDS_V12` de `outils/modele_capacite.py`, classe Q des tests. Les gains sont mesurés **après le FP8 et le MTP, au plafond de 64** : 13 003 clients/h sur le modèle (la v11 donnait 13 316 ; le modèle compte maintenant les fractions d'appel, voir (5)). Coins : ceux de la v11.

#### (1) Ce que fait l'agent aujourd'hui [S, nos journaux du 09/11 au soir]

Deux sources : l'enregistrement des tokens (198 conversations, environ 33 par scénario) et le texte de 311 conversations finies (`conversations-texte.jsonl`, où S3 est sur-représenté). Les tokens sont comptés par le tokenizer de Gemma.

**Appels au modèle**
- **7,25 appels par conversation** : 3,79 appels d'outil, de 41,7 tokens générés chacun, et 3,46 réponses au client, de 61,9 tokens.
- **Par tour** : 1 appel dans 46 % des tours, 2 dans 33 %, 3 dans 8 %, 4 dans 13 %.
- **Par scénario** (appels par conversation) : S1 6,7 ; S2 6,3 ; S3 6,4 ; W1 10,1 ; W2 7,3 ; W3 6,8.
- **Ce qui les cause** : chaque appel d'outil est suivi d'un nouvel appel au modèle, qui lit son résultat. La chaîne typique est `verifier_identite` → `consulter_client` → `lister_…` → `consulter_…` → réponse.
- **L'agent n'appelle presque jamais deux outils à la fois** : 16 messages sur 776 en portent plusieurs, alors que les consignes le permettent (« un ou plusieurs outils »).
- **Un seul enchaînement ne dépend pas du résultat précédent** : `consulter_client` juste après `verifier_identite`, dont les arguments (le numéro client) sont connus d'avance. Il se produit 0,72 fois par conversation en S1, 1,0 en S2, W1 et W3, et 0,82 en W2. Tous les autres appels d'outil prennent un identifiant rendu par le précédent : `lister_operations`, `lister_virements`, `consulter_operation`, `consulter_carte`, `consulter_credit`.

**Taille des réponses d'outils** : **367 tokens par conversation** dans le contexte.

| Outil | Tokens (moyenne) | Part du total |
|---|---|---|
| `lister_operations` | 672 (toutes les opérations depuis la date, 7 champs chacune) | 38 % |
| `consulter_client` | 229 (avec adresse, IBAN et solde de chaque compte) | 34 % |
| `lister_virements` | 179 | 6 % |
| `consulter_operation` | 184 | 5 % |
| les écritures | 10 à 114 | le reste |

#### (2) La spécification pour E1 (trois variantes, à préparer à sec, une à la fois)

Contraintes communes :
- **Le règlement ne change pas**, la correction non plus (`correcteur.py`).
- Un outil appelé par le code est **écrit dans la trajectoire** comme un appel d'outil ordinaire, avec son message d'outil, pour que les actions obligatoires et l'ordre « identité avant écriture » se vérifient comme aujourd'hui.
- On mesure au calme sur les 90 tâches de développement : réussite par scénario, appels par conversation, tokens des résultats d'outils. Comparaison contre la base, sur les mêmes tâches et les mêmes graines.

**Variante A, « outils en parallèle »** (consignes seules) :
- ajouter aux `CONSIGNES` de `mcp_banque/banque/agent.py` une phrase : « Quand plusieurs outils n'ont pas besoin du résultat l'un de l'autre, appelez-les dans le même message (par exemple `verifier_identite` et `consulter_client`, dont vous connaissez déjà les arguments). »
- L'exécuteur les joue dans l'ordre du message.
- **Attendu** : 6,5 appels par conversation (−0,78). Contrôle : la part des tours où ces deux outils partent ensemble.
- **Risque** : le client lit des données avant la vérification. Ce n'est pas une écriture, donc pas une faute grave pour le correcteur, mais il faut le vérifier dans `informations_dues` / `sans_interdit`.

**Variante B, « réponses d'outils raccourcies »** (serveur MCP, outils de lecture seulement) :
- **`lister_operations(compte_id, depuis=None, montant=None, libelle_contient=None)`** :
  - les deux filtres sont optionnels (montant à ±0,01 €, libellé sans casse) ;
  - au plus 15 opérations, de la plus récente à la plus ancienne ;
  - champs : `operation_id`, `date`, `libelle`, `montant`, `statut`, et `carte_id` seulement si le compte a plusieurs cartes ;
  - `heure` retirée (le règlement ne s'en sert pas) ;
  - un champ `autres` donne le nombre d'opérations non montrées.

  Attendu : de 672 à environ 150 tokens.
- **`consulter_client`** : retirer `iban` et `solde` des comptes (le règlement ne les cite pas pour le compte du client ; l'IBAN des virements est dans `lister_virements`) et `client_depuis` (`anciennete_mois` suffit). **Garder l'adresse**, que S1 et W1 font confirmer avant `commander_carte`. Attendu : de 229 à environ 170 tokens.
- **`lister_virements`, `consulter_operation`** : retirer les champs vides ou en double. Environ −50 tokens chacun.
- **Attendu au total : environ −240 tokens de résultats d'outils par conversation** (de 367 à environ 130).
- **Risque** : un champ retiré dont une tâche avait besoin. Le contrôle est la réussite par scénario, puis la liste des appels qui demandent un filtre.

**Variante C, « le code décide »** (chaînage, serveur MCP et exécuteur) :
- **`verifier_identite(client_id, date_naissance, code_postal, motif=None)`**. Le `motif` est optionnel et vaut `carte`, `virement`, `plafond`, `fraude`, `credit` ou `litige`, choisi par le modèle d'après la demande du client. Si l'identité est vérifiée, le code ajoute à la réponse la fiche du client (`consulter_client`, version B), puis :
  - `virement` : `lister_virements` du compte courant ;
  - `fraude`, `litige` : `lister_operations` des 45 derniers jours (version B) ;
  - `credit` : `consulter_credit` du crédit unique ;
  - `plafond`, `carte` : `consulter_carte` de la carte unique.

  Il ne l'ajoute que si le choix est sans ambiguïté (un seul compte, un seul crédit, une seule carte) ; sinon, rien. Chaque ajout est écrit dans la trajectoire comme un appel d'outil.
- **Champs calculés par le code**, pour que le modèle n'ait pas à appliquer les seuils du règlement :
  - `consulter_carte` : `hausse_possible` (ancienneté ≥ 6 mois, carte active, pas de hausse en cours) et le maximum de la gamme ;
  - `lister_virements` : `reclamation_non_recu_possible` (date `arrivee_au_plus_tard` dépassée) et `annulation_possible` (programmé, date future) ;
  - `consulter_operation` : `credit_provisoire_possible` (≤ 150 €, ≤ 120 jours).

  Ces champs ne retirent pas d'appels ; ils raccourcissent et fiabilisent les réponses, ce que le modèle ne compte pas.
- **Attendu** : environ −1,44 appel par conversation (`consulter_client` 0,78, et la liste du motif 0,66 : S2 1,0, W1 1,0, W3 1,0, W2 0,82, S3 0,12).
- **Risque** : un motif mal choisi. La liste ajoutée est alors inutile ; le modèle rappelle le bon outil, qui reste disponible. Contrôle : la part de motifs justes par scénario.

#### (3) Les gains prédits [C]

| Variante | Appels par conversation | Gain (après FP8 et MTP, plafond 64) | Gain sur la base (plafond 32) |
|---|---|---|---|
| A, outils en parallèle | 6,47 | **×1,05** (×1,05 à ×1,06) | ×1,08 |
| B, réponses raccourcies | 7,25 | **×1,11** (×1,10 à ×1,11) | ×1,07 |
| C, le code décide (A comprise) | 5,81 | **×1,17** (×1,15 à ×1,19) | ×1,25 |
| **B + C** | 5,81 | **×1,30 (×1,28 à ×1,31)**, soit environ 16 900 clients/h | ×1,33 |

Ce qui joue :
- chaque appel en moins retire un préremplissage (les 66 tokens recalculés, plus le neuf), un premier token (0,23 s fixes, plus l'attente), et le temps d'outil ;
- chaque token de réponse d'outil en moins retire du préremplissage, qui fait 40 % du temps de la carte après le MTP, et du contexte relu à chaque pas.
- **Le tour moyen à 150/min passe de 3,13 à 2,28 s**, pour la même qualité si le contrôle tient.
- La marche se joue **avec astérisque**, puisqu'elle change l'agent : la qualité au calme et sous charge tranche (protocole, marche 4).

#### (4) Les poids en 4 bits sur H100 [S, source de vLLM 0.32.0 et dépôts]

**Ce qui est publié et épinglable** :
- **`google/gemma-4-31B-it-qat-w4a16-ct`**, révision `52f3f65bc7a02d555763bc923bd1d9094898219d`, Apache-2.0, sans accès restreint ([dépôt](https://huggingface.co/google/gemma-4-31B-it-qat-w4a16-ct)). C'est un point de contrôle **entraîné pour la quantification (QAT)** par Google, au format compressed-tensors :
  - int4 symétrique, **en groupes de 32**, activations non quantifiées ;
  - la vision et `lm_head` sont exclues (`config.json`).
  - La carte ne donne **aucune table de qualité contre le BF16**. La presse dit « presque toute la précision » ([Unsloth](https://unsloth.ai/docs/models/gemma-4/qat), secondaire).
  - **La carte précise qu'avec le MTP, la tête doit être un point de contrôle QAT de même précision.** Seul `google/gemma-4-31B-it-qat-q4_0-unquantized-assistant` existe.
- **Ailleurs** : W4A16 communautaires (Intel AutoRound, GotoAI, non calibré ; [liste](https://huggingface.co/Intel/gemma-4-31B-it-int4-AutoRound-V2)), NVFP4 de NVIDIA (pour Blackwell). **Aucun W4A8 FP8 publié pour Gemma 4 31B.**

**Ce que vLLM 0.32.0 sait servir sur Hopper** :
- **W4A16 (activations BF16) : Marlin ou Machete** (`mixed_precision/machete.py`, SM90). Les produits linéaires du préremplissage tournent au débit BF16, deux fois moins vite que notre FP8 actuel.
- **W4A8 FP8 : CUTLASS** (`mixed_precision/cutlass.py`, `CutlassW4A8LinearKernel`). SM90 seulement, int4 sans zéro, **groupes de 128 seulement**, activations FP8 par token. Le point QAT de Google, en groupes de 32, **ne passe pas par ce chemin**.

**Gains prédits sur notre forme** [C] :

| Poids | Octets lus par pas | Préremplissage | Après FP8 et MTP (plafond 64) | Sur la base (64, sans MTP) |
|---|---|---|---|---|
| W4A16 QAT de Google | ×0,60 | ×1,85 (BF16) | **×0,80 (×0,74 à ×0,82) : on perd** | ×1,07 |
| W4A8 FP8, groupes de 128 | ×0,56 | ×1,0 à ×1,3 [H] | **×1,10** (×1,03 à ×1,18) | ×1,42 |

- **Le W4A16 est écarté.** Après le MTP, la carte passe 40 % de son temps à préremplir, et le W4A16 double ce temps-là. Il ne gagne que sans MTP.
- **Le W4A8 serait juste, mais il faut le fabriquer** :
  - soit avec llm-compressor (GPTQ, W4A8 FP8, groupes de 128), environ 1 à 2 h de H100 pour calibrer, soit 2,50 à 5 $ ;
  - soit en requantifiant le QAT en groupes de 128, ce qui perd une partie de l'avantage du QAT.
  - Sa qualité n'est publiée nulle part pour Gemma 4.
  - Son noyau CUTLASS est à mesurer au préremplissage : à ×1,3, le gain tombe à ×1,03.
- **Contrôle par le rejeu forcé** : même tokenizer, donc les traces de la base se rejouent telles quelles sous le nouveau point de contrôle (configuration `qat-w4a16` ajoutée à `outils/rejeu_force.py`), avec la règle des trois bruits. Puis 90 tâches au calme. Le W4A8 aura sa configuration quand le point de contrôle existera.

#### (5) Le classement, après le FP8 et le MTP de ce soir

| # | Levier | Gain prédit | Qualité, contrôle | Travail | Carte |
|---|---|---|---|---|---|
| 1 | **L'agent qui travaille moins, B + C** (le code décide, réponses raccourcies) | **×1,30** (×1,28 à ×1,31) ; tour −27 % | astérisque : réussite au calme et sous charge (marche 4) ; les champs calculés réduisent le risque de faute | E1, 2 à 3 jours, à sec | 1,5 h (3,40 $) : calme, 3 paliers |
| 2 | W4A8 FP8 (à fabriquer) | ×1,10 (×1,03 à ×1,18) | inconnue : rejeu forcé, calme | 1 jour, plus le calibrage | 3 h (7 $) |
| 3 | INT4 du cache (`int4_per_token_head`, ou INT4 glissantes + FP8 pleines) | **×1,00 à ×1,19** | moyen (section 2.9) | un argument (ou le greffon de la marche 10) | 1,75 h (4 $) |
| 4 | Plafond 128 | ×1,03 | nul | un argument | 0,5 h |
| — | ~~W4A16 QAT de Google~~ | ×0,80 après le MTP | — | — | — |

Sur l'INT4 du cache, la v10 prédisait ×1,16, en supposant que le temps de lecture suit les octets. La marche FP8 vient de montrer qu'il ne les suit pas : moitié moins d'octets, même temps par token. Si l'INT4 fait pareil, il ne vaut que la place, environ ×1,02. Il ne mérite une séance qu'après un banc de santé de 15 minutes qui montre un temps par token plus court.

**Au passage : une correction du modèle.** La boucle de préremplissage arrondissait le nombre d'appels par conversation (6,57 appels comptaient pour 7). Le drapeau `appels_fractionnaires` (`FORME_V12`) compte le dernier appel pour sa fraction. Les versions écrites gardent l'ancien calcul et leurs chiffres ; la référence de cette section passe de 13 316 à 13 003 (−2 %).

### 2.12 Le recalage sur la séance « plafond 64 » du 10/11 (version 13)

Séance `marches3-h100-20261109-2237` (`mesures/marches3-h100-10-11.md`). Calculs : `RECALAGE_V13`, `FP8_V13`, `MTP_V13`, `debit_v13`, `fourchette_v13` de `outils/modele_capacite.py`, classe R des tests.

#### (1) Pourquoi le FP8 du cache est plus lent (−13 %) [S, journaux ; C, modèle]

Trois causes, toutes lues dans les journaux de vLLM et de la séance :
1. **Un cache du préfixe plus grossier.**
   - Avec `--kv-cache-dtype fp8`, vLLM passe les pages à 64 tokens (« Setting kv cache block size to 64 for FLASH_ATTN backend(s) »), et le plus petit commun multiple des blocs, qui fixe la granularité du cache du préfixe, passe de 32 à **128 tokens** (« kv lcm block sizes 128 »).
   - Chaque appel recalcule donc la fin du dernier bloc entamé : **236 tokens préremplis par appel, contre 186 au moteur**, soit +27 %. Les tokens neufs passent de 2 128 à 2 625 par seconde, à 93–95/min.
2. **Le mélange FA3 et FA4.**
   - Le moteur sert toutes les couches en FA4 (« Using FA4 for all layers to avoid mixed FA3/FA4 penalty »).
   - Avec le FP8, vLLM prend FA3 pour les couches glissantes (têtes de 256) et FA4 pour les pleines (« per-layer FA3/FA4 selection for FP8 KV cache on SM90 »).
   - Au même lot et au même flux de tokens neufs, le temps par token est **1,1 fois celui du BF16, pour deux fois moins d'octets** : 29,4 ms contre 26,3 ms. La loi du temps par token en explique +2,2 ms par le lot et les tokens neufs ; il reste +0,9 ms au noyau.
3. **Un préremplissage plus lent pour les têtes de 256**, comme le signale le blog FP8 de vLLM (section 2.9) : de l'ordre de 5 %.

Décomposition sur le modèle, partant du moteur à 6 454 :
- deux fois moins d'octets au même temps : +2 % ;
- granularité de 128 : **−7 %** ;
- attention FP8 × 1,1 : −12 % en tout ;
- préremplissage × 1,05 : **−14 %**, soit 5 571 (mesuré 5 615).

Pour mémoire, si le FP8 suivait les octets, la marche ferait +42 %. **Le FP8 de vLLM 0.32.0 ne rapporte rien sur cette carte et pour cette forme ; il n'est à reprendre qu'avec un noyau maison, ou si vLLM garde des blocs de 32 en FP8.**

#### (2) Le recalage

- **k_dec 1,5, k_att 1,1, k_pre 2,25 → 2,55**, calés sur les 5 paliers de la base et du moteur à 64 séquences, avec 1,5 % d'écart quadratique sur le tour p95.
  - Les paliers à 64 montent plus haut en lot (29 séquences) qu'à 32. Ils montrent un coût par séquence plus fort et un coût fixe plus faible que la v9 : le creux k_att 0,6 à 1,0 de la v9 était mal contraint.
  - Moteur prédit **6 454, mesuré 6 455**.
- **Le MTP recalcule 121 tokens de plus par appel** : 357 mesurés, même à vide (3 requêtes en cours), contre 236 au FP8 seul. C'est sans doute un bloc de 128 tokens perdu à la fin de chaque requête, qui porte des tokens de brouillon non vérifiés [H sur la cause].
- **Son pas** : (15,5 ms + 0,86 ms × lot) / (1 − part du préremplissage). L'ordonnée est la lecture des poids et les passes de la tête ; la pente est calée sur le palier à 59 séquences.
  - Pendant la montée du palier à 185/min, le pas mesuré passe de 83 ms à 27 séquences à 163 ms à 59.
  - **Le débit plafonne vers 19 appels par seconde** : 185/min en demandait 22,7.
  - Le modèle rend la saturation : stable jusqu'à 160/min, débordé à 170 et à 185.

#### (3) Les prédictions (moteur, 64 séquences, gabarit, hôte 400 Gio)

| Marche | Limite prédite (clients/h) | Lot à la limite | Débits à jouer (/min) |
|---|---|---|---|
| Moteur (mesuré) | 6 455 | 23 | — |
| **MTP sans FP8** | **9 674 (9 284 à 10 013), ×1,50** | 32 | **130, 145, 160** |
| **Agent allégé** (`BANQUE_VARIANTE=allege`) | **9 737 (9 646 à 9 867), ×1,51** | 37 | **135, 150, 165** |
| **Agent allégé + MTP** | **12 706 (12 234 à 13 100), ×1,97** | 44 | **175, 190, 210** |
| (MTP sur FP8) | 9 301 | 31 | — |
| (MTP sans FP8, 128 séquences) | 9 682 : rien de plus | 33 | — |

- **Le MTP sans FP8 vaut ×1,50, pas ×2.** Il préremplit 61 % du temps, à cause des 121 tokens recalculés en plus par appel. Trouver la cause de ce recalcul vaudrait plus que le FP8 : sans lui, le MTP ferait 12 504 clients/h, ×1,94 sur le moteur au lieu de ×1,50 [C].
- Sans FP8, la place du cache est en BF16 (34,98 Gio avec la tête) : les caches gardés sur la carte tombent à 81 %, et l'hôte compense.
- **L'agent allégé** est rapporté à notre forme d'après la mesure d'E1 : 7,83 → 5,72 appels par conversation, soit −27 % ; lectures −40 % de tokens. Cela donne −1,98 appel, −73 tokens générés et −147 tokens de résultats d'outils par conversation. Il vaut autant que le MTP, sans toucher au service, et les deux se cumulent (×1,97).
- **Le robot devient l'instrument limitant** : à 210/min, il faut environ 12 appels de robot par seconde. OpenAI seul a cédé à 110/min (marche 1) ; il faut répartir entre plusieurs fournisseurs.

#### (4) La séance suivante, pour E2

H100 SXM chez Vast (environ 2,30 $/h). Arguments communs : moteur `"video":0` (cache de compilation vidé), gabarit, hôte 400 Gio, `--max-num-seqs 64`, `--max-num-batched-tokens 4096`, **sans FP8**. Robots répartis entre plusieurs fournisseurs. L'enregistrement des 200 conversations du 09/11 est réutilisé.

| # | Service | Ce qu'on joue | Durée |
|---|---|---|---|
| 0 | installation, poids de Gemma et de la tête | | 15 min |
| 1 | moteur | santé ; un palier de contrôle à **104/min** (mesuré 9,52 s) ; accord glouton deux fois (référence et témoin) | 35 min |
| 2 | + MTP (tête épinglée, 3 tokens) | paliers **130, 145, 160** ; acceptation par position ; accord glouton contre le moteur ; service arrêté, **rejeu forcé** : `vers-rejeu` (tokens du MTP) puis `rejouer --config moteur --lot 32`, et `marges` contre l'accord du moteur (environ 15 min) | 85 min |
| 3 | moteur, agent allégé (`BANQUE_VARIANTE=allege`, sans MTP) | 90 tâches au calme, 16 à la fois (astérisque) ; paliers **135, 150, 165** | 80 min |
| 4 | + MTP, agent allégé | paliers **175, 190, 210** | 65 min |

- **Durée** : environ 4 h 40, plus 4 redémarrages, soit **environ 5 h**. Minuterie à 5 h 30.
- **Coût** : Vast environ 11,50 $ (12,70 $ à la minuterie). Robots environ 8 $ : environ 22 000 conversations à 0,00037 $, dont 60 % aux marches 3 et 4. **Environ 20 $, plafond 23 $.**
- **Les débits visent bas** : le premier sous le coin bas de la fourchette, le dernier au centre. Arrêt de la marche au premier palier dont la file dépasse le lot, ou qui dépasse 30 s.
- **Le rejeu forcé du MTP se juge par `marges`**, contre la référence « moteur » en BF16, sans FP8 : verdict « arrondis » si aucun désaccord franc (plus d'un nat) et si 90 % des écarts sont sous 0,1 nat. Le témoin glouton (74 % au FP8 cette nuit) donne l'ordre de grandeur du bruit de regroupement.

### 2.13 MTP et agent allégé mesurés, ce qui reste, et le plan de fin (version 14)

Séance `marches4-h100-20261110-0400` (`mesures/marches4-h100-10-11.md`). Calculs : `MTP_V14`, `forme_allegee_v14`, `debit_v14` de `outils/modele_capacite.py`, classe S des tests. Règle du rejeu : `marges` de `outils/rejeu_force.py`, classe E de ses tests.

#### (1) Les 10 désaccords francs du MTP, un par un [S, fichiers de la séance]

Il s'agit des 400 appels de l'accord glouton. La référence est le moteur servi, en BF16 sans FP8 ; le candidat est le MTP servi. La « marge » est l'écart de log-probabilité sous le rejeu hors ligne du moteur, au premier désaccord.

| Appel | Où | Position | Marge | Moteur → MTP | Témoin du moteur (autre ordre) |
|---|---|---|---|---|---|
| 293 | S1, après un outil | 5 | 3,25 | « Je vais » → « Je vous » | stable jusqu'au token 37 |
| 90 | W2, après un outil | 16 | 3,00 | « PC-45258**6**9 » → « PC-45258**9** » | stable jusqu'au token 63 |
| 351 | W1, premier appel du tour | **0** | 2,13 | « Je » → appel d'outil | **bifurque au même token** |
| 140 | W1, après un outil | 15 | 1,94 | « plus » → « le » | bifurque plus tôt (token 4) |
| 238 | W1, après un outil | 4 | 1,88 | « Bonjour » → « De » | **bifurque au même token** |
| 65 | S3, après un outil | 5 | 1,88 | « ne » → « constate » | **bifurque au même token** ; et le choix du moteur n'est pas le premier choix du rejeu (2,25 nats dessous) |
| 244 | S1, premier appel du tour | 5 | 1,13 | « cet » → « cette » | stable jusqu'au token 15 |
| 127, 122, 336 | après un outil | 4, 35, 42 | 1,00 | « J' » → « Je », « vous » → « donc », « . » → « , » | 127 : même token ; 336 : plus tôt ; 122 : stable |

**Où ils tombent** :
- six sur dix dans les six premiers tokens de l'appel, le plus souvent au premier mot de la réponse visible, juste après la fin du canal de réflexion (« Je… », « Bonjour… ») ;
- un au tout premier token d'un appel (351). Ce token vient du préremplissage de la cible, **où le MTP n'intervient pas** : l'écart y est celui du service, pas de la vérification ;
- huit sur dix juste après un résultat d'outil, comme 73 des 111 désaccords en tout.

**La référence est instable aux mêmes endroits** : pour 4 des 10 appels, le témoin d'ordre du moteur, sans MTP, bifurque au même token. Pour 2 autres, il bifurque plus tôt dans le même appel.

**Le contrôle décisif est le bras de référence.**
- Avec le même rejeu, on mesure aussi la marge du token qu'avait choisi **le moteur servi**. Le moteur lui-même s'écarte du rejeu hors ligne : **6 désaccords à plus d'un nat** (8 à un nat ou plus, maximum 2,25), contre **7** pour le MTP (12 à un nat ou plus, maximum 3,25).
- Trois des « 10 francs » de l'outil valaient exactement 1,0 nat. Les log-probabilités viennent de logits BF16, par pas de 1/8 de nat ; ils passaient le seuil par un arrondi de flottant. Corrigé.
- La différence entre 7 et 6 n'a aucune portée statistique.

**Le seul désaccord qui change un fait donne raison au MTP.** Appel 90 : le résultat d'outil porte `"id": "PC-452589"`. Le MTP l'écrit juste ; c'est le moteur qui insère un « 6 » (pris dans le `credit_id` voisin, `PR-2595869`).

**Verdict sur la règle d'acceptation : la règle « zéro désaccord franc » était mal calée, pas le MTP.**
- Elle jugeait le candidat contre zéro, alors que la référence servie a elle-même autant de désaccords francs. Le service compte : regroupement, découpage, cache du préfixe.
- Règle corrigée dans `marges` : le candidat est jugé contre le **bras de référence**. Il passe si ses désaccords francs ne dépassent pas ceux de la référence de plus de deux écarts de Poisson (ici : 7 contre une borne de 11,3), avec la liste des pires cas à relire.
- Verdict recalculé sur les fichiers de la séance : **« comme la référence »**.
- **Une mesure de plus avant de figer le MTP dans le chiffre** : les **90 tâches au calme avec le MTP**. La qualité au banc tranche, comme pour toute marche ; elle n'a pas encore été mesurée pour le MTP.
- Si l'on veut un troisième bras propre : rejouer les tokens du témoin d'ordre sous la même configuration. C'est 5 minutes de carte ; on attend environ 6 francs.

#### (2) Pourquoi l'agent allégé seul déborde, et pourquoi il passe avec le MTP [S]

| | Appels par tour | Tokens générés par appel | Générés par conversation | Temps par token | Lot |
|---|---|---|---|---|---|
| Moteur, 104/min | 2,07 | 51,2 | environ 337 | 27,9 ms | 21,3 |
| Agent allégé, 135/min | **1,57** | **62,7** | **environ 340** | 33,7 ms | 27,8 |

- **L'agent allégé retire des appels, pas des tokens à décoder.** Les lectures enchaînées et les outils groupés font des messages plus longs : un appel de moins, mais autant de tokens générés par conversation. La v13 supposait 73 tokens de moins ; c'est faux, et c'est pourquoi elle prédisait 9 737.
- **Sans MTP, la carte est limitée par le décodage.** Vers 28 à 30 séquences, à environ 33 ms par token, elle produit environ 800 à 850 tokens par seconde. À 135/min, l'agent allégé en demande 30 % de plus qu'à 104/min ; il gagne en préremplissage et en latence, pas en décodage.
- **Les 96 % de cache de la carte à 150/min sont la conséquence du débordement, pas sa cause.** À 135/min, le cache est à 48 % pour 27,8 séquences, soit 0,67 Go par séquence, comme au moteur. À 150/min, 89 requêtes attendent et les préremplissages entamés retiennent leurs blocs.
- **Avec le MTP, chaque pas produit 3,4 tokens par séquence** : le décodage n'est plus le goulot, et ce que l'agent allégé retire (préremplissages, premiers tokens, attentes d'outils) compte de nouveau. De là, 11 667.
- **Le modèle recalé** (pas du MTP en BF16 : 15 ms + 0,80 ms par séquence, divisé par 1 − préremplissage ; 75 tokens recalculés en plus par appel) rend les 5 paliers validés à 4 % près :
  - MTP 4,65, 5,26, 6,31 s contre 4,60, 5,34, 6,76 ;
  - cumul 5,12 et 6,48 s contre 4,86 et 6,67 ;
  - agent allégé seul 11,45 s contre 11,94 ;
  - et le débordement du cumul à 210/min, par la mémoire du cache en BF16.
  - Limites du modèle : MTP 10 781, agent allégé seul 7 367, cumul **12 280** (mesuré 11 667, +5 %).

#### (3) Ce qui reste à gagner sur cette carte [C]

**Où en est-on ?** Dans la définition de la section 9 (carte parfaite, cache FP8 permis, sans décodage spéculatif), la limite physique de notre forme est de **39 852 clients/h**. Avec un MTP parfait à 3,41 tokens par pas, elle est de 55 831. **À 11 667, on en est à 29 %** (21 % si l'on compte le MTP dans la limite). On est parti de 4 % (référence à 1 657).

| Levier, sur le cumul (modèle 12 280) | Gain | Nature |
|---|---|---|
| Trouver la cause des 75 tokens recalculés en plus par le MTP | **×1,14** | source de vLLM, 0 $ ; un réglage ou un correctif |
| **FP8 « réparé »** : blocs de 32 et FA4 aussi pour les têtes de 256, donc deux fois la place sans les pertes mesurées | **×1,10** (×1,12 avec 128 séquences) | **le kernel maison de l'enveloppe** : un moteur greffé, ou un correctif de vLLM |
| Préremplissage 20 % plus efficace (`--max-num-batched-tokens` 8192, FA4 au préremplissage) | ×1,11 | réglage, à mesurer au banc de santé |
| Pas du MTP 20 % moins cher par séquence | ×1,05 | noyau |
| Plafond 128 | ×1,01 | rien sans place |
| FP8 de vLLM tel quel | ×0,96 | écarté |
| INT4 du cache, NVFP4 (v10) | ≤ ×1,0 attendu | **écartés** : même chemin de vLLM que le FP8 (Triton ou FlashInfer FA2), même problème de granularité, et le FP8 a montré que moins d'octets ne rend pas plus rapide |
| Kernel de préfixe partagé (v5) | ×1,00 à ×1,03 (v5) | écarté, comme prévu |
| **Tout ce qui précède** | **×1,45**, environ 17 700 clients/h, soit 45 % de la limite | |

Le kernel maison qui vaut l'enveloppe est donc le « FP8 réparé », pas le kernel de préfixe partagé. Mais le premier poste est la cause des 75 tokens du MTP, qui ne coûte qu'une lecture de source.

#### (4) Le plan de fin

**A. Ce qu'il faut encore mesurer avant le gel** (une séance de repérage, environ 2 h, environ 8 $) :
1. **La qualité au calme avec le MTP** : 90 tâches de développement, MTP et agent allégé. C'est la configuration finale.
2. **Le bras témoin du rejeu** : les tokens du témoin d'ordre, rejoués sous le moteur (5 min), pour clore la règle.
3. **W3 avec l'agent allégé** (9/15, −2,2 points en tout) : rejouer W3 par API, plusieurs graines, avec et sans variante. C'est le travail d'E1, quelques dollars de robots. La marche ne garde l'agent allégé que si W3 revient dans le bruit.
4. **La capacité des robots** à 200/min et plus, répartis entre plusieurs fournisseurs, et l'empreinte du robot.
5. **Optionnel, avant le gel seulement** : la cause des 75 tokens recalculés par le MTP (lecture de source, 0 $) et, si l'enveloppe kernel part, le FP8 réparé. Après le gel, rien de cela n'entre dans le chiffre.

**B. Ce qui doit être figé** (un commit, dont l'empreinte est publiée avant la première séance officielle ; protocole v6, §§ 2 à 11) :
- **Modèle** : `google/gemma-4-31B-it` révision `842da3794eaa…` ; tête MTP `google/gemma-4-31B-it-assistant` révision `627c5ec1458b…`.
- **Moteur** : vLLM 0.32.0, commit `5df63a7`.
- **Service** :
  - gabarit des outils figés (`gabarit_sha256` `c86277cb…`) et `--chat-template-content-format string` ;
  - `--quantization fp8` (poids), cache BF16, `"video":0` avec cache de compilation vidé ;
  - `--max-num-seqs 64`, `--max-num-batched-tokens 4096` ;
  - hôte 400 Gio (connecteur simple, tant que `/dev/shm` < 420 Gio) ;
  - MTP à 3 tokens proposés ;
  - `--enable-prompt-tokens-details`.
- **Banc** :
  - règlement et outils (`empreinte_reglement_outils` `5865e4638cd6d695`), 17 outils, `BANQUE_VARIANTE` (vide, ou `allege` selon A.3) ;
  - correcteur ; `MAX_TOKENS` 512 ; température 0.
- **Robot** : GPT-6 Luna, température 0, `max_tokens` 200, empreinte du prompt `b69bce3d35d12704`, fournisseurs répartis (liste figée) et patience de 30 s.
- **Charge** :
  - calendrier par blocs de 6 ;
  - réflexion « réaliste » ;
  - délai d'outil de 300 ms ;
  - paliers officiels de 10 minutes de chauffe (jamais moins de 4), 15 minutes de fenêtre, vidage complet ;
  - conditions de validité d'un palier : tour p95 sous 10 s, premier token, pannes, régime stable, carte saine, orphelines, générateur, file inférieure au lot.
- **Qualité** : réussite au calme sur les tâches de test, règle de l'astérisque (−3 points au plus, tokens générés à −20 % au plus) ; rejeu forcé jugé par `marges` (bras de référence) et la règle des trois bruits.
- **Graines** : développement 2026 ; **graine officielle tirée au moment des séances** (`charge.calendrier tirer`), son empreinte commitée avant.

**C. La campagne officielle** :
- **Tâches de test** : les 90 tâches de test, dont les 45 écrites par l'agent indépendant. Graine officielle.
- **Deux machines** : deux H100 SXM chez Vast, sur deux hôtes différents (si possible dans deux centres de données), jouées en même temps. **Le chiffre retenu est le plus bas des deux** (§ 7).
- **Ce qu'on joue sur chaque machine** :
  - la **référence** (24, 26, 28/min) ;
  - la **configuration finale** (MTP et agent allégé, ou MTP seul selon A.3), à **170, 185, 195/min**. On vise sous les 11 667 du repérage : 175 et 190 y étaient validés, 210 débordait ;
  - chaque configuration a sa santé et ses 90 tâches au calme ;
  - les marches intermédiaires ne sont pas rejouées : elles restent décrites par le repérage.
- **Durée** : un palier officiel dure environ 37 min (chauffe, fenêtre, vidage). Par machine : installation 20 min ; référence 2 h 10 (calme 30 min, 3 paliers) ; finale 2 h 20 ; soit **environ 5 h**.
- **Coût** : Vast environ 23 $ (2 × 5 h à 2,25 $/h) ; robots environ 12 $ (environ 31 000 conversations à 0,00037 $). **Environ 35 $, plafond 45 $.** Dans le budget : environ 78 $ dépensés sur 200, dont l'enveloppe kernel de 60 $ intacte.
- **Puis** : la courbe de sensibilité au règlement (×2, ×4, 36 000 tokens), descriptive, sur une seule machine si le budget le permet (environ 3 h, 10 $).

### 2.14 La cause des tokens recalculés par le MTP, et la voie du kernel (version 15, à sec)

#### (1) Les 75 tokens recalculés par le MTP : un réglage, pas un kernel [S, source de vLLM 0.32.0]

- **La cause.** Avec un brouillon « à la EAGLE » (méthodes `eagle`, `eagle3`, `mtp`, `dflash`, `dspark` : `SpeculativeConfig.use_eagle`, `vllm/config/speculative.py`, l. 1944–1948), le gestionnaire du cache **jette le dernier bloc trouvé** dans le cache du préfixe :
  - `SlidingWindowManager._contiguous_blocks_for_hit` : « Need to drop the last matched block if eagle is enabled » (`vllm/v1/core/single_type_kv_cache_manager.py`, l. 943–952) ;
  - `replay_boundaries` (`vllm/v1/core/kv_cache_coordinator.py`, l. 65–86).
  - Chaque appel recalcule donc un bloc entier de plus. Le bloc vaut 32 tokens au moteur et 128 avec le FP8.
- **Ce qu'on a mesuré colle à cette cause** :
  - moteur : 187 tokens préremplis par appel ; MTP : 222 à 263, soit +35 à +76 ;
  - FP8 : 236 ; FP8 + MTP : 357, soit +121, presque un bloc de 128.
  - Le reste de l'écart vient des tokens du dernier pas, acceptés après la dernière mise en cache (`allocate_slots` ne met en cache que jusqu'à `request.num_tokens` : `kv_cache_manager.py`, l. 623–631).
- **Pourquoi ce bloc est jeté** : un brouillon EAGLE a son propre cache, qu'il doit reconstruire avec les états cachés de la cible sur ces positions.
- **La tête `gemma4_mtp` n'a pas ce besoin** : elle n'a que des projections Q et lit le cache de la cible (`gemma4_mtp.py`, l. 5–7). Elle ne prend l'état caché que de la dernière position, recalculée de toute façon.
- **Le réglage existe** : `disable_eagle_block_drop` (`speculative.py`, l. 452–456), « expérimental, pour mesurer l'effet sur l'acceptation de la réutilisation de ce bloc ». Il se met dans `--speculative-config` (`"disable_eagle_block_drop": true`). Le connecteur de l'hôte le suit (`simple_kv_offload/manager.py`, l. 204), et vLLM prévient au démarrage.
- **Risque** : l'acceptation. La justesse ne bouge pas : la vérification gloutonne reste exacte (section 2.10).
- **Prédit** [C, `debit_v14(recalcul_mtp=10)`] : **×1,12** sur le cumul (modèle : 12 280 → 13 764), soit environ **13 100 clients/h** rapporté au mesuré (11 667). Il resterait une dizaine de tokens de plus qu'au moteur.
- **À jouer au repérage d'avant gel** (protocole v7, § 16.4) : acceptation par position, tokens recalculés par appel, rejeu des tokens contre le moteur, paliers à 185, 200 et 215/min. Une seule relance de service.

#### (2) La voie du kernel : le « FP8 réparé »

**Ce qui relève vraiment d'un kernel.** Le FP8 de vLLM perd pour trois raisons (section 2.12), dont deux se règlent sans kernel :
- **Le mélange FA3/FA4** : il est choisi par `Gemma4Config` pour le FP8 sur SM90 (`vllm/model_executor/models/config.py`, l. 229–283), mais `--attention-config '{"flash_attn_version":4}'` impose FA4 partout. Le chemin FA4 SM90 « FP8-KV-dequant » prend une requête BF16 et déquantifie K et V dans le noyau (`flash_attn_interface.py`, l. 437–473). Mais **vLLM ne déclare la taille de page que pour les têtes de 512** : son fonctionnement en têtes de 256 est à vérifier [H].
- **La granularité de 128 tokens, elle, tient au noyau.** « The SM90 FP8-KV-dequant kernel uses a 64-token TMA tile/page » (`flash_attn.py`, l. 298–324) impose des pages de 64 aux couches pleines. L'égalisation des pages en fait 128 pour le cache du préfixe (section 2.12). vLLM ne permet pas de succès partiels de bloc pour un modèle sans Mamba (`partial_hash_hits_enabled`, `kv_cache_utils.py`, l. 750–780) : `--prefix-match-unit` n'y change rien.

**Prédictions** sur le cumul avec le bloc gardé (modèle 13 764) [C, `debit_v14`] :

| Variante | Gain |
|---|---|
| FP8 de vLLM tel quel | ×0,98 |
| FP8 + FA4 partout (réglage), granularité de 128 restante | ×1,01 |
| **FP8 réparé : pages de 32 pour les têtes de 512** | **×1,11** (64 séquences), **×1,13** (128 séquences) |
| Total sur le mesuré | environ 13 100 → 14 500 à 14 800 clients/h |

Sous le MTP, tout le gain vient de la place, qui fait grossir le lot, et des 50 tokens qui ne sont plus recalculés. Le modèle du pas du MTP est empirique : une lecture du cache plus rapide n'y paraît pas, ce qui rend la prédiction prudente.

**Le plan, pas à pas** (enveloppe de 60 $ ; H100 à environ 2,30 $/h) :

| Étape | Où | Quoi | Point d'arrêt | Coût |
|---|---|---|---|---|
| K0 | Mac, 0 $ | Extraire de l'image les sources CuTe DSL de FA4 (`vllm/vllm_flash_attn/cute`, absentes de nos sources) ; lire le noyau SM90 FP8-dequant ; écrire le changement : une page de 32 tokens, soit deux boîtes TMA de 32 par tuile de 64, soit le chemin de chargement paginé sans TMA ; écrire la référence mathématique (FA4 BF16 sur K et V déquantifiés) | le noyau suppose-t-il 64 ailleurs que dans la boîte TMA ? Si oui, on replanifie | 0 $ |
| K1 | H100, 45 min | Sans kernel :<br>(a) `--kv-cache-dtype fp8 --attention-config '{"flash_attn_version":4}'`, santé et un palier ;<br>(b) `--attention-backend TRITON_ATTN --kv-cache-dtype fp8` (Triton accepte le FP8 et les blocs de 16, sans contrainte de 64), santé ;<br>(c) microbanc de l'attention aux formes du banc (têtes de 256 et 512, requête de 1 et de 4 tokens, contexte de 6 300, lot de 40) : FA4 BF16 contre FA4 FP8 contre Triton FP8 | **n°1** : si (b) est à moins de 10 % de FA4, la granularité se règle **sans kernel** (marche de réglage) ; si (a) montre que FA4 FP8 en tête de 256 est faux ou lent, le kernel doit aussi couvrir la tête de 256 | 1,70 $ |
| K2 | H100, environ 4 h | Le noyau à pages de 32 : modifier le noyau CuTe, puis un test unitaire contre la référence, au niveau 1 de la section 5 (mêmes sorties aux arrondis près). Microbanc contre les pages de 64 | **n°2** : pas plus de 5 % plus lent que les pages de 64, sinon arrêt | 9,20 $ |
| K3 | H100, 1,5 h | Dans vLLM : un greffon de `_get_sm90_fa4_fp8_kv_block_size` à 32, et vérifier « kv lcm block sizes 32 » au démarrage ; rejeu forcé contre la base (trois bruits ; le FP8 reste avec astérisque) | **n°3** : granularité de 32 vérifiée et rejeu dans le seuil | 3,50 $ |
| K4 | H100, 2 h | Sur la configuration finale : FP8 réparé avec 64 puis 128 séquences ; 90 tâches au calme ; 3 paliers en visant bas | prédit ×1,11 à ×1,13 | 4,60 $ |

- **Total : environ 19 $** (25 $ avec 30 % de marge), dans l'enveloppe.
- **La L4 ne sert pas ici.** FA4 SM90 (TMA, WGMMA) n'existe pas sur SM89 : tout ce qui touche au noyau exige une H100. La L4 ne garde que la mise au point du greffon côté vLLM et le repli Triton.
- **Règle de la méthode** : à deux fois la durée d'une étape, on s'arrête et on replanifie.
- **Avant ou après le gel** : le kernel n'entre dans le chiffre officiel que s'il est accepté avant le gel (protocole v7, § 10). Sinon, c'est une étude séparée, publiée comme telle.

**Ce qui n'est pas un kernel maison qui vaille** : le kernel de préfixe partagé (le préfixe tient dans le L2), le kernel K = V (×1,04), et le kernel géant (écarté).

### 2.15 Les débits du repérage d'avant gel et de la campagne (version 17, prédiction écrite avant)

**La prédiction** (modèle v14, `debit_v14`, section 2.13). Elle est ancrée sur la dernière mesure voisine : le cumul MTP + agent allégé du 10/11, 11 667 mesurés pour 12 280 au modèle, soit × 0,950, appliqué à toutes les lignes [C] :

| Service (moteur, gabarit, hôte 400 Gio, 64 séquences, sans FP8) | Modèle | **Prédit** | Repère mesuré |
|---|---|---|---|
| MTP seul | 10 781 | **10 243** (171/min) | au-delà de 9 600 : 160/min validé à 6,76 s |
| MTP + `disable_eagle_block_drop` (10 tokens recalculés en plus au lieu de 75) | 12 455 | **11 833** (197/min), soit ×1,16 sur le MTP seul | — |
| Agent allégé + MTP | 12 280 | 11 667 (194/min) | 11 667 |
| Agent allégé + MTP + `disable_eagle_block_drop` | 13 764 | **13 077** (218/min) | — |
| Référence | — | 1 657 (28/min) | 1 657 |

**Les grilles** (protocole v7, § 6 : d1 à d5 = 0,80 à 1,20 L ; on joue d2, puis l'on monte jusqu'au premier rejet, ou l'on descend une fois à d1) :

| Marche | d1 | d2 (premier joué) | d3 | d4 | d5 |
|---|---|---|---|---|---|
| MTP seul | 137 | 154 | 171 | 188 | 205 |
| MTP + `disable_eagle_block_drop` | 158 | 177 | 197 | 217 | 237 |
| Agent allégé + MTP | 156 | 175 | 194 | 214 | 233 |
| Agent allégé + MTP + `disable_eagle_block_drop` | 174 | 196 | 218 | 240 | 262 |
| Référence (campagne) | 22 | 25 | 28 | 30 | 33 |

- **La grille de la finale, pour la campagne**, se recalcule sur la limite **mesurée** au repérage d'avant gel pour la configuration retenue (L mesurée, × 0,80 à × 1,20), puis se commite avec le gel, avant le tirage de la graine.
- **Pour E2**, les scripts lisent des listes : la liste à jouer est d2, d3, d4, d5, avec d1 en repli si d2 est rejeté.
  - Exemple : `DEBITS_MTP_SEUL="154,171,188,205"`, repli 137 ; `DEBITS_SANS_DROP="177,197,217,237"`, repli 158.
  - Les scripts doivent s'arrêter **au premier palier rejeté**, pas seulement au premier au-delà de 30 s.
- **Deux remarques pour E2** :
  - le robot doit tenir 1,3 × 262/min pour la grille la plus haute, soit environ 340 conversations par minute sur une machine ;
  - la décision 2 (a) doit comparer deux services identiques. Si `disable_eagle_block_drop` est gardé, le cumul de référence n'est plus les 11 667 du 10/11 (mesurés sans lui). Il faut alors jouer la grille « agent allégé + MTP + `disable_eagle_block_drop` », ou comparer sans l'option des deux côtés.

### 2.16 La voie du kernel « FP8 réparé », préparée à sec (version 18)

**Ce que dit la source du noyau** (le fork de flash-attention de vLLM, commit `9cd61de` épinglé par `cmake/external_projects/vllm_flash_attn.cmake`, récupéré dans `~/.cache/agent-sous-charge/sources/flash-attention-vllm`) :
- **Le producteur FP8 du noyau FA4 SM90 est « TMA seulement »** et lit une page par tuile (`flash_fwd_sm90.py`, `load_fp8`, l. 793–906). L'interface l'impose : « requires the paged-KV page_size == tile_n », car une page différente donnerait un atome TMA nul (`interface.py`, l. 959–973).
- **Pour les têtes de 512, la tuile fait 64 tokens**, d'où les pages de 64 que vLLM déclare (`flash_attn.py`, l. 298–324), puis la granularité de 128 au cache du préfixe.
- Le consommateur (déquantification FP8 → FP16 vers sK et sV, puis les produits) lit la tuile entière dans un tampon unique `sStage`. Il ne dépend pas de la façon dont la tuile a été remplie.

**Le correctif** (`kernel/fa4_fp8_pages/patcher.py`, appliqué à une **copie** des noyaux, avec des ancres vérifiées) :
- Une tuile de 64 se remplit par **deux copies TMA d'une page de 32 lignes**, vers les deux moitiés de `sStage`, sur la même barrière. Le nombre d'octets attendus (la tuile) ne change pas.
- La boîte TMA est la tranche des 32 premières lignes de la disposition de la tuile, avec ses pas (`composition` par `(32, d):(1, 64)`). Une tranche de 32 lignes commence sur une frontière de 1 024 octets de l'entrelacement 128 B.
- La table de pages se lit en colonne `n × 2 + j`. Sa largeur doit être paire, ce que l'interface vérifie (vLLM : 32 768 / 32 = 1 024 colonnes).
- La taille de page entre dans la clé de compilation.
- Le chemin d'origine (page = tuile) reste celui d'avant : une copie par tuile, même ordre.

**Le greffon** (`kernel/fa4_fp8_pages/greffon/sitecustomize.py`) **ne fait rien sans `AGENT_FA4_FP8_PAGE`** : le service par défaut reste intact. Avec `AGENT_FA4_FP8_PAGE=32` et `AGENT_FA4_CUTE_DIR` :
- il charge `vllm.vllm_flash_attn.cute` depuis la copie corrigée ;
- il rend 32 au lieu de 64 pour les têtes de 512 en FP8 ;
- il ne relève plus la taille de bloc préférée.
- Avec `--block-size 16`, l'égalisation des pages donne 32 tokens aux couches pleines, et le plus petit commun multiple vaut 32. Le journal doit le dire (K3).
- Une erreur du greffon arrête le processus : Python avale les erreurs de `sitecustomize`, et le test à sec l'a montré.

**L'outil de comparaison** (`kernel/fa4_fp8_pages/banc_attention.py`) :
- **K1, temps** : médiane de 50 appels, aux formes du banc (MTP : 4 tokens de requête, lot de 40, contexte de 6 300 ; préremplissage : morceaux de 256), sommés sur les 50 couches glissantes et les 10 pleines, découpes bornées à 1.
- **K2, sorties de la couche pleine** sur le même contenu logique du cache (FP8 à l'échelle 1,0), avec seule la pagination qui change :
  - **au bit près** contre le noyau d'origine à pages de 64 (ou 1 ulp FP16 sur 0,01 % des éléments au plus, puisque l'ordre de réduction est le même) ;
  - **invariance au lot** (4 requêtes seules contre dans le lot de 40, au bit près) ;
  - vitesse dans les 5 %.
- **De bout en bout**, le rejeu forcé (`outils/rejeu_force.py`, configurations `fp8-pages32` et `fp8-triton`) se juge contre `fp8` (pages de 64, le même calcul), par la règle des trois bruits. La configuration du greffon refuse de tourner si son environnement n'est pas posé au lancement (`env_requis`).

**Les quatre points d'arrêt**, écrits d'avance dans `kernel/fa4_fp8_pages/decisions.py` :

| Étape | Règle | Si non |
|---|---|---|
| **K1, n°1** | Triton FP8 (blocs de 16, granularité de 32 sans kernel) à 10 % de FA4 BF16 au décodage du MTP **et** au préremplissage → **voie Triton**, sans kernel | voie noyau : K2 |
| K2 | au bit près (ou 1 ulp sur 0,01 % au plus), invariant au lot, ≤ 1,05 × le temps à pages de 64 | arrêt, retour au Mac |
| K3 | « kv lcm block sizes 32 » au journal et rejeu « équivalent » | arrêt |
| **K4** | **gain > 5 %** sur la configuration finale, même machine, et perte cumulée ≤ 3 points au calme (4 passages) | le FP8 reste écarté du chiffre |

**La prédiction, revue honnêtement** [C, `debit_v14`] :
- Sur la configuration finale avec le bloc gardé : **×1,08** si la granularité tombe à 32 et si le préremplissage FA3 des têtes de 256 garde ses 5 % de surcoût.
- ×1,04 si la granularité reste à 64.
- ×1,11 si le préremplissage ne coûte rien.
- La v15 disait ×1,11 à ×1,13 : elle supposait le préremplissage neutre.
- **Avec le seuil de 5 %, le kernel ne passe que dans le cas central ou meilleur.** On l'écrit avant de louer.

**Où chaque chose se vérifie** :

| | Mac (fait, 0 $) | L4 | H100 |
|---|---|---|---|
| Le correctif s'applique au commit épinglé, compile (syntaxe), refuse une autre version | **oui** (`outils/test_kernel_fp8.py`, classe A) | | K0, sur les noyaux de l'image |
| Le greffon : inactif par défaut, actif sous la variable, arrêt sur erreur | **oui**, dans un vrai sous-processus avec un faux vLLM (classe B) | | K3 (journal) |
| La correspondance des pages et la largeur de la table | **oui** (classe C) | | K2 |
| Les règles de décision | **oui** (classe D) | | |
| Le noyau tourne, au bit près, invariant au lot, vitesse | non : CuTe DSL ne compile que pour SM90 | **non** : FA4 SM90 (TMA, WGMMA) n'existe pas sur SM89 | **K2** |
| La voie Triton FP8 | non (pas de torch sur le Mac) | possible pour la justesse, inutile pour la vitesse | **K1** |
| L'équivalence de bout en bout et le gain | | | **K3, K4** |

**La séance** : `pod/kernel-fp8-h100.sh` et `pod/page-depense-kernel-fp8-h100.md`. Environ 5 h 25, minuterie à 6 h, environ 19 $ (plafond 23 $) sur l'enveloppe kernel. Le lanceur du Mac et la répétition à sec sont à écrire par E2.

## 3. Les marches, une par une

Chaque prédiction compare la marche seule à la référence : forme mesurée (section 1.3), H100 SXM. Le tableau de classement donne le centre (k_dec 2,5, k_att 1,6, k_pre 3,3) et les 8 coins ; les sous-sections 3.3 à 3.9 détaillent au coin k_att = k_dec = 2,5 de la version 2 ; la section 3.2 est en version 4. Coûts au tarif Runpod Community du 08/11 (H100 SXM 2,69 $/h, H100 PCIe 1,99 $/h, L4 0,44 $/h) [S, `banc/arbitrage-cloud.md`]. Durée de carte d'une marche ordinaire : 1,5 h (repérage de 3 débits et contrôle), 20 minutes de démarrage comprises, comme dans le budget de Fable (I9).

**Le classement au règlement naturel** [C, marche seule ; centre, puis pire et meilleur des 8 coins] (refait par `python3 outils/modele_capacite.py`, tableau « KB1 ») :

| Marche | Mistral | Gemma |
|---|---|---|
| Gabarit qui fige les outils dans le préfixe | **×4,03** (×2,19 à ×4,57) | **×1,95** (×1,55 à ×2,12) |
| Cache KV en FP8 | ×1,09 (×1,07 à ×1,28) | ×1,39 (×1,28 à ×1,44) |
| Cache gardé sur l'hôte | ×1,00 (×1,00 à ×1,03) | ×1,66 (×1,35 à ×1,77) |
| Agent : 25 % d'appels en moins | ×1,14 (×1,09 à ×1,21) | ×1,17 (×1,12 à ×1,25) |
| Décodage spéculatif (1,8 token par pas) | ×1,17 (×1,09 à ×1,30) | ×1,18 (×1,10 à ×1,34) |
| Kernel de préfixe partagé, seul | ×1,09 (×1,06 à ×1,23) | ×1,03 (×1,03 à ×1,09) |
| Kernel, **après le gabarit** (L2 inutile) | ×1,65 (×1,42 à ×2,79) | ×1,14 (×1,12 à ×1,29) |
| Kernel, après le gabarit, **L2 servant la moitié** | ×1,27 (×1,21 au pire coin) | ×1,07 |
| Kernel, après le gabarit et le FP8 (L2 inutile) | ×1,67 (×1,42 à ×2,23) | ×1,08 (×1,07 à ×1,21) |
| Kernel géant | ×1,04 (×1,02 à ×1,06) | ×1,04 (×1,02 à ×1,07) |

À 36 000 tokens de règlement, au centre : Mistral, gabarit ×2,28 (×1,41 à ×2,63), kernel seul ×1,47 (×1,36 à ×2,46), kernel après le gabarit ×5,10 (×3,94 à ×9,89), FP8 ×1,23 ; Gemma, FP8 ×1,60, gabarit ×1,56, kernel seul ×1,22.

**Ce que KB1 change** : chez Mistral, le pire coin du gabarit (×2,19) bat le meilleur coin de toutes les autres marches : le classement tient quelles que soient les efficacités. Chez Gemma, gabarit, hôte et FP8 se recouvrent ; seul le centre les classe.

Cumulée dans l'ordre de cette section, au centre, tout l'escalier mène Mistral de 2 677 à 29 106 clients/h au règlement naturel (40 % de la limite), et de 1 077 à 16 193 à 36 000 tokens (30 %). Gemma passe de 2 734 à 21 624 (48 %) [C, version 4]. La fin de l'escalier est imposée par le calcul : elle ne dépend plus de k_att. Ce n'est pas une promesse : chaque facteur porte ses inconnues, et le profileur décide de l'ordre réel.

Ce que le modèle ne voit pas : les réglages fins de vLLM, la file d'attente près de la saturation, la qualité. Ces marches-là n'ont qu'une prédiction qualitative, dite comme telle.

### 3.0 L'escalier de Gemma, remis en ordre sur les mesures H100 (version 5)

> **Dépassé par la section 2.6 (version 6)** pour la référence, le gabarit et l'hôte. La version 5 croyait que la carte gardait la moitié des caches entre deux tours ; elle n'en garde presque aucun.

Chaque marche seule contre la référence mesurée (2 461 clients/h), puis cumulée dans cet ordre [C, `debit_h100`, tests de la classe K] :

| Marche | Seule (centre) | Fourchette des coins | Cumulée |
|---|---|---|---|
| 0. Gabarit : les outils entre le règlement et le bloc session (gabarit `..._outils_figes.jinja`, ou bloc session sorti du message système) | **×1,60** | ×1,37 à ×1,77 | 3 940 |
| 1. Moteur d'attention : FLASH_ATTN en FA4, par `"video":0` | ×1,04 [H : k_dec × 0,95] | ×1,02 à ×1,04 | 4 102 |
| 2a. Cache gardé sur l'hôte pendant la réflexion | ×1,47 | ×1,26 à ×1,70 | 5 362 |
| 2b. Cache KV en FP8 (astérisque ; FA3 pour les couches glissantes) | ×1,47 | ×1,37 à ×1,57 | 8 368 |
| 3. Décodage spéculatif MTP, tête `gemma-4-31B-it-assistant` (2,5 tokens par pas, 3 proposés, brouillon 12 %) | **×1,61** [H : acceptation] | ×1,35 à ×1,95 ; ×1,39 à 1,8 token par pas, ×1,71 à 3 | 17 661 |
| 4. Kernel de préfixe partagé | ×1,05 | ×1,03 à ×1,09 | 19 732 |

- **La marche la plus grosse pour Gemma** :
  - le **gabarit** (×1,60), qui repose entièrement sur nos mesures ;
  - et le **MTP** (×1,61 au centre), à égalité, mais sur une acceptation supposée : la PR vLLM #41745 mesure ×3,19 sur H100 avec 8 tokens proposés, à **une seule** requête, et rien à plusieurs.
  - On joue le gabarit d'abord : il est sûr, et il ne change rien au calcul. Le MTP vient après le moteur d'attention, qui lui ouvre les graphes CUDA complets.
- **Pourquoi la mémoire pèse autant chez Gemma** : à la référence, 55 % seulement des caches survivent entre deux tours. Chaque conversation ouverte garde 839 Mo de fenêtre glissante, et 37,64 Gio ne tiennent qu'environ 37 conversations (839 Mo + 2 900 × 81 920 o ≈ 1,08 Go chacune). Le cache sur l'hôte (×1,47) et le FP8 (×1,47) s'additionnent bien (×2,0 ensemble, de 4 102 à 8 368).
- **Le kernel de préfixe partagé n'a pas de place chez Gemma** : ×1,05. Seules 10 couches sur 60 lisent le règlement (section 3.8).
- **Tout l'escalier** mène de 2 461 à 19 732 clients/h, soit **53 % de la limite physique** (37 451) [C]. Le lot passe à 68 séquences : c'est le cache FP8 et la mémoire du CPU qui le permettent.
- **Coût en heures de carte** :
  - gabarit : 1,2 h, 4,40 $ (section 3.2) ;
  - moteur d'attention : un redémarrage et 3 débits, 0,7 h, 1,90 $ ;
  - hôte : 1,5 h, 4 $ ;
  - FP8 : 2,5 h, 6,70 $ ;
  - MTP : 2 h, 5,40 $ ;
  - environ 22 $ pour les cinq.

### 3.1 Réglages de service (taille des lots, découpage des préremplissages, cache du préfixe, graphes CUDA)

- **Prédiction** [C, limitée] : le modèle prend déjà le cache du préfixe et les graphes CUDA (actifs par défaut dans vLLM 0.32.0). Pour `max-num-seqs`, il ne prédit rien.
- **`max-num-batched-tokens` compte plus qu'avant** : il fixe la taille des tranches de préremplissage mêlées au décodage. Or le préremplissage prend 40 à 75 % du temps de la carte. C'est le réglage le plus probable du petit balayage, avec `flash_attn_max_num_splits_for_cuda_graph` (32 par défaut) [S].
- **Risque** : faible. **Durée** : intégrée à la référence (balayage de 3 × 3 valeurs écrit d'avance). **Carte** : H100 seulement.

### 3.2 Le gabarit qui fige les outils dans le préfixe (marche n°1, proposée par E1, préparée à sec le 08/11)

- **Ce que c'est** : placer les 17 schémas d'outils **une fois pour toutes**, juste après le règlement et avant le bloc session du client. Ils entrent alors dans le préfixe partagé par toutes les conversations, et ils ne bougent plus d'un tour à l'autre. Rien d'autre ne change : ni les messages, ni les appels d'outils, ni leur analyse.

**Comment vLLM 0.32.0 construit le prompt, lu dans le code** [S] :
- **Mistral, `--tokenizer-mode mistral`** :
  - `vllm/renderers/mistral.py` appelle `MistralTokenizer.apply_chat_template` (`vllm/tokenizers/mistral.py`), qui passe par `MistralCommonBackend` de transformers jusqu'à `encode_chat_completion` de mistral_common, après avoir ramené les identifiants d'appels à 9 caractères (`truncate_tool_call_ids`).
  - `tekken.json` déclare la version v11, donc `InstructTokenizerV11`. Il hérite de `_message_position_to_encode_tools_settings = UserMessagePosition.last` : `[AVAILABLE_TOOLS]` est rangé devant le **dernier** message du client (`mistral_common/tokens/tokenizers/instruct.py`, `encode_user_message`). Mistral l'a lui-même déplacé au **premier** message du client à partir de v13 (`InstructTokenizerV13`).
  - **Aucune option ne le fige** : `--chat-template` et `chat_template_kwargs` sont refusés pour les tokenizers Mistral (`validate_request_params` : « chat_template is not supported for Mistral tokenizers »). `--tokenizer-mode hf` ne s'applique pas : le dépôt n'a ni `tokenizer.json` ni gabarit Jinja, seulement `tekken.json`.
  - **La solution retenue : un greffon vLLM**, `pod/gabarit_outils/` (point d'entrée `vllm.general_plugins`, chargé à l'analyse des arguments dans le processus du serveur d'API, `vllm/engine/arg_utils.py`). Actif seulement avec `GABARIT_OUTILS_FIGES=1`, il coupe le premier message système au marqueur `\n<session>` posé par l'agent d'E1, et rend : `[SYSTEM_PROMPT]` consignes + règlement `[/SYSTEM_PROMPT]` `[AVAILABLE_TOOLS]` schémas `[/AVAILABLE_TOOLS]` `[SYSTEM_PROMPT]` bloc client `[/SYSTEM_PROMPT]`, puis la conversation, sans plus jamais d'outils devant un message du client.
  - Le JSON des outils est produit exactement comme mistral_common le fait ; le format des appels et des résultats reste v11 ; `--tool-call-parser mistral` lit la sortie du modèle, qui ne change pas de format. L'état passe par une `ContextVar`, sûre même si vLLM rend les prompts dans un réservoir de fils (`make_async` dans le moteur de rendu).
- **Gemma 4 31B, gabarit Jinja** (`pod/tool_chat_template_gemma4.jinja`, celui de vLLM 0.32.0) :
  - les outils sont rendus à la fin du tour système, après **tout** le contenu du message système, donc après le bloc client ;
  - le gabarit ne les déplace pas d'un tour à l'autre : rien n'est recalculé entre deux tours ;
  - la solution retenue : une copie, `pod/tool_chat_template_gemma4_outils_figes.jinja`, qui coupe le message système au même marqueur et rend les outils entre le règlement et le bloc client, dans le même tour système. Elle passe par `--chat-template` (le dernier de la ligne de commande l'emporte).
- **Aucun changement de l'agent ni du serveur MCP** : la coupure se fait au marqueur que l'agent d'E1 pose déjà. `mcp_banque/` n'est pas touché.
- **Scripts** : `pod/servir-modele-outils-figes.sh` (installe le greffon s'il manque, pose `GABARIT_OUTILS_FIGES=1`, puis lance `servir-modele.sh` avec les mêmes arguments épinglés) et `pod/servir-gemma-outils-figes.sh`.

**La preuve à sec, avec les vrais tokenizers** [S, nos données] (`pod/verifier_gabarit.py`, sur 10 conversations de développement de l'essai à sec, refaites avec le règlement actuel du dépôt et les gabarits réellement servis) :

| | Mistral, avant | Mistral, après | Gemma, avant | Gemma, après |
|---|---|---|---|---|
| Préfixe commun entre deux conversations | 3 452 tokens | **6 044** | 3 545 | **5 578** |
| Recalculés au premier appel d'un tour suivant (moyenne) | **2 972**, dont 2 943 en plus du neuf | **29**, le neuf seul | 41, le neuf seul | 41 |
| Recalculés entre deux appels d'un même tour | 175, le neuf seul | 175 | 171 | 171 |
| Préremplis par conversation | **10 568** | **915** | 2 980 | 947 |

- Le règlement a grossi depuis le comptage d'E1 (commit `c2fde04`) : 3 354 tokens chez Mistral (3 183 dans `tokens.json`), 3 436 chez Gemma (3 259). D'où un préfixe partagé de 3 452 tokens au lieu de 3 279.
- Ces chiffres remplacent ceux des versions 2 et 3 dans le modèle (`FORMES_BANC`, version 4). Les 64 conversations de l'essai à sec, comptées par l'API, donnaient 2 957 tokens recalculés par tour : la même chose à 0,5 % près.
- **Répétition à sec** : `bash pod/a-sec-gabarit.sh` (environ 1 minute, 0 $) :
  - elle sert le faux agent par les deux scripts de la marche ;
  - elle y fait passer 6 conversations du banc d'E1 (serveur MCP, robots scriptés) à travers un proxy qui capture les requêtes (`pod/proxy_capture.py`) ;
  - elle rend ces 73 requêtes avec les vrais tokenizers, avant et après, et refait la preuve sur les 10 conversations enregistrées.
  - **Résultat du 08/11 : réussi**, sur les 7 contrôles. Sur les requêtes capturées : Mistral passe de 2 656 tokens recalculés en plus du neuf par tour à 0 ; le préfixe partagé passe de 3 452 à 6 044 tokens.

**Prédiction écrite d'avance** [C, `FORMES_BANC` version 4 ; centre k_dec 2,5, k_att 1,6, k_pre 3,3 ; 8 coins] :
- **Mistral** : de 2 677 à **10 792 clients/h**, ×4,03 (de ×2,19 à ×4,57 ; de 7 898 à 16 827 clients/h après). Rien qu'arrêter de déplacer les outils vaut ×1,58 ; les partager entre conversations fait le reste. 2 fois le règlement ×3,44 ; 4 fois ×2,87 ; 36 000 tokens ×2,28.
- **Gemma** : de 2 734 à **5 339**, ×1,95 (de ×1,55 à ×2,12).
- **La prédiction la plus facile à vérifier**, sans chercher la nouvelle limite : au débit de la référence, le tour moyen de Mistral passe de 10 s à **2,6 s**, et la part de la carte prise par le préremplissage de 68 % à **7 %**. Chez Gemma : 10 s à 4,0 s, 58 % à 15 %.
- Côté vLLM, `cached_tokens` (avec `--enable-prompt-tokens-details`) doit valoir 6 044 tokens environ au premier appel de chaque conversation chez Mistral (3 452 avant), et le prompt entier moins le neuf à chaque appel suivant.

**Le plan de mesure sur H100**, pour le modèle retenu à l'essai rapide, juste après lui, sur la même machine :
1. **k_pre d'abord, sur le serveur de la référence encore lancé** (5 minutes) : `pod/mesurer_k_pre.py` envoie le préfixe du banc suivi de 256 à 4 096 tokens neufs, une requête à la fois, et ajuste temps = c0 + k_pre × temps idéal. C'est l'inconnue n°1 du modèle : on remet la valeur dans `FORMES_BANC` et on **réécrit la prédiction avant de passer à la suite**.
2. **Relancer vLLM avec le script de la marche** (`servir-modele-outils-figes.sh` ou `servir-gemma-outils-figes.sh`, mêmes arguments ; 3 à 5 minutes, les poids sont déjà sur le disque). Vérifier la ligne `gabarit_outils actif` dans le journal (Mistral).
3. **Contrôle du prompt sur le vrai serveur** (1 minute) : `pod/verifier_gabarit.py conversations.json --url http://127.0.0.1:8000 --modele <id> --etiquette apres` passe les 10 conversations par `/tokenize` (messages et outils), donc par le vrai chemin du serveur, greffon compris. Code 0 attendu : aucun recalcul au-delà du neuf. Sinon, on arrête la marche et on garde la référence.
4. **Le rejeu au calme pour l'astérisque** (environ 10 minutes par configuration) :
   - les 90 tâches de développement, une fois chacune, mêmes graines, même robot, à 16 conversations à la fois, sous le gabarit de référence puis sous le nouveau ;
   - critère, fixé d'avance : la réussite ne baisse pas de plus de 3 points, différence appariée par tâche ;
   - à 90 tâches, l'erreur type de la différence est d'environ 2,3 à 3 points (calcul de Fable, I7) : le résultat est **descriptif**, et il compte dans le plafond de perte cumulée (3 points contre la référence, protocole section 8) ;
   - on publie aussi les actions graves, et la part de tours dont le premier appel d'outil est identique.
5. **Le débit** : trois débits autour de la limite prédite (protocole section 6), dont un **au débit de la référence** pour la prédiction facile du tour. Puis un profil Nsight Systems au palier de rupture (environ 40 minutes en tout).
6. **Ce qui arrête la marche** : un recalcul au contrôle n°3 ; une perte de plus de 3 points au calme ; ou un gain sous l'incertitude de la mesure.

**Durée et coût**, pour le modèle retenu :
- environ 1,2 h de H100 SXM, soit 3,25 $ à 2,69 $/h ;
- plus les robots : 180 conversations au calme et environ 600 en charge, à 0,0014 $, soit environ 1,10 $ ;
- **environ 4,40 $ en tout**. Pour les deux modèles, le double. Rien sur L4 : la mesure n'a de sens que sur la vraie carte.

- **Risque** :
  1. **La qualité** : le modèle a été entraîné avec les outils au dernier message (Mistral v11) ou après tout le message système (Gemma). Les placer entre le règlement et le bloc client sort de sa distribution : d'où l'astérisque et le rejeu au calme. Un second `[SYSTEM_PROMPT]` en milieu de prompt est inhabituel pour Mistral.
  2. Le protocole (B2) dit « client unique placé juste après le règlement » : il faudra écrire « juste après le préfixe partagé (consignes, règlement et, avec cette marche, schémas d'outils) ».
  3. Le greffon dépend des noms internes de mistral_common (testé avec 1.13.1, installé dans le venv des tokenizers). La version installée par vLLM 0.32.0 sur le pod doit être relue au contrôle n°3 ; si les noms ont changé, le contrôle échoue proprement (prompt d'origine, recalcul visible).
- **Où la placer** : en tête de l'escalier, parce que c'est elle qui change le régime. Après elle, le préremplissage ne domine plus et les autres marches (kernel compris) retrouvent du poids.

### 3.3 Cache KV en FP8 (astérisque)

- **Prédiction** [C] : Mistral ×1,13 au naturel (fourchette ×1,1 à ×1,3), ×1,32 à 36 000 tokens ; Gemma ×1,44 (×1,3 à ×1,4), ×1,67 à 36 000.
  - Le gain est faible chez Mistral au naturel : à 6 660 tokens de contexte et au lot de 21, le cache lu par pas (21 × 1,09 Go = 23 Go) pèse à peu près autant que les 23,6 Go de poids, et le préremplissage domine de toute façon.
  - Chez Gemma, le FP8 divise aussi par deux les 839 Mo de fenêtre glissante par conversation : plus de caches gardés entre deux tours.
- **Ce que d'autres ont mesuré** [S] : billet vLLM du 22/04/2026 (Red Hat AI, AWS), H100, FA3, Llama-3.1-8B.
  - Pente du temps entre tokens à 54 % du BF16 ; **seuil de rentabilité vers 7 000 tokens de contexte**. Notre contexte moyen (6 660 tokens au décodage, 7 194 à la fin) est pile à ce seuil : ce qui confirme le faible gain chez Mistral au naturel.
  - À 8 requêtes concurrentes et environ 20 000 tokens d'entrée : +14,9 % de débit.
  - Précision : au plus 1 à 2 points perdus sur du raisonnement et du long contexte, échelles non calibrées. **Rien sur l'appel d'outils.**
- **Transposition** [C] : leurs +15 % sont à concurrence fixe (8). Ils mesurent un pas, pas un débit sous seuil de latence. Chez nous, un pas plus court laisse le lot grandir jusqu'au seuil, ce que le modèle calcule.
- **Risque** : la requête est aussi quantifiée en FP8 avec FA3 [S] ; la précision n'a jamais été mesurée sur des appels d'outils ; chez Gemma, les couches de 512 passent par FA4 sur Hopper, en blocs de 64 tokens, et la PR qui combine FP8 et prédiction multi-tokens est encore ouverte (#49262) [S].
- **Durée et coût** : 1,5 h + 0,5 h de calme rejoué + 0,5 h d'équivalence, soit 2,5 h de H100, 6,70 $. H100 seulement.

### 3.4 Garder la mémoire des conversations sur l'hôte pendant la réflexion

- **Prédiction** [C] :
  - Mistral : **×1,00**. Le cache tient dans les 50 Go de la carte : environ 74 conversations ouvertes de 554 Mo à la référence, soit 41 Go.
  - **Gemma : ×1,54** au naturel (fourchette ×1,4 à ×1,7), ×1,14 à 36 000 tokens. La référence perd la moitié de ses caches entre deux tours, à cause des 839 Mo de fenêtre glissante par conversation ouverte.
- **Ce que d'autres ont mesuré** [S] : le connecteur `OffloadingConnector` de vLLM, 50 Go/s mesurés dans un sens entre H100 et CPU (billet vLLM du 08/01/2026, IBM Research). Pensieve, InferCept, CachedAttention et LMCache annoncent ×1,1 à ×14, mais **contre des vLLM sans cache du préfixe** : ces chiffres ne se transposent pas à 0.32.0.
- **Point technique** : par défaut, le connecteur ne décharge que les blocs écrits au préremplissage (`offload_prompt_only = true`) [S]. Les quelque 45 tokens générés au dernier appel seront recalculés au tour suivant ; c'est négligeable.
- **Risque** : moyen (connecteur récent ; `cpu_bytes_to_use` et `block_size` à choisir). **Durée et coût** : 1,5 h de H100, 4 $. **D'abord pour Gemma**, et seulement si le profil montre des évictions. H100 seulement.

### 3.5 Ordonnancement : priorité aux conversations commencées, préchargement

- **Préchargement juste avant la réponse probable du client** : **écarté par le calcul** [C].
  - Recharger une conversation depuis la mémoire du CPU coûte 554 Mo / 50 Go/s = 11 ms pour Mistral en BF16, et 1 071 Mo / 50 Go/s = 21 ms pour Gemma. Face à 10 s de budget par tour, cela fait 0,1 à 0,2 % ; le modèle donne ×1,00.
  - Littérature : **personne ne le fait** [S]. Continuum garde le cache pendant les appels d'outils de 2 s ou moins ; CachedAttention et LMCache préchargent les requêtes déjà en file ; KVFlow suit un graphe d'étapes connu.
- **Priorité aux conversations commencées** : vLLM 0.32.0 a `--scheduling-policy priority`, et la préemption prend alors la requête de plus faible priorité [S]. On peut faire un « PLAS » simplifié côté client (priorité = service déjà reçu) sans toucher au moteur.
  - Autellix annonce ×4 à ×15, mais contre vLLM 0.6.1 sans cache du préfixe ; contre une base optimisée, ×2 à ×4 [S].
  - **Prédiction** : le modèle ne la voit pas (il n'a pas de file). On attend un effet sur la queue près de la saturation, pas sur le débit au seuil : de 0 à +10 % [H]. Coût : 0,5 h greffée sur une marche, 1,30 $.
- **Refus poli à l'entrée** : une règle de comptage (échec), pas une optimisation ; rien à prédire.

### 3.6 L'agent : moins d'appels, outils en parallèle, réponses d'outils plus courtes

- **Prédiction** [C] : 25 % d'appels en moins par tour (de 2,29 à 1,72) donne ×1,16 chez Mistral (×1,1 à ×1,2) et ×1,19 chez Gemma (×1,1 à ×1,3) au naturel. Le délai d'outil pèse peu sur le débit : il compte dans le tour, pas dans la carte.
- **Nos données** : 34 tours sur 213 n'ont qu'un appel, 27 en ont 4 ou 5. Les appels d'outils génèrent 35,7 tokens en moyenne, les messages 53,0 [S, essai à sec].
- **Ce que d'autres ont mesuré** [S] : LLMCompiler (ICML 2024), latence ×1,4 à ×3,7 plus basse, avec GPT-3.5 et LLaMA-2 70B ; Gaia2 (ICLR 2026), où les appels d'outils en parallèle **dégradent** Llama 4 Maverick (−6,3 points, +71 s). Nos tours sont courts et souvent dépendants (lire avant d'écrire) : on ne transpose pas LLMCompiler.
- **Risque** : élevé sur la qualité ; le garde-fou « agent muet » du protocole (−20 % de tokens générés, astérisque) s'applique.
- **Durée et coût** : surtout du travail sur le Mac (E1), puis 1,5 h de H100 (4 $) et un rejeu au calme.

### 3.7 Deviner les mots à l'avance (décodage spéculatif)

- **Ce qui existe dans vLLM 0.32.0** [S] : `ngram`, `suffix` (il faut `arctic-inference==0.1.1`), `eagle3`, `draft_model`, `gemma4_mtp`, et un réglage qui baisse le nombre de tokens proposés quand le lot grossit (`num_speculative_tokens_per_batch_size`).
  - Gemma 4 31B a une tête officielle de Google (`google/gemma-4-31B-it-assistant`) et une tête EAGLE-3 de Red Hat (longueurs d'acceptation de 2,2 à 2,8 pour 3 à 5 tokens proposés sur du dialogue, sans mesure de vitesse).
  - **Mistral Small 3.2 n'a aucune tête publiée**. Ce sera donc n-grammes ou arbre de suffixes. Nos appels d'outils (JSON court et répétitif, 36 tokens) sont le terrain favorable de ces méthodes.
- **Ce que d'autres ont mesuré, avec leurs conditions** [S] :
  - SuffixDecoding : ×5,3 sur AgenticSQL et ×2,5 sur SWE-Bench, mais **au lot de 1** (Llama-3.1-8B, H100).
  - EAGLE-3 dans SGLang sur une H100 (Llama-3.1-8B) : ×1,81 au lot de 2, **×1,32 à ×1,48 entre les lots de 16 et 64**.
  - TurboSpec : la spéculation ne paie plus à partir du lot de 16 quand l'acceptation vaut 0,5.
  - MagicDec : au-delà d'environ 4 000 tokens de contexte, le gain monte avec le lot. Notre contexte moyen (6 660) est au-dessus.
  - PR vLLM #41745 : Gemma 4 31B avec sa tête, ×3,19 sur H100 **à une seule requête**.
- **Prédiction** [C], 3 tokens proposés, 1,8 token par pas : ×1,21 chez Mistral au naturel (×1,1 à ×1,3), ×1,38 à 36 000 tokens. Le gain est limité parce que le préremplissage domine : la spéculation n'accélère que le décodage.
- **Risque** : l'acceptation sur nos dialogues bancaires en français est **inconnue**. On la mesure gratuitement au calme, avec les métriques `vllm:spec_decode_*`, pendant la séance de référence. L'arbre de suffixes n'apprend que sur le développement (protocole).
- **Durée et coût** : 1,5 h + 0,5 h d'équivalence, 2 h de H100, 5,40 $. H100 seulement.

### 3.8 Kernel maison de préfixe partagé

- **Au centre de KB1 et sur ses 8 coins** (tableau de la section 3) : seul ×1,08 (×1,06 à ×1,22) ; après le gabarit ×1,61 (×1,40 à ×2,72) si le L2 n'aide pas, ×1,27 (×1,20 au pire coin) s'il sert la moitié des relectures. Les puces qui suivent sont au coin k_att = k_dec = 2,5 de la version 2.
- **Prédiction** [C], Mistral, sans lecture servie par le L2 (`part_prefixe_hbm` = 1), coin k_att = k_dec = 2,5 :
  - **seul**, au règlement naturel : ×1,12 (fourchette ×1,1 à ×1,2). Le préfixe partagé (3 279 tokens) ne pèse qu'un tiers du contexte, et le préremplissage domine.
  - **après le gabarit** (version 2 : préfixe de 5 852 tokens, partie propre moyenne de 808 ; version 4 : 6 044 et 802) : **×2,10** ; ×2,77 à 2 fois le règlement, ×3,96 à 4 fois, ×7,29 à 36 000 tokens.
  - seul à 36 000 tokens : ×1,70 (fourchette ×1,45 à ×2,46).
- **Le risque du cache L2 devient central** [C] (le mécanisme est réel, PAT §8.3 : « L2 cache alone cannot fully eliminate redundant KV loads » [S], mais il mord surtout quand le préfixe d'une couche tient dans les 50 Mo) : le préfixe partagé après le gabarit pèse 6 044 × 8 têtes × 128 × 2 (K et V) × 2 o = **25 Mo par couche en BF16, 12 Mo en FP8**. Il tient dans les 50 Mo du L2. Si le L2 sert la moitié des relectures, le gain après le gabarit tombe de ×2,10 à ×1,43 ; s'il les sert presque toutes, vers ×1,0. À 4 fois le règlement (63 Mo par couche en BF16, outils compris) et à 36 000 tokens (158 Mo), le L2 ne suffit plus : ×2,40 et ×4,20 même avec la moitié servie.
- **Gemma** : ×1,05 seul au naturel (10 couches sur 60 seulement lisent le règlement), ×1,18 après le gabarit (×1,09 avec la moitié servie par le L2), ×1,92 après le gabarit à 36 000 tokens.
- **Ce que d'autres ont mesuré** [S] (détail en section 9) :
  - **PAT sur H100** (ASPLOS 2026, annexe A), lu correctement cette fois (KI1) : son kernel de préfixe partagé gagne **×1,3 à ×6,9** face aux kernels normaux (FlashInfer, FlashAttention, Cascade Inference, RelayAttention, DeFT, FastTree) dans ses configurations à préfixe partagé [S]. Seule sa configuration la plus courte (préfixe de 4 096, lot de 10, partie propre de 416, lue sur une figure par le sous-agent) montre un bon décodage normal à peu près à égalité. **C'est cette configuration-là qui ressemble à notre règlement naturel après le gabarit (6 044 tokens)** ; le reste de PAT ressemble à notre sensibilité.
  - DeFT (A100, Llama-3-8B en GQA 32/8, préfixe de 4 000, lots de 20 à 50) : attention ×1,6 à ×1,7, pas de décodage ×1,24 à ×1,33.
  - FlashInfer, tableau 5 (lots de 16 et 64, partie propre de 128 seulement ; carte non indiquée) : ×1,03 à ×1,5 à un préfixe de 1 024, ×2,6 à ×16 à 8 192 et 32 768, sur le kernel seul.
  - Une mesure tierce dans vLLM (PR #44397, Qwen3-14B, `enforce_eager`, préfixes de 512 à 4 096) : la cascade FA3 plus lente que le décodage normal partout. Elle s'arrête justement à 4 096 tokens.
  - Le billet FlashInfer (02/02/2024) donne ×26 face à son propre décodage sans cascade sur **H100 SXM**, mais au préfixe de 32 768, au lot de 128 et plus, et avec une partie propre de 256 au plus [S].
- **Transposition par le calcul** [C], après le gabarit, au lot de 32 : l'attention seule gagne (T + u) / (T/b + u) = 6 846 / (189 + 802) = ×6,9 (version 4 : T = 6 044, u = 802) ; le pas entier (W + b(T + u)k) / (W + Tk + buk), avec W = 23,57 Go et k = 163 840 o, gagne (23,57 + 35,89) / (23,57 + 0,99 + 4,20) = **×2,07** au même lot (×2,0 en version 2). Ce calcul suppose qu'aucune relecture n'est servie par le L2.
- **Verdict à 3 000 tokens de règlement (la taille réelle)** [C, centre et 8 coins] :
  - **seul, il n'a pas de place** : ×1,08 chez Mistral (×1,22 au meilleur coin), ×1,03 chez Gemma. Toutes les autres marches font mieux, sauf le kernel géant.
  - **après le gabarit, sa place dépend entièrement du L2** : ×1,65 si le L2 ne sert rien (version 4), ×1,27 s'il sert la moitié des relectures, et près de ×1,0 s'il les sert toutes. Or le préfixe d'une couche (25 Mo en BF16, 12 Mo en FP8) tient dans les 50 Mo du L2, et l'étude la plus proche (la configuration courte de PAT) ne trouve presque rien à cette taille. **Prédiction écrite d'avance : le point d'arrêt n°1 l'arrête au règlement naturel.**
  - Chez Gemma, il n'a de place nulle part dans la sensibilité : après le gabarit et le FP8, ×1,37 au mieux à 36 000 tokens, ×1,15 au pire coin avec la moitié servie par le L2.
- **À quelle taille il retrouve une place** (Mistral, après le gabarit) [C] :
  - le préfixe d'une couche déborde du L2 de 50 Mo quand il dépasse 50e6 / (8 × 128 × 2 × 2 o) = 12 207 tokens en BF16, soit un règlement d'environ **9 500 tokens** (12 207 − 96 de consignes − 2 573 d'outils), **3 fois** la taille naturelle. En FP8 (2 048 o par token et par couche), il faut 24 414 tokens de préfixe, soit un règlement d'environ **21 700 tokens** (7 fois) ;
  - à 9 549 tokens de règlement, le kernel vaut encore ×1,37 au pire coin avec la moitié des relectures servie par le L2, et ×1,61 au centre ; à 6 366 tokens (2 fois), le pire coin tombe à ×1,29, sous le seuil de ×1,3 du point d'arrêt n°1 ;
  - **donc : une place solide à partir d'environ 9 500 tokens de règlement avec un cache BF16, et d'environ 20 000 tokens si le cache est en FP8** (au pire coin, avec la moitié servie par le L2, ×1,58 à 20 000 tokens). Le L2 n'est pas réservé au préfixe (les poids y passent aussi) : le vrai seuil peut être plus bas, ce que K1 mesurera.
  - C'est la place du kernel dans la vidéo : la marche de la **courbe de sensibilité**, quand une banque met un vrai règlement de 10 000 à 36 000 tokens (36 000 tokens est un ordre de grandeur réaliste).
- **Coût** : de 1,60 $ (verdict) à 21,70 $ (Triton) ; la version CUDA est hors de l'enveloppe (KI5).

### 3.9 Kernel géant

- **Prédiction** [C] : 10 % de temps de décodage en moins donne ×1,03 à ×1,06 de clients au règlement naturel, parce que le décodage n'est plus qu'une partie du temps de la carte. Le gain réaliste est de 3 à 10 % du pas (section 6).
- **Verdict** : écarté (section 6). On mesure les trous entre kernels avec Nsight Systems, en 0,2 h greffées sur une séance (0,50 $).

## 4. Le kernel de préfixe partagé : plan pas à pas

### 4.1 Ce qu'on construit, et pourquoi c'est juste en mathématiques

L'attention d'une requête q sur [règlement ‖ partie propre] se coupe en deux attentions, recollées exactement par leurs log-sum-exp (Hydragen, équation 5 ; FlashInfer, opérateur ⊕) [S] :

> O = (e^{L₁} × O₁ + e^{L₂} × O₂) / (e^{L₁} + e^{L₂}), avec O₁, L₁ l'attention et son log-sum-exp sur le règlement, O₂, L₂ sur la partie propre.

Pour le règlement, les b requêtes du lot (× 4 têtes de requête par tête KV chez Mistral) sont empilées en une seule « séquence » non causale face au même cache : le règlement est lu une fois pour tout le lot. C'est exactement ce que faisait `cascade_attention` dans vLLM avant le 12/10 (lu à la source, commit parent `03091e28b8`) : un appel `flash_attn_varlen_func` sur le préfixe (`causal=False`, `return_softmax_lse=True`), un appel sur les suffixes (`causal=True`), puis `merge_attn_states` [S].

**Quand la passe du règlement devient-elle limitée par le calcul ?** [C] Par token du règlement et par tête KV, on lit 2 × 128 × s octets (s = 1 en FP8, 2 en BF16) et l'on fait 4 × 128 × R opérations, où R = 4b est le nombre de lignes de requête. L'intensité vaut donc 2R/s = 8b/s opérations par octet. Le point d'équilibre de la H100 vaut 989/3,35 = 295 en BF16 et 591 en FP8. La passe bascule dans le calcul :

- à **b = 74** avec un cache BF16 ;
- à **b = 37** avec un cache FP8 calculé en BF16 ;
- à **b = 74** avec un cache FP8 calculé en FP8. FlashAttention 3 impose une requête FP8 avec un cache FP8 [S] ; vLLM quantifie alors la requête.

Avec le kernel, le modèle prédit des lots de 12 à 260 selon le règlement, le gabarit et les inconnues : on passera souvent ce point. **Dans la pile cumulée** (gabarit, FP8, agent, spéculatif), le lot avant le kernel est de 82 à 219 chez Mistral au centre (KI7) : la passe du règlement y est limitée par le calcul, là où la passe « préremplissage » de FA3 ne fait que 61 à 85 % du crête et où, sans découpe, elle n'occupe que 8 à 16 des 132 SM. C'est là, et seulement là, que les instructions propres à la H100 (wgmma) pèsent. En dessous, tout se joue sur la bande passante, et un kernel Triton bien fait suffit.

**Le coût de l'assemblage** [C] : 2 kernels d'attention et 1 fusion par couche au lieu d'un kernel, soit environ 80 lancements de plus par pas pour Mistral. À 4,63 µs le lancement (mesure de ForgeMegakernel sur H100 avec graphes CUDA) [S], cela fait 0,37 ms par pas, environ 2 % d'un pas de 15 à 20 ms. La fusion elle-même lit et écrit b × 32 × 128 × 2 o × 3 par couche : 63 Mo par pas au lot de 64, soit 19 µs. Négligeable.

### 4.2 Le point d'entrée dans vLLM 0.32.0 [S]

- `vllm/v1/attention/backends/registry.py` : `AttentionBackendEnum.CUSTOM` et `register_backend(backend, class_path=None, is_mamba=False)`, qui sert de décorateur ou s'appelle avec le chemin de la classe en chaîne (KM4). Le moteur se choisit ensuite par `--attention-backend CUSTOM`, et l'option `backend_per_kind` le choisit par type de couche (pleine ou glissante).
- L'enregistrement se fait dans un greffon : un point d'entrée `vllm.general_plugins` (`vllm/plugins/__init__.py`, `load_general_plugins`), chargé dans chaque processus.
- La classe hérite de `FlashAttentionBackend`, `FlashAttentionMetadataBuilder` et `FlashAttentionImpl` (`backends/flash_attn.py`). Elle n'ajoute que la branche « préfixe commun ».
- **Ce qu'il faut refaire soi-même** :
  - vLLM 0.32.0 passe toujours `common_prefix_len = 0` au constructeur de métadonnées (gardé comme « no-op » pour les greffons) [S]. Notre constructeur doit donc trouver le préfixe commun lui-même.
  - Le plus sûr : longueur du préfixe fixée à l'avance (elle est figée par le protocole), arrondie au bloc de 16 tokens inférieur, et contrôle que les premières colonnes de la table des blocs sont identiques pour les requêtes du lot. Le cache du préfixe de vLLM garantit que le règlement occupe les mêmes blocs physiques. **Le contrôle se fait sur la copie CPU de la table des blocs, dans le constructeur de métadonnées, comme dans l'ancien code** (KI2), pas sur le GPU.
- **Graphes CUDA (KI2)** : le problème n'est pas la forme, c'est le **branchement**. Un graphe capturé rejoue une suite fixe de kernels : il ne peut pas choisir à chaque pas « cascade ou chemin normal », ni sortir du lot une requête qui ne partage pas le règlement (démarrage, requête de santé, premier préremplissage du règlement, lignes de remplissage des lots capturés). L'ancien code décidait sur le CPU et **excluait la cascade des graphes complets**, alors que la référence FA3 tourne en graphes complets (`AttentionCGSupport.ALWAYS`) [S]. Deux stratégies, à choisir **avant K2** et à écrire :
  - **(a) cascade toujours active** : toute requête passe par les deux passes ; une requête sans le règlement y entre avec un préfixe de longueur 0 (log-sum-exp à −∞, ce qui doit redonner exactement l'attention normale : contrôle de K2). Les graphes complets restent possibles. **C'est la stratégie recommandée** : sur notre banc, toutes les conversations partagent le règlement.
  - **(b) attention hors graphe** (mode « piecewise ») : environ 80 lancements et du Python de plus par pas ; le surcoût face à la référence est alors mesuré à K3 et publié à part.
- **Nombre de découpes** (`num_splits`) : le fixer à une valeur constante (au moins 17 par tête, KI7), pour que le résultat d'une séquence ne dépende pas de la taille du lot (section 5).
- **La fusion** : `merge_attn_states` est dans `vllm/v1/attention/ops/merge_attn_states.py` (avec `triton_merge_attn_states.py`) [S, KM2]. Le greffon épingle vLLM 0.32.0 : `common_prefix_len` et `num_common_prefix_blocks` doivent disparaître dans une PR à venir, et `disable_cascade_attn` en 0.33.0 ; la signature de `build` changera.
- **Ce qui a fait échouer la cascade dans vLLM** (PR #61126 et sa discussion, PR #44397, issue #15647) [S] :
  1. un seuil d'activation « arbitraire » (≥ 8 requêtes, préfixe ≥ 256 tokens, modèle de vagues) qui, pour notre forme, ne s'activait qu'à partir de 17 conversations ;
  2. une mesure tierce où la cascade FA3 était plus lente que le décodage normal à tous les préfixes ≤ 4 096 tokens ;
  3. une heuristique jamais refaite après l'arrivée de FA3 ;
  4. un balayage du planificateur à chaque pas ;
  5. des bogues récurrents ;
  6. une option désactivée par défaut, donc personne ne la mesurait.

  Woosuk Kwon, dans la discussion : la cascade est « surtout utile au décodage », et le préremplissage, limité par le calcul, n'y gagne pas. **Rien dans la discussion ne dit que l'idée est fausse** : la cascade a été retirée parce qu'elle coûtait en maintenance et ne servait à personne avec les réglages par défaut.

### 4.3 Les étapes, leurs points d'arrêt et leur coût

L'enveloppe : 60 $ réservés aux kernels (`CLAUDE.md`). Le projet a dépensé environ 10 $ de GPU à ce jour, rien sur cette enveloppe (`REPRISE.md`). Le plan n'en dépense qu'une partie, et chaque étape ne part que sur le chiffre de la précédente. Règle de la méthode : à deux fois la durée estimée d'une étape, on s'arrête et on replanifie.

**K0 · Sur le Mac, 0 $, une séance.** Écrire la référence mathématique et le squelette du greffon.
- Dans `~/.cache/agent-sous-charge/` : un environnement avec PyTorch pour CPU.
- Un test qui compare, en float64, l'attention complète à « règlement ⊕ partie propre » sur des formes tirées au hasard. Il couvre GQA 4:1 et 2:1, la tête de dimension 512 de Gemma, un règlement qui ne tombe pas sur un bloc entier, une seule séquence, un lot mêlant préremplissage et décodage.
- Le squelette du greffon (classes, enregistrement, détection du préfixe), testé à blanc. On y vérifie aussi le point d'entrée `vllm.general_plugins`, que ni E3 ni Fable n'ont fait tourner (KM4).
- **Arrêt si** l'écart en float64 dépasse 1e-12 (une erreur de formule).

**K1a · Répétition à sec sur L4, 0,5 h, 0,22 $ (KI4).** Le microbanc tel qu'il tournera sur H100, avec `fa_version=2` : même interface `flash_attn_varlen_func`, mêmes formes, mêmes trois variantes, sans modèle (des tenseurs tirés au hasard aux formes de Mistral). Le but : que le script tourne sans faute, que ses sorties soient écrites et copiées, et que les trois variantes donnent la même attention (niveau 1). On ne débogue jamais sur une carte louée (protocole, section 11) ; la L4 est le moins cher des endroits où FA tourne.

**K1 · Sur H100 SXM, 0,5 h, 1,35 $, greffé sur la première séance de référence, après la copie de ses données, avec une minuterie de 30 minutes (KI4).** C'est la mesure décisive, sans aucun kernel maison.
1. **Premier contrôle** (KM1) : l'appel FA3 de l'ancien code (`causal=False`, `return_softmax_lse=True`, `block_table[:1]`) tourne et rend un log-sum-exp de la bonne forme. Woosuk Kwon a écrit dans la discussion de la PR #61126 : « Only FA4 (essentially only for GQA) supports cascade attn » ; l'ancien code passait pourtant `fa_version` tel quel, et l'ancien test couvrait FA2 et FA3. On le vérifie avant tout.
2. Microbanc de l'attention seule (`flash_attn_varlen_func` de vLLM, FA3), pour Mistral (8 têtes KV, dimension 128) :
   - lots de 8, 16, 32, 64 et 128 ;
   - préfixe partagé de **4 096** (point de contrôle KI1 : on doit y retrouver le résultat publié, à peu près nul, sinon le microbanc est faux), 3 279 (naturel), 6 044 (naturel, outils figés), 9 035 (2 fois, outils figés), 15 401 (4 fois, outils figés) et 38 669 tokens (36 000, outils figés) ;
   - partie propre de 800 (outils figés) et 3 400 (gabarit officiel) ;
   - trois précisions : cache BF16 et requête BF16, cache FP8 et requête FP8 (le cas de la pile cumulée, KI7), et le cas BF16 de la référence ;
   - `num_splits` fixé à au moins 17 découpes par tête, pour remplir les 132 SM : sans découpe, la passe du règlement n'a que 8 têtes KV × ⌈4b/128⌉ blocs, soit 8 pour b ≤ 32 et 16 pour b = 64 [C] ;
   - trois variantes : (a) le décodage normal, avec le règlement **partagé physiquement** comme le fait le cache du préfixe ; (b) le même avec le règlement **recopié** pour chaque séquence (aucun partage possible dans le L2) ; (c) l'assemblage « règlement une fois + partie propre + fusion ».
3. **Lire la part servie par le L2 sans compteurs** : (b) − (a) mesure ce que le L2 économise déjà. On en tire `part_prefixe_hbm`, qu'on injecte dans le modèle. Nsight Compute ne marchera probablement pas sur un pod Runpod : ses compteurs exigent un réglage de l'hôte (`NVreg_RestrictProfilingToAdminUsers`) que le conteneur ne peut pas changer [S]. Probable, pas prouvé : on le teste en une commande (`grep RmProfilingAdminOnly /proc/driver/nvidia/params`) dans la première minute.
4. **Lire k_att** (KB1) : le temps de (b), divisé par le temps idéal de ses octets, donne l'efficacité de la lecture du cache. C'est ce chiffre qui tranche entre les coins du modèle.
5. Relever la bande passante atteinte par (a), en octets utiles par seconde.
6. **Point d'arrêt n°1** : on remet les temps mesurés de (a) et (c), `part_prefixe_hbm` et k_att dans le modèle, au règlement naturel avec les outils figés (la forme qu'aura le banc si la marche « gabarit » passe), puis sur la courbe de sensibilité.
   - **Prédiction écrite d'avance** : au règlement naturel, le préfixe de 6 044 tokens (25 Mo par couche en BF16, 12 Mo en FP8) tient dans le L2 ; on s'attend à ce que (b) soit nettement plus lent que (a), donc à un **arrêt de la ligne au naturel**. Aux règlements de 9 500 tokens et plus (préfixe de plus de 50 Mo par couche en BF16), on s'attend à continuer.
   - On **continue** si le gain prédit de bout en bout dépasse ×1,3, et si l'attention seule gagne au moins ×1,5 au lot que prédit le modèle.
   - Sinon, on **arrête la ligne du kernel** et on publie le chiffre : « le cache L2 fait déjà le travail ». C'est un vrai résultat pour la vidéo.

**K2 · Sur L4, environ 3 h, environ 1,30 $.** Le greffon de bout en bout, sur une petite carte.
- Modèle d'essai de même forme d'attention que Mistral Small : `mistralai/Mistral-7B-Instruct-v0.3` (32 têtes de requête, 8 têtes KV, dimension 128) [H : config à relire avant la location], **avec les poids en FP8** (`--quantization fp8`, que la L4 prend en charge). En BF16, ses 14,5 Go de poids ne laisseraient qu'environ 5,1 Go de cache, soit 39 000 tokens (131 072 o par token), pour 70 000 à 76 000 demandés par la charge prévue [C, KI3]. En FP8, il en reste environ 94 000, et le greffon est testé dans la précision de la référence.
- Sur L4, vLLM n'utilise que FA2 (FA3 est réservé aux cartes 9.x [S]). Le greffon doit donc marcher avec les deux versions, ce qui est déjà le cas de `flash_attn_varlen_func`.
- Contrôles :
  1. équivalence de l'opérateur (section 5, niveau 1), **y compris pour une requête sans préfixe partagé**, traitée avec un préfixe de longueur 0 (log-sum-exp à −∞ dans la passe du règlement, KI2) ;
  2. invariance au lot ;
  3. capture des graphes CUDA selon la stratégie choisie (section 4.2) ;
  4. 30 minutes de charge à 32 conversations sans erreur ;
  5. 50 conversations rejouées token par token contre le moteur standard (niveau 3).
- **Point d'arrêt n°2** : tout passe, sinon on corrige sur le Mac. À 6 h de L4 (deux fois l'estimation), on s'arrête et on replanifie.

**K3 · Sur H100 SXM, environ 1,5 h, environ 4 $, comme une marche ordinaire, plus 0,5 h une seule fois (1,35 $) pour le second moteur du plancher d'équivalence (KI6).** Avec Mistral Small 3.2 sur le vrai banc :
- équivalence token par token sur 200 conversations (section 5) ;
- trois débits autour de la limite, comme pour toute marche, **dans les deux positions** (KI7) : sur la référence (cache BF16), et après le gabarit et le cache FP8, où se situera vraiment la marche. Le modèle prédit, au centre, ×1,08 dans la première position et ×1,64 dans la seconde au règlement naturel (si le L2 n'aide pas) ;
- si la stratégie des graphes est (b), le surcoût de l'attention hors graphe face à la référence en graphes complets, mesuré et publié à part ;
- un profil Nsight Systems au palier de rupture.

**Point d'arrêt n°3**, la règle de la section 10 du protocole :
- on garde si le score monte de plus que l'incertitude de la mesure, sans casser l'équivalence ;
- on compare le gain mesuré à la prédiction faite à K1, et l'écart est publié.

**À ce stade, on a dépensé environ 8,30 $ et la marche est faite.** Les étapes suivantes ne servent qu'à aller plus vite que l'assemblage.

**K4 · Le kernel Triton fusionné. Développement sur L4 (environ 6 h, 2,64 $), réglage sur H100 SXM (environ 4 h, 10,76 $).** Un seul lancement par couche :
- les tuiles du règlement sont partagées par toutes les requêtes d'une tête KV ;
- la partie propre est découpée par séquence ;
- la fusion se fait dans le kernel.

Références à lire avant d'écrire : `triton_decode_attention.py` de vLLM (décodage découpé en Triton avec GQA, cache paginé et log-sum-exp en sortie) [S], `hydragen/attention.py` (fusion par log-sum-exp en Triton) [S], l'exemple `example_gqa_decode.py` de TileLang [S].

- **Ne démarre que si** K1 et K3 montrent que l'assemblage perd plus de 15 % face au temps idéal de ses octets : trop de lancements, passe du règlement qui remplit mal les 132 SM, ou plus de 15 % de différence avec le gain prédit.
- **Point d'arrêt n°4** : on garde si le kernel fusionné bat l'assemblage d'au moins ×1,15 sur l'attention au lot de travail, avec l'équivalence tenue.

**K5 · La version CUDA (wgmma, TMA, spécialisation des warps) : hors de l'enveloppe (KI5).**
- Le chiffre de la version 1 (« 6 à 8 h ») n'était pas crédible : il n'existe aucun exemple de décodage GQA pour Hopper dans CUTLASS ni dans CuTe DSL [S], et FlashAttention 3 a demandé des mois à ses auteurs. Avec la règle des deux fois la durée, K5 seul ferait 43 $, et 19,6 + 43 = 62,6 $ dépasserait les 60 $ [C].
- Il ne démarre donc que sur un chiffre de K4 **et** un nouveau oui écrit d'Amir. Sa porte reste écrite, comme critère pour rouvrir la question : la passe du règlement limitée par le calcul au lot de travail (b ≥ 37 à 74, voir 4.1) **et** le Triton sous 70 % du calcul crête.
- **Elle s'ouvrira probablement toute seule** (KI7) : dans la pile cumulée, le lot avant le kernel est de 82 à 219 chez Mistral (au centre, selon le règlement), au-delà des deux points de bascule. La réponse reste « non » tant que KI5 tient.
- Base, si elle s'ouvrait un jour : la boucle principale de FlashAttention 3 (`hopper/`), qui sait déjà faire le non-causal avec la GQA empaquetée.

**Total** [C] :
- jusqu'au verdict de K1 : environ 1,60 $ (K1a et K1) ;
- jusqu'à la marche faite (K3) : environ 8,30 $ ;
- avec le Triton (K4) : environ 21,70 $, soit 28 $ avec 30 % de marge d'incidents.

Le détail : K1a 0,5 h × 0,44 = 0,22 $ ; K1 0,5 h × 2,69 = 1,35 $ ; K2 3 h × 0,44 = 1,32 $ ; K3 1,5 h × 2,69 = 4,04 $ et 0,5 h × 2,69 = 1,35 $ pour le second moteur ; K4 6 h × 0,44 + 4 h × 2,69 = 13,40 $. Si K4 prend deux fois son estimation (26,80 $), le total reste à 35 $. **Tout tient dans les 60 $, avec de la place pour les incidents.** La moitié des étapes payantes se greffe sur des séances déjà prévues. Ce qui se fait sur L4 : la justesse et les répétitions (K1a, K2, développement de K4). Ce qui exige une H100 : toute mesure de vitesse (K1, K3, réglage de K4) et tout ce qui touche wgmma, TMA ou le cache FP8 de FA3.

### 4.4 Pour Gemma 4 31B, si c'est lui qui gagne l'essai rapide

Le kernel ne touche que les 10 couches pleines, de dimension 512, avec 4 têtes KV et 8 requêtes par tête KV.
- FA3 ne prend pas cette dimension. L'assemblage passerait donc par FA4 dans son chemin SM90, qui rend aussi le log-sum-exp (`return_lse`) [S], ou par FlashInfer (`BatchPrefillWithPagedKVCacheWrapper` avec `return_lse`, et `merge_state`), qui prend la dimension 512 [S].
- Le gain prédit n'est que de ×1,05 au naturel, ×1,18 après le gabarit, ×1,9 après le gabarit à 36 000 tokens [C]. Le gabarit (×1,75), le cache sur l'hôte (×1,54) et le cache FP8 (×1,44) passent avant.
- Plan : mêmes étapes, K1 refait en dimension 512.
- Le cas `MultiLevelCascadeAttentionWrapper` de FlashInfer existe dans la version épinglée par vLLM 0.32.0 (0.7.0.post1) [S]. Mais une mesure récente le trouve 2,3 à 7,9 fois plus lent que le décodage normal de FlashInfer sur H100 (FoldAttention, arXiv 2609.33410, non relu par des pairs) [S]. Il sert d'oracle de justesse, pas de référence de vitesse.

## 5. L'équivalence numérique

Le principe (protocole, section 8, I7) : un kernel maison doit donner les mêmes sorties que le kernel standard, aux arrondis près. « Aux arrondis près » se mesure : c'est le bruit du kernel standard face à lui-même.

**Niveau 1 · l'opérateur** (sur L4 à K2, sur H100 à K3).
- Comparer la sortie et le log-sum-exp de l'assemblage et du kernel standard à une vérité calculée en float32 depuis le même cache.
- Critère : l'erreur du kernel maison face à la vérité ne dépasse pas 1,5 fois celle du kernel standard face à la vérité. Elle reste aussi sous les tolérances de l'ancien test de vLLM (`test_cascade_flash_attn.py`, retiré le 12/10 : `atol = rtol = 1e-2` en BF16, têtes (4, 4), (8, 2), (16, 2), dimensions 128, 192, 256, FA2 et FA3) [S].
- Formes : la grille de K1, plus les cas tordus de K0.

**Niveau 2 · l'invariance au lot.**
- Une même séquence décodée seule, puis au milieu de lots de 8, 32 et 64 : sa sortie ne doit pas changer plus que celle du kernel standard dans les mêmes conditions.
- Dans FlashAttention, chaque ligne de requête suit le même ordre de réduction quelle que soit la composition de la tuile ; ce qui casse l'invariance, c'est un nombre de découpes qui change avec le lot. D'où `num_splits` fixé (section 4.2).
- Repère : vLLM a un mode `VLLM_BATCH_INVARIANT=1` (bêta, `docs/features/batch_invariance.md`) [S]. Il donne le plancher « aucun bruit de lot » du moteur standard.

**Niveau 3 · le modèle, token par token** (200 conversations de développement enregistrées, environ 0,5 h de H100, comme le prévoit le protocole).
- **La correction à apporter au protocole** : redonner les conversations avec `prompt_logprobs` ferait tout passer par le **préremplissage**, donc jamais par le kernel de décodage qu'on veut tester.
- Il faut forcer le **décodage**. vLLM 0.32.0 a exactement ce qu'il faut : `SamplingParams.trace_decode_token_ids`, avec `enable_trace_replay=True` au démarrage, qui « force le moteur à émettre une suite de tokens fixée d'avance » tout en calculant les vraies probabilités [S].
- On rejoue chaque appel enregistré : son prompt passe par le préremplissage, ses tokens générés passent un par un par le décodage, avec `logprobs = 20`.
- **Ce que le rejeu forcé refuse** (KI6) : `_validate_trace_replay` rejette le décodage spéculatif, `prompt_logprobs`, les sorties structurées et `n ≠ 1` [S]. Pour le décodage spéculatif, exact par construction, on mesure donc l'**accord glouton token par token sans rejeu forcé**, et on le dit. Pour l'agent, il faut vérifier que les appels d'outils ne passent pas par une sortie structurée pendant le rejeu.
- **Mesures par token** :
  - la **différence de log-probabilité du token forcé** entre la référence et le kernel, toujours définie ;
  - la divergence de Kullback-Leibler calculée sur l'**union** des deux listes de 20 meilleurs tokens, avec une masse résiduelle pour le reste (sans quoi elle n'est pas définie quand les listes diffèrent) ;
  - l'accord sur le token le plus probable, et la position du premier désaccord en génération gloutonne.
- **Seuil** (KI6) : le **plus grand** de trois bruits, mesurés dans la même séance :
  1. la référence entre le lot de 1 et le lot de 32 (protocole, section 8), sans `VLLM_BATCH_INVARIANT` ; ce bruit vient surtout des multiplications de matrices, qui changent de kernel selon le lot ;
  2. FA3 contre un second moteur légitime (FlashInfer ou Triton) sur les mêmes 200 conversations : c'est le bruit propre à l'attention (0,5 h de H100 une fois, 1,35 $) ;
  3. l'erreur de l'opérateur face au float32 (niveau 1), × 1,5.
  - Avec `VLLM_BATCH_INVARIANT=1`, le premier bruit vaudrait zéro et rien ne passerait : on ne l'utilise pas pour le seuil.
  - Le kernel passe si la moyenne et le p99 des mesures, et le taux de désaccord, ne dépassent pas ce plancher, avec un intervalle de confiance à 95 % par rééchantillonnage sur les conversations.
- Coût : 200 conversations × 330 tokens forcés = 66 000 pas de séquence. Le modèle donne 15 à 70 ms par pas selon le lot et le règlement (67 ms au lot de 29 à 36 000 tokens avec le kernel, KM6) : au lot de 32, 66 000 / 32 × 70 ms = 2,4 minutes au plus, plus les préremplissages (200 × 10 479 tokens au pire, quelques minutes). La demi-heure du protocole est large.


**L'outil, écrit le 09/11 (version 8) : `outils/rejeu_force.py`** (tests à sec : `python3 -m unittest outils/test_rejeu_force.py`, 11 tests, faux moteur).
- **Entrée** : les appels enregistrés par E2 au service de base, avec `"return_token_ids": true` dans chaque requête de l'agent (`prompt_token_ids` et `token_ids` rendus par vLLM). Le format est convenu dans la note `format-rejeu.md` des notes partagées d'E2.
- **Options de vLLM 0.32.0 retenues** [S] :
  - moteur hors ligne `vllm.LLM`, puisque l'API HTTP n'expose pas la trace ;
  - `enable_trace_replay=True` ;
  - `VLLM_USE_V2_MODEL_RUNNER=1`, car le rejeu exige le Model Runner V2 (`config/vllm.py`, `_verify_trace_replay_config`) ;
  - par appel : `trace_decode_token_ids`, `logprobs = 20`, température 0, `ignore_eos`, sans détokenisation.
  - Les log-probabilités sont calculées après l'écrasement du token tiré par celui de la trace (`sampler.py`, l. 127-130). Les appels d'une conversation sont rejoués dans l'ordre, par vagues, et le cache du préfixe sert l'historique comme au service.
- **`num_splits`** : aucune option ne le fixe partout. On met `flash_attn_max_num_splits_for_cuda_graph = 1` dans les deux configurations : cela borne les pas de décodage capturés en graphes complets, et seulement eux (`flash_attn.py`, l. 850-863). Les pas mêlés à un préremplissage gardent l'heuristique de FlashAttention. `VLLM_BATCH_INVARIANT=1` mettrait 1 partout, mais il changerait aussi les multiplications de matrices : on ne l'utilise pas.
- **Les trois bruits** sont rejoués par le même outil sur la base :
  - deux passages identiques, au lot de 32 ;
  - le lot de 1, sur 50 conversations ;
  - deux découpages du préremplissage : `max_num_batched_tokens` de 4 096 contre 8 192, ce qui met le premier appel en deux morceaux ou en un.
- **La règle** (`juger`) porte sur cinq statistiques :
  - la KL moyenne et au 99e centile, calculée sur l'union des deux tops de 20 avec une masse résiduelle ;
  - l'écart |Δ log p| du token forcé, moyen et au 99e centile ;
  - le taux de désaccord sur le token le plus probable.
  - Pour chacune, le seuil est le **plus grand** des trois bruits de la base, et R = candidat ÷ seuil est rééchantillonné 400 fois par conversations.
  - **Équivalent** (sans astérisque) si le 95e centile de R ≤ 1,5 pour les cinq. **Écart** (avec astérisque) si le 5e centile de R dépasse 1,5 pour au moins une. **Indécis** sinon.
  - 1,5 est la tolérance du niveau 1. Sur |Δ log p|, elle tolère une perturbation 1,5 fois plus forte que le bruit ; sur la KL, qui croît comme le carré, environ 1,22 fois.
  - Les désaccords **francs** (là où la base avait plus d'un nat d'avance) sont listés, avec les 10 positions les plus éloignées, et signalés s'il y en a plus que dans le pire bruit. Une trace non suivie à l'identique est comptée à part, jamais mêlée aux mesures.
- **Ce que montrent les tests à sec** (faux moteur, 40 conversations, bruit de calcul de 0,01 sur les logits) :
  - un candidat au même bruit est **équivalent** (R de 0,87 à 0,97 ; 95e centiles ≤ 1,31) ;
  - un bruit 1,3 fois plus fort reste « indécis », jamais « écart » ;
  - un écart systématique de 0,02 est rejeté (R de 1,6 à 1,7) ;
  - un écart de 0,05 est rejeté nettement (R de 2,5 à 4,9).
- **Le FP8 attend « écart »** : c'est l'astérisque. Le rejeu mesure alors sa taille, et le rejeu au calme sur 90 tâches tranche la qualité.


## 6. Le kernel géant : faisabilité réelle

Ce qui existe [S] :
- **Hazy Research, mai 2025** : Llama-1B, lot de 1, BF16, sur H100, à 78 % de la bande passante contre au plus 50 % pour vLLM et SGLang. Les auteurs estimaient les bulles à environ 43 % du pas (de 1 350 à 770 passes par seconde, avec 5 µs d'attente sur chacun des 112 kernels : une estimation « optimiste » de leur part, pas une mesure ; les 42 % « stores, waits, loads » du billet sont, eux, une décomposition sur B200, KM3). Le code est écrit en dur pour Llama-1B.
- **Hazy Research, septembre 2025** : Llama-70B sur 8 H100, 16 bits, +22 % sur SGLang, avec des gains surtout au-delà de 4 096 tokens par lot.
- **Leur version de 2026 (MegaKittens)** ne tourne que sur Blackwell.
- **MPK (CMU, arXiv 2512.22219, OSDI 2026)** :
  - ×1,1 à ×1,2 sur Qwen3-8B sur H100, lots de 1 à 16, en BF16 ;
  - FP8 dense et fenêtre glissante sur Blackwell seulement, ni Mistral ni Gemma ;
  - mesuré par un tiers à 0,65 fois SGLang.
- **Cohere (septembre 2026)** : 1 H100, un modèle à experts, BF16, lot ≤ 8, ×1,58 sur vLLM 0.24 au lot de 1, ×1,32 au lot de 8.
- **Sur de gros modèles denses, le gain fond** : +2,8 % sur Llama-2-13B dans SGLang (ForgeMegakernel, H100), +2 à +13 % sur Llama-70B en INT4 (FlashFormer), environ +7 % en moyenne sur Qwen3-32B (Event Tensor, B200).

Le calcul pour nous [C] :
- un pas de décodage lit 23,6 Go de poids (7 ms) plus 1 à 15 ms de cache ;
- environ 420 kernels par pas, à 1,3 à 4,6 µs de coût fixe chacun, font 0,5 à 1,9 ms de bulles ;
- soit 3 à 19 % du pas sans le cache, 2 à 12 % avec ;
- un kernel géant n'en récupère qu'une partie : il garde ses propres attentes de synchronisation.

**Gain attendu : 3 à 10 % du temps de décodage, 2 à 6 % de clients** (le modèle de capacité donne ×1,03 à ×1,06 au règlement naturel pour 10 % de pas en moins, ×1,05 à ×1,10 à 36 000 tokens : le décodage n'est plus qu'une partie du temps de la carte).

Le coût :
- des mois de spécialiste (Hazy : « a couple months » de débogage ; MPK : 96 000 lignes et 21 auteurs) ;
- ou, par génération automatique, 177 $ et 15 h en médiane par combinaison (modèle, lot, contexte), démontré seulement jusqu'à 13B en BF16, lot de 16 et 4 096 tokens.

**Verdict** : hors de l'enveloppe, pour un gain plus petit que l'incertitude d'une marche. À la place, deux choses gratuites ou presque :
1. Un profil Nsight Systems d'un pas de décodage, greffé sur une séance payée. Il donne le nombre réel de kernels, la somme des trous et la bande passante atteinte, qui est le vrai plafond du gain.
2. Si les trous dépassent 10 % du pas, une fusion ciblée du MLP (90 % des octets lus), à la manière de DeepFusionKernel (arXiv 2602.11808, +13 % sur H100) [S], devient une marche candidate. Elle passe par son propre ticket, dans le brouillard.

## 7. Ce que la lecture contredit dans le protocole v5

1. **Section 2, « en FP8 natif »** : les deux modèles sont publiés en BF16 et quantifiés à la volée par vLLM ; la tête de sortie reste en BF16 (1,3 à 2,8 Go lus à chaque pas) [S].
2. **Section 9, la limite physique** : il manque la mémoire de la carte et la précision du cache (calculée en BF16, la limite pourrait être dépassée par une marche en FP8). Et sur notre forme de conversations, c'est le calcul qui l'impose pour Mistral, pas la bande passante (section 2.3).
3. **Section 10, marche 6** :
   - l'expression « le plus gros gain possible » est fausse sur le vrai banc : au règlement naturel, le kernel seul vaut ×1,12 (Mistral) et ×1,05 (Gemma). Il ne prend de la valeur qu'après la marche « gabarit », et le L2 peut alors tout absorber (section 3.8) ;
   - l'ordre « Triton, puis CUDA » saute une étape gratuite : l'assemblage de kernels existants ;
   - FlashInfer n'est pas une bonne référence de vitesse pour la cascade sur H100 ;
   - le cache L2 peut annuler le gain : non mesuré.
4. **Section 10, marche 2, « cache KV en FP8 (astérisque) »** : sur H100 avec FA3, un cache FP8 impose une requête FP8 ; vLLM quantifie aussi la requête [S]. C'est un changement numérique plus large que « le cache seul », à dire dans l'astérisque.
5. **Section 10, marche 3, « préchargement juste avant la réponse probable »** : inutile ici par le calcul (11 à 21 ms de rechargement pour 10 s de budget). Garder le cache sur l'hôte ne sert que si la mémoire de la carte limite, ce qui est le cas de Gemma, pas de Mistral à la référence (section 3).
6. **Section 10, marche 7, kernel géant** : non faisable dans l'enveloppe, et un gain de 3 à 6 % de clients au règlement naturel (section 6). À remplacer par une mesure des trous et, au besoin, une fusion ciblée.
7. **Section 8, « on redonne au modèle 200 conversations enregistrées, token par token »** : il faut le faire par le décodage forcé (`trace_decode_token_ids`), sinon on ne teste pas le kernel de décodage (section 5).
8. **Sections 10 et 13, « Nsight Compute, chaque kernel face à la limite »** : probablement indisponible sur un pod Runpod (compteurs réservés à l'administrateur de l'hôte). Il faut un plan B : temps des kernels par Nsight Systems ou des événements CUDA, divisés par les octets utiles, et la variante « règlement recopié » de K1.
9. **Section 2, Gemma** : FA3 ne prend pas ses couches pleines (tête de 512) ; vLLM les passe à FA4 sur Hopper. Mesuré le 09/11 : vLLM prend le composite TRITON_FLASH_ATTN (parce que la vidéo reste permise), qui envoie le texte à FA4 (section 2.5). Le moteur d'attention de référence de Gemma n'est donc pas celui de Mistral, et il faut le confirmer au démarrage.
10. **I5 de la relecture de Fable, « vers 600 clients/h »** : il supposait un règlement de 36 000 tokens et 6 tours de 2 appels. Sur la vraie forme, la référence est de 2 474 clients/h au règlement naturel (887 à 36 000 tokens), et elle varie du simple au double avec k_pre et k_dec, à mesurer sur H100.
11. **Section 10, marche 6, « d'après le calcul de Fable, sans lui, le seuil de 10 s plafonne vers 600 clients par heure avec un règlement de 36 000 tokens »** : sur le vrai banc, le goulot n'est pas la relecture du règlement au décodage, c'est le **préremplissage**, qui prend 40 à 75 % du temps de la carte. Le gabarit officiel de Mistral le triple, en recalculant 2 957 tokens par tour.
12. **Section 3, B2, « client unique placé juste après le règlement »** et section 2 (ligne Règlement) : le préfixe partagé est fait des consignes et du règlement (3 279 tokens), et le gabarit range les outils **après** le client. La marche « gabarit » demande d'écrire « juste après le préfixe partagé (consignes, règlement et, si la marche est retenue, schémas d'outils) ».
13. **Section 10, l'escalier** : il manque la marche « gabarit qui fige les outils dans le préfixe », qui est la plus grosse sur le vrai banc (section 3.2). Elle change le prompt : elle passe donc avec astérisque, comme le cache en FP8.
14. **Section 7, la règle du tour p95** : le modèle comparait le tour **moyen** au seuil (facteur 1, convention de Fable). Mesuré au calme sur H100, le tour p95 vaut 2,0 fois le tour moyen chez Gemma : le seuil de 10 s au p95 veut dire 5 s en moyenne. Et chaque appel paie environ 0,23 s hors de la carte (serveur d'API). Les deux sont dans le modèle depuis la version 5.

## 8. Ce qui a été écarté, et pourquoi

- **FlashMLA** : il est fait pour l'attention MLA de DeepSeek (une seule tête latente de dimension 576/512), pas pour la GQA de Mistral et Gemma. Sa version Hopper a quitté la branche principale le 30/09/2026 [S].
- **ThunderKittens** : son kernel d'attention H100 est un kernel de préremplissage, sans décodage, sans cache paginé ni découpe [S]. Il sert de modèle d'écriture, pas d'outil.
- **CUTLASS 88_hopper_fmha et la CuTe DSL** : pas de décodage, et l'exemple CuTe DSL pour Hopper n'accepte pas la GQA [S].
- **Gluon (Triton)** : expérimental, et son exemple d'attention ne tourne que sur Blackwell [S].
- **PAT** (le travail le plus proche) : greffon pour vLLM 0.9.0, ancien moteur, sans graphes CUDA ; inutilisable avec 0.32.0 [S]. Ses mesures H100 servent de mise en garde (section 0, point 3).
- **Hydragen, cascade de FlashInfer (blog), ChunkAttention, Bifurcated attention** : leurs gains de ×3 à ×32 ont été mesurés à des lots de 128 à 4 096, souvent sans GQA, sur A100 ou (pour le billet FlashInfer, ×31 et ×26) sur H100 SXM, face à des vLLM de 2024 (KM3). On ne les transpose pas ; on les recalcule (section 3.7).
- **Le kernel géant**, voir la section 6. **Le préchargement**, voir la section 3.

## 9. Sources

Lues le 08/11/2026 par la session E3 (le code de vLLM, les `config.json` et la PR #61126 directement ; le reste par cinq sous-agents de recherche, qui ont lu les sources elles-mêmes). Notes brutes, avec toutes les valeurs et leurs conditions : `~/.cache/agent-sous-charge/sources/e3-notes/` ; clones et PDF sous `~/.cache/agent-sous-charge/sources/`.

**vLLM et les modèles (lus directement)**
- vLLM v0.32.0, tag `v0.32.0`, commit `5df63a7` (17/10/2026), clone dans `~/.cache/agent-sous-charge/sources/vllm-0.32.0`. Lu :
  - `vllm/config/model.py` (l. 290-314 : `disable_cascade_attn`, `enable_trace_replay`) ;
  - `vllm/engine/arg_utils.py` (message de dépréciation) ;
  - `vllm/v1/core/kv_cache_manager.py` (`get_num_common_prefix_blocks`, devenu une coquille vide) ;
  - `vllm/v1/attention/backends/registry.py` (énumération, `register_backend`, `CUSTOM`) ;
  - `vllm/plugins/__init__.py` (`load_general_plugins`) ;
  - `vllm/config/attention.py` (`backend`, `backend_per_kind`, `flash_attn_version`, `flash_attn_max_num_splits_for_cuda_graph`) ;
  - `vllm/v1/attention/backends/flash_attn.py` (tailles de tête, types de cache) et `fa_utils.py` (choix de FA3 sur Hopper) ;
  - `vllm/platforms/cuda.py` (ordre des moteurs) ;
  - `vllm/model_executor/layers/quantization/fp8.py` (`get_quant_method`) ;
  - `vllm/model_executor/models/gemma4.py` (l. 84-120, K = V) et `gemma4_mtp.py` ;
  - `vllm/v1/kv_cache_interface.py` (`SlidingWindowSpec.max_memory_usage_bytes`) ;
  - `vllm/config/speculative.py` (méthodes : `ngram`, `suffix`, `eagle3`, `draft_model`, `gemma4_mtp`…) ;
  - `vllm/config/scheduler.py` (`policy` : `fcfs` ou `priority`) ;
  - `vllm/sampling_params.py` (l. 444, `trace_decode_token_ids`) ;
  - `docs/features/batch_invariance.md`.
- PR vllm-project/vllm#61126, « [Attention] Remove cascade attention », Woosuk Kwon, ouverte le 12/10/2026 à 01 h 00 UTC, fusionnée le 12/10/2026 à 17 h 41 UTC, commit de fusion `e1a5086`, +505/−1 764 lignes, 48 fichiers. Lu : la description entière, les 7 commentaires humains (échange Woosuk Kwon et noooop, 02 h 00 à 04 h 55 UTC), les 2 revues.
- Code d'avant le retrait, au commit parent `03091e28b8` : `vllm/v1/attention/backends/flash_attn.py` (fonctions `use_cascade_attention`, l. 1958-2033, et `cascade_attention`, l. 2036-2127) et `tests/kernels/attention/test_cascade_flash_attn.py` (tolérances). Copies dans `e3-notes/`.
- Issue vllm-project/vllm#25679 (25/09/2025) : la cascade donnait des résultats faux avec FlashInfer, d'où sa désactivation sur ce moteur.
- PR #11635 (ajout de la cascade, fusionnée le 01/01/2025), PR #44397 (mesure tierce, fermée le 06/10/2026), issue #15647 (heuristique pour FA3, jamais résolue) : lues par le sous-agent « préfixe ».
- `config.json` et métadonnées Hugging Face (API `huggingface.co/api/models/…`, sans les poids) :
  - `mistralai/Mistral-Small-3.2-24B-Instruct-2506`, révision `95a6d26c4bfb`, modifiée le 22/12/2025 ;
  - `google/gemma-4-31B-it`, révision `842da3794eaa`, modifiée le 20/07/2026 ;
  - `google/gemma-4-31B-it-assistant`, révision `627c5ec1458b`, modifiée le 15/07/2026.

**La relecture adverse** : `relecture-kernel-fable.md` (session Fable, 08/11/2026, dossier de notes partagé `local_c8907771…`), et ses scripts `verif.py` et `verif2.py` (non relus ici ; leurs sorties sont retrouvées par les tests de la classe I).

**Le banc (E1) et nos données**
- `banc/SPEC.md`, `banc/mesures-tokens/tokens.json`, `rendu-mistral-fr.txt`, `rendu-gemma-fr.txt`, `entree.json` (master, commit `b5c94a3`).
- Essai à sec de E1 : `~/.cache/agent-sous-charge/essai-a-sec/20261108-202516-essai1/` et `20261108-202947-essai2/` (`conversations.jsonl`, champ `simulation` ; 41 + 23 conversations), relu par `mesurer_forme()`.
- Rendu à deux tours fait par E3 avec les tokenizers des deux dépôts (`~/.cache/agent-sous-charge/tokenizers/`), mistral_common 1.13.1 (tekken v11), gabarit jinja de Gemma : `~/.cache/agent-sous-charge/sources/e3-notes/deux_tours.py` et `rendus-deux-tours.txt`.
- vLLM 0.32.0, `vllm/tokenizers/mistral.py` (l. 147-150 : pas de gabarit personnalisé pour les tokenizers Mistral) ; fichiers du dépôt Mistral Small 3.2 (API Hugging Face : `tekken.json`, aucun `chat_template`).

**Les cartes et MLPerf** (sous-agent « limite », notes `notes-limite.md`)
- NVIDIA, page produit H100 (lue le 08/11/2026) ; livre blanc « NVIDIA H100 Tensor Core GPU Architecture » V1.04 (2023), tableau 3 ; fiche HGX H100/H200 n° 3361709 (juillet 2024) ; H100 PCIe Product Brief PB-11133-001_v02 (novembre 2022) ; fiche L4 n° 3408215 (août 2024) et livre blanc Ada V2.02, annexe D. Fiche PDF H100 non lue (403).
- MLCommons, dépôts `inference_results_v5.0`, `v5.1`, `v6.0`, `v6.1` (`summary_results.json`, `mlperf_log_summary.txt`) ; `loadgen/mlperf.conf` (contraintes de latence).
- Luo et al., arXiv 2402.13499 v1 (21/02/2024) et 2501.12084 v2 (04/09/2025), microbancs sur H800 PCIe.
- Databricks, « LLM Inference Performance Engineering: Best Practices » (12/10/2023).
- NanoFlow, arXiv 2408.12757 v2 (25/05/2025). « Mind the Memory Gap », arXiv 2503.08311 v2 (11/07/2025).

**Le préfixe partagé** (sous-agent « préfixe », notes `notes-prefixe.md`)
- Hydragen, arXiv 2402.05099 v2 (13/05/2024), lu en entier avec les annexes ; code `ScalingIntelligence/hydragen`, commit unique `1ea2255` (10/05/2024).
- FlashInfer, arXiv 2501.01005 v2 (21/04/2025, MLSys 2025), §3.1.2, §4.4, annexes G.1 à G.3 ; billet des auteurs « Cascade Inference » (02/02/2024, source de première main) ; `flashinfer/cascade.py` à v0.7.3 (`775207d`) et v0.7.0.post1 (`7dc5f4f`, la version épinglée par vLLM 0.32.0).
- RelayAttention, arXiv 2402.14808 v3 (30/05/2024, ACL 2024), code `rayleizhu/vllm-ra` `46a1ce0`.
- ChunkAttention, arXiv 2402.15220 v4 (01/08/2024, ACL 2024), code `microsoft/chunk-attention` `dde08ce`.
- Bifurcated Attention, arXiv 2403.08845 v2 (11/07/2024). DeFT, arXiv 2404.00242 v4 (07/03/2025, ICLR 2025).
- PAT, arXiv 2511.22333 v3 (16/03/2026, ASPLOS 2026), code `flashserve/PAT` `8cb067f`.
- CoDec, arXiv 2505.17694 v2 (28/03/2026). FoldAttention, arXiv 2609.33410 v1 (27/09/2026, non relu par des pairs).
- Écartés car hors sujet : POD-Attention (2410.18038), Lean Attention (2405.10480), TyphoonMLA (2509.21081), PackInfer (2602.06072). GraniKV (2608.15584) est retiré par ses auteurs.

**Les kernels propres à la H100** (sous-agent « Hopper », notes `notes-hopper.md`)
- FlashAttention 3, arXiv 2407.08608 v2 (12/07/2024) et le résumé NeurIPS 2024 (les chiffres diffèrent : 740 contre 840 TFLOPS) ; dépôt `Dao-AILab/flash-attention` `b2edfab` (07/11/2026), `hopper/flash_attn_interface.py`, `hopper/flash_api.cpp` ; fourche vLLM au commit `9cd61de` (`cmake/external_projects/vllm_flash_attn.cmake`).
- FlashMLA, README au premier commit `414a2f3` (24/02/2025), au commit `ba89a34` (15/09/2026, dernier avec Hopper) et sur la branche principale (27/10/2026).
- ThunderKittens, arXiv 2410.20399 v1 (ICLR 2025) ; dépôt `67845f5` (12/09/2026).
- CUTLASS v4.8.1 (21/10/2026) : `examples/88_hopper_fmha`, CuTe DSL `examples/python/CuTeDSL/` ; documentation de la DSL 4.8.
- Triton v3.7.1 (la version tirée par torch 2.13.0, épinglé par vLLM 0.32.0) : `language/core.py` (`make_tensor_descriptor`), `backend/compiler.py`, `AccelerateMatmul.cpp`, tutoriels 06 et 09, tutoriels Gluon.
- FlashAttention 4, arXiv 2603.05451 v1 (05/03/2026), et le README de `flash_attn/cute`. TileLang, arXiv 2504.17577 v2, `examples/flash_decoding/example_gqa_decode.py` à v0.1.12.
- NVIDIA, page « ERR_NVGPUCTRPERM » (compteurs de performance réservés à l'administrateur).

**Le kernel géant** (sous-agent « megakernel », notes `notes-megakernel.md`)
- Hazy Research : « Look Ma, No Bubbles! » (27/05/2025) ; « We Bought the Whole GPU… » et son introduction (28/09/2025) ; « ThunderKittens 2.0 » (19/02/2026) ; « Retire the Abstractions » (05/08/2026). Dépôt `HazyResearch/Megakernels` : `main` `7309cec`, `throughput` `91eaff2`, `mk-v2` `ebf5bc0`.
- MPK, arXiv 2512.22219 v2 (10/06/2026, OSDI 2026), dépôt `mirage-project/mirage` `d90383d` (05/11/2026) ; RFC vLLM #22201 (fermée le 02/07/2026).
- Cohere, « Megakernels » (08/09/2026), dépôt `cohere-ai/cohere-megakernel` `67d0b9c`.
- Event Tensor, arXiv 2604.13327 v2 (MLSys 2026). ForgeMegakernel, arXiv 2609.12379 (11/09/2026). FlashFormer, arXiv 2505.22758 v2. DeepFusionKernel, arXiv 2602.11808. RFC vLLM #60904 « MonoKernels » (ouverte).
- Introuvable : « Blitz ». Non lu : le billet Medium de MPK (403).

**Les autres marches** (sous-agent « marches », notes `notes-marches.md` ; code vLLM v0.32.0 relu dans un second clone, `vllm-v0.32.0-marches`)
- vLLM 0.32.0 : `docs/features/speculative_decoding/` (`suffix.md`, `n_gram.md`, `mtp.md`, `dynamic_speculative_decoding.md`), `docs/features/quantization/quantized_kvcache.md`, `docs/features/kv_offloading_usage.md`, `vllm/v1/core/sched/scheduler.py` (préemption par priorité).
- SuffixDecoding, arXiv 2411.04975 v3 (07/10/2025, NeurIPS 2025) ; PR vLLM #25784 (fusionnée le 03/11/2025) ; billets Snowflake du 01/05/2025 et du 02/12/2025.
- EAGLE (2401.15077 v3), EAGLE-2 (2406.16858 v2), EAGLE-3 (2503.01840 v3, tableaux 1, 3, 4, 5). TurboSpec (2406.14066 v3). MagicDec (2408.11049 v5, ICLR 2025). DCore (2610.24993 v3). Billet vLLM « How Speculative Decoding Boosts vLLM Performance by up to 2.8x » (17/10/2024).
- Hugging Face : `google/gemma-4-31B-it-assistant` (`627c5ec`), `RedHatAI/gemma-4-31B-it-speculator.eagle3` (`28a1c8b`), `thoughtworks/Gemma-4-31B-Eagle3` (`05db845`), `BarraHome/Mistral-Small-24B-Instruct-EAGLE3-Speculator` (`ada3b50`), `cvalgian/EAGLE3-Mistral-Small-24B-Instruct-2501` (`24a3bea`). Rapport technique Gemma 4, arXiv 2607.02770 v2 (§2.6). PR vLLM #41745 (Gemma 4 MTP, fusionnée le 06/05/2026), #49262 (ouverte).
- Billet vLLM « The State of FP8 KV-Cache and Attention Quantization in vLLM » (22/04/2026). Billet vLLM « Inside vLLM's New KV Offloading Connector » (08/01/2026).
- Continuum, arXiv 2511.02230 v7 (08/09/2026). InferCept, 2402.01869 v2 (ICML 2024). Pensieve, 2312.05516 v3 (EuroSys 2025). CachedAttention, 2403.19708 v3 (ATC 2024). KVFlow, 2507.07400 v1. LMCache, 2510.09665 v2. « KVCache Cache in the Wild », 2506.02634 v5.
- Autellix, arXiv 2502.13965 v1. Parrot, 2405.19888 (lu par mots-clés seulement). JITServe (ex-Tempo), 2504.20068 v3 (lu par mots-clés seulement).
- LLMCompiler, arXiv 2312.04511 v3 (ICML 2024). Gaia2, arXiv 2602.11964 (ICLR 2026), annexe B.3.2. LayerScale, 2605.26289 v1 (auteur unique, entreprise : pas un banc neutre).

**Ce qui reste de seconde main ou non vérifié** : la fiche PDF H100 (403) ; le billet Medium de MPK (403) ; la question Runpod sur les compteurs de Nsight Compute (429) ; les lectures « par mots-clés » de Parrot et JITServe. Aucune mesure de Gemma 4 avec cache FP8 et tête MTP ensemble n'existe (PR #49262 ouverte).

## 10. Relecture de Fable (08/11/2026), objection par objection

Rapport : `relecture-kernel-fable.md` (session Fable, dossier de notes partagé), lu en entier : 1 bloquante, 8 importantes, 6 mineures et une annexe de recalculs. Fable a relu la **version 1** du plan (hypothèses de E0, règlement de 6 000 à 36 000 tokens). Chaque objection est traitée ici sur la **vraie forme du banc** (version 2) ; l'annexe est retrouvée à l'identique avec la forme de E0 (tests, classe I).

| # | Objection | Décision | Ce qui change, et la preuve |
|---|---|---|---|
| KB1 | Un seul facteur k_dec = 2,5 multiplie poids et cache, alors qu'il a été calé quand le cache ne faisait que 29 % des octets ; c'est lui qui faisait le ×3,1 du kernel | **Retenue** | Trois efficacités séparées dans le code (`k_dec` pour les poids, `k_att` pour le cache, `k_calc` pour le calcul), chacune avec sa fourchette sourcée (section 2.1), un centre et 8 coins. L'annexe se retrouve exactement : 609 → ×3,08 ; k_att 1,3 → 1 068 et ×1,87 (×1,36 avec la moitié servie par le L2) ; k_att 1,6 → 899 et ×2,18 ; k_att 2,0 → 742 et ×2,59 [tests I]. **Le titre change** : sur le vrai banc, le kernel n'est plus la plus grosse marche (×1,08 seul, de ×1,06 à ×1,22) ; c'est le gabarit, dont le pire coin (×2,22) bat le meilleur coin de toutes les autres marches [tests J]. À 36 000 tokens de règlement, le kernel seul fait ×1,47 (×1,36 à ×2,46) et le cache FP8 ×1,23 : la fourchette est publiée, pas le haut. |
| KI1 | PAT est lu à l'envers ; le mécanisme du L2 n'est pas écrit ; 4 096 tokens comme point de contrôle | **Retenue** | Relu : PAT gagne ×1,3 à ×6,9 sur H100 en moyenne, seule sa configuration courte est nulle (section 3.8). Le mécanisme est écrit avec les tailles par couche : 25 Mo à 6 044 tokens (le naturel après le gabarit) tient dans le L2, 63 Mo à 4 fois et 158 Mo à 36 000 n'y tiennent pas. Le point de contrôle de 4 096 tokens est dans la grille de K1. Conséquence plus forte que ne le disait Fable : **notre règlement naturel tombe justement dans le régime où le L2 suffit.** |
| KI2 | Les graphes CUDA : un problème de branchement, pas de forme | **Retenue** | Stratégie à choisir avant K2, écrite en section 4.2 : (a) cascade toujours active avec un préfixe de longueur 0 pour les requêtes qui ne le partagent pas (recommandée), ou (b) attention hors graphe avec un surcoût mesuré à part. La détection se fait sur la copie CPU de la table des blocs, comme dans l'ancien code. Contrôle « préfixe de longueur 0 » ajouté à K2. |
| KI3 | K2 ne tient pas sur la L4 en BF16 | **Retenue** | K2 avec les poids en FP8 (environ 94 000 tokens de cache, contre 39 000 en BF16 pour 70 000 à 76 000 demandés) [C, test I]. |
| KI4 | K1 est du code jamais exécuté, lancé pour la première fois sur la H100 | **Retenue** | Nouvelle étape K1a : répétition à sec sur L4 avec `fa_version=2`, 0,5 h, 0,22 $. Sur H100, K1 passe à 0,5 h (1,35 $), après la copie des données de la référence, avec une minuterie de 30 minutes. |
| KI5 | K5 (6 à 8 h de wgmma/TMA) n'est pas crédible, et la règle des deux fois la durée fait sauter l'enveloppe | **Retenue** | K5 sort de l'enveloppe : il exige un chiffre de K4 et un nouveau oui écrit d'Amir. Budget publié : 8,30 $ jusqu'à la marche faite, 21,70 $ avec Triton, 28 $ avec 30 % de marge, 35 $ si K4 prend deux fois son temps [C, tests H]. |
| KI6 | Le rejeu forcé refuse le décodage spéculatif ; le seuil mesure surtout le bruit des multiplications de matrices ; la divergence sur 20 tokens n'est pas définie | **Retenue** | Vérifié dans le code de 0.32.0 (`_validate_trace_replay` refuse aussi `prompt_logprobs`, les sorties structurées et `n ≠ 1`). Section 5 réécrite : accord glouton sans rejeu forcé pour le spéculatif ; plancher = le plus grand de trois bruits (lot 1 contre lot 32, FA3 contre un second moteur, opérateur face au float32 × 1,5) ; mesure par la différence de log-probabilité du token forcé et une divergence sur l'union des listes. +1,35 $ une fois pour le second moteur. |
| KI7 | L'ordre de l'escalier pousse le kernel au point de bascule ; K1 et K3 prévus en BF16 alors que la pile est en FP8 | **Adaptée** | Sur le vrai banc, c'est encore plus net : le lot avant le kernel est de 82 à 219 dans la pile cumulée, au-delà des deux points de bascule (37 et 74). Le kernel est prédit et mesuré dans les deux positions (seul : ×1,08 ; après le gabarit et le FP8 : ×1,64 au centre, sans aide du L2) ; K1 ajoute le cas « cache FP8 et requête FP8 » et fixe `num_splits` à au moins 17 par tête ; la porte de K5 s'ouvrira probablement, et la réponse reste « non » (KI5). |
| KI8 | Les dimensions de Gemma 4 31B ne sont pas vérifiables sans accès, et sont marquées [S] | **Adaptée** | Le `config.json` a bien été lu par E3 le 08/11, sans jeton (HTTP 200 après redirection ; Fable n'y avait pas accès). La copie est jointe, avec son empreinte : `~/.cache/agent-sous-charge/sources/e3-notes/google_gemma-4-31B-it.config.json`, SHA-256 `e967dd38…8dd1` (et celle de Mistral, `01ab910a…edb`). L'étiquette [S] reste, avec ce moyen de la vérifier. |
| KM1 | La phrase « Only FA4 (essentially only for GQA) supports cascade attn » n'est pas citée | **Retenue** | Citée, et devenue le premier contrôle de K1 (l'appel FA3 de l'ancien code doit tourner). |
| KM2 | Le chemin de `merge_attn_states`, et la signature de `build` qui changera | **Retenue** | Chemin écrit (`vllm/v1/attention/ops/merge_attn_states.py`) ; greffon épinglé sur 0.32.0 (section 4.2). |
| KM3 | Le billet FlashInfer mesurait sur H100, pas sur A100 ; les 43 % de bulles chez Hazy | **Retenue pour FlashInfer, adaptée pour Hazy** | Section 8 corrigée (×31 et ×26 sur H100 SXM). Pour Hazy, les 43 % sont bien dans le billet, mais comme une **estimation** des auteurs sur H100 (1 350 contre 770 passes par seconde, avec 5 µs d'attente sur 112 kernels), pas comme une mesure ; les 42 % cités par Fable sont une autre chose (la décomposition du pas sur B200). La phrase dit maintenant « estimation ». |
| KM4 | La signature de `register_backend` ; le point d'entrée `vllm.general_plugins` non vérifié | **Retenue** | Signature écrite ; point d'entrée à vérifier à K0. |
| KM5 | Le calcul du décodage chargé au facteur du préremplissage, sans le dire | **Retenue** | Un facteur `k_calc` à part (par défaut k_pre), dit en section 2.1. |
| KM6 | « 20 ms par pas » au lieu de 67 ms | **Retenue** | Corrigé (section 5) ; la demi-heure tient. |

**Ce qui est rejeté** : rien en entier. Deux objections sont adaptées plutôt que retenues telles quelles : KI8 (le fichier était lisible pour E3 ; on joint la preuve au lieu de changer l'étiquette), et une partie de KM3 (les 43 % de Hazy existent, mais comme estimation).

**Ce qui reste à mesurer, et nulle part ailleurs que sur la carte** : k_pre (l'inconnue n°1 sur le vrai banc), k_att et la part servie par le L2 (K1), la bande passante atteinte, et le facteur p95/moyenne du tour.

## 11. Les mots

- **Cache KV** : ce que le modèle garde en mémoire de ce qu'il a déjà lu d'une conversation, pour ne pas le relire. **Cache du préfixe** : le même cache, partagé entre conversations qui commencent pareil.
- **Pas de décodage** : un tour de la carte qui produit un token pour chaque conversation du lot. **Lot** : les conversations qui avancent ensemble à ce pas.
- **Préremplissage** : la lecture d'un texte neuf (message, résultat d'outil) avant de répondre ; limité par le calcul.
- **Log-sum-exp** : le résumé d'une attention partielle (le logarithme de la somme des scores) qui permet de recoller deux attentions partielles exactement.
- **Cache L2** : une petite mémoire très rapide (50 Mo) au cœur de la carte, qui garde ce qui vient d'être lu.
- **wgmma, TMA** : les instructions propres à la H100 pour multiplier des matrices (wgmma) et copier des blocs de mémoire (TMA) en tâche de fond.
- **Triton** : un langage pour écrire des kernels en Python, compilé pour la carte. **CUDA** : le langage natif de NVIDIA, plus long à écrire, qui donne accès à tout.
- **Greffon** : un module chargé par vLLM au démarrage, sans modifier vLLM.
- **Graphes CUDA** : une suite de kernels enregistrée une fois et rejouée d'un coup, pour éviter le coût de lancement de chacun.
- **Kernel géant (megakernel)** : un seul programme qui fait tout un pas de décodage sans jamais rendre la main.
- **Divergence de Kullback-Leibler** : une mesure de l'écart entre deux distributions de probabilité ; zéro si elles sont identiques.
