**Je ne paierais pas encore le 4 bits.** Ta prudence est justifiée, mais « carte proche de 700 W donc troisième instance presque inutile » va plus loin que les preuves.

Le fait décisif est plus simple : **×30 demande 692,5 conversations/minute, seulement 12,6 % au-dessus des 615 tenues. Le FP8 actuel n’a jamais été déclaré saturé à 707.** Il a manqué du temps pour le mesurer. [Compte rendu de la séance](<DEPOT>/mesures/mps-runner-19-11.md)

Lecture seule respectée : aucun fichier modifié, aucune clé consultée, aucune dépense.

**1. Ce que disent réellement les compteurs**

J’ai recalculé les statistiques sur les fenêtres évaluées, en excluant chauffe et vidage. Pour 707, il n’existe aucune fenêtre validée : seulement une portion tardive de 124 secondes.

| Débit visé | Puissance moyenne / p95 | Activité mémoire | Fréquence SM moyenne | CPU par moteur | KV moyen / maximum par instance |
|---|---:|---:|---:|---:|---:|
| 465/min | 610 / 644 W | 73,3 % | 1 979 MHz | 102,9 % | 30,5 / 63,5 % |
| 535/min | 635 / 666 W | 72,8 % | 1 975 MHz | 103,0 % | 34,7 / 66,2 % |
| 615/min | 664 / 686 W | 71,3 % | 1 964 MHz | 102,8 % | 44,1 / 91,5 % |
| 707/min, partiel | 666 / 689 W | 70,4 % | 1 957 MHz | 102,8 % | 46,1 / 96,2 % |

Sources brutes : `gpu-smi.csv`, `processus.jsonl`, `instances.jsonl`, `cgroup.jsonl`, bornés par les `rapport.json` des essais dans l’archive indiquée. Tes puissances plus basses semblent venir de fenêtres différentes, probablement avec davantage de chauffe.

Trois distinctions sont essentielles :

- **GPU à 100 %** : au moins un noyau travaille presque constamment. Cela ne signifie pas que toutes les unités de calcul sont remplies.
- **Mémoire à 72 %** : fraction du temps pendant laquelle la mémoire est lue ou écrite. Ce n’est ni 72 % des Go/s disponibles, ni 72 % de mémoire remplie.
- **Puissance proche du plafond** : carte fortement sollicitée, mais aucun pourcentage de débit restant ne s’en déduit.

MPS ne rend pas ces mesures inutiles. Il les rend surtout insuffisantes pour attribuer le travail aux moteurs et identifier les ressources encore disponibles. [Définitions NVIDIA](https://docs.nvidia.com/deploy/nvidia-smi/index.html)

**Correction importante : le CPU par fil n’est pas vide.** Dans les fenêtres examinées, aucun relevé moteur ne manque de `par_fil`. À 615, le fil le plus chargé consomme en moyenne environ 0,85 seconde de CPU par seconde. Le processus entier consomme environ un cœur. Les fichiers py-spy, eux, contiennent des refus de permission.

Cela ne prouve pas une saturation CPU : du temps CPU peut être de l’attente active de CUDA. D’ailleurs, le fil principal devient légèrement moins chargé quand le débit augmente. Le conteneur ne manque pas globalement de CPU : environ 4,4 cœurs consommés sur un quota de 26,9, sans nouvel événement de limitation.

**Mon diagnostic : contrainte mixte CPU/GPU, avec une pression GPU croissante. Calcul contre bande passante reste indécidable.** La borne CPU de novembre est une preuve historique, pas un diagnostic automatiquement transférable à cette pile.

Les autres indices :

- De 465 à 615, les périodes entre pas passent d’environ **26,6 à 32,3 ms**, mais les requêtes en décodage passent d’environ **15,6 à 24,9 par instance**. Les pas plus longs traitent davantage de travail.
- À 615, la file moyenne reste faible : **1,16 requête par instance**.
- Le plafond de 64 séquences n’est pas atteint dans les maxima observés : **43 à 615, 46 dans le fragment de 707**.
- L’acceptation MTP reste autour de **73,5 %**, soit environ **3,205 tokens produits par brouillon**, bonus compris.
- Le KV n’est plus à 29–32 % à forte charge : **44 % en moyenne à 615, avec des pointes à 91,5 %**.

Enfin, **les durées des crochets ne sont pas des durées GPU fiables ici** : ils rapportent des pas médians d’environ 0,1 ms alors que la carte travaille continuellement. Leur « recouvrement des pas » presque nul ne démontre donc pas une absence de recouvrement CUDA sous MPS.

**2. Gain plausible du 4 bits**

Je refuse une prévision précise : **le dénominateur manque, puisque le plafond des deux FP8 est encore inconnu.** Comparer un futur plafond W4 aux seuls 615 tenus favoriserait artificiellement W4.

Comme fourchette de travail économique, je retiendrais **−20 % à +30 % de capacité conforme** pour trois W4A16 contre deux FP8, à qualité tenue. C’est une hypothèse à tester, pas un intervalle statistique ni une mesure publiée sur ce montage.

Pourquoi cette largeur :

- W4 réduit le volume des poids, mais ne divise pas par deux tout le travail.
- Trois moteurs peuvent masquer davantage d’attentes CPU.
- Ils dupliquent aussi certaines lectures et partagent les ressources GPU.
- Le cache hôte passe de 200 à 133 Gio par instance.
- Le changement de précision peut réduire l’acceptation MTP et allonger les conversations.
- Marlin peut masquer une partie du coût de déquantification. « Il déquantifie donc il perd à fort lot » n’est pas une conclusion générale valide.

Les auteurs de Marlin montrent des gains sur leurs propres matrices et matériels, mais cela ne fournit aucun multiplicateur applicable à notre comparaison H100, MoE, FP8, MTP et MPS. [Dépôt Marlin](https://github.com/IST-DASLab/marlin)

**La mesure gratuite qui tranche aujourd’hui porte sur la décision de quantifier : le plafond FP8 n’est pas atteint.** Aucune analyse des fichiers ne peut mesurer gratuitement la vitesse d’un checkpoint W4 qui n’existe pas encore.

Ordre des essais :

| Essai | Valeur de l’information |
|---|---|
| Deux FP8 actuels à 693 ou 707 | Priorité absolue : peut supprimer tout besoin de W4 |
| MTP 4, même pile | Peu coûteux, gain possible sans changer les poids |
| Une FP8 à `u=0.94` | Diagnostic des duplications et du moteur unique ; pas mon premier pari |
| MNS 96 | Faible priorité tant que 64 n’est pas atteint |
| Deux W4 avant trois | Bonne comparaison, mais exige déjà d’avoir payé la quantification |

`u=0.94` est **un budget mémoire**, pas une réservation de 94 % du calcul.

Pour MTP 4, la troisième position est acceptée à environ 64,7 %. En prenant cette valeur comme plafond optimiste pour la quatrième, le gain maximal de tokens par pas serait **20,2 %**. Pour obtenir les 12,6 % manquants, le pas ne devrait alors s’allonger que d’environ **6,7 % au maximum**. Voilà une prédiction vérifiable.

**3. Ce qui a été raté**

Le principal levier moins cher que W4 est peut-être **de terminer la mesure existante**.

Ensuite :

- **Conserver explicitement `VLLM_USE_V2_MODEL_RUNNER=0` dans chaque candidat.** La grille générique et les valeurs par défaut ne le propagent pas automatiquement. Sinon, on risque de payer à nouveau le défaut connu.
- Tester MTP 4 avant de quantifier.
- Ne modifier MNS, taille des lots ou découpage du préremplissage que si les métriques ou les noyaux le justifient. Séparer les changements.
- Vérifier l’équilibre entre instances : files, cache, préremplissage et débit. Une moyenne globale peut cacher une instance momentanément pleine.
- Ne pas vendre l’ordonnancement asynchrone forcé comme une optimisation nouvelle : il est déjà automatique avec MTP dans cette pile.

Le levier budgétaire le mieux démontré reste l’orchestration. La v9 a payé environ **13 $ de reprises liées au générateur, 9 $ d’attente de la seconde machine et 2,7 $ de test figé**. Ces pertes sont mesurées ; le gain W4 ne l’est pas. [Coût v9](<DEPOT>/mesures/campagne26-h100-17-11.md)

**4. Le plan le moins cher**

**Avant toute location, gratuitement :**

1. Définir la v10, son échantillonnage, ses critères, ses reprises et sa phrase publiable.
2. Préparer les configurations exactes avec le runner contournant le défaut.
3. Réserver le temps et l’argent de la confirmation et de la clôture avant de budgéter l’exploration.
4. Préparer les compteurs de dépense par étape, avec arrêt automatique.

**Sur une seule location :**

| Ordre | Action | Porte d’arrêt |
|---|---|---|
| 1 | Installation, identité des poids, contrôle du texte seul puis sous concurrence | Texte corrompu ou service incorrect : arrêt du candidat |
| 2 | FP8 actuel à 693 ou 707 | Si tenu : branche W4 supprimée |
| 3 | Sinon, MTP 4 ; au plus un autre réglage motivé | Pas de gain reproductible : retour au meilleur FP8 |
| 4 | Endurance d’au moins une heure et qualité de développement sur la configuration finale exacte | Plantage, qualité perdue ou indécise : pas de confirmation |
| 5 | Configuration figée, puis v10 préparée à l’avance | Aucun réglage choisi d’après la qualité de test |
| 6 | Copie vérifiée, destruction | Temps réservé dès le départ |

**W4 serait une branche conditionnelle**, seulement si FP8 échoue à l’objectif et si le diagnostic justifie encore l’essai :

- quantification bornée à **60 minutes**, chargement et sauvegarde compris dans un budget explicite ;
- texte immédiatement après chargement, puis mélange long/court sous concurrence ;
- deux W4 d’abord pour isoler l’effet de précision ;
- trois W4 seulement si cela reste prometteur ;
- qualité sur le candidat final exact avant confirmation.

Une heure de quantification représente environ **1,8 à 2 $ de GPU**, mais pas le coût complet de cette branche. Installation, redémarrages, comparaisons et qualité s’ajoutent. Soixante minutes sont un plafond de perte accepté, pas une durée GPTQ démontrée.

**Les 12 $ ne sont pas un devis établi.** La page actuelle annonce 20 $ pour l’atelier. Ses étapes détaillées représentent déjà environ 10 à 13 $ de GPU, avant le reste et sans v10. [Page de dépense](<DEPOT>/pod/page-depense-x30-26b.md:103)

Pour la voie FP8 d’abord, **12 à 15 $ tout compris est une enveloppe indicative à chiffrer**, pas une garantie. Ajouter W4 nécessite une réserve séparée ou la suppression d’autres essais.

**La v10 change aussi ce qui peut être affirmé.** Le protocole présent reste v9. À 693/min sur 15 minutes, 10 % représentent environ **1 040 conversations vivantes notées** : un effectif utile, à répartir entre tâches, instances et périodes. Mais :

- aucun score de qualité ne doit être attribué au rejeu ;
- la qualité au calme ne remplace pas la qualité sous charge ;
- le trafic vivant et le rejeu doivent être comparés en tokens, outils, longueurs et cache ;
- une seule machine ne remplace pas la réplication sur deux hôtes de la v9.

La formulation honnête serait **« capacité sous charge composée de 90 % de rejeu et 10 % de conversations vivantes notées »**. Extrapoler directement à 100 % de robots demanderait une validation supplémentaire.

**5. Observabilité utile, sans promettre l’impossible**

Je collecterais trois niveaux.

**En continu, faible coût :**

- GPU : puissance moyenne et instantanée si disponibles, énergie cumulée, limites effectives, fréquences SM et mémoire, températures, raisons de ralentissement.
- Chaque instance : files, séquences actives, cache KV, préemptions, tokens préremplis et générés, cache hôte, acceptation MTP par position.
- CPU : PID et TID conservés, temps CPU différentiels, attente d’ordonnancement via `schedstat` si accessible, changements de contexte, affinités et limites du conteneur.
- Identités : configuration, versions, empreintes, horodatage mural et monotone.

Lire la puissance toutes les 100 ms ne garantit pas dix mesures physiques indépendantes. Il faut conserver le nom exact du compteur et sa cadence réelle.

**Une courte capture Nsight Systems :**

Commencer par CUDA et NVTX, sans échantillonnage CPU :

```bash
nsys profile --trace=cuda,nvtx --sample=none --cpuctxsw=none -d 20 …
```

Le lanceur existe déjà dans l’atelier. Vérifier qu’il capture **les deux moteurs sur une période commune**. Commencer avec une trace des graphes ; réserver le détail par nœud à quelques secondes, puis mesurer son surcoût. Vérifier les options dans la version installée. [Guide Nsight Systems](https://docs.nvidia.com/nsight-systems/UserGuide/index.html)

**Compteurs GPU supplémentaires, si autorisés :**

Essayer les métriques SM, Tensor et DRAM avec `--gpu-metrics-devices=0`, selon l’aide de la version. Elles ont leurs propres permissions : root dans le conteneur ne garantit pas leur accès. Sous MPS, elles décrivent le GPU global. [Permissions NVIDIA](https://developer.nvidia.com/ERR_NVGPUCTRPERM)

Systems peut donner **noms, durées et chevauchements des noyaux**. Ce n’est pas une mesure des compteurs matériels par noyau. Ne pas promettre cette dernière sous MPS : Nsight Compute ne prend pas en charge ce profilage. [Limitations NVIDIA](https://docs.nvidia.com/nsight-compute/ReleaseNotes/)

Le contrôle du texte doit inclure la concurrence. Le signalement **#46088** concernait notamment un mélange de requêtes longues et courtes. Il a été fermé sans correction démontrée : c’est un risque à tester, pas une preuve que notre version est cassée, ni une raison d’adopter automatiquement le KV FP8. [Ticket vLLM](https://github.com/vllm-project/vllm/issues/46088)

Cinq visuels sont déjà possibles :

1. **Débit contre latence**, avec seuils et 707 marqué « incomplet ».
2. **Frise synchronisée puissance, fréquence, files et KV**, pour voir les pointes ensemble.
3. **Deux instances côte à côte**, pour révéler les déséquilibres cachés.
4. **Travail par pas** : période, séquences, tokens et acceptation MTP, sans appeler cela du temps GPU.
5. **CPU par fil**, avec moteur principal, secondaires, frontal et limitations du conteneur.

**Ma recommandation proposée : finir FP8 avant d’acheter W4.** Le résultat gratuit de cette relecture n’est pas « la carte est pleine ». C’est « nous avons peut-être déjà la configuration nécessaire à ×30, mais nous avons arrêté la mesure trop tôt ».