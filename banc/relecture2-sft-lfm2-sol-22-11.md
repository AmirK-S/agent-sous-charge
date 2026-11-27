non louable

**BLOQUANTS restants**

1. **`charge/routeur.py:253` : une réponse HTTP en erreur compte comme une instance lue.**  
   Aucun contrôle du statut HTTP ne précède l’ajout du texte. Reproduction en mémoire : deux réponses 200 et une réponse 500 donnent « instances lues 3/3 ». `spec_fenetre` publie ensuite des ratios sur cette somme partielle.  
   **Correction :** exiger un statut 200 et les compteurs attendus pour chaque instance. Sinon, compter l’instance comme manquante. Ajouter un test avec une réponse 500.

2. **`charge/sft_lfm2.py:130` : générés − acceptés ne donne pas toujours le nombre de pas.**  
   Dans la source locale de vLLM, `scheduler.py:2121` compte les acceptés avant la coupure aux jetons d’arrêt. `scheduler.py:2508` coupe ensuite la sortie. `generation_tokens_total` compte cette sortie raccourcie. Les deux compteurs portent donc sur des jetons différents.  
   Reproduction sans écriture : 100 pas ordinaires, puis un pas avec quatre acceptés mais deux jetons conservés après arrêt. Le bilan annonce **1,041 jeton par pas**, contre **1,010 réellement émis**. La part des pas avec brouillon utilise aussi ce mauvais dénominateur.  
   **Correction :** mesurer directement les pas par requête, avec et sans brouillon. Compter les jetons selon la même convention. Ajouter un test couvrant une sortie spéculative coupée par EOS.

**Remarques**

- Les pièces sont commitées et présentes dans l’arbre de HEAD. Le premier bloquant de livraison est levé pour cette branche. Fusion dans master et vérification de l’archive restent les prérequis du § 7.
- L’exclusion de `SUFFIX_K=0` du test d’empreinte est correcte. Les empreintes historiques vérifiées restent identiques.
- La clé de qualité utilise désormais le dossier du candidat. Le gabarit et le rejeu de son identité restent toutefois ceux par défaut avant le démarrage. Le rangement sous l’identité réelle, dans `qualite_calme.sh:92`, compense cet écart.
- Le test de chaleur est commité et appelé avant l’atelier. À `pod/sft-lfm2-mac.sh:43`, la destruction est demandée puis son état affiché. Son succès n’est pas imposé par un contrôle, contrairement au commentaire.
- Aucun autre bloquant établi sur le SFT, la fusion, les grilles, le plafond nominal ou l’archive finale.
- Sept tests sélectionnés sans écriture passent. Les deux reproductions ci-dessus restent en mémoire. Je n’ai relancé ni la suite complète, ni les tests torch, ni la répétition à sec. Aucun fichier modifié.