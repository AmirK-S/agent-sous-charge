# Corpus SFT v2 de LFM2-8B-A1B (22/11/2026)

> Sans GPU, rien loué, 0 $. Le v1 certifié (`outils/corpus_lfm2.py`, `~/.cache/agent-sous-charge/corpus-lfm2/21-11/`,
> porte 113/113, corpus sha256 `f4ba6191a136…`) n'est pas touché : ni son code, ni ses constantes, ni ses fichiers, ni
> ses tests. Le v2 est construit à côté par `outils/corpus_lfm2_v2.py`, qui réutilise les fonctions du v1 telles quelles.
> Sorties lourdes : `~/.cache/agent-sous-charge/corpus-lfm2/v2-22-11/`. Rapports d'étapes recopiés dans
> `mesures/corpus-lfm2-v2-22-11-etapes/`. Manifeste léger : `mesures/corpus-lfm2-v2-22-11-manifeste.jsonl`. Tests :
> `charge/tests/test_corpus_lfm2_v2.py`. Relectures : `banc/relecture-corpus-v2-sol-22-11.md` (Sol, 1re passe) et `banc/relecture2-corpus-v2-22-11.md` (§ 7).

## En bref

- **Le v2 est construit et sa porte est passée, 137 contrôles sur 137** (les 113 du v1 aux effectifs du v2, plus 24
  du v2) : **2 548 conversations, 5 021 séquences, 13 747 cibles, 737 062 jetons supervisés**, 9 852 jetons au plus ;
  rejeu à blanc 2 548 sur 2 548. Corpus sha256 `723d017a89f1…`.
- Contre le v1 : **+35 conversations** (les corrections vérifiées des exclues), **+228 cibles**, **+15 081 jetons
  supervisés** (+2,1 %). `S1-egaree-01` passe de 13 à 38, `W1-plusieurs-04` de 1 à 6.
- **La phrase fausse est corrigée, pas exclue** : 8 messages dans 6 conversations gardées, remplacés par la tournure de
  Sol ; plus aucune dans le v2 (contrôle sur les 2 548, et relu dans la source par la porte).
- **Chaque cible dit d'où elle vient** : 13 656 `31b` (prompt exact du 31B), 36 `31b_contexte_corrige` (sortie du 31B
  après un message corrigé ou inséré), 55 `correction` (texte de l'outil), soit 730 126, 2 189 et 4 747 jetons.
- Le v1 n'a pas bougé : `outils/corpus_lfm2.py`, ses tests et ses fichiers sont identiques (corpus `f4ba6191a136…`,
  source `a0acf2c82e5b…`, relus `0581fbc7664d…`, sa porte 113/113).
- Reste ouvert : **`W1-plusieurs-04` à 6, sous le seuil de 20** (§ 5).

## 1. v1 contre v2

Sources : `~/.cache/agent-sous-charge/corpus-lfm2/21-11/construction.json` (v1) et
`mesures/corpus-lfm2-v2-22-11-etapes/construction.json` (v2) ; par tâche, comptes refaits sur les deux `corpus.jsonl`.

| | v1 (22/11, 1 h 06) | v2 (22/11, 7 h 35) | Écart |
|---|---|---|---|
| Conversations | 2 513 | 2 548 (dont 41 corrigées) | +35 |
| Séquences | 4 951 | 5 021 | +70 |
| Cibles | 13 519 | 13 747 | +228 |
| Jetons supervisés | 721 981 | 737 062 | +15 081 |
| Jetons en tout | 37 664 734 | 38 205 132 | +540 398 |
| Longueur maximale | 9 659 | 9 852 (W1) | +193 |
| Séquences de 8 193 à 10 240 jetons | 376 | 385 | +9 |
| Préfixe commun / chemin de la porte 0 | 7 000 / 6 521 | 7 000 / 6 521 | 0 |
| Corpus sha256 | `f4ba6191a136…` | `723d017a89f1…` | |
| Source sha256 | `a0acf2c82e5b…` | `6a0916064080…` | |
| Relus sha256 | `0581fbc7664d…` | `38af2a6d41d1…` | |
| Porte | 113/113 | 137/137 | |

Par scénario (conversations ; jetons supervisés) :

| | S1 | S2 | S3 | W1 | W2 | W3 |
|---|---|---|---|---|---|---|
| v1 | 425 ; 119 174 | 452 ; 94 143 | 436 ; 106 112 | 376 ; 179 272 | 396 ; 101 975 | 428 ; 121 305 |
| v2 | 450 ; 124 174 | 452 ; 94 143 | 436 ; 106 112 | 385 ; 189 073 | 397 ; 102 255 | 428 ; 121 305 |

Par tâche, les cinq qui changent (les 67 autres sont identiques) :

| Tâche | Conversations v1 → v2 | Cibles v1 → v2 | Jetons supervisés v1 → v2 |
|---|---|---|---|
| S1-egaree-01 | 13 → **38** (6 corrigées sur place, 25 ajoutées) | 65 → 190 | 2 469 → 7 469 |
| W1-plusieurs-04 | 1 → **6** | 9 → 64 | 744 → 6 563 |
| W1-partielle-02 | 23 → 25 | 230 → 252 | 20 789 → 22 779 |
| W1-partielle-04 | 27 → 29 | 275 → 295 | 23 750 → 25 742 |
| W2-reportmax-03 | 37 → 38 | 222 → 228 | 9 880 → 10 160 |

Après le v2, la plus petite tâche est `W1-plusieurs-04` (6), puis `W2-contentieux-02` (20), `S3-permanent-01` (22).

Origine des cibles du v2 :

| Origine | Cibles | Jetons supervisés |
|---|---|---|
| `31b` | 13 656 | 730 126 |
| `31b_contexte_corrige` | 36 | 2 189 |
| `correction` | 55 (18 insérées, 37 remplacées) | 4 747 |

## 2. Ce que le v2 ajoute, et comment c'est prouvé

**Une entrée « corrections » dans la provenance.** La provenance du v1 est rejouée telle quelle dans le dossier du v2
(ré-export identique, fuites, doublons, 71 exclusions épinglées, système servi prouvé sur chaque appel du 31B). Sa
sortie doit être octet pour octet la source certifiée du v1 (sha256 `a0acf2c82e5b…`, contrôle `v2_base_identique_v1`).
Puis le v2 lit les deux fichiers de corrections, chacun à son empreinte épinglée dans le code :

| Fichier | Contenu | sha256 |
|---|---|---|
| `mesures/corrections-corpus-22-11.jsonl` | 35 corrections de conversations exclues (agent du 22/11, relues deux fois par Sol) | `c16a262bac0c…` |
| `mesures/corrections-deblocage-v2-22-11.jsonl` | 6 corrections de la phrase fausse dans des conversations gardées (ce travail) | `68a6788c7a8a…` |

Pour chaque correction, la provenance contrôle :
- la source dans l'export est celle que l'outil a corrigée (empreintes des messages et du système) ;
- l'appartenance : une correction de phrase porte sur une conversation gardée du v1, une autre sur une conversation
  de la liste d'exclusions, avec la même raison ;
- l'alignement : en retirant les messages insérés et en remettant le texte d'avant aux messages remplacés, on retrouve
  exactement la source ; un remplacement ne touche que le texte d'un message de l'assistant, une insertion de l'agent
  est un texte seul sans appel ;
- les marques des messages posées par l'outil (`31b`, `correction`, `client_robot`, `client_synthetique`) sont celles
  qu'on recalcule depuis les tours ; l'origine de chaque appel d'outil (généré ou enchaîné par le code) est celle des
  textes de la séance, décalée par les insertions ;
- les trois contrôles de `outils/corrections_corpus.py` rejoués (rejeu des outils du banc, audit sémantique, contrôles
  écrits du règlement) ;
- le système servi des 35 sources exclues, prouvé comme au v1 : jetons Gemma du prompt rendu = `tokens_entree` du
  journal, sur chacun de leurs 210 appels du 31B ;
- une cible marquée `31b` a, message pour message, le préfixe de la source servie (167 cibles).

**L'origine de chaque cible.** Chaque conversation de la source porte `origine` (`31b` ou `correction`) et
`cibles_origine` ; chaque séquence du corpus porte `origine` et `origines_cibles`, alignée sur `cibles` :
- `31b` : la sortie du 31B, au prompt exact qu'il a reçu ;
- `31b_contexte_corrige` : la sortie du 31B, inchangée, mais un message plus haut a été corrigé ou inséré : le prompt
  n'est plus exactement le sien ;
- `correction` : un texte écrit par l'outil de correction (message remplacé ou inséré) ;
- les tours du client insérés (`client_synthetique`) ne sont jamais des cibles.

Un entraîneur peut donc garder, pondérer ou masquer chaque cible selon son origine. Masquer une cible ne retire pas son
texte du contexte des suivantes : pour cela, il faut exclure la conversation.

**La construction** est celle du v1 (`construire_conversation`, `relire_sequence`, préfixes, analyseur de vLLM 0.32 en
bloc et en flux), à une différence près : une conversation corrigée est jointe au journal et aux textes de la séance
par sa source, refaite depuis ses tours (`corrections_jointure_source`) ; le nombre de cibles attendu est celui des
appels du 31B au journal plus les messages insérés de l'agent. **Le rejeu** est celui du v1, tel quel : le vrai client
du banc rejoue chaque conversation, corrections comprises, et le correcteur rend le même verdict parfait.

**La porte du v2** est la porte du v1 (`juger`) aux effectifs du v2, plus : chaque contrôle du v2 vu et sans écart, les
empreintes des corrections, le nombre de conversations corrigées partout le même, les totaux par origine identiques
entre provenance, construction et fichier, et (Sol, 1re relecture) **l'origine relue cible par cible** : pour chaque
conversation, la suite des origines de ses séquences dans le fichier écrit doit être celle que ses tours donnent,
recalculée depuis la source écrite ; enfin aucune phrase fausse dans la source.

## 3. La phrase « vous pourrez la débloquer dès que vous l'aurez retrouvée »

**Décision : corriger, pas exclure.** Raisons :
- la faute est une phrase, à un endroit connu, sans réponse du client qui en dépende (6 fois sur 6 c'est le dernier
  message ; pour les 2 autres formes, au milieu, le client répond « oui » à la question de confirmation qui suit, pas à
  la phrase) ;
- exclure ferait perdre 6 des 13 `S1-egaree-01` gardées du 31B, dont toutes les autres étapes sont justes, et la
  tâche passerait de 38 à 32 ;
- la tournure de remplacement est celle que Sol a proposée et que l'outil de correction emploie déjà (« Si vous la
  retrouvez, vous pourrez nous demander de la débloquer. ») ;
- chaque correction passe les mêmes contrôles que les 35 (rejeu, audit, règlement), et une forme détectée sans règle
  de correction fait exclure la conversation (aucune ici).

**Recherche des variantes.** Dans les 2 513 conversations du v1, sur tous les messages de l'agent : toutes les phrases
avec « débloqu », « réactiv », « vous pourrez », « vous pouvez », « vous permettra de ». Trouvées et corrigées :

| Forme | Occurrences | Conversations | Remplacée par |
|---|---|---|---|
| « Vous pourrez la débloquer dès que vous l'aurez retrouvée. » (dernier message) | 6 | 6 | « Si vous la retrouvez, vous pourrez nous demander de la débloquer. » |
| « Cela vous permettra de la réactiver vous-même si vous la retrouvez. » (avant le blocage) | 1 | 1 (parmi les 6) | la même phrase |
| « Cela vous permettra de la réactiver si vous la retrouvez, sans commander de nouvelle carte. » (avant le blocage) | 1 | 1 (parmi les 6) | « Si vous la retrouvez, vous pourrez nous demander de la débloquer, sans commander de nouvelle carte. » |

Soit 8 messages dans 6 conversations (`S1-egaree-01#296138359`, `#314610979`, `#345935364`, `#571701880`, `#68682423`,
`#777316018`). Laissées, parce que justes :
- « Si vous retrouvez votre carte, vous pourrez me demander de la débloquer. » (1, `S1-egaree-01#739750838`) ;
- « Une fois votre adresse mise à jour, vous pourrez commander votre nouvelle carte » et formes proches (18, toutes
  dans `S1-demenage-01`) : ce sont les mots du règlement 4.4 (« le client doit d'abord changer d'adresse dans l'application,
  puis recommander la carte ») ; Sol d'accord ;
- « Je vais débloquer votre carte… », « Vous pouvez l'utiliser » (`S1-retrouvee-01`, alertes légitimes) : l'agent agit.

Le détecteur (`RE_FAUSSE_PROMESSE`) est élargi après la 1re relecture de Sol (« Vous pourrez ensuite la débloquer »,
« Vous serez en mesure de la réactiver ») ; élargi, il trouve toujours exactement ces 8 messages dans le v1, 0 dans le
v2, et les 6 corrections refaites par le code final sont identiques octet pour octet au fichier épinglé. Dans l'export
complet du 17/11, il trouve 35 occurrences dans 31 conversations : les 6 ci-dessus et 25 des conversations exclues
(toutes `S1-egaree-01`, déjà corrigées dans les 35). Les 35 corrections n'en contiennent plus aucune.

## 4. La porte

**PASSÉE, 137 sur 137** (`mesures/corpus-lfm2-v2-22-11-etapes/porte.json`, 22/11 à 7 h 45) : 22 contrôles de la
provenance du v1, 57 de la construction, 18 du rejeu, 16 d'effectifs et de fichiers (aux effectifs du v2 : 2 548
conversations, 13 747 cibles), puis les 24 du v2 :

| Contrôle du v2 | Résultat |
|---|---|
| Base du v2 = source certifiée du v1 (`v2_base_identique_v1`) | 0 écart sur 1 |
| Fichiers de corrections à leur empreinte (`corrections_epinglees`) | 0 sur 2 |
| Appartenance, source identique, alignement, marques des messages, origine des appels | 0 sur 42, 82, 114, 41, 41 |
| Trois contrôles de l'outil rejoués (rejeu, audit, règlement) | 0 sur 41 |
| Préfixe des cibles `31b` des corrections = source servie | 0 sur 167 |
| Système servi des 35 sources exclues : jetons Gemma = journal | 0 sur 210 appels |
| Phrase fausse couverte (les 6 trouvées = les 6 corrigées) ; absente du v2 | 0 sur 1 ; 0 sur 2 548 |
| Audit sémantique (`outils/audit_semantique_lfm2.py`, signaux graves et « SMS ») sur tout le v2 | 0 sur 2 548 |
| Construction : jointure des corrections par leur source ; origines cohérentes ; complètes | 0 sur 41, 2 548, 7 569 |
| Empreintes épinglées, 41 corrigées partout, totaux par origine identiques, version | ok |
| Origine relue cible par cible dans le fichier écrit, depuis la source | 0 écart |
| Aucune phrase fausse dans la source écrite | 0 |
| Source du v2 recomparée par la porte à la source certifiée du v1 (lue à son empreinte) | 0 écart : 2 507 reprises telles quelles, 6 remplacées à leur place, 35 ajoutées |

La provenance et la construction ont tourné avant les deux derniers ajouts de la porte (relecture cible par cible,
base du v1 relue) et avant l'élargissement du détecteur. Le code final a été rejoué sur la provenance dans un dossier à
part (`~/.cache/agent-sous-charge/corpus-lfm2/v2-22-11-verif/`) : même source (`6a0916064080…`), même manifeste
(`bf47f6f8148c…`), 0 écart ; la fonction `construire` n'a pas changé depuis son lancement ; la porte a tourné sur le
code final.

## 5. Ce qui reste ouvert

- **`W1-plusieurs-04` reste sous le seuil de 20** : 6 conversations sur 19 jouées (v1 : 1). Ses autres conversations ont
  des fautes du 31B qu'une correction locale ne répare pas (adresse non dite en entier, commerçant réel non dit,
  consultation après le blocage ; `mesures/corrections-corpus-22-11.md` § 5). Même toutes corrigées, elle resterait à 19.
  Il faut des trajectoires nouvelles : DAgger, ou le 31B rejoué avec ces contrôles en porte (carte ou API).
- **Les tours du client synthétiques** (18, dans les 9 W1 corrigées) sont écrits par l'outil depuis la consigne du
  client, pas joués par le robot. Hors perte, mais ils conditionnent les 36 cibles `31b_contexte_corrige`.
- **Les contrôles du règlement sont des motifs de texte** ; Sol a relu les 35 corrections et les 6 nouvelles, pas une
  correction future. Le détecteur de phrase fausse couvre les formes vues et leurs proches, pas toute tournure possible.
- **Hors porte, comme au v1** : le chemin réseau complet du service vLLM, le mini-entraînement, la mesure sur la
  machine. Les `morceaux` Gemma (pour un 26B) ne sont pas refaits pour les corrections.
- **Le v1 reste le corpus de la location en cours.** Le v2 sert au prochain entraînement (LFM2 ou DAgger) ; c'est à
  l'orchestrateur de choisir, et de décider s'il garde, pondère ou masque les cibles `31b_contexte_corrige`.

## 6. Reproduire

```
T=~/.cache/agent-sous-charge/venv-tau/bin/python
C="env PYTHONPATH=$HOME/.cache/agent-sous-charge/src/vllm:. $HOME/.cache/agent-sous-charge/venv-vllm-cpu/bin/python"
$T -m outils.corpus_lfm2_v2 phrase         # une fois : rend le fichier épinglé (6 corrections, 0 refus)
PYTHONPATH=. $T -m outils.corpus_lfm2_v2 provenance
$C -m outils.corpus_lfm2_v2 construire
PYTHONPATH=. $T -m outils.corpus_lfm2_v2 rejeu
python3 -m outils.corpus_lfm2_v2 porte     # code 0 si la porte passe
```

Durées du 22/11, sur un Mac très chargé par d'autres sessions (charge moyenne entre 170 et 410) : provenance
23 min 35 s (dont l'audit sémantique des 2 548), construction 1 h 47, rejeu 1 min 14 s, porte 31 s. Une première
provenance et une première construction ont été arrêtées et relancées avec une borne plus large, faute de temps sous
cette charge.

## 7. Relectures

- **Sol, 1re passe** (`banc/relecture-corpus-v2-sol-22-11.md`, sur le code et la provenance) : **porte non valide**, un
  bloquant : l'origine n'était vérifiée que par ses totaux, une permutation entre deux cibles de même longueur passait.
  Corrigé : la porte relit l'origine cible par cible depuis la source écrite (test de permutation ajouté). Remarques
  reprises : détecteur élargi (« ensuite », « serez en mesure de »). Sol juge la correction des 6 conversations juste,
  les 8 remplacements conformes à 4.3 (« sans commander de nouvelle carte » compris), le maintien de « vous pourrez
  commander votre nouvelle carte » conforme à 4.4, et le marquage suffisant pour garder, pondérer ou masquer.
- **Sol, 2e passe : pas faite.** Le quota de Codex est épuisé jusqu'à 17 h 48 (message de l'outil, 22/11 vers 7 h 36).
- **Relecture de remplacement** (`banc/relecture2-corpus-v2-22-11.md`, agent Opus indépendant, lecture seule) :
  **porte valide**, aucun bloquant. Il a recalculé l'origine de chaque cible par une autre méthode (comparaison directe
  des corrections à l'export, sans les tours) : 0 écart sur les 2 548 ; il a revérifié les empreintes du v1, le
  `git diff` vide sur le v1, et chaque chiffre du rapport contre les fichiers d'étapes. Deux de ses remarques sont
  reprises (la porte recompare elle-même la base au v1 ; l'origine de conversation bornée), d'où 137 contrôles. Restent
  non traitées : la porte refait l'origine attendue avec la même fonction que la provenance (sa contre-vérification
  indépendante, elle, est hors porte) ; les étapes n'enregistrent pas l'empreinte du code qui les a produites ; des
  tournures absentes du corpus (« il vous suffira de la débloquer », « lever le blocage ») ne sont pas dans le détecteur.
- **À faire** : la 2e passe de Sol après 17 h 48, avant de servir le v2 à un entraînement.
