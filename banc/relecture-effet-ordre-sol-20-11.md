**La « falaise KV » est bien étayée ; « pas d’effet d’ordre » n’est pas démontré.** Je remplacerais la conclusion par : « Décrochages associés au cache et aux rechargements depuis l’hôte ; effet d’ordre encore indéterminé. »

Vérifications refaites sur les données brutes de `sglang-w4-20261120-0008.finale` :

- **Épisodes confirmés**, par différences des compteurs `hote_trouves` divisées par le temps réel entre collectes. Pour 06/07, instance 2 : 379,8–387,8 s contre 376,4–410,4 s, file maximale 12 contre 65. Les départs sont proches à 3,4 s près, pas « à la même seconde » ; l’échantillonnage est d’environ 2 s.
- Pour 08/09, instance 1 : 339,5–347,5 s contre 339,0–347,0 s. Mais 09 présente **un épisode supplémentaire à 385–421 s**, sans équivalent important en 08. La différence porte donc aussi sur l’apparition des épisodes, pas seulement leur durée.
- **Cache confirmé directement dans les journaux vLLM** du service `010049` : 136 713 et 136 286 jetons, 9,95 et 9,92 Gio. Les autres `service.json` de référence concordent, sauf l’exception initiale annoncée.
- **Bridage : affirmation à qualifier.** Sur les fenêtres de ces six passages, aucun incrément de bridage CPU, thermique ou matériel. En revanche, le plafonnement électrique logiciel cumule 94 à 118 s environ par fenêtre de 150 s. Les fréquences moyennes proches ne prouvent pas une absence générale de limitation.

Les départs reproductibles désignent bien des sollicitations du trafic. Ils n’excluent pas qu’un état persistant allonge ensuite les épisodes. Aucun état survivant identifié signifie « mécanisme non trouvé », pas « absence prouvée ».
Le calcul 4/4 → 0,0625 suppose des signes indépendants et équiprobables, avec direction fixée d’avance ; en bilatéral, c’est 0,125. Le mélange A/A et A/B affaiblit encore cette lecture.
La chute des succès GPU, les rechargements et la file soutiennent fortement un goulot KV/offload. **Ils ne démontrent ni une saturation physique du PCIe, ni que le calcul cesse de limiter ensuite.** Les jetons logiques/s ne sont pas des octets transférés/s.

Mon jugement sur les corrections :

- **Chauffe 360 s, fenêtre 300 s : mieux**, mais le p99 des conversations ne garantit pas le régime stationnaire. Vérifier aussi la stabilisation des conversations en vol, du cache et des files ; conserver les incidents de chauffe dans le rapport.
- **« Aucune chute » : trop strict comme critère de service.** Une recharge brève peut rester compatible avec les seuils de qualité et de latence. Garder les épisodes comme diagnostic, puis juger l’endurance avec les critères préenregistrés.
- **Détecteur : oui**, avec différences horodatées, traitement des remises à zéro, hystérésis, durée minimale et règle de fusion des interruptions. Tester la sensibilité au seuil arbitraire de 30 k.
- **Grandeur continue : oui**, choisie avant mesure, avec effet minimal pertinent et incertitude. Relire le p95 d’une chauffe insuffisante reste descriptif. « Tous dans le même sens sur quatre paires » est un signal, pas une preuve d’absence sinon.
- **Plan d’ordre à corriger :** X,Y,X,Y ne fournit que deux paires, contrairement au minimum proposé. Randomiser ou contrebalancer les positions sur davantage de graines.
- **`U_INSTANCE=0,49` : hypothèse utile, pas réglage acquis.** Le gain théorique est bien ≈1,58 Gio par instance, soit ≈16 % de KV si le reste reste constant. Mais [le code](<DEPOT>/charge/x30.py:63) refuse actuellement une somme supérieure à 0,94 ; 0,98 réduit fortement la marge mémoire.

Leviers classés par gain potentiel, avec leur coût de vérification :

1. **Maintenir le préfixe commun sur GPU : potentiel élevé**, si son éviction déclenche réellement la boucle. Vérification gratuite dans la source exacte, puis traces par blocs/groupes et essai contrôlé ; modification moteur potentiellement coûteuse. Le mécanisme des fenêtres glissantes reste à établir.
2. **Augmenter le KV disponible : potentiel moyen à élevé près du seuil**, vérification relativement simple par incréments et essais appariés. +16 % de cache ne signifie pas +16 % de capacité.
3. **Accélérer l’hôte vers GPU : potentiel élevé pendant les crises, incertain hors crise.** Mesurer octets/s, durée des copies, concurrence lecture/écriture et placement NUMA avant de changer connecteur ou regroupement des transferts. Coût de vérification moyen ; les connecteurs ont des réglages distincts dans la [documentation vLLM 0.32](https://docs.vllm.ai/en/v0.32.0/features/kv_offloading_usage/).

**Priorité pratique : source et instrumentation gratuites, puis marge KV, puis chemin de transfert.** Aucun gain chiffré de plafond n’est encore justifié.