**Verdict : non tenue. Les comptes principaux sont justes, mais ils ne démontrent ni une cause purement due au hasard, ni l’égalité des populations ou des modèles.**

1. **BLOQUANT : la conclusion causale dépasse les données (§ conclusion, § 3).**  
   Les répliques à 2/4 montrent que le calme n’empêche pas la faute. Elles ne démontrent pas que le 0/4 vient exclusivement du petit effectif. Sur les trois séances, l’écart observé reste de **21 points : 54 % à l’export contre 33 % au calme**. Fisher p = 0,2268 signifie que les données ne permettent pas de conclure à une différence, pas qu’elles établissent l’égalité.  
   **Correction :** écrire « Le petit effectif rend l’écart compatible avec une fluctuation ; une différence entre conditions reste possible ». Réserver la preuve forte à deux constats : le professeur commet réellement cette faute, et l’export du 17/11 ne l’a pas ajoutée.

2. **BLOQUANT : « le 26B recopie le taux, il ne fait pas pire » n’est pas démontré (§ 4.2).**  
   Je retrouve bien p = **0,1237** pour 4/4 contre 66/126, et **0,4680** pour 19/40 contre 62/114. Aucun de ces tests ne démontre une équivalence ou une non-infériorité. La campagne compare en plus des tâches, graines et conditions différentes, avec des répétitions. La phrase de l’audit « pire sur cet échantillon » reste descriptivement exacte pour 4/4 contre 0/4.  
   **Correction :** « Le professeur présente lui aussi cette faute ; ces observations ne permettent pas de déterminer si la distillation augmente son taux ». Comparer ensuite les modèles sur un protocole commun, avec une marge définie avant les résultats.

3. **IMPORTANT : les calculs de Fisher et Wilson sont corrects, mais leur interprétation oublie les répétitions.**  
   J’ai retrouvé **2/4, 2/4, 0/4**, **19/38, 18/38, 25/38**, donc **66/126**, ainsi que les intervalles publiés et Fisher **0,0213** le 17/11. Cependant, les 126 conversations proviennent de **42 graines rejouées trois fois**. Les intervalles binomiaux et Fisher regroupé supposent une indépendance qui n’est pas établie. Le test de graine non significatif ne suffit pas à l’établir.  
   **Correction :** présenter ces résultats comme des analyses sous hypothèse d’indépendance, puis ajouter une analyse tenant compte des graines et des séances. Le p = 0,0213 reste calculatoirement juste ; son caractère exploratoire limite sa portée, il ne l’annule pas.

4. **IMPORTANT : le mécanisme proposé est spéculatif (§ conclusion, § 3).**  
   Les premiers messages clients diffèrent effectivement pour les **42 graines**. Cela montre que les entrées varient. Cela ne prouve ni que cette variation explique les bascules, ni que deux fins de phrase ont des probabilités presque égales. Aucune probabilité de jeton n’est mesurée.  
   **Correction :** remplacer « mécanisme retenu » par « mécanisme plausible ». Pour le tester, rejouer des historiques strictement identiques à plusieurs niveaux de charge, puis faire varier séparément les formulations du client.

5. **IMPORTANT : la permutation de graine est raisonnable, son verdict est trop fort (§ 3).**  
   Je reproduis **p = 0,2029** à l’export et **0,8368** au calme. Le test cherche une concordance accrue entre répliques, sous hypothèse d’échangeabilité des graines dans chaque séance. Il ne permet pas d’« écarter » tout effet de graine, ni d’affirmer qu’un effet fort est exclu sans analyse de puissance.  
   **Correction :** « Aucun effet stable de graine détecté avec ce test ». Le tableau attendu devrait aussi suivre les taux propres aux séances, comme la permutation : environ **3,4 ; 13,1 ; 15,6 ; 5,9**, plutôt que **3,6 ; 12,9 ; 15,4 ; 6,1**. Cette différence ne remet pas en cause le p calculé.

6. **IMPORTANT : l’analyse de charge comporte une erreur de position et reste peu probante (§ 3, `charge_finale`).**  
   Les corrélations annoncées sont reproduites : **+0,202, +0,079, −0,251**. Mais, le 16/11 (1), `S1-egaree-01#1160081186` contient la promesse au **message 12**, puis un remerciement du client et une réponse finale au message 14. La charge associée est donc celle d’un autre appel. Par ailleurs, des corrélations faibles dans chaque export n’excluent pas un effet entre les conditions 16 et 64, ni un effet de seuil. Le nombre de requêtes en vol n’est pas la composition réelle des lots GPU.  
   **Correction :** corriger « toujours dans le dernier message », aligner la charge sur l’appel concerné et qualifier les corrélations de descriptives. Retirer « preuve moyenne que la charge n’y est pour rien ».

7. **IMPORTANT : le contrôle des futurs lots est justifié ; le taux annoncé pour DAgger ne l’est pas (§ 4.1).**  
   Le **52 %** décrit une tâche précise, avec ces consignes et ce robot. DAgger interrogera le professeur sur des historiques produits par l’élève, donc sur une autre distribution. Même les anciennes séances donnent **16/49**, compte que je confirme.  
   **Correction :** conserver le contrôle sémantique de chaque nouveau lot, avec confirmation des alertes. Remplacer « toute nouvelle sortie la contiendra une fois sur deux » par « les nouveaux lots risquent de contenir cette faute ; leur taux doit être mesuré ».

8. **IMPORTANT : la conséquence pour v10 doit distinguer détection et garantie (§ 5).**  
   Quatre occasions peuvent suffire à **bloquer** si une faute est confirmée. Elles suffisent mal à rassurer lorsque rien n’est détecté. L’amendement le dit déjà. En revanche, contrôler davantage un candidat qu’un autre augmente ses chances d’être bloqué.  
   **Correction :** préfixer un même budget d’occasions par capacité et par candidat, publier tâches et graines distinctes, et appliquer la même politique de campagne. La règle **3/n** suppose des occasions indépendantes et une détection adéquate. Les nombres **30 et 60** correspondent approximativement à une borne **unilatérale** à 95 %, contrairement aux Wilson bilatéraux utilisés ailleurs. Ils ne bornent pas les fautes que le détecteur laisse passer.

9. **MINEUR : quelques éléments de précision et de reproductibilité manquent.**  
   À **50 %**, zéro faute sur quatre vaut **6,25 %**, pas 5 %. Les **5,14 %** sont corrects avec 66/126, mais sous hypothèse de taux commun fixé et de tirages indépendants. Le **p = 0,22** entre exports correspond bien au khi-deux indépendant ; avec l’appariement par graine, Cochran donne environ **0,19**, sans changer la conclusion. Les **86 par groupe** nécessitent de préciser taux visés, puissance et test. Enfin, la relecture de Sol citée est absente de cet arbre.  
   **Correction :** expliciter ces hypothèses et intégrer les calculs annexes au rapport reproductible. J’ai exécuté les **huit tests sans écriture**, tous verts ; le neuvième crée un fichier temporaire et n’a pas été lancé. Aucun fichier n’a été écrit.