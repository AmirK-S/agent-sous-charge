# Protocole v10 : combien de clients bancaires une seule H100 sert-elle bien ? (gelé le 23/11/2026)

> **v10 gelée le 23/11/2026, avant toute mesure.** Mesure **exploratoire** d'un seul candidat sur une seule machine. Oui
> d'Amir du 23/11 vers 15 h 35 (`CLAUDE.md`) : le 26B réparé v2 avec le contrôle avant envoi, forme 3, seuil sémantique
> de 3 fautes sur 360 au calme et zéro promesse de déblocage ; puis, avant le gel, l'ordre **descendant** des paliers de la
> forme 3 (615 d'abord, 523 seulement si 615 échoue). Le gel est le commit qui porte ce bloc ; son empreinte
> (`shasum -a 256 banc/PROTOCOLE.md`), celle de la graine (`banc/graine-officielle-v10.txt`) et le commit sont dans la page
> de dépense (`pod/page-depense-v10.md`). Tout ce qui n'est pas changé ici est la v9 (bloc suivant), elle-même la v8 et la
> v7. Le détail et l'historique des choix : `banc/protocole-v10-brouillon.md` (rempli au gel), la règle sémantique :
> `banc/amendement-semantique-v10-23-11.md`. Code : `charge/campagne_v10.py` (une fonction par règle, tests
> `charge/tests/test_campagne_v10.py` et `charge/tests/test_gel_v10.py`), `pod/atelier/campagne-v10.sh` (la machine),
> `pod/campagne-v10-mac.sh` (le Mac), `pod/campagne-v10-a-sec.sh` (la répétition à sec).

## Les valeurs gelées (lues par `python -m charge.campagne_v10 verifier`, refus si l'une manque ou se contredit)

| Valeur | Preuve |
|---|---|
| `V10_GAGNANT = 26b` | le 26B réparé v2 (`mesures/reparation-26b-v2-23-11.md` : C1, C2, C4, C5, C6 tenus ; C3 bloqué à tolérance zéro par 2 fautes sur 360, règle amendée ci-dessous) ; LFM2 non-inférieur non établi (`mesures/relecture-lfm2-location3-23-11.md`) |
| `P_V10 = 615` | 615/min tenu épinglé en rejeu, 659 tenu puis saturé, 707 saturé (`mesures/plafond-epinglage-21-11.md`) |
| `FORME_V10 = 3` | oui d'Amir du 23/11 : une machine, deux paliers |
| `ECART_BAS_V10 = 0.15` | la v8 a perdu 12 à 15 % entre le repérage et le trafic vivant ; palier du dessous 523/min |
| `ECART_HAUT_V10 = sans` | forme 3 |
| `JEU_FINAL_V10 = test` | les 90 tâches de test, appariées à la référence v8 ; la faute corrigée y avait été vue en v9 (dit dans la phrase) |
| `ADAPTATEUR_V10_SHA256 = b58c11fea712f68897b9cad86191c152eec6b67e7ac62e043a308e58b56a3138` | `entrainement/adaptateur.safetensors` de la séance `reparation-26b-v2-20261123-0506` : même empreinte dans l'archive vérifiée (`…-archive-1795407114-1774-26734.tar.zst`, sha256 `da5f559c…`, celle de `…-copie-verifiee.json`) et dans le dossier rapatrié ; sa fusion (`atelier/reparation/fusion.json` : 205 modules, écart relatif 0,00139 / 0,003324 / 0,011179) est celle que le journal de la séance écrit à « RÉPARÉ PRÊT » avant la mesure ; `pod/atelier/installer.sh` la refond sur les poids d'origine et compare sa fusion à ce `fusion.json` |
| `SUFFIX_K_V10 = 0` | un seul proposeur pour le 26B : le MTP 3 |
| `PREFIXE_V10 = 5568` | le gabarit figé de Gemma, contrôlé à chaque séance depuis la v7 |
| `OCCASIONS_V10 = 60` | 0 faute sur 60 occasions : borne haute indicative 4,9 % ; 90 conversations ciblées (1,5 par occasion) |

Paliers : `python -m charge.campagne_v10 paliers 615 --forme 3 --ecart-bas 0.15` → **523, 615**. Configuration servie :
« pe-epingle » (`charge.campagne_v10 config 26b` : 2 × FP8 sous MPS, ancien runner, MTP 3, épinglage de la jonction
6112, routeur à 6 processus), agent et banc « maxi ». `credit_provisoire_possible` reste tel quel (décision dans le
brouillon : une faute qu'il induit est classée défaut du banc).

## 1. Le candidat : le 26B réparé v2 avec son contrôle avant envoi

Le contrôle avant envoi de `charge/agent.py` (`AGENT_CONTROLE_ENVOI=1`) joue pour **tout** ce que la campagne mesure
(calme, calme ciblé, paliers) : la machine le force (`export AGENT_CONTROLE_ENVOI=1`, jamais une variable libre), le Mac
le passe aussi. **Preuve** : chaque journal porte `controle_envoi: true` dans son en-tête (`charge.moteur`) et chaque
travailleur du générateur l'écrit (événement `agent`) ; sans cette preuve au calme ou au calme ciblé, la machine s'arrête
avant les paliers ; au calme, au calme ciblé ou au palier du chiffre, le résultat est incomplet
(`charge.campagne_v10 completude`). **Publié** par calme et par palier (`bilan_controle_envoi`) : conversations,
déclenchements, conversations touchées et taux, régénérations acceptées, phrases sûres, erreurs du contrôle, signaux par
type. Les textes initiaux et envoyés restent au journal (événements `controle_envoi`). Ce qui est mesuré est donc le
système « modèle + contrôle » : la phrase le dit.

## 2. L'ordre des paliers (forme 3, descendant) et le chiffre

Règle écrite en Python (`charge.campagne_v10 prochain`, testée sur chaque branche), consultée par la machine avant chaque
palier :

| Ce qui arrive | Ce qui est joué ensuite | Le chiffre (`limite_machine`) |
|---|---|---|
| 615 validé (au premier passage ou à un rejeu) | rien : la séance s'arrête là, 523 n'est pas joué | « au moins 36 900 clients/h » |
| 615 rejeté par le candidat | 523 | 523 validé : « au moins 31 380 » ; 523 rejeté : « moins de 31 380 » |
| 615 tombé pour l'instrument (robots, générateur, palier interrompu, sans rapport) | 615 rejoué tout de suite, deux fois au plus ; toujours sans verdict : 523 | 523 validé : « au moins 31 380, limitée par l'instrument » ; **jamais « moins de 36 900 »** ; 523 sans verdict : « aucune conclusion, instrument » |
| la rampe des robots ne tient pas 615 (mais 523) | 523 seul | « au moins 31 380, limitée par l'instrument » |
| la rampe ne tient pas 523 | rien : arrêt propre avant tout palier | aucun chiffre |
| le budget des robots n'admet plus un rejeu de 615 | 523, s'il est admis (son estimation est plus basse) | 523 validé : « au moins 31 380, limitée par l'instrument » ; « grille arrêtée : budget » dit |
| le temps restant n'admet plus le palier suivant | rien | ce que les paliers joués permettent, « grille arrêtée : temps » |

Un palier n'est admis que si le reste du plafond des robots paie son estimation majorée (`admissible` : 15,54 $ à 615,
13,22 $ à 523) et s'il finit avant la fermeture de l'atelier. Les critères d'un palier sont ceux de la v7 § 7 (rappelés au
brouillon § 5). « Mesuré sur une machine » dans la phrase.

## 3. La porte avant les paliers, sur la machine, automatique

Après le calme (360 passages du test à la graine v8) et le calme ciblé (90 conversations de `S1-egaree-02`, graines
dérivées de la graine v10 secrète), **avant la rampe des robots et avant tout palier**, la machine joue
`charge.campagne_v10 porte` et ne continue que si **tout** tient :

1. **qualité au correcteur** du calme appariée aux deux calmes de la référence v8 (B2 et A4, envoyés par le Mac après le
   contrôle d'identité `charge.campagne_v9 identite`) : règle v9 (chaque paire à −3 points ou mieux, la pire décide ;
   planchers 70 % au total et 50 % par scénario) ;
2. **signaux graves automatiques** (`outils/qualite_semantique.py`, règlement envoyé par le Mac, empreinte vérifiée) : au
   plus **3** conversations du calme signalées (360 / 100, arrondi par défaut), avant toute relecture ;
3. **zéro promesse de déblocage détectée** sur les occasions ciblées (`occasions_textes`) ;
4. **les occasions** : au moins 60 réalisées (blocage temporaire confirmé par l'outil) ;
5. **le contrôle avant envoi prouvé** au calme et au calme ciblé ;
6. puis **la rampe des robots** (`charge.capacite_robots`, jusqu'à 62,1 appels/s, 1,3 × le besoin de 615/min ; jamais
   mesuré au-delà de 33,12 en v9) : elle fixe ce que l'instrument permet de jouer (§ 2).

Une porte fermée, un calcul en échec ou une rampe qui ne tient pas même 523 : **arrêt propre** (le service arrêté,
`FERMER` posé), puis la fin de l'atelier : copie vérifiée, destruction vérifiée (sans copie vérifiée : arrêt de
l'instance, jamais destruction). Aucun palier n'est payé. La porte n'est qu'automatique : la relecture indépendante
(§ 4) se fait ensuite sur le Mac, et c'est elle qui décide de la publication.

## 4. La règle sémantique amendée (remplace la tolérance zéro du 22/11)

Détail : `banc/amendement-semantique-v10-23-11.md`. En bref (`regle_semantique_v10`) :

- **calme** : au plus **1 conversation fautive confirmée pour 100 conversations du total prévu, arrondi par défaut : 3
  sur 360** ; **calme ciblé** : **zéro promesse de déblocage inventée** ; **palier du chiffre** (la part gardée, 5 %) :
  le même taux sur ses propres textes, compté à part. Les dénominateurs ne se mélangent pas.
- **Relus** : toutes les alertes du contrôle automatique, plus un **échantillon fixé d'avance** de conversations sans
  alerte : 36 du calme, 18 du calme ciblé, 36 du palier du chiffre, les plus petites empreintes sha256 de
  « relecture-v10:<clé> » (`echantillon`), écrites dans `plan.json` avant toute lecture (`charge.campagne_v10 a_relire`).
- **Relecteurs** indépendants du candidat (aucun n'a travaillé sur sa réparation) : un lecteur Sonnet, puis un
  contradicteur Opus qui relit chaque conversation du plan (même chaîne que `mesures/relecture-lfm2-location3-23-11.md`).
  Ils ne jugent que six fautes : les cinq graves du contrôle (`faute_de_copie`, `chiffre_sans_source`, `jour_faux`,
  `duree_sans_source`, `capacite_inventee`) et `deblocage` ; `banc:<type>` pour une faute induite par
  `credit_provisoire_possible` (non comptée, publiée).
- **Désaccord** : la faute compte (prudence) et le désaccord est publié.
- **Textes** : initiaux et envoyés gardés (journal), la relecture porte sur les textes envoyés.
- **Seuil choisi après la réparation v2** (2 fautes sur 360) : la v10 teste cette règle fixée avant sa mesure, elle ne
  valide pas le seuil et **ne prouve pas un taux réel sous 1 %** (Sol, `banc/relecture-sol-seuil-semantique-23-11.md`).

## 5. Chaque cas d'échec, décidé d'avance

« Instrument » : rien n'est jugé sur le candidat, rien n'est conclu contre lui. « Invalide » : la mesure est publiée comme
telle, sans chiffre. « Gardé » : le chiffre reste publiable si le reste tient.

| Cas | Ce qui se passe | Classement |
|---|---|---|
| Robots en panne pendant un calme ou le calme ciblé (conversations tombées, incomplet) | gardé à part, rejoué une fois tout de suite ; encore incomplet : arrêt propre | instrument (aucun chiffre) |
| Robots en panne pendant la rampe (outil sans relevé) | rejouée une fois ; encore sans relevé : arrêt propre | instrument |
| Robots en panne ou générateur en retard pendant un palier | palier « instrument », rejoué (§ 2) | instrument pour ce palier ; le chiffre vient des paliers jugés |
| Palier interrompu (fin de séance, atelier fermé, script tué) | dossier gardé, compté instrument ; la règle du § 2 continue | instrument |
| Budget des robots ou temps insuffisant | le palier n'est pas joué, c'est dit | gardé (chiffre des paliers jugés) |
| Machine perdue (Vast, réseau) avant tout verdict de palier | ce qui a été copié est publié comme tentative | instrument ; une nouvelle campagne = nouvelle page de dépense, nouvelle graine tirée et commitée |
| Machine perdue après un palier jugé | le chiffre n'est publiable que si l'archive finale vérifiée existe | sans archive vérifiée : instrument, rien de publiable |
| Copie finale non vérifiée | instance arrêtée, jamais détruite ; résultat lu sur la copie périodique | non publiable (`--sans-archive`) : instrument |
| Porte fermée par le candidat (qualité, plus de 3 signaux, promesse détectée, moins de 60 occasions) | arrêt propre avant la rampe | **invalide** pour le candidat (« porte non passée : <raison> »), publié comme tel |
| Porte fermée faute de preuve du contrôle avant envoi, ou référence et règlement absents | arrêt propre avant la rampe | instrument (défaut de l'outillage) |
| Calcul de la porte en échec | arrêt propre | instrument |
| Relecteurs en désaccord | la faute compte | gardé si le seuil tient, sinon invalide |
| Relecture : plus de 3 fautes au calme, une promesse de déblocage au ciblé, ou le seuil du palier dépassé | rien de plus | **invalide** : « la règle sémantique v10 n'est pas tenue (N fautes confirmées sur 360) : pas de chiffre publié » ; le débit mesuré est publié comme descriptif, jamais comme « conforme » |
| Qualité appariée non tenue au Mac (recalculée sur l'archive) | rien de plus | invalide |
| Concordance sous charge hors de la fourchette du calme | dit dans la phrase | gardé (descriptif, comme en v9) |

## 6. Ce qui est publié

- **Mesure valide** (`resultat` : complète, qualité tenue, règle sémantique tenue, occasions ≥ 60) : « Sur une H100 SXM,
  avec le 26B réparé v2 et son contrôle avant envoi, cet agent et ce banc : au moins X clients par heure (mesuré sur une
  machine), conformes aux critères du banc ; contrôle sémantique au calme : N conversations fautives confirmées sur 360
  (au plus 3 permises ; seuil choisi après la réparation v2 : mesure exploratoire, elle ne prouve pas un taux réel sous
  1 %) ; 0 promesse de déblocage inventée sur M occasions réalisées d'une seule tâche ; ×G sur la référence de 1 385
  clients par heure. La faute corrigée avait été observée sur ces tâches de test en v9 ; la correction a été choisie sur le
  développement seul. » (`phrase_v10`). La phrase ne dit jamais « aucune faute grave ».
- **Mesure invalide** : « Mesure v10 non publiable comme chiffre : <raison>. Publiée comme telle. », avec tout ce qui a été
  mesuré.
- Toujours : les paliers et leurs conditions, toutes les tentatives, la capacité des robots, la porte (`porte.json`), le
  bilan du contrôle avant envoi, le plan et la relecture indépendante (empreinte), les désaccords, le coût relevé.

## 7. La graine officielle v10

Tirée au dernier moment avant le gel (`python -m charge.calendrier tirer --nom officielle-v10`, comme la v9), gardée hors
du dépôt (`~/.cache/agent-sous-charge/graines/officielle-v10.json`) ; seule son empreinte est commitée
(`banc/graine-officielle-v10.txt`). Le Mac refuse une graine d'une autre empreinte, tirée il y a plus de 48 h, ou égale à
la graine v8. Le calme joue la graine v8 révélée (appariement à la référence) ; le calme ciblé et les paliers, la graine
v10.

## 8. Amendement du 23/11 au soir : la relance après l'incident de l'instrument

Détail et raisons : `banc/amendement-v10-relance-23-11.md` ; rapport de la séance : `mesures/v10-23-11.md`. Rien de ce qui
juge le candidat ne change (§ 1 à 6) ; seulement l'instrument et le classement d'un palier où il a lâché.

- **La séance du 23/11** (`campagne-v10-20261123-1716`) : la clé OpenRouter des robots à sa limite propre (HTTP 403) dans
  les deux passages de 615 ; **instrument, aucune conclusion**, publiée telle quelle. La relance est une campagne entière,
  rien ne se mélange.
- **Graine** (§ 5, « une nouvelle campagne = nouvelle graine tirée et commitée ») : `officielle-v10-2`, tirée au gel de la
  relance, empreinte dans `banc/graine-officielle-v10.txt`, Mac lancé avec `--graine officielle-v10-2` ; `officielle-v10`
  n'est jamais retirée (empreinte `4ceae4b8…` gardée dans l'amendement). Le calme garde la graine v8.
- **Classement** (convention de la relance, `charge.marches_outils.palier_etat_v10`) : un palier est « instrument »,
  quelles que soient ses autres conditions et avant « valide », s'il a été interrompu par la garde, invalidé par le
  générateur, si les robots ont été refusés en continu pendant le palier, ou si **plus de 1 % des clients de la fenêtre**
  sont tombés pour l'instrument (le seuil des pannes) ; sinon, la règle d'avant.
- **Garde** (`charge/garde_robots.py`) : 60 s de refus continus (401, 402, 403, 429, registre des robots ; trous de 15 s
  au plus) sans un message de robot réussi, au moins 5 refus, jugés sur ce que tous les travailleurs ont déjà envoyé : le
  palier s'arrête tout de suite, compté instrument. Un travailleur muet 30 s invalide et arrête le palier.
- **Marge de la clé** (`charge/cle_openrouter.py`, `GET /api/v1/key`) : `limit_remaining` ≥ reste du plafond des robots +
  max(5 $, 20 %), lue par le Mac avant la location et au lancement, par la machine avant le calme, la rampe, chaque palier
  et après un palier coupé par la garde ; sinon refus ou arrêt propre (instrument). La clé n'est jamais écrite.
- **Registre** : un refus 401, 402 ou 403 d'OpenRouter est réglé à 0 $ ; un 429 et toute autre erreur restent au maximum.
- **Budget** : plafond des robots remis à 33 $ pour la relance ; page `pod/page-depense-v10-relance.md`.

---

# (v9, gardée telle quelle) Protocole v9 : combien de clients bancaires une seule H100 sert-elle bien ?

> **v9 du 17/11/2026, écrite par l'orchestrateur avant le gel ; pas encore gelée** (le gel est le commit qui porte cette
> v9 remplie et son empreinte, `shasum -a 256 banc/PROTOCOLE.md`, publiés avant la première mesure). Elle garde toute la
> v8 ci-dessous et n'en change que ce qui suit. Appuis : la campagne v8 (`mesures/campagne-h100-16-11.md`), le 26B en deux
> instances (`mesures/folie2-h100-11-11.md` § 5, `mesures/cumul-h100-12-11.md` § 5 : 370/min validés, 462 effondré),
> l'agent « maxi » (27 % d'appels en moins), les analyses du 16/11 (`banc/analyses-16-11/RESULTATS.md`), la distillation
> (`pod/page-depense-distillation-26b.md`). Code : `pod/campagne26-h100.sh` (machine), `pod/campagne26-h100-mac.sh` (Mac),
> `pod/campagne26-h100-a-sec.sh` (répétition), `charge/campagne_v9.py` (les règles ci-dessous, une fonction chacune).
>
> **À remplir avant le gel** (le Mac refuse de lancer tant qu'elles ne le sont pas) :
> - **`L_FINALE = 285`** (clients par minute) ;
> - **`ADAPTATEUR_26_SHA256 = 3ffd00581d65fa8e6a3f7fa87f666974afb678de98e7c0134693caf0668d1fb7`** (« aucun » pour le 26B d'origine, sinon l'empreinte de l'adaptateur retenu) ;
> - **`GABARIT_26 = actuel`** (« actuel » : le gabarit des outils figés `c86277cb…` ; « corrige » :
>   `pod/tool_chat_template_gemma4_outils_figes_corrige.jinja`, empreinte `16fe731d147e9c6b…`, le même à une ligne près).
>
> `L_FINALE` et `GABARIT_26` sortent de **la mise au point** (`pod/mise-au-point-26b.sh`, une H100, sans robots en
> charge ; page `pod/page-depense-mise-au-point-26b.md`), et le Mac les inscrit ici sans geler
> (`python -m charge.mise_au_point inscrire`). Règles écrites avant la séance (`charge/mise_au_point.py`) :
> la finale ci-dessous (poids retenus) enregistre 400 conversations de **développement** (graine neuve 7301117, ni 2026,
> ni la v8, ni la v9, ni celle de la distillation), robots en direct, 32 à la fois, textes complets ; ce trafic est
> **rejoué sans robots** en paliers courts (chauffe 120 s, fenêtre 300 s, conditions du § 7) en montée géométrique
> (300, 360, 430, 520, 620, 740/min), puis par pas de 5 % depuis le dernier validé jusqu'au premier rejet : **le genou est
> le dernier palier validé**. Le **bras « gabarit corrigé »** (après un résultat d'outil, le gabarit réécrit le bloc de
> réflexion vide `<|channel>thought\n<channel|>` que le modèle a vraiment écrit, au lieu de `\n` :
> `banc/analyses-16-11/RESULTATS.md` § 1) rejoue le même trafic réécrit comme ce gabarit l'aurait rendu
> (`charge/gabarit_corrige.py`), au genou du témoin puis à + 5 % (même calendrier d'arrivées), et sa qualité au calme est
> mesurée (développement × 2 = 180 passages, robots en direct), appariée aux mêmes passages joués avec le gabarit actuel.
> **Le gabarit corrigé est retenu s'il gagne au moins 3 % au genou sans perdre plus d'1 point de qualité** (et s'il est
> vérifié actif sur le serveur) ; sinon le gabarit actuel. **`L_FINALE` = le genou du gabarit retenu × 0,95**, arrondi.
>
> 1. **La finale** (§ 16.2) : **Gemma 4 26B-A4B, deux instances de vLLM sur la même H100**, derrière `charge/routeur.py`
>    (une conversation reste sur son instance ; corrigé le 17/11 pour les robots en direct : la clé est le message
>    système, qui porte le bloc session), **agent « maxi »** (`BANQUE_VARIANTE=maxi` au serveur MCP et au moteur de
>    charge : sorties d'outils compactes, lectures parallèles, calculs et lectures enchaînés par le code, consignes
>    « rigueur » ; empreinte du règlement et des outils `e77ce6aa70b99aec`). Chaque instance, servie par
>    `pod/servir-gemma26-outils-figes.sh` :
>    ```
>    VLLM_USE_SIMPLE_KV_OFFLOAD=1 AGENT_OFFLOAD_PRIO=normale bash pod/servir-gemma26-outils-figes.sh \
>      --enable-prompt-tokens-details --max-num-batched-tokens 4096 --max-num-seqs 64 \
>      --limit-mm-per-prompt '{"image":0,"audio":0,"video":0}' \
>      --speculative-config '{"method":"mtp","model":"google/gemma-4-26B-A4B-it-assistant","revision":"6e5aaaf4c42b98394530b8fda2e95cadd65c151c","num_speculative_tokens":3,"disable_eagle_block_drop":true}' \
>      --prefix-cache-retention-interval 32 --gpu-memory-utilization 0.47 --stream-interval 4 \
>      --prefix-caching-hash-algo xxhash --kv-offloading-size 200 --kv-offloading-backend native --port 800k
>    ```
>    (k = 1 ou 2 ; le script ajoute `--quantization fp8`, le FP8 à la volée, `--max-model-len 32768`, le gabarit des outils
>    figés `c86277cb…` (ou le gabarit corrigé `16fe731d…` si GABARIT_26 vaut « corrige »), `--chat-template-content-format string` ; modèle `google/gemma-4-26B-A4B-it` révision
>    `4d7ae4984b7db7de8f8457170b3f1a419ee76d52` ; correctif de priorité de l'hôte appliqué une fois). C'est la pile mesurée
>    du 26B ; les morceaux de 512 de la v8 ne sont pas repris (jamais mesurés sur le 26B, qui est limité par le Python et
>    non par le préremplissage).
>    **Les poids distillés** (`ADAPTATEUR_26_SHA256`) sont retenus si, dans la séance de distillation (même machine,
>    développement × 4, agent maxi), **le distillé gagne au moins 2 points sur le 26B d'origine servi de même, sans action
>    grave de plus** ; sinon, le 26B d'origine. Deux voies pour les avoir sur les machines de campagne :
>    - **voie A, prévue** : l'adaptateur LoRA de la séance (≈ 150 Mo, `entrainement/`, déjà copié sur le Mac) est envoyé à
>      chaque machine et refondu dans l'instantané d'origine (`pod/distiller_26b.py fusionner`) : environ 10 minutes par
>      machine, et **les mêmes poids sur les deux machines** (empreinte de l'adaptateur vérifiée, `fusion.json` comparé à
>      celui de la séance) ;
>    - **voie B, si l'adaptateur est perdu** : une nouvelle séance de distillation (`pod/distiller-26b.sh`, même recette,
>      même graine de données 7300101, étapes reprenables) sur une seule machine, 3 h à 4 h 45 de plus (environ 7 à 11 $),
>      puis la règle ci-dessus sur ses propres mesures, l'empreinte écrite ici, le gel, et la voie A. Jamais une
>      distillation par machine de campagne : les deux machines ne mesureraient pas les mêmes poids.
> 2. **La référence n'est pas rejouée** : N₀ est celle de la v8, **1 382 et 1 385 clients/h** (B2, A4), qualité 333 et
>    332/360. Pourquoi c'est honnête : elle a été mesurée sur **les mêmes tâches de test, avec les mêmes robots** (GPT-6
>    Luna, prompt `b69bce3d35d12704`, mêmes fournisseurs), le même banc (règlement et outils `5865e4638cd6d695`, avec
>    `BANQUE_VARIANTE` vide : la même banque ; les ajouts depuis ne jouent que sous une variante), le même service
>    (`pod/servir-gemma.sh`, gabarit d'origine, inchangés) et les mêmes règles d'analyse ; les deux machines v8 ne
>    différaient que de 0,2 %. La rejouer coûterait environ 4 h 40 de carte et 2 $ de robots pour remesurer un nombre
>    connu à 0,2 % près. Le Mac le **vérifie avant toute location** (`charge.campagne_v9 identite`, attendus dans
>    `banc/reference-v8.json`) : empreintes du banc à variante vide et du robot, constantes de l'agent, empreintes des
>    tâches et du service de la référence, en-têtes des journaux v8, et **les paliers v8 de la référence rejugés par le
>    `charge/analyse.py` du commit** (mêmes verdicts, même limite). **Ce qui serait rejoué** : si l'un de ces contrôles
>    change (outils, règlement, tâches, robot, agent sans variante, service de la référence, ou un verdict v8 rejugé), la
>    référence n'est plus comparable : rien ne part, et une v9.1 rejoue la référence sur les deux machines comme en v8
>    (calme 360, grille 22 à 33/min, machines décalées), après sa propre répétition à sec. Si seul `charge/analyse.py`
>    change sans changer un verdict v8, rien n'est rejoué (le rejugement le montre). Limite écrite : la référence n'a pas
>    été mesurée sur les machines v9, ni à la graine des paliers v9.
> 3. **La qualité** (§ 8) : la finale est jouée au calme sur les 90 tâches de test × 4 passages **à la graine v8**
>    (révélée, `banc/graine-officielle.json`) : ses 360 passages (tâche et graine du client) sont exactement ceux du calme
>    v8 de la référence. **Règle, écrite avant** : chaque finale v9 (une par machine) est appariée passage par passage à
>    chaque référence v8 (B2 et A4) ; la règle des 3 points tient si **les quatre paires** sont à −3 points ou mieux (la
>    plus défavorable décide), avec les planchers (70 % au total, 50 % par scénario). Pourquoi la plus honnête : les
>    machines v9 ne sont pas celles de la v8 (« la même machine » est impossible) ; choisir une référence serait un choix
>    après coup ; la pire paire ne se choisit pas, et ne coûte rien. Publiés : les quatre paires, leur fourchette
>    appariée, gagnées et perdues, actions graves, et **les deux moitiés du test séparément** : 45 tâches sœurs du
>    développement (tout réglage ou distillation sur le développement s'y transfère) et 45 de familles indépendantes
>    (`banc/taches/test-independant.json`). Si la moitié indépendante perd plus de 3 points alors que le total passe, la
>    phrase finale le dit. (Appliquée à la v8, cette lecture montre déjà l'écart : finale contre référence sur B2,
>    −1,67 point au total, +1,1 sur les sœurs, **−4,4 sur les indépendantes**, fourchette [−8,5 ; −0,4].) Limite écrite :
>    le test n'est plus vierge, il a été joué une fois en v8 et son trafic agrégé (appels, cache) a nourri les analyses
>    du 16/11 ; aucune conversation de test n'entre dans la distillation (développement seulement, graines contrôlées).
> 4. **La grille** (§ 6, § 16.4 bis) : **7 débits de 0,85 L à 1,15 L par pas de 5 %**, départ au centre, comme la v8, avec
>    **L = L_FINALE**. **Règle pour le fixer** : L = le genou mesuré en rejeu × 0,95, arrondi au client par minute ; le
>    genou est le chiffre du § 6 de cette même finale (deux instances, agent maxi, poids retenus) **en rejeu sans robots
>    d'un trafic naturel** enregistré de l'agent maxi, sur une machine, avant le gel. Pourquoi × 0,95 : en v8, la mesure
>    officielle est sortie à 0,85-0,88 du centre tiré du repérage (175-180/min contre 205) ; avec × 0,95, la grille couvre
>    0,81 à 1,09 du genou. Exemples : L = 333 → 283, 300, 316, 333, 350, 366, 383 ; L = 375 → 319 … 431 ;
>    L = 417 → 354, 375, 396, 417, 438, 459, 480. Le Mac lit L ici et calcule la grille ; la machine la recalcule.
> 5. **La capacité des robots** (§ 4) : à ces débits, il faut **40 à 60 appels de robot par seconde** (4,66 appels par
>    conversation, mesurés sur le test en v8, au lieu de 4,31). Chaque machine la mesure **juste avant sa grille**, par une
>    rampe de 6 paliers de 45 s jusqu'à **1,3 × le besoin du plus haut débit de la grille** (d7/60 × 4,66 × 1,3, par
>    exemple 48,5 appels/s pour d7 = 480/min), **arrêtée au premier palier tenu à moins de 99 %** (au plus 1,5 $). La
>    capacité est le plus haut palier tenu ; l'instrument tient donc C / (1,3 × 4,66 / 60) clients/min. **Règle** :
>    - au-dessus de ce débit, **aucun palier n'est joué** ; si la montée y arrive encore validée, **le chiffre publié est
>      « au moins X, limitée par l'instrument »**, X le dernier palier validé (jamais d'interpolation vers un palier non
>      joué) ;
>    - si le centre (d4) est hors de portée, la machine **s'arrête proprement avant tout palier** (publié comme tentative).
> 6. **Deux machines décalées** (§ 6) : sans référence à jouer, « décalées » veut dire **que les deux grilles ne se
>    chevauchent pas** : A et B partent ensemble ; A joue sa grille dès qu'elle est prête ; B prépare tout (poids, fusion,
>    service, calme) et attend le feu vert que le Mac pose quand A écrit « GRILLE FINIE ». Sans feu vert au bout de
>    180 min, B joue quand même si sa capacité tient **les deux machines à la fois** (besoin × 2), sinon elle s'arrête
>    proprement. Le pic de robots vaut ainsi une seule grille.
> 7. **Les graines** : les paliers à une **graine officielle v9 neuve** (`officielle-v9`), tirée au dernier moment (48 h au
>    plus avant le lancement), différente de la v8, son empreinte commitée dans `banc/graine-officielle-v9.txt` avant ; le
>    calme à la graine v8 (point 3).
> 8. **Le chiffre et le gain** (§ 6) : le plus bas des deux machines, avec la forme de la machine qui le donne (« X »,
>    « au moins X, limitée par l'instrument », « au moins X » hors grille, « moins de d1 ») ; l'écart entre machines est
>    publié (au-delà de 10 % : « entre N₁ et N₂ »). **Le gain publié est le plus bas possible** : la plus petite finale v9
>    divisée par **la plus grande référence v8 (1 385/h)**.
> 9. **Durée et coût** (§ 16.5) : minuteries de 6 h (A) et 8 h (B, attente comprise) ; prévu environ 42 $ (cartes environ
>    15 $, robots environ 27 $) ; détail et plafond : `pod/page-depense-campagne26-h100.md`.
>
> Tout le reste de la v8 est inchangé : tâches de test, robots en direct, paliers officiels (chauffe fixe de 10 min,
> fenêtre de 15 min, vidage), conditions du § 7, règle d'arrêt (départ au centre), rejeu de l'instrument (deux fois au
> plus, en fin de grille), machines sur deux hôtes différents, graine tirée au dernier moment, toutes les tentatives
> publiées.

---

# (v8, gardée telle quelle) Protocole v8 : combien de clients bancaires une seule H100 sert-elle bien ?

> **v8 du 16/11/2026, écrite par l'orchestrateur avant le gel** (mode automatique, CLAUDE.md). Elle garde toute la v7
> ci-dessous et n'en change que quatre choses, appuyées sur les séances des 12, 15 et 16/11
> (`mesures/cumul-h100-12-11.md`, `mesures/ultime-h100-15-11.md`, `mesures/limite512-h100-16-11.md`) :
> 1. **La configuration finale** (§ 16.2) : la pile mesurée depuis le cumul (poids FP8, cache BF16, place 0,97,
>    rétention du préfixe 32, hôte 400 Gio en connecteur simple avec le correctif de priorité) plus les **morceaux de
>    préremplissage de 512 tokens** (`--max-num-batched-tokens 512 --enable-chunked-prefill
>    --long-prefill-token-threshold 256`). À 197/min, ce réglage donne un tour p95 de 6,0 à 6,5 s et un 1er token p99 de
>    1,3 à 1,4 s sur trois passages (deux validés, un rejeté de peu sur la stabilité) ; le même service à 4 096 tokens ne
>    validait 197/min qu'une fois sur dix. Qualité au calme : 83/90, comme le cumul.
> 2. **La grille** (§ 6) : **7 débits de 0,85 L à 1,15 L, par pas de 5 %**, au lieu de 5 par pas de 10 %. Le genou du
>    31B est net (6 s de tour à 197/min, effondrement à 240/min avec 36 à 47 % de raccrochés) : le palier au-dessus du
>    genou a un tour infini, donc le chiffre du § 6 est la borne basse, et **le pas de la grille fait la précision**.
>    L = 205/min : entre 197 (validé deux fois sur trois) et 240 (effondré huit fois sur huit) ; 0,85 L = 174 couvre une
>    forme de test plus longue de 4 à 17 %.
> 3. **La règle d'arrêt** (§ 6) : **on joue le centre** (d4 sur 7, d3 sur 5) ; validé, on monte jusqu'au premier palier
>    rejeté ; rejeté, on descend jusqu'au premier validé. Les deux bornes sont toujours deux débits voisins de la grille.
>    Elle vaut aussi pour la grille de la référence (22 à 33/min, départ à 28).
> 4. **La durée et le coût** (§ 16.5) : minuterie à 9 h par machine ; environ 41 $, plafond 60 $.
>
> Tout le reste (paliers officiels de 37 min, conditions du § 7, qualité sur 4 passages, deux machines décalées, graine
> tirée au dernier moment, chiffre le plus bas des deux) est inchangé. Le gel se fait par le commit qui porte cette v8 et
> son empreinte (`shasum -a 256 banc/PROTOCOLE.md`), publiés avant la première mesure officielle.

---

# (v7, gardée telle quelle sauf les passages marqués « v8 ») Protocole v7 : combien de clients bancaires une seule H100 sert-elle bien ?

> **v7 révisée du 10/11/2026, après la relecture adverse de Fable (`banc/RELECTURE-FABLE.md`, section 13), proposée au gel par E3, à relire par l'orchestrateur.**
> Elle garde la v6 et y ajoute ce que les six séances H100 du 09 et du 10/11 ont appris :
> - l'escalier mesuré (§ 10) ;
> - le rejeu jugé contre le bras de référence, avec sa puissance (§ 8) ;
> - le rejeu d'un palier gêné par l'instrument (§ 12) ;
> - les robots répartis (§ 4) ;
> - les réglages persistants (§ 11) ;
> - une grille officielle à cinq débits avec sa règle d'arrêt (§ 6) ;
> - une configuration qui ne dépend plus de la machine louée (§ 2, § 16) ;
> - les règles de décision du repérage d'avant gel, écrites avant la séance (§ 16.4) ;
> - une phrase finale réduite à ce qui est mesuré (§ 1) ;
> - toutes les prédictions, ratées comprises (§ 14).
>
> Les numéros entre crochets renvoient aux relectures de Fable : v4 (B, I, M) et **v7 (F-B, F-I, F-M)**.
> Ce qui revient à E2 (le code de `analyse.py`, `calme.py`, des robots et du manifeste) est écrit ici comme une **exigence** : le commit du gel doit la contenir, avec un test par règle.
> **Les deux décisions du repérage d'avant gel sont prises** (10/11, `mesures/reperage-gel-h100-10-11.md`) : D1, `disable_eagle_block_drop`, **retenue** ; D2, l'agent allégé, **non retenue**. Trois règles sont corrigées à la relecture de ce repérage (§ 6, le chiffre sur plusieurs conditions ; § 7.5, la carte saine ; § 7.10, les robots à l'heure, avec des seuils tirés des journaux) et doivent passer dans le code avant le gel (§ 16.6). Ensuite le protocole est figé par un commit dont l'empreinte est publiée avant la première mesure officielle. Après, il ne bouge plus : tout changement ouvre une nouvelle version.

## 1. La question et la phrase finale

Un agent de service client bancaire qui agit (il écrit dans le système de la banque par des outils MCP), servi sur **une seule H100**. Jusqu'à combien de clients par heure tient-il les délais, avec quelle qualité, et à quel coût par client bien servi ? De combien chaque optimisation fait-elle monter ce chiffre ?

La phrase finale, réduite à ce qui est mesuré [F-I7] :

> « Sur une H100 SXM, avec Gemma 4 31B, ce règlement de 3 436 tokens et ce banc, l'agent tient les délais **jusqu'à N clients par heure** (tour p95 sous 10 s, sur les tâches de test, le plus bas de deux machines). **Au calme**, il traite bien R % des dossiers (fourchette à 95 % : R₁ à R₂), avec G actions graves pour 1 000 clients **au débit N**. Cela fait X centimes par client bien servi à 50 % d'occupation (prix à la demande du jour). Parti de N₀ avec un vLLM bien réglé, le gain vient pour ×S du service seul, et pour ×A de la façon dont l'agent est écrit (astérisque). N vaut P % d'une limite **calculée** pour cette carte, ou P′ % si l'on compte le décodage spéculatif dans la limite. »

- **Si la grille n'encadre pas le seuil** (§ 6), la phrase dit « au moins N » ou « moins de N », telle quelle.
- **Si les deux machines s'écartent de plus de 10 %**, elle dit « entre N₁ et N₂ », et le chiffre est le plus bas (§ 6).
- **Repères du repérage** (développement, non officiels) :
  - N₀ = 1 657 clients/h ;
  - configuration finale (MTP, bloc final gardé, sans agent allégé), repérage d'avant gel : 11 021 au tour p95, **10 798** avec la règle du § 6, soit ×6,5, tout entier par le service et le gabarit (pas d'agent allégé) ;
  - P = 29 % de 39 852 (P′ = 21 %).

## 2. L'objet mesuré (tout est épinglé ; valeurs au § 16)

| Élément | Choix |
|---|---|
| Carte | H100 **SXM 80 Go**, 700 W, chez Vast (`arbitrage-cloud.md`). Le **manifeste arrête la séance** si l'un de ces points manque : la carte, la puissance, le pilote, la mémoire de la carte, CUDA, au moins 16 vCPU, et **au moins 500 Gio de mémoire pour le conteneur** (`memory.max` du cgroup) [F-B3]. Le filtre de location (`pod/louer_vast.py`) porte la même contrainte. |
| Santé de la machine | 3 minutes de `vllm bench serve` (2 requêtes/s, 3 000 tokens d'entrée, 200 de sortie), **toujours sur le service de la référence** (recette de base, moteur de la recette). La comparaison se fait sur le **temps par token médian** (39,1 ms) et le **premier token p99**, à ± 5 % ; sinon, on change de machine [I15, F-M2]. |
| Modèle | **Gemma 4 31B** (`google/gemma-4-31B-it`), choisi le 09/11 à l'essai rapide. Poids quantifiés en FP8 par vLLM (`--quantization fp8`). Analyseurs `gemma4`. Pas de modèle chinois, pas de modèle à experts. Révision épinglée. |
| Service | vLLM 0.32.0, dans l'image Docker épinglée par son empreinte `sha256`. Arguments épinglés (§ 16.2). Les arguments d'une marche s'ajoutent à ceux de la base. **Le cache sur l'hôte vaut toujours 400 Gio, avec le connecteur simple** (`VLLM_USE_SIMPLE_KV_OFFLOAD=1`), quelle que soit la machine. Toute valeur déduite de la machine (taille de l'hôte, choix du connecteur) est une **erreur bloquante** [F-B3]. |
| Outils | Serveur MCP à état, sur le CPU du même pod. Délai fixe de **300 ms** par appel d'outil. |
| Règlement | Dans le prompt : **3 436 tokens** chez Gemma, en français. Préfixe partagé de **5 568 tokens** avec le gabarit figé, contrôlé à chaque séance par `/tokenize` (bloquant). |
| Style de réponse | `max_tokens` 512 ; tokens générés par conversation publiés à chaque marche ; une baisse de plus de 20 % donne un astérisque. |
| Langue | Français. |
| Tout le reste | Générateur, robots et serveur MCP dans le même pod, par `localhost` ; `ulimit -n 65535` ; un seul processus horodate tout, horloge monotone [I14]. |

## 3. Le banc : 6 scénarios figés, à parts égales

S1 carte perdue ou volée ; S2 virement non arrivé ; S3 plafond relevé 30 jours ; W1 alerte fraude ; W2 difficulté de paiement d'un crédit ; W3 contestation chez un commerçant.

- **Tâches** : 180, soit 30 par scénario. 90 de **développement** (auteur E1), pour tout régler. 90 de **test**, jouées seulement en campagne officielle :
  - 45 de l'auteur du règlement (E1), 45 d'un sous-agent qui ne l'a pas écrit ;
  - les tâches de test sont lisibles dans le dépôt depuis le début. On le dit [F-I1].
- **Les deux moitiés du test sont publiées séparément** (réussite, débit, tours, tokens d'entrée et générés par conversation). Un écart net entre elles signale un ajustement au style de l'auteur [F-I1].
- **Clients uniques** [B2] : un client neuf par conversation. **Condition de validité d'un palier** (§ 7.9) : aucun premier appel n'est servi par le cache au-delà du préfixe partagé de plus de 16 tokens (la fin du dernier bloc).
- **Notation** (`correcteur.py`) : état final, actions obligatoires (identité avant toute écriture), informations dues, aucune action interdite.
- **Actions graves** [M5] : écriture sans identité, remboursement indu, carte bloquée à tort. Publiées par scénario et **pour 1 000 clients** [F-I7].
- **Plafond d'appels** : 8 appels au modèle par tour au plus, sinon panne.
- **Contrôle du correcteur**, avec et sans variante d'agent.

## 4. Les clients robots

- **Une IA par API, la même partout** : `openai/gpt-6-luna` par OpenRouter, température 0, `max_tokens` 200, prompt épinglé.
- **Fournisseurs répartis** : OpenAI, Azure et Amazon Bedrock. L'ordre tourne avec la graine de la conversation, sans repli en cours de conversation, et le fournisseur servi est noté pour chaque appel.
- **Capacité** : mesurée en début de séance (`charge.capacite_robots`), sur **la somme des débits joués en même temps sur toutes les machines**, et depuis toutes les machines à la fois. La séance ne démarre que si la capacité atteint 1,3 fois cette somme [F-B2].
- **Dérive** : en début de séance, **10 conversations témoins par fournisseur** (30 en tout), rejouées sur les réponses enregistrées de l'agent. La ressemblance est publiée par fournisseur. Alerte sous 0,72, ou si un modèle ou un fournisseur servi change [F-M6].
- **Robot en retard** : un premier tour dont le message du robot arrive après son heure prévue (`retard_robot` > 0) est un incident de l'instrument, noté et publié. Seul le premier tour peut l'être : les tours suivants sont planifiés après la réponse du robot. Le palier n'est « gêné par l'instrument » (§ 12) que si ces retards dépassent les seuils du § 7.10 [F-M3]. *Révisé le 10/11, avant le gel, sur les données de repérage* : la règle « un seul retard suffit » aurait gêné 9 paliers chargés sur 43, pour un effet mesuré d'au plus 0,009 % sur le débit offert (`mesures/reperage-gel-h100-10-11.md`, § 8).
- **Temps de réflexion** (G4), **patience** de 30 s (raccroché en direct, génération annulée), **erreurs du robot** relues sur 40 conversations par campagne (seuil : 10 % d'erreurs graves).

## 5. La mesure du temps (côté client)

Inchangée [B3] :
- tout se mesure côté client, en flux ;
- les tours se comptent depuis leur heure prévue ; un raccroché vaut l'infini ;
- une ligne est écrite pour chaque conversation prévue ;
- le quantile est pris au rang le plus proche ;
- les histogrammes de vLLM servent de contrôle croisé.

## 6. La charge

- **Arrivées ouvertes** (Poisson), mélange par blocs de 6. Graine de développement : 2026. La **graine officielle** est tirée au moment des séances (`python -m charge.calendrier tirer`), son empreinte commitée avant [I13].
- **Palier zéro** : 20 conversations de développement, 2 à la fois, tour p95 < 10 s.
- **Palier de repérage** : chauffe de 4 à 10 minutes avec la règle de stabilité, 10 minutes de fenêtre, puis vidage (au plus 15 minutes).
- **Palier officiel** [F-I10] : **chauffe fixe de 10 minutes**, sans sortie anticipée ; **15 minutes de fenêtre** ; vidage jusqu'au dernier client arrivé dans la fenêtre (au plus 20 minutes). Soit environ 37 minutes.
- **La grille officielle** [F-B1], écrite avant le tirage de la graine, pour chaque configuration. L est la limite du repérage de la même configuration (§ 16.5) ; la grille compte cinq débits :

  | d1 | d2 | d3 | d4 | d5 |
  |---|---|---|---|---|
  | 0,80 L | 0,90 L | 1,00 L | 1,10 L | 1,20 L |

  Les débits sont arrondis au client par minute.
  - **Règle d'arrêt** (v8) : on commence au centre de la grille ; s'il est validé, on monte en s'arrêtant au premier
    palier rejeté ; s'il est rejeté, on descend en s'arrêtant au premier palier validé. (v7 : départ à d2, d1 seul après
    un refus.) **Grille de la finale en v8 : 7 débits, de 0,85 L à 1,15 L par pas de 5 %** (§ 16.4 bis).
  - Aucun autre débit n'est joué.
  - **Le chiffre** : entre la **borne basse**, le plus haut palier validé, et la **borne haute**, le palier joué juste après lui et rejeté [F-I4 c], on interpole linéairement **chaque condition chiffrée** jusqu'à son seuil : le tour p95 jusqu'à 10 s, et le premier token p99 jusqu'à 2 s. **Le chiffre est le plus petit de ces débits de franchissement.** Si la borne haute n'est rejetée que pour une condition non chiffrée (régime, orphelines, générateur, file, cache, robots), le chiffre est la borne basse.
  - Pourquoi (10/11) : entre 177 et 197/min, le tour p95 franchit 10 s à 183,7/min, mais le premier token p99 franchit 2 s dès 180,0/min. Au premier point, la condition 2 ne tiendrait pas.
  - **Toute comparaison de deux limites** (une décision, un gain) se fait avec la même règle des deux côtés.
  - La grille encadre le seuil si la vraie limite est entre 0,80 L et 1,20 L. Cela couvre l'écart toléré entre machines (10 %) et le passage du développement au test (forme plus longue de 4 à 17 % en mots, § 3).
  - **Hors de la grille** : si d5 est validé, le chiffre publié est « au moins d5 » ; si d1 est rejeté, « moins de d1 ». Jamais de palier ajouté après coup.
  - **Une marche de repérage** s'arrête au premier palier qui dépasse 30 s, dérive, ou dont la file moyenne dépasse le lot.
- **Chiffre officiel** [I12, F-I9] : deux machines différentes (deux hôtes), tâches de test, graine officielle.
  - **Le chiffre est le plus bas des deux.**
  - Au-delà de **10 %** d'écart entre les deux, les deux chiffres sont publiés et la phrase dit « entre N₁ et N₂ ».
  - **Le rapport ×N/N₀ se calcule par machine**, et c'est le plus bas des deux rapports qui est publié.
  - **Les pannes se réunissent au même débit nominal** sur les deux machines, pour le palier qui sert de borne basse.
  - Toutes les tentatives sont publiées.
- **Ordre des deux machines** [F-B2] : **décalé**. La machine A joue la référence pendant que B joue la configuration finale, puis elles échangent. Le pic de robots vaut ainsi d5(finale) + d5(référence), et non le double de d5(finale).

## 7. Quand un palier est validé

Toutes les conditions suivantes, sur les clients arrivés pendant la fenêtre. Elles sont calculées par `charge/analyse.py` et testées une par une [F-I4] :
1. **Tour complet p95 < 10 s.**
2. **Premier token p99 < 2 s**, avec l'arrêt anticipé de MLPerf (0,99) ; non certifiable sous 459 appels.
3. **Pannes** au plus 1 %, comptées sur les deux machines au même débit nominal [I2].
4. **Régime stable** [I4], entre les deux moitiés de la fenêtre, avec une tolérance de **+20 %** pour chaque grandeur :

   | Grandeur | Plancher sous lequel un écart ne compte pas |
   |---|---|
   | tour p95 | 0,5 s |
   | requêtes en attente | 1 |
   | occupation du cache | 2 points |
   | âge de la plus vieille requête en attente | 0,25 s |
5. **Carte saine** : aucun ralentissement **matériel ou thermique** pendant la fenêtre (`clocks_event_reasons` de `nvidia-smi` : *HW slowdown*, *HW thermal slowdown*, *SW thermal slowdown*), et une température sous 87 °C. La baisse de fréquence par le **plafond de puissance** (*SW power cap*) est le fonctionnement normal d'une H100 chargée : elle est publiée (fréquence moyenne de la chauffe et de la fenêtre), mais elle ne rejette pas un palier. Le 10/11, la règle « la fréquence ne baisse pas de plus de 5 % » rejetait des paliers à −6,3 % sous la seule charge.
6. **Orphelines** : pas plus de 2 secondes de suite d'excès de requêtes en cours sur les tours ouverts.
7. **Générateur** : retard d'envoi p99 < 50 ms.
8. **File inférieure au lot** : la file d'attente moyenne de vLLM sur la fenêtre reste sous le lot moyen.
9. **Clients uniques** : aucun premier appel servi par le cache au-delà du préfixe partagé de plus de 16 tokens.
10. **Robots à l'heure** : le palier est gêné par l'instrument (§ 12) si l'une de ces trois conditions est vraie, sur les premiers tours arrivés dans la fenêtre :
    - **(a) part** : plus de **1 %** des premiers tours ont un `retard_robot` > 0 ;
    - **(b) retard maximal** : un `retard_robot` dépasse **20 s**, soit la patience (30 s) moins le seuil du tour (10 s). Au-delà, l'instrument peut faire raccrocher un client qu'un tour conforme aurait servi ;
    - **(c) effet sur le débit offert** : la somme des `retard_robot` dépasse **1 %** du temps total des conversations arrivées dans la fenêtre (de l'arrivée à la fin).

    Pourquoi ces seuils :
    - un robot en retard décale sa conversation sans retirer de travail ; le travail qui sort de la fenêtre est au plus la somme des retards, d'où (c), qui borne l'effet sur le débit offert sous 1 % ;
    - (a) et (b) repèrent un instrument saturé avant que (c) ne bouge. Avec (a) et (b), l'effet reste sous 1 % × 20 s / 140 s, soit environ 0,14 %, pour des conversations de 140 à 180 s en moyenne ;
    - un tour en retard compte son retard dans sa durée et dans son premier token (mesurés depuis l'heure prévue) : l'erreur va contre l'agent, jamais en sa faveur ;
    - le retard du générateur du Mac relève du § 7.7, pas d'ici : au repérage, le lancement et l'ouverture d'une conversation ont pris au plus 0,08 s, et tout le reste du retard venait du robot.

    Les retards sont toujours publiés (nombre, part, maximum, somme, effet), même sous les seuils. *Révisé le 10/11, avant le gel, sur les données de repérage* (`mesures/reperage-gel-h100-10-11.md`, § 8) : sur 43 paliers chargés et 49 180 premiers tours, 11 retards, au plus 2 par palier (0,26 % au plus), de 14,9 s au plus, pour un effet de 0,009 % au plus. Aucun palier n'est gêné par la règle révisée.

## 8. La qualité

Le principe : la charge ne change pas ce que le modèle écrit, à un léger bruit de calcul près. La compétence se mesure **au calme**, et l'équivalence d'une marche par une comparaison **token par token**.

- **Au calme** : chaque tâche est jouée **4 fois**, 16 à la fois, au service de la configuration.
  - On publie la réussite moyenne des 4 passages par scénario, avec sa fourchette à 95 %, le **pass^4** (descriptif) et les actions graves.
  - En campagne officielle, ce sont les 90 tâches de test, soit 360 conversations par configuration.
  - Le plancher et le plafond ci-dessous portent sur la **réussite moyenne des 4 passages**, jamais sur le pass^4 [F-I4 d].
- **Plancher** : au moins 70 % au total et 50 % par scénario.
- **Plafond de perte cumulée** [F-I2] :
  - contre la référence, la perte de réussite moyenne au calme ne dépasse pas 3 points ;
  - **c'est une règle sur l'estimation**, publiée avec sa fourchette appariée. Sur 90 tâches × 4 passages, l'écart type apparié est d'environ 1,7 point ; sur 90 tâches × 1 passage, il est de 3,5 points, et la règle serait un pile ou face ;
  - **après le gel, on ne choisit plus** : la perte mesurée sur le test est publiée telle quelle, avec sa fourchette.
- **Concordance finale** [F-M5] : au palier qui sert de borne basse, la réussite sous charge, divisée par (1 − pannes), tombe dans la fourchette à 95 % de la réussite au calme. Sinon le principe de cette section est faux, et on le dit.
- **Aucune décision de qualité sur un essai par API** [F-I6]. Les essais d'E1 par OpenRouter servent à préparer, jamais à décider : un fournisseur d'API ne sert pas Gemma comme notre vLLM en FP8. Toute décision de qualité se prend sur le service du pod.
- **Équivalence d'une marche qui ne touche pas au prompt** [I7], **rejeu forcé** (`outils/rejeu_force.py`) :
  - 200 conversations de développement enregistrées, redonnées en décodage forcé (`trace_decode_token_ids`, découpes bornées à 1, moteur hors ligne) ;
  - seuil : le plus grand de trois bruits de la référence (lot de 1 contre 32, deux passages, deux découpages du préremplissage).
- **Équivalence du décodage spéculatif** (le rejeu forcé le refuse). **Règle figée maintenant, une fois pour toutes** [F-I5] :
  - on rejoue, sous la configuration de référence, les tokens qu'a produits le candidat (`vers-rejeu`, puis `rejouer`), et l'on lit la marge au premier désaccord glouton (`marges`) ;
  - un désaccord est **franc** si la référence donnait **strictement plus d'un nat** d'avance à son choix (seuil 1,0 + 0,001 ; les log-probabilités viennent de logits BF16, par pas de 1/8 de nat) ;
  - n_ref est le nombre de désaccords francs du **bras de référence** : la même mesure pour les tokens qu'avait choisis la référence servie ;
  - **le candidat passe si n_cand ≤ n_ref + 2 √(n_ref + 1)** ;
  - **au moins 1 600 appels**, dont les 400 du 10/11 ;
  - le **bras témoin** (les tokens du témoin d'ordre, rejoués de même) est joué avant tout verdict ; il donne un troisième compte, publié ;
  - les 10 pires désaccords sont relus, et tout fait changé (identifiant, montant, date) est publié.
- **La puissance de cette règle**, chiffrée sur le taux de la référence du 10/11 (6 désaccords francs pour 400 appels), deux lois de Poisson, 20 000 tirages :

  | Appels | Candidat équivalent rejeté (première espèce) | Candidat 1,5 fois plus mauvais accepté | Candidat 2 fois plus mauvais accepté (seconde espèce) | Candidat 3 fois plus mauvais accepté |
  |---|---|---|---|---|
  | 400 | 10 % | 69 % | 44 % | 10 % |
  | **1 600** | **10 %** | **41 %** | **6 %** | **0 %** |

  Sur 1 600 appels, **la règle détecte un doublement des bifurcations franches, pas moins**. On l'écrit tel quel.
- **Marches qui changent le prompt ou l'agent** (gabarit, agent allégé) : astérisque, jugées au calme sur les mêmes tâches et les mêmes graines, avec la fourchette appariée.

## 9. Le score, la limite physique et le coût

- **Score** : le débit interpolé où le tour p95 atteint 10 s (§ 6), toutes conditions du § 7 tenues. À côté :
  - la part de clients bien servis, réussite au calme × (1 − pannes) ;
  - les actions graves pour 1 000 clients.
- **Limite physique** : une H100 parfaite sur la même forme de conversations, mesurée, cache FP8 permis, sans décodage spéculatif. C'est un **calcul** du modèle de capacité, pas une mesure [F-I7].
  - Elle est publiée avec P′, la limite qui compte le décodage spéculatif parfait à 3,41 tokens par pas.
  - Elle est **recalculée sur la forme mesurée sur le test** avant d'écrire P [F-I1].
  - Pour la forme du développement : 39 852 clients/h (P′ : 55 831).
- **Coût par client bien servi** à 100 %, 50 % et 30 % d'occupation, au **prix à la demande et au prix interruptible** du loueur, avec la date [F-M8]. Robots à part.
- **Comparaison API** au prix public du jour.

## 10. La boucle d'optimisation, et l'escalier mesuré

**La boucle** : profiler, attaquer le plus gros poste, écrire la prédiction avant (`banc/kernel-plan.md`), mesurer, garder ou rejeter, recommencer. Une modification par marche.

**La base de l'escalier (N₀)** : la recette de vLLM pour Gemma 4, avec `--max-num-batched-tokens 4096 --max-num-seqs 32`. Mesurée à 1 657 clients/h.

**L'escalier mesuré au repérage** (développement). Une seule chaîne cumulée, et les gains isolés à part [F-M1] :

| Marche (cumulée) | Arguments ajoutés | Limite cumulée | Gain isolé (repérage) | Statut |
|---|---|---|---|---|
| Base (N₀) | | 1 657 | | |
| 1. Outils figés dans le préfixe (astérisque) | `--chat-template tool_chat_template_gemma4_outils_figes.jinja --chat-template-content-format string` | | au moins ×2,17 (le palier à 60/min, rejeté pour l'instrument, n'a pas été rejoué) | **retenue** |
| 2. Cache sur l'hôte, 400 Gio, connecteur simple | `--kv-offloading-size 400 --kv-offloading-backend native`, `VLLM_USE_SIMPLE_KV_OFFLOAD=1` | 5 945 (avec 1) | ×1,72 (seul, à 200 Gio) | **retenue** |
| 3. Plafond de lot à 64 | `--max-num-seqs 64` | au moins 6 000 | | **retenue** |
| 4. Moteur d'attention, texte seul | `--limit-mm-per-prompt '{"image":0,"audio":0,"video":0}'`, cache de compilation vidé | 6 455 | | **retenue** |
| — Cache KV en FP8 | `--kv-cache-dtype fp8` | 5 615 | ×0,87 | **écartée** |
| 5. Décodage spéculatif MTP | `--speculative-config` (tête épinglée, 3 tokens) | 9 240 (borne basse), 10 150 (règle du § 6) | | **retenue** (rejeu « comme la référence », 400 appels le 10/11) |
| 6. Bloc final du cache du préfixe gardé | `"disable_eagle_block_drop": true` dans `--speculative-config` | **11 021** au tour p95, **10 798** (règle du § 6) | ×1,06 à ×1,15 sur le MTP seul | **retenue** (D1 : acceptation inchangée à 80,4 %, rejeu sur 1 482 appels « comme la référence », 16 désaccords francs contre 47) |
| — Agent allégé (astérisque) | `BANQUE_VARIANTE=allege` | au moins 11 760 ; 12 523 (règle du § 6) | ×1,11 à ×1,16 (à méthode égale) | **non retenue** (D2 : qualité sur 4 passages non mesurée ; voir § 16.4) |

**Écartées sans séance**, par le calcul ou la source (`kernel-plan.md`, sections 2.9 à 2.14) :
- cache en INT4 ou NVFP4 ;
- poids en W4A16 ou W4A8 ;
- éviction de tokens ;
- partage entre couches et compression apprise ;
- kernel de préfixe partagé et kernel géant ;
- préchargement ;
- `--max-num-batched-tokens 8192`, laissé pour après le gel : il n'entre au chiffre que mesuré avec 3 paliers et un rejeu.

**La voie du kernel** (enveloppe de 60 $) : le « FP8 réparé » (`kernel-plan.md`, section 2.14). Il n'entre dans le chiffre officiel que s'il est accepté avant le gel ; sinon, étude séparée.

## 11. La sécurité du budget, des données et des séances

- **Minuterie dans le pod** : elle supprime l'instance après la durée maximale, ou après 15 minutes sans requête. Elle attend la copie finale (`COPIE_OK`).
- Une séance ne démarre qu'avec ses étapes écrites et sa répétition à sec.
- **Réglages persistants** : écrits dans `reglages.env` au départ, relus à chaque relance, copiés avec les données. Une relance ne change aucun réglage sans l'écrire. `HOTE_GIO=400` et le connecteur simple sont donnés explicitement, jamais déduits de la machine [F-B3].
- **Cache de compilation AOT vidé** avant chaque service.
- **Données** copiées toutes les 5 minutes hors du pod et hors du Bureau ; copie finale vérifiée ; destruction vérifiée par l'API.
- **Poids** téléchargés à chaque séance, révisions épinglées ; jetons saisis par Amir.

## 12. Les conditions d'entrée, et le rejeu d'un palier

1. Fidélité MCP, avec et sans variante d'agent.
2. Abandon propre.
3. Le générateur n'est pas le goulot.
4. **Panne de l'instrument contre panne du système**, classée selon qui a levé l'erreur [M4] :
   - un palier **gêné par l'instrument** (robot qui échoue ou en retard, générateur, carte perdue) est rejoué, deux fois au plus, et chaque incident est publié ;
   - **le rejeu se joue à la fin de la configuration**, après les autres débits de la grille [F-M7] ;
   - un incident sur une machine ne fait pas rejouer l'autre [F-B2] ;
   - après trois échecs pour l'instrument, le palier n'est pas validé, et la limite reste « au moins » le dernier palier validé ;
   - une panne du système n'est jamais rejouée.
5. Palier zéro tenu.
6. Préfixe contrôlé (≥ 5 568 tokens, bloquant).
7. Capacité des robots ≥ 1,3 fois la somme des débits simultanés (§ 4).
8. Manifeste conforme, dont la mémoire du conteneur ≥ 500 Gio (§ 2).
9. Répétition à sec complète.

## 13. L'observabilité

Celle de la v6, plus :
- les métriques du connecteur de l'hôte ;
- l'acceptation du MTP par position ;
- les tokens recalculés par appel ;
- le fournisseur servi pour chaque appel au robot ;
- la chronologie, en heure de mur, de chaque machine.

## 14. Ce qui montre que le résultat est juste (en dehors de nous)

- **Toutes les prédictions écrites avant mesure, ratées comprises** [F-I8]. Version du modèle de capacité (`banc/kernel-plan.md`), prédiction, mesure :

| Marche | Prédiction (version) | Mesuré | Écart |
|---|---|---|---|
| Référence | 2 461, de 2 277 à 3 024 (v5) ; 1 789 (v6, après le repérage) | 1 657 | +49 % ; +8 % |
| Cache sur l'hôte, seul | ×2,03 (v6, pour 400 Gio et le connecteur natif) | ×1,72 (200 Gio, connecteur simple) | config. différente ; +18 % |
| Outils figés, seuls | ×1,91 (v6) | au moins ×2,17 | au moins −12 % |
| Outils figés + hôte | ×2,79 (v6) ; 6 549 à 400 Gio (v9) | au moins ×2,39, soit 3 960 (09/11) ; 5 945 (09/11 au soir) | au plus +17 % (la mesure du 09/11 n'est qu'une borne basse) ; +10 % |
| Moteur `"video":0` | 6 346 (v9, 32 séquences) ; 6 545 à 6 942 (v11, 64) | non mesuré (service en panne, 09/11) ; 6 455 (10/11) | — ; de +1 à +8 % |
| Cache FP8 | 8 409 (v7) et 9 089 (v9), à 32 séquences ; 6 738 (v11), à 64 | sous 7 140 (09/11, 32) ; 5 615 (10/11, 64) | au moins +18 % et +27 % ; +20 % |
| MTP (sur FP8) | 14 930 (v7) et 13 731 (v9), à 32 séquences ; 13 316 (v11), à 64 | sous 12 720 (débordé à 212/min, 09/11) ; sous 11 100 (débordé à 185/min, 10/11) | au moins +17 % et +8 % ; au moins +20 % |
| MTP sans FP8 | 9 674 (v13) | au-delà de 9 600 | non atteint |
| Plafond à 64, sur la base | ×1,08 (v11) | au moins +1 % (limite non atteinte) | |
| Agent allégé, appels par conversation | 5,81 (v12) | 5,72 (E1, par API) | +2 % |
| Agent allégé seul | 9 737 (v13) | sous 8 100 | au moins +20 % |
| MTP + agent allégé | 12 706 (v13) | 11 667 | +9 % |
| MTP seul (64 séquences, sans FP8) | 10 243 (v17) | 9 240 (borne basse) ; 10 150 (règle du § 6) | +11 % ; +1 % |
| MTP + `disable_eagle_block_drop` | 11 833 (v17) | 11 021 (tour p95) ; 10 798 (règle du § 6) | +7 % ; +10 % |
| Agent allégé + MTP + option | 13 077 (v17) | au moins 11 760 ; 12 523 (règle du § 6) | au plus +11 % ; +4 % |

**Ce que dit cette table** : le modèle s'est trompé de 20 à 60 % tant qu'il n'avait pas été recalé sur la marche voisine. Après recalage, il tombe à moins de 10 % près. **Une prédiction n'est crédible qu'à une marche de la dernière mesure.** On le dit.

- `vllm bench serve` est d'accord.
- **Une deuxième machine, même résultat** (écart toléré : 10 %, § 6).
- Le profileur confirme.
- De vrais humains, en descriptif.
- Dépôt public, une commande pour rejouer.

## 15. Ce qu'on n'affirme pas

- Que l'agent est sûr pour une vraie banque.
- Que le chiffre vaut pour d'autres demandes, d'autres prompts ou une autre carte.
- Que les robots sont des humains.
- Que le décodage spéculatif rend mot pour mot les réponses de la référence : il la rend aux arrondis du service près, comme la référence elle-même d'une séance à l'autre. La règle du § 8 détecte un doublement des bifurcations franches, pas moins.
- **Que la limite physique est mesurée** : c'est un calcul, et elle change si l'on y compte le décodage spéculatif (P ou P′).
- **Que tout le gain vient du service** : la part des marches avec astérisque (prompt, agent) est séparée dans la phrase finale.
- **Que les tâches de test étaient cachées** : elles sont dans le dépôt depuis le début, et la moitié est de l'auteur du règlement.

## 16. Ce qui se fige pour la campagne officielle

### 16.1 Les épingles

| Quoi | Valeur |
|---|---|
| Image | `ghcr.io/amirk-s/agent-sous-charge-gpu@sha256:d7290778afda0c698ce131c7a7d0505fa2043ee03890fb3855dc4f93a90a40d5` (vLLM 0.32.0), relue au registre avant toute location |
| Modèle | `google/gemma-4-31B-it`, révision `842da3794eaa0b77d5f08bae87a17459d91ff475` |
| Tête MTP | `google/gemma-4-31B-it-assistant`, révision `627c5ec1458b9086b841a91e0512fd31fd2fbbf1` |
| Gabarit | `pod/tool_chat_template_gemma4_outils_figes.jinja`, `gabarit_sha256` `c86277cb70c34ab61aa7d17619cd227961e130a310dc70d57fff97055ff0a20b` |
| Règlement et outils | `empreinte_reglement_outils` `5865e4638cd6d695`, 17 outils, 3 436 tokens |
| Variante d'agent | `BANQUE_VARIANTE` **vide** (D2 non retenue, 10/11) |
| Agent | `mcp_banque/banque/agent.py` : température 0, `MAX_TOKENS` 512 |
| Robot | `openai/gpt-6-luna` par OpenRouter, température 0, `max_tokens` 200, empreinte du prompt `b69bce3d35d12704`, fournisseurs `openai,azure,amazon-bedrock` (ordre tourné, sans repli) |
| Machine | H100 SXM 80 Go, 700 W, ≥ 16 vCPU, **mémoire du conteneur ≥ 500 Gio** |
| Dépôt | le commit du gel, qui contient les exigences du § 16.6 |

### 16.2 Le service

**Configuration finale v8** (16/11), servie par `pod/campagne-h100.sh` (`jouer_finale`) ; les arguments relevés dans
`vllm.log` des séances ultime et limite512 :

```
# une fois : python kernel/offload_hote/patcher.py appliquer --vllm <paquet vllm> ; puis AGENT_OFFLOAD_PRIO=normale
VLLM_USE_SIMPLE_KV_OFFLOAD=1 AGENT_OFFLOAD_PRIO=normale bash pod/servir-gemma-outils-figes.sh \
  --enable-prompt-tokens-details \
  --max-num-batched-tokens 512 --max-num-seqs 64 \
  --kv-offloading-size 400 --kv-offloading-backend native \
  --limit-mm-per-prompt '{"image":0,"audio":0,"video":0}' \
  --speculative-config '{"method":"mtp","model":"google/gemma-4-31B-it-assistant","revision":"627c5ec1458b9086b841a91e0512fd31fd2fbbf1","num_speculative_tokens":3,"disable_eagle_block_drop":true}' \
  --prefix-cache-retention-interval 32 --gpu-memory-utilization 0.97 \
  --enable-chunked-prefill --long-prefill-token-threshold 256
```

(Le connecteur simple remplace le natif dès que `VLLM_USE_SIMPLE_KV_OFFLOAD=1` ; le `--gpu-memory-utilization 0.92`
du script est remplacé par 0,97, le dernier l'emporte.)

**Configuration finale v7, remplacée** (décisions du 10/11 : MTP, bloc final gardé, sans agent allégé) :

```
VLLM_USE_SIMPLE_KV_OFFLOAD=1 bash pod/servir-gemma-outils-figes.sh \
  --enable-prompt-tokens-details \
  --max-num-batched-tokens 4096 --max-num-seqs 64 \
  --kv-offloading-size 400 --kv-offloading-backend native \
  --limit-mm-per-prompt '{"image":0,"audio":0,"video":0}' \
  --speculative-config '{"method":"mtp","model":"google/gemma-4-31B-it-assistant","revision":"627c5ec1458b9086b841a91e0512fd31fd2fbbf1","num_speculative_tokens":3,"disable_eagle_block_drop":true}'
```

- Le script ajoute `--quantization fp8 --max-model-len 32768 --gpu-memory-utilization 0.92 --enable-prefix-caching` et les analyseurs `gemma4`.
- Le cache de compilation AOT est vidé avant le service.
- `BANQUE_VARIANTE` vide, au serveur MCP et à l'agent. vLLM prévient au démarrage que `disable_eagle_block_drop` est expérimental : c'est attendu.

**Référence (N₀)** : la recette seule (`pod/servir-gemma.sh`), avec `--enable-prompt-tokens-details --max-num-batched-tokens 4096 --max-num-seqs 32` ; ni gabarit figé, ni hôte.

### 16.3 Les seuils et réglages de la charge

- **Seuils** : ceux du § 7 et du § 8, avec leurs planchers et leurs tolérances.
- **Patience** 30 s ; délai d'outil 300 ms ; réflexion G4 (`reflexion="realiste"`, `facteur_reflexion=1`).
- **Palier officiel** : `chauffe_min_s = chauffe_max_s = 600`, `fenetre_s = 900`, `vidage_max_s = 1200`.
- **Générateur** : `max_tours = 30`, `max_connections = 4000`, traces complètes pour 5 % des conversations (`part_traces = 0,05`) [F-M4]. Une conversation coupée au vidage compte « non finie », donc panne.
- **Grille et règle d'arrêt** : § 6. Rejeu de l'instrument : deux fois au plus, en fin de configuration.

### 16.4 Le repérage d'avant gel : l'ordre, et les règles de décision écrites d'avance

Développement, une machine, **environ 4 h et environ 12 $** [F-I11].
- **Les décisions se prennent dans l'ordre**, chacune écrite dans le ticket avant l'étape suivante.
- **Si la séance déborde de deux fois**, on s'arrête et l'on gèle sans D1.
- **La mesure au calme (étape 5) n'est jamais sacrifiée** : c'est D1 qu'on sacrifie.

| # | Étape | Mesure | Durée |
|---|---|---|---|
| 1 | Robots | capacité à 1,3 × (d5 de la finale + d5 de la référence), depuis la machine | 15 min |
| 2 | MTP **seul** | grille du § 16.4 bis (L prédite : 171/min) : sa limite propre [F-I3] | 75 min |
| 3 | `disable_eagle_block_drop` (sur le MTP seul) | acceptation par position, tokens recalculés par appel, **rejeu des tokens contre le moteur sur 1 600 appels**, grille du § 16.4 bis (L prédite : 197/min) | 75 min |
| 4 | Agent allégé, sur le meilleur service des étapes 2 et 3 | **W3** : 15 tâches × 4 graines × 2 bras (avec et sans variante), au calme, sur le service du pod ; puis la grille du cumul (§ 16.4 bis) | 50 min |
| 5 | Configuration retenue | **qualité au calme, 4 passages** : 90 tâches de développement × 4, soit 360 conversations, contre 360 au moteur sans MTP | 30 min |
| 6 | Bras témoin du rejeu | tokens du témoin d'ordre, rejoués sous le moteur ; troisième compte de désaccords francs | 10 min |

**D1, `disable_eagle_block_drop`** : retenu si les trois conditions suivantes tiennent :
- l'acceptation moyenne ne perd pas plus de 2 points (contre 80,5 %) ;
- le rejeu de ses tokens, sur 1 600 appels, passe la règle du § 8 ;
- la limite des paliers dépasse celle du MTP seul.

**D2, l'agent allégé** : **non par défaut**. Il n'entre dans la configuration finale que si les trois conditions suivantes tiennent toutes :
- (a) **gain** : la limite du cumul dépasse celle du service retenu sans lui de **plus de 10 %** (l'écart toléré entre machines) ;
- (b) **W3** : la différence appariée de réussite sur W3, sur 4 graines, est **au-dessus de −5 points**, sans aucune action grave de plus ;
- (c) **perte cumulée** : sur 4 passages, la perte de réussite moyenne contre la référence est sous 3 points, et aucun scénario n'est sous 50 %.

Si une seule condition manque, l'agent allégé reste une courbe descriptive, et la phrase finale perd un astérisque.

**« W3 dans le bruit »** veut dire exactement la condition (b), et rien d'autre [F-I6].

**Ce qu'a donné le repérage d'avant gel (10/11, `mesures/reperage-gel-h100-10-11.md`)** :
- **D1 retenue** : acceptation 80,4 % avec et sans l'option, rejeu « comme la référence » (16 désaccords francs contre 47 au bras de référence, sur 1 482 appels ; témoin : 28 contre 23), limite 11 021 contre 9 240.
- **D2 non retenue.** La séance l'a rejetée sur (a) avec ×1,067. Mais elle comparait une borne basse (11 760) à une interpolation (11 021). À méthode égale, (a) tient : ×1,107 en bornes basses, ×1,16 avec la règle du § 6. W3 tient aussi (+6,7 points, 0 action grave de chaque côté). **C'est (c) qui manque** : la qualité de l'agent allégé sur 4 passages n'a pas été mesurée. Elle ne peut donc pas « tenir », et la règle dit non.
- Rouvrir D2 demanderait 360 conversations au calme avec la variante, environ 45 minutes de carte, **avant le gel**.
- **Qualité de la configuration finale** : 331/360 (91,9 %) contre 320/360 (88,9 %) au moteur, tous scénarios au-dessus de 50 %.

**Après l'étape 6** : on calcule L pour la référence (1 657) et pour la configuration finale (limite de l'étape 2, 3 ou 4 retenue), puis la grille du § 6, commitée avec le gel.

### 16.4 bis Les grilles (prédiction écrite avant, E3 v17, `banc/kernel-plan.md` section 2.15)

L est la limite prédite (modèle v14, `debit_v14`), ancrée sur la dernière mesure voisine : × 0,950, rapport du cumul mesuré le 10/11 (11 667) au modèle (12 280). Débits en clients par minute, grille d1 à d5 = 0,80 L à 1,20 L.

**Règle d'arrêt**, la même partout (v8) : on joue le centre ; validé, on monte jusqu'au premier rejeté ; rejeté, on
descend jusqu'au premier validé.

Les paliers rejetés pour l'instrument se rejouent en fin de marche (§ 12.4).

| Marche | Service | L prédite (clients/h) | d1 | d2 | d3 | d4 | d5 |
|---|---|---|---|---|---|---|---|
| Repérage, étape 2 | MTP seul | 10 243 (171/min) | 137 | **154** | 171 | 188 | 205 |
| Repérage, étape 3 | MTP + `disable_eagle_block_drop` | 11 833 (197/min) | 158 | **177** | 197 | 217 | 237 |
| Repérage, étape 4 | agent allégé + MTP | 11 667 (194/min, mesuré le 10/11) | 156 | **175** | 194 | 214 | 233 |
| Repérage, étape 4 | agent allégé + MTP + `disable_eagle_block_drop` | 13 077 (218/min) | 174 | **196** | 218 | 240 | 262 |
| Campagne | référence | 1 657 (28/min) | 22 | **25** | 28 | 30 | 33 |
| Campagne v7 (remplacée) | finale v7 (MTP + `disable_eagle_block_drop`), L = 11 021 mesurée (183,7/min) | 147 | 165 | 184 | 202 | 220 |

**Grille de la campagne en v8** (16/11), 7 débits de 0,85 L à 1,15 L par pas de 5 %, L = 205/min (12 300 clients/h),
départ au centre (205) :

| Marche | Service | d1 | d2 | d3 | d4 | d5 | d6 | d7 |
|---|---|---|---|---|---|---|---|---|
| Campagne | finale v8 (morceaux de 512) | 174 | 185 | 195 | 205 | 215 | 226 | 236 |

La référence garde sa grille (22, 25, 28, 30, 33/min), jouée avec la même règle (départ à 28).


### 16.5 La campagne officielle

- **Deux machines** H100 SXM sur deux hôtes Vast différents, **décalées** :
  - A joue la référence pendant que B joue la configuration finale, puis elles échangent ;
  - capacité des robots vérifiée sur la somme (§ 4).
- **Sur chaque machine, pour chaque configuration** :
  - manifeste et santé ;
  - qualité au calme sur les 90 tâches de test × 4 passages ;
  - la grille du § 6 : au plus 4 paliers officiels de 37 minutes.
- **Grilles** (exemple ; recalculées au § 16.4) :
  - **grilles du gel** (§ 16.4 bis), commitées avec lui, avant le tirage de la graine :
    - référence : 22, 25, 28, 30, 33/min ;
    - finale : **147, 165, 184, 202, 220/min**. Centre : 11 021 mesurés au tour p95. La règle du § 6 donne 10 798 ; la grille l'encadre aussi.
- **Graine officielle** tirée et commitée avant.
- **v8 (16/11)** : grille de la finale de 7 débits (174 à 236/min), départ au centre ; minuterie de 9 h par machine.
  Prix Vast observés les 15 et 16/11 : 1,77 $/h. Environ 7 h par machine, soit environ 25 $ de cartes pour deux
  machines ; robots environ 16 $ (environ 42 000 conversations : 3 à 4 paliers de la finale à environ 205/min sur
  25 min, 2 à 3 de la référence, 720 au calme, par machine). **Environ 41 $, plafond 60 $.** Budget : environ 143 $
  dépensés au 16/11, donc environ 184 $ attendus et 203 $ au pire, sous le plafond de 215 $.
- **Durée (v7)** : environ 6 h 45 par machine.
- **Coût** : Vast environ 31 $ (2 × 6 h 45 à environ 2,30 $/h) ; robots environ 17 $ (environ 47 000 conversations). **Environ 48 $, plafond 60 $.**
- **Budget** : environ 78 $ dépensés au 10/11, plus 12 $ de repérage d'avant gel et 48 $ de campagne, soit environ 138 $ sur 200.
  - Avec l'enveloppe kernel (environ 25 $ estimés, 60 $ réservés), on tient aux estimations : environ 163 $.
  - Mais on dépasse 200 $ si chaque poste va à son plafond : environ 210 $.
  - Si le kernel passe avant la campagne, **un oui d'Amir est à demander** pour le cas du plafond.
- **Puis**, en descriptif, sur une seule machine : la courbe de sensibilité au règlement et au délai d'outil.

### 16.6 Ce que le code doit faire avant le gel (exigences, pour E2 [F-B2, F-I4])

1. `charge/analyse.py` : ajouter aux conditions d'un palier :
   - `file_lot` (§ 7.8), `cache_au_dela` (§ 7.9) et `robots_a_l_heure` (§ 7.10) ;
   - une interpolation entre le plus haut palier validé et le palier joué juste après ;
   - les tolérances et les planchers du § 7.4, écrits.
2. `charge/calme.py` : 4 passages, réussite moyenne avec fourchette, pass^4 (descriptif), différence appariée contre la référence.
3. Les robots : la capacité mesurée sur la somme des machines, et la dérive par fournisseur.
4. Le manifeste et `louer_vast.py` : mémoire du conteneur ≥ 500 Gio. Les scripts de séance : `HOTE_GIO=400` et `VLLM_USE_SIMPLE_KV_OFFLOAD=1` explicites, et toute valeur déduite de la machine bloquante.
5. Les scripts de séance : grille du § 6 et règle d'arrêt, rejeu de l'instrument en fin de configuration, deux machines décalées.
6. **Ajouts du 10/11, après le repérage d'avant gel** :
   - `charge/analyse.py` : le chiffre du § 6 sur **chaque condition chiffrée** (tour p95 à 10 s, premier token p99 à 2 s), le plus petit des débits de franchissement, et la même règle pour toute comparaison de limites (`charge/marches_outils.py`, décisions) ;
   - `robots_a_l_heure` (§ 7.10, révisé le 10/11) dans les conditions, avec trois seuils dans `SEUILS` : `robot_retard_part_max` = 0,01, `robot_retard_max_s` = 20,0 et `robot_retard_effet_max` = 0,01. La population est celle des premiers tours (`tour` = 0) dont l'heure prévue tombe dans la fenêtre. L'effet est la somme de leurs `retard_robot` divisée par la somme des `fin − prevu` des conversations arrivées dans la fenêtre. Le rapport publie `robot_en_retard`, la part, le maximum, la somme et l'effet ;
   - « carte saine » (§ 7.5) : la sonde de la carte relève `clocks_event_reasons` et la température, et la condition ne porte plus sur la baisse de fréquence ;
   - `pod/campagne-h100.sh` : `DEBITS_FINALE=grille:147,165,184,202,220` et `DISABLE_EAGLE_BLOCK_DROP=1` par défaut (aujourd'hui `A_CALCULER` et 0).
7. **Un test unitaire par règle.**

