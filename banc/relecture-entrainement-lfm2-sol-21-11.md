**Le SFT initial est un bon pari ; le choix de LFM2 et l’escalade vers une OPD maison puis du RL ne sont pas encore justifiés.** Deux défauts sont à corriger avant toute dépense : le contrat d’appels d’outils proposé et la réintroduction possible des données d’évaluation.

## 1. Est-ce le meilleur chemin vers la qualité du 26B, au coût minimal ?

**Non démontré. Je garderais le début du plan et supprimerais son escalade préprogrammée.**

Les résultats locaux soutiennent le SFT : le 26B passe de **315 à 340/360**, contre 345 pour le professeur. Mais cela représente un gain de **6,9 points de pourcentage** ; l’écart initial était de **30 conversations, soit 8,3 points**, pas « 30 points ». La réussite d’un élève déjà proche ne permet pas d’extrapoler à LFM2, dont aucune qualité n’a été mesurée dans votre harnais. [Mesure du 17 novembre](<DEPOT>/mesures/distillation-26b-17-11.md:8)

Autre correction essentielle : **340/360 est un score de développement sur Banque Aubépine, votre banc interne**, après abandon de `banking_knowledge`. Ce n’est pas un résultat τ³ public. Plusieurs formulations récentes entretiennent cette confusion. [Carte du projet](<DEPOT>/CARTE.md:58)

### Le chemin que je recommande

```text
Corpus intègre et évaluation finale protégée
→ Criblage court : qualité, outils, longueur et débit
→ Un SFT sur les traces déjà payées
→ Corrections ciblées des erreurs de l’élève
→ OPD complexe ou RL seulement après preuve de nécessité
```

**a. Vérifier le choix de l’élève avant de le spécialiser.**  
LFM2 a échoué à la porte de débit et n’a pas encore de référence de qualité. Comparer brièvement LFM2 et **LFM2.5-8B-A1B** serait plus rationnel que développer immédiatement l’option C : Liquid rapporte des progrès importants sur τ², mais le raisonnement obligatoire peut allonger les réponses. **LFM3-1.7B**, publié le 27 octobre 2026 et absent du plan, mérite aussi examen si son intégration reste courte ; son architecture hybride et sa syntaxe XML ajoutent cependant des contraintes. Aucun de ces scores publics ne prédit leur réussite sur Aubépine. [Annonce LFM2.5](https://www.liquid.ai/blog/lfm2-5-8b-a1b), [fiche LFM3](https://huggingface.co/LiquidAI/LFM3-1.7B)

**b. Faire un seul SFT, puis mesurer.**  
Les **3–8 $** annoncés constituent un budget hypothétique de première porte, pas le coût garanti pour atteindre 340. C’est néanmoins le meilleur premier pari puisque les traces existent. En revanche, consacrer dès maintenant un à deux jours à l’alignement inter-tokenizers est prématuré : le coût humain dépasse rapidement le coût GPU annoncé.

**c. Préférer ensuite des corrections ciblées à un réétiquetage massif.**  
Faire jouer l’élève, identifier ses erreurs, demander au professeur une correction vérifiée, puis agréger ces exemples correspond à DAgger. Le principe et son application aux agents multi-tours existent déjà. [DAgger](https://arxiv.org/abs/1011.0686), [On-policy Expert Corrections](https://arxiv.org/abs/2512.14895)

Pour les difficultés W2, j’utiliserais ponctuellement le **31B**, meilleur professeur disponible : 60/60 contre 51/60 pour le 26B distillé. Une organisation par lots et en phases successives évite d’exiger la présence simultanée de tous les modèles sur la carte.

Attention : après une écriture bancaire erronée irréversible, une bonne réponse du professeur ne répare pas l’épisode. Il faut pouvoir revenir à l’état **avant** l’action, cloner l’environnement et vérifier la continuation proposée.

**d. Ne pas confondre les portes avec l’objectif.**  
310/360 signifie **86,1 %**, contre **94,4 %** pour 340/360. C’est un seuil de criblage. De même, une tolérance de trois points peut accepter environ 330/360 : cela ne satisfait pas la demande d’égaler le 26B. [Étapes proposées](<DEPOT>/banc/entrainement-lfm2-21-11.md:162)

Il faut définir avant mesure une marge acceptable, comparer les modèles sur les mêmes tâches et graines, examiner l’incertitude et les scénarios, puis vérifier la qualité **sous charge**. Une différence non significative ne démontre pas l’égalité.

**e. Compter le coût total.**  
Conserver le 26B reste l’option économique démontrée. Le petit modèle ne devient moins cher qu’après amortissement de l’apprentissage, de l’intégration et des reprises, avec un coût inférieur **par conversation réussie aux mêmes contraintes de latence**. Pour une expérience pédagogique, entraîner peut rester intéressant ; pour économiser de l’exploitation, il faut faire ce calcul.

## 2. Étape 1 : ce qui peut échouer silencieusement

### Deux défauts immédiats

**Premier défaut : « appels en JSON » ne correspond pas au couple gabarit/analyseur épinglé.**

LFM2 reçoit des déclarations d’outils en JSON, mais son gabarit génère nativement :

```text
<|tool_call_start|>[f(a=1)]<|tool_call_end|>
```

L’analyseur vLLM attend une liste d’appels dans un arbre syntaxique Python. Une liste JSON d’objets peut être traitée comme du texte ordinaire plutôt que comme des appels. **Schéma JSON, enveloppe API JSON et syntaxe générée sont trois choses différentes.** Garder la syntaxe native est ici le chemin le plus simple. [Gabarit officiel](https://huggingface.co/LiquidAI/LFM2-8B-A1B/blob/main/chat_template.jinja), [analyseur vLLM 0.32](https://raw.githubusercontent.com/vllm-project/vllm/v0.32.0/vllm/tool_parsers/lfm2_tool_parser.py)

**Deuxième défaut : ajouter `m2-g26-distille/qualite/` peut contaminer directement l’évaluation.**

Le plan le propose alors que cette qualité utilise précisément la graine 2026 servant à mesurer les 340/360. Le pipeline actuel l’exclut explicitement, ainsi que les tâches réservées. Il faut maintenir ces exclusions ou déclarer cette évaluation consommée et la remplacer. [Plan, étape 1](<DEPOT>/banc/entrainement-lfm2-21-11.md:157), [exclusions existantes](<DEPOT>/outils/distillation_donnees.py:291)

### Contrôles à rendre bloquants avant location

| Ce qui peut rater sans plantage | Comment le détecter |
|---|---|
| **Fuite, doublons, mauvaise provenance** : mélange entraînement/qualité, mauvaise variante, tâche réservée sous une autre graine | Manifeste source/modèle/révision/tâche/graine/ID/empreinte ; intersections nulles ; dédoublonnage exact et par trajectoire normalisée. Expliquer toute différence avec les 2 584 IDs attendus. |
| **Mauvaise jointure journal–texte**, exemple perdu ou dupliqué | Clé complète et unique ; rapprochement des effectifs ; chaque rejet porte une raison. |
| **« Réussie » assimilée à « parfaite »** : état final correct malgré hallucination ou mauvaise action rattrapée | Audit de trajectoires complètes, stratifié par scénario, longueur et outil ; vérifier les critères détaillés, les coupures et les actions graves. Comparer la couverture W2 avant/après filtrage. |
| **Reconstruction avec pertes** : espaces retirés, assistants fusionnés, pensées ou frontières mal interprétées | Partir des messages structurés conservés, puis comparer source et représentation convertie. Éviter de prendre le convertisseur de rejeu comme vérité SFT. |
| **Politique, outils ou session différents de ceux du professeur** | Empreintes et comparaison des entrées réellement vues ; préserver aussi l’état de découverte des outils. |
| **Syntaxe incompatible, arguments doublement encodés, appel devenu texte** | Pour chaque cible : rendu → véritable analyseur LFM2 → comparaison des noms et arguments ; vérifier que l’analyseur signale effectivement un appel. |
| **Types et échappements altérés** | Comparaison récursive des types **et** valeurs : `"00123"`, `25`/`25.0`, booléens, `None`, listes imbriquées, accents, apostrophes, antislashs, sauts de ligne. Refuser les clés JSON dupliquées ; ne pas laisser `False == 0` masquer un écart. |
| **Appels/résultats mal associés**, notamment deux appels au même outil ou des appels parallèles | Vérifier IDs, ordre, absence d’orphelins et correspondance appel–résultat ; rejouer les actions et comparer réponses et état final. |
| **Rôles ou contenus dénaturés** : résultat devenu assistant, `None` devenu `"null"`, texte accompagnant un appel perdu | Comparaison message par message ; cas explicites de contenu mixte, résultat vide et plusieurs résultats successifs. |
| **Information future introduite** : réponse attendue, verdict ou messages ultérieurs dans le prompt | Reconstruire chaque préfixe uniquement depuis les informations disponibles à ce tour ; séparer métadonnées d’évaluation et entrées du modèle. |
| **Gabarit divergent ou mobile** : révision, ordre des outils, options de réflexion, gestion des chaînes vides | Épingler tokenizer, gabarit, configuration et options ; comparer les rendus sur tout le corpus avec le vrai tokenizer CPU. |
| **BOS/EOS et arrêts erronés** : spéciaux doublés, fin d’appel confondue avec fin de tour, modèle entraîné à continuer le client | Vérifier les séquences exactes de début/fin pour texte et outils ; ajouter les spéciaux une seule fois ; masquer le padding par position. |
| **Tokenisation non additive et frontières fausses** | Vérifier sur tout le corpus que les morceaux reproduisent les tokens du rendu complet ; contrôler les tokens traversant les frontières, les offsets Unicode et le décalage causal. |
| **Masques de perte faux**, malgré une perte qui baisse | Visualisation colorée et assertions : sorties assistant et fins nécessaires couvertes exactement ; aucun système, utilisateur, résultat d’outil ou padding supervisé. |
| **Troncature ou sélection biaisée** : fin W2 supprimée, longues conversations rejetées en masse | Histogrammes des historiques complets, maximum et rejets par scénario ; aucune troncature silencieuse ni cible partielle. Le seul préfixe de 6 521 tokens ne suffit pas. |
| **Empaquetage et pondération incorrects** | Désactiver l’empaquetage au pilote ; ensuite prouver l’isolation de l’attention **et des états convolutifs**. Publier la normalisation de perte et les tokens cibles par scénario. |
| **Faux entraînement réussi** : mauvaises cibles LoRA, gradients nuls, routeur modifié involontairement, mauvais adaptateur évalué | Petit LFM2 CPU : modules ciblés, gradients, poids modifiés, baisse de perte, sauvegarde/rechargement et équivalence après fusion. |
| **Écart entraînement/service**, notamment en streaming | Tester le véritable analyseur sur sorties complètes et fragments coupés aux frontières difficiles ; vérifier conservation des sentinelles, options du serveur et contrat du client. |

Deux précisions rendent ces contrôles plus importants qu’ils n’en ont l’air :

- Les messages structurés existent déjà dans l’export. Le convertisseur de rejeu applique des transformations et des replis qui ne conviennent pas comme vérité de supervision. [Export structuré](<DEPOT>/outils/distillation_donnees.py:353), [reconstruction des appels](<DEPOT>/charge/convertir_rejeu.py:196)
- Le **40/40 compare deux rendus des mêmes messages déjà reconstruits**. Deux renderers peuvent être d’accord après la même perte d’information. Cela prouve une parité de rendu sur échantillon, pas la fidélité à la source. [Recoupement](<DEPOT>/pod/atelier/recouper_gabarit.py:72)

Enfin, `assistant_only_loss=True` ne fournit pas magiquement le bon masque : TRL dépend de blocs de génération adaptés dans le gabarit. Les masques Gemma ne se transposent pas par simple remplacement de chaînes. [TRL SFT](https://huggingface.co/docs/trl/en/sft_trainer), [Transformers, gabarits](https://huggingface.co/docs/transformers/main/en/chat_templating)

**Porte CPU proposée : zéro fuite, zéro écart sémantique, zéro cible d’outil non analysable, zéro incohérence de masque, aucune troncature cachée et mini-pipeline validé.** Ces contrôles sont proposés ; ils n’ont pas été exécutés pendant cet audit. Ils ne prouvent pas la convergence du 8B, sa consommation mémoire réelle ou le fonctionnement des noyaux CUDA.

**Aucun alignement entre tokenizers n’est nécessaire pour le SFT ou DAgger** : on convertit les messages, puis on tokenize avec l’élève.

## 3. Innovation ou ingénierie connue ?

**Principalement de l’ingénierie connue, avec une contribution expérimentale potentiellement utile.**

| Élément | Antériorités publiques |
|---|---|
| Distillation sur les sorties de l’élève, KL inverse | [GKD](https://arxiv.org/abs/2306.13649) et [MiniLLM](https://arxiv.org/abs/2306.08543), ICLR 2024 |
| Corrections sur les états visités par un agent multi-tours | [OEC](https://arxiv.org/abs/2512.14895), puis [Revisiting DAgger](https://arxiv.org/abs/2605.12913) |
| Distillation entre tokenizers | [ULD](https://arxiv.org/abs/2402.12030), puis OPD inter-familles avec [BPM](https://arxiv.org/abs/2607.22334) et [CAST](https://arxiv.org/abs/2610.13257) |
| RL multi-tours avec outils et utilisateur simulé | [MT-GRPO sur τ-bench airline](https://arxiv.org/abs/2604.02869), [Fission-GRPO](https://arxiv.org/abs/2601.15625) |
| SFT → professeur spécialisé → OPD agentique → RL agentique | Recette déjà décrite par [Liquid pour LFM2.5-24B-A2B](https://www.liquid.ai/blog/lfm2-5-24b-a2b) |
| Plusieurs processus pour mieux occuper le GPU | Cas d’usage documenté de [NVIDIA MPS](https://docs.nvidia.com/deploy/mps/latest/when-to-use-mps.html) |
| Coût CPU des hybrides, noyaux Triton, graphes complets/partiels | Déjà décrit, notamment pour Granite H-Tiny, par [IBM/vLLM](https://pytorch.org/blog/hybrid-models-as-first-class-citizens-in-vllm/) |

### L’option C est moins acquise que le plan ne le suggère

La phrase « il suffit » de sommer les `prompt_logprobs` puis de répartir les écarts est trop forte.

Un score du texte retokenisé **ne définit pas automatiquement une KL inverse exacte dans l’espace de l’élève** :

- plusieurs séquences de tokens peuvent représenter le même texte ;
- réécrire un appel d’outil change l’événement probabiliste mesuré ;
- des frontières textuelles alignées ne garantissent pas des préfixes causaux équivalents ;
- répartir uniformément un avantage ne démontre pas que l’on calcule le gradient voulu.

BPM traite explicitement la masse probabiliste dans un espace commun ; CAST distingue alignement et attribution du crédit. L’option C doit donc être présentée comme **une heuristique expérimentale à formaliser et comparer**, pas comme une implémentation presque évidente.

La revendication défendable serait : **« mesurer, de façon reproductible, le compromis qualité–coût–capacité d’un petit agent spécialisé sur un seul GPU »**. Une nouvelle méthode de distillation n’est pas démontrée à ce stade.

## 4. Le plus gros risque ignoré

**Fabriquer une égalité de score par auto-validation, puis la prendre pour une égalité de compétence.**

Le plan mentionne le par cœur, mais ses garde-fous ne sont pas proportionnés :

- Il propose de réintroduire les conversations de qualité dans l’apprentissage.
- Les 18 tâches réservées deviennent un ensemble de validation dès qu’elles pilotent les itérations.
- Leur avantage de 1,4 point correspond à **une seule réussite sur 72 conversations** : cela ne démontre pas l’absence de mémorisation.
- Le total masque les régressions : le 26B approche le professeur globalement tout en perdant neuf réussites en crédit.

Il faut protéger une évaluation finale indépendante, contenant des variations qui changent réellement la décision attendue, comparer par gabarit et scénario, puis limiter la conclusion à ce qui a été testé sur Aubépine.

**Le second risque est de prouver une vitesse et une qualité qui ne coexistent jamais.** La porte de débit utilise du trafic du professeur converti. Les réponses « 18 % plus courtes » reflètent une différence de tokenisation du rejeu, pas des réponses autonomes de LFM2. Après entraînement, le nombre de tours, d’appels, de récupérations et de tokens peut changer. Il faudra enregistrer son propre trafic, rechercher son plafond, puis vérifier sa qualité à ce palier.

**Verdict : conserve SFT puis corrections ciblées ; corrige d’abord la fuite d’évaluation et le contrat d’outils, et exige une preuve conjointe qualité–débit avant toute OPD complexe.**