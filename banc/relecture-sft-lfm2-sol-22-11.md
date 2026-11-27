non louable

**BLOQUANTS**

1. **[pod/essai-h100-mac.sh:199](<DEPOT>/pod/essai-h100-mac.sh:199) : le code préparé ne partirait pas sur la machine.**  
   Le lancement réel envoie `git archive HEAD`. Les nouveaux scripts SFT sont actuellement non suivis. Les modifications de `charge/x30.py` ne sont pas commitées. Le pilote appellerait donc un script absent. La répétition utilise les fichiers de travail, ce qui masque ce défaut.  
   **Correction :** commiter et intégrer toutes les pièces, puis vérifier le contenu exact de l’archive avant de louer.

2. **[charge/sft_lfm2.py:89](<DEPOT>/charge/sft_lfm2.py:89) : un relevé incomplet peut produire une mesure suffix fausse.**  
   `charge/routeur.py:249` ignore les erreurs de lecture d’une instance et renvoie la somme restante. Si les instances présentes diffèrent entre début et fin, la soustraction mélange leurs compteurs cumulés. Aucun contrôle ne rejette ce cas. J’ai reproduit en mémoire une acceptation de 50 % et 3 jetons par pas avec **des compteurs différentiels négatifs**.  
   **Correction :** exiger les trois instances aux deux relevés, vérifier les réponses HTTP et les compteurs. Sinon, écrire « mesure suffix invalide », sans ratio.

3. **[charge/sft_lfm2.py:136](<DEPOT>/charge/sft_lfm2.py:136) : « jetons par pas » désigne une moyenne conditionnelle.**  
   Le calcul fait `1 + acceptés / brouillons`. Dans vLLM, `scheduler.py:2970` exclut les pas sans brouillon de ce dénominateur. Le bilan peut donc surestimer le gain moyen, surtout sur LFM2 brut. La couverture simulée ne garantit pas celle de cette séance.  
   **Correction :** afficher « jetons par pas avec brouillon ». Pour annoncer une moyenne générale, mesurer aussi les pas sans brouillon et leur proportion sur la fenêtre chaude.

**Remarques non bloquantes**

- La recette SFT paraît correcte : attention, projections des convolutions et couches denses. Les experts et le routeur sont exclus. La perte utilise bien les seules cibles, avec le décalage causal.
- La projection de durée réduit le nombre de pas ou refuse l’entraînement. La chauffe minimale de 300 s est bien transmise. `k=4` est correctement configuré.
- Je n’ai trouvé aucun autre défaut établi de plafond ou de conservation des journaux. L’archive finale contient le dossier SFT. La destruction exige une copie vérifiée.
- Le test `charge/tests/test_porte0.py:339` doit exclure `SUFFIX_K=0` de son ancien calcul d’empreinte. Son échec figure dans le journal de répétition consulté. Les empreintes historiques vérifiées restent correctes.
- Sept contrôles sans écriture passent. Je n’ai pas exécuté les tests torch ni la répétition complète, qui écrivent des fichiers.
- Le plafond de 13 $ reste nominal : la page prévoit explicitement du stockage facturé au-delà de 48 h si les récupérations échouent. Ce risque est déclaré, mais ce n’est pas une garantie absolue de 13 $.