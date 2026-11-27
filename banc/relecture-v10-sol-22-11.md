Le brouillon est franc sur le test déjà consulté, les limites du contrôle sémantique et l’incertitude du trafic vivant. Mais remplir les valeurs ne suffit pas : plusieurs garde-fous restent défaillants.

**P0, bloquants**

- **Le lancement casse sur une variable non définie.** Dans [pod/campagne-v10-mac.sh:120](pod/campagne-v10-mac.sh:120), `local x="$1" args=(--nom "$NOM-$x" ...)` développe `$x` avant son affectation. Avec `set -u`, le premier appel échoue. Reproduit avec un exemple Bash minimal. Séparer les deux déclarations. Les tests de scripts vérifient surtout la présence de mots, pas cette exécution, dans [charge/tests/test_campagne_v10.py:330](charge/tests/test_campagne_v10.py:330).

- **Des mesures de qualité incomplètes peuvent autoriser la publication.** [pod/atelier/campagne-v10.sh:170](pod/atelier/campagne-v10.sh:170) accepte le calme dès que son journal existe, même après une interruption. [pod/campagne-v10-mac.sh:171](pod/campagne-v10-mac.sh:171) omet silencieusement une machine sans calme. Or [charge/campagne_v9.py:245](charge/campagne_v9.py:245) compare seulement les passages communs, sans exiger les 360 attendus. Le contrôle sémantique ignore aussi les fichiers absents, dans [charge/campagne_v10.py:455](charge/campagne_v10.py:455). Exiger chaque machine prévue, les 360 passages exacts et tous les fichiers de textes requis avant d’autoriser la phrase.

- **Le plafond annoncé ne couvre pas tous les robots.** La rampe lancée dans [pod/atelier/campagne-v10.sh:221](pod/atelier/campagne-v10.sh:221) passe directement par HTTP, sans utiliser le registre partagé : [charge/capacite_robots.py:57](charge/capacite_robots.py:57). Son coût n’est jamais ajouté à ce registre. Le reste disponible est donc surestimé et les plafonds « mécaniques » de [pod/brouillon-page-depense-v10.md:84](pod/brouillon-page-depense-v10.md:84) ne sont pas garantis. Faire réserver chaque appel de rampe dans le même registre.

- **La reprise efface des tentatives officielles.** Tant que toute la grille n’est pas marquée terminée, [pod/atelier/campagne-v10.sh:258](pod/atelier/campagne-v10.sh:258) vide `grille.txt`, puis rejoue dans les mêmes dossiers. Après interruption, les anciennes tentatives disparaissent de la sélection et les textes peuvent s’accumuler. Cela contredit « toutes les tentatives publiées ». Garder chaque tentative dans un dossier distinct et reprendre depuis un historique conservé.

**P1**

- **La durée donnée comme mesurée est fausse pour au moins un palier v9.** [pod/brouillon-page-depense-v10.md:27](pod/brouillon-page-depense-v10.md:27) et [charge/campagne_v10.py:288](charge/campagne_v10.py:288) annoncent une plage de 30,4 à 31,5 minutes. Dans le journal local de A, `p299`, j’ai retrouvé **55,1 minutes**, dont 30 minutes de vidage, **16 328 conversations et 6,80 $ de robots**. Le palier `p285` confirme bien les 8 816 conversations citées. Garder 31,5 minutes comme hypothèse attendue est possible, mais il faut citer l’incident long et le couvrir dans le scénario défavorable.

- **Le « pire calculé » n’est pas le pire autorisé.** [charge/campagne_v10.py:339](charge/campagne_v10.py:339) ajoute seulement deux rejeux de P. Pourtant [pod/atelier/campagne-v10.sh:270](pod/atelier/campagne-v10.sh:270) permet deux rejeux de **chaque débit** tombé pour l’instrument. En forme 2, cela permet six passages par machine, contre quatre chiffrés. Renommer ce scénario ou calculer le maximum réellement permis, avec les durées longues.

- **Le plafond proposé ne finance pas forcément le rejeu annoncé.** [pod/brouillon-page-depense-v10.md:78](pod/brouillon-page-depense-v10.md:78) additionne l’attendu et un rejeu sans sa marge de 30 %. Après l’attendu, il resterait environ 8,05 $ sur 24 $ pour le 26B, alors que l’admission exige 10,50 $. Même problème pour LFM2 : environ 14,17 $ disponibles contre 17,08 $ exigés. Recalculer après correction du registre. Par ailleurs, l’estimation ne garantit pas « jamais un palier coupé », contrairement à [charge/campagne_v10.py:368](charge/campagne_v10.py:368).

- **Les réglages de répétition peuvent modifier une vraie campagne.** [pod/campagne-v10-mac.sh:122](pod/campagne-v10-mac.sh:122) ajoute les variables libres après les valeurs officielles. Les robots scriptés, durées réduites et nombres de conversations réduits restent acceptés hors mode à sec, dans [pod/atelier/campagne-v10.sh:40](pod/atelier/campagne-v10.sh:40) et [pod/atelier/campagne-v10.sh:73](pod/atelier/campagne-v10.sh:73). Les refuser en production et comparer les réglages réellement utilisés au protocole gelé.

- **La concordance sous charge est promise, mais absente du résultat automatique.** [banc/protocole-v10-brouillon.md:107](banc/protocole-v10-brouillon.md:107) la rend descriptive, ce qui est clairement écrit. Cependant [charge/campagne_v10.py:556](charge/campagne_v10.py:556) autorise la phrase sans calculer ni joindre cette concordance, pourtant promise à la publication. Produire le diagnostic pour chaque palier retenu et préciser dans la phrase si la qualité sous charge s’écarte du calme.

- **La borne sémantique est présentée trop fortement.** [banc/protocole-v10-brouillon.md:170](banc/protocole-v10-brouillon.md:170) annonce un « taux de promesse au plus p % à 95 % ». Pourtant les occasions portent essentiellement sur une tâche, le détecteur a des angles morts, et [charge/campagne_v10.py:516](charge/campagne_v10.py:516) additionne aussi les passages du calme répétés sur les deux machines. En outre, [outils/qualite_semantique.py:106](outils/qualite_semantique.py:106) compte un appel demandé sans vérifier que le blocage a réussi. Présenter une borne indicative sous hypothèses, portant sur les promesses détectées, et vérifier les occasions réellement réalisées.

**P2**

- **L’encadrement n’est pas réservé à la forme 1.** [charge/campagne_v10.py:418](charge/campagne_v10.py:418) produit `[X, Y]` dès que le palier suivant est rejeté, sans connaître la forme. Cela contredit [banc/protocole-v10-brouillon.md:119](banc/protocole-v10-brouillon.md:119). Transmettre la forme au calcul.

- **Les publications sur les occasions restent incomplètes.** [banc/protocole-v10-brouillon.md:152](banc/protocole-v10-brouillon.md:152) promet le nombre de tâches et de graines distinctes. [charge/campagne_v10.py:517](charge/campagne_v10.py:517) ne renvoie que les occasions, les promesses et la borne. Ajouter les comptes distincts et leur répartition par machine.

- **La durée réduite de la rampe à sec n’est pas appliquée.** [pod/atelier/a-sec-campagne-v10.sh:43](pod/atelier/a-sec-campagne-v10.sh:43) fixe `CAPACITE_DUREE_S=5`, mais [charge/campagne_v10.py:254](charge/campagne_v10.py:254) conserve 45 secondes et le script ne lui transmet pas cette variable.

Les totaux attendus se recalculent correctement : **40,98 $ pour le 26B et 61,08 $ pour LFM2 en forme 2**. Les coûts unitaires des robots et de la rampe concordent avec les journaux consultés. Les sources de durée et la couverture du scénario défavorable doivent être corrigées. La forme 3, la refonte LFM2, suffix et la relance MCP maxi sont bien raccordés dans le code, sans preuve ici d’un fonctionnement réel sur H100.

Vérification en lecture seule : 23 tests sans écriture passent. La répétition complète n’a pas été lancée, car elle écrit des fichiers.

**à corriger**