Relecture de `cba0990`, sans modification de fichier. **La correction résout les attentes internes du banc, mais la porte reste non louable selon le but fixé.** Quatre bloquants subsistent, dont trois dans des chemins préexistants.

Vérifications : 11 tests sans écriture réussis, une coupure réelle de processus réussie sur ce Mac, deux simulations en mémoire de la fonction réelle `essai`, et une reproduction du classement d’un générateur interrompu. La suite `TestEcheanceDure`, qui crée des fichiers temporaires, n’a pas été exécutée dans cet environnement en lecture seule.

1. **BLOQUANT B1 : un groupe survivant peut encore produire un verdict compté.**

   `pod/atelier/balayer.py:623`, `:625`, `:629`, `:643`.

   **Preuve :** après un banc terminé normalement, si `tuer_groupes(restes_)` échoue, `bloquer()` interdit la suite, mais le code charge quand même `essai.json` et conserve son état.

   Reproduction avec la fonction réelle, nettoyage simulé inefficace :

   ```
   résumé tenu   → blocage écrit → ligne tenu   → porte : passe
   résumé saturé → blocage écrit → ligne saturé → porte : échoue
   ```

   L’arrêt des essais suivants ne suffit donc pas à empêcher une mesure fausse dans le bilan.

   **Correction :** dès qu’un groupe survit, remplacer le verdict par `observation_interrompue`, avec la raison et les groupes concernés, avant toute écriture ou promotion. Conserver le blocage. Ajouter les deux cas reproduits aux tests.

2. **BLOQUANT B2 : un générateur interrompu peut encore être compté saturé. Chemin préexistant.**

   `pod/atelier/banc_moteur.py:565`, `charge/x30.py:929`, `:931`.

   **Preuve :** le code de sortie non nul du générateur invalide seulement un résultat `TENU`. Un résultat `SATURE` reste comptable. De plus, le classement renvoie la saturation avant de traiter les conversations non finies.

   Reproduction : rapport avec une conversation non finie et des latences mauvaises, instrument déclaré sain, générateur sorti avec `-9` : l’état conservé est `sature`. Ce cas peut suivre un arrêt du générateur après une détection de changement du service, sans déclenchement de l’échéance externe.

   **Correction :** pour les configurations `essai_min`, faire de l’interruption anormale du générateur un motif prioritaire d’observation interrompue, y compris lorsque les données partielles suggèrent une saturation. Appliquer explicitement la règle demandée aux observations partielles, sans modifier les grilles du 26B.

3. **BLOQUANT B3 : la fin de la machine peut se bloquer avant d’atteindre l’arrêt facturable. Chemin préexistant.**

   `pod/x30-26b.sh:202`, `charge/pod/fin_machine.sh:71`, `:81`, `:204`, `:207`, `pod/louer_vast.py:336`.

   **Preuve :** la fermeture de l’atelier relance `servir.sh arreter` sans échéance. La fin indépendante de la machine prend ensuite le relais, mais appelle elle-même un `nvidia-smi` sans timeout dans `pids_carte`, avant l’archive et avant toute demande d’arrêt de la machine. L’archivage est également exécuté synchroniquement sans échéance totale.

   Ainsi, un `nvidia-smi` bloqué peut neutraliser successivement les deux chemins. La garde du Mac intervient seulement après l’échéance, à +10 minutes ou +30 minutes selon la réponse SSH. Si le Mac est indisponible, ce chemin n’impose plus le plafond annoncé.

   **Correction :** séparer l’arrêt budgétaire des opérations de nettoyage et d’archive. Un contrôleur indépendant doit demander l’arrêt à une échéance réservant sa vérification, même si ces opérations restent bloquées. Borner aussi l’arrêt de fermeture et les commandes GPU. Sans copie prouvée, conserver le disque.

4. **BLOQUANT B4 : le plafond absolu de 5,80 $ et la conservation des journaux restent incompatibles sur le chemin de récupération épuisée. Risque préexistant et documenté.**

   `pod/louer_vast.py:463`, `pod/page-depense-lfm2-instances.md:172`, `:197`.

   **Preuve :** après l’échec de la récupération automatique, la garde termine en laissant le disque arrêté et facturé, sans nouvelle borne monétaire exécutée. La page dit explicitement que le plafond de 5,80 $ ne borne alors plus la dépense, que le crédit devient la seule borne et que les journaux sont à risque.

   Avec le dépôt conseillé, la dépense peut approcher 7 $. Avec le dépôt minimal, l’épuisement du crédit menace les journaux non récupérés. La transparence de la page est correcte, mais ce chemin ne satisfait pas le but soumis à cette relecture.

   **Correction :** prévoir une conservation durable des journaux dans un budget effectivement réservé, avec une politique de récupération bornée par le solde restant. Sinon, il faut modifier l’engagement présenté ; aucune correction du balayeur ne résout cette incompatibilité.

5. **À CORRIGER : la découverte du groupe du générateur comporte une course.**

   `pod/atelier/balayer.py:497`, `:535`, `pod/atelier/banc_moteur.py:462`.

   **Preuve :** le balayeur lit les groupes supplémentaires avant de signaler le banc. Celui-ci peut être coupé entre le `Popen` du générateur et la publication de son groupe. Un fichier absent ou temporairement invalide devient silencieusement `[]`. La disparition de tous les groupes n’est alors pas prouvée.

   **Correction :** prévoir un échange de lancement contrôlé par le balayeur, ou une enceinte commune contenant tous les descendants. Publier les métadonnées atomiquement, vérifier leur identité et traiter un état inconnu comme non vérifié.

6. **À CORRIGER : la vérification de disparition précède la récolte du statut du banc.**

   `pod/atelier/balayer.py:498`, `:500`, `charge/x30.py:1988`.

   **Preuve :** `tuer_groupes()` utilise `killpg(..., 0)` ; le `wait()` du banc arrive ensuite. Sous Linux, un enfant zombie peut donc être pris pour un groupe survivant et provoquer un blocage injustifié. Ma vérification sur macOS ne démontre pas le comportement Linux.

   **Correction :** récolter le statut de l’enfant pendant la vérification, puis vérifier les membres restants. Ajouter une exécution des tests sur Linux.

7. **REMARQUE : l’écriture avant arrêt est correctement corrigée, sans double ligne d’essai.**

   `pod/atelier/balayer.py:251`, `:663`, `:665`.

   **Preuve :** la ligne `essai` est écrite, vidée et synchronisée avant le nettoyage. La seconde écriture porte le type `redemarrage`, donc ne double pas la mesure. Sur coupure externe, le résumé éventuel du banc est remplacé par une observation interrompue.

   **Correction :** aucune sur cet ordre. En revanche, `arrete` peut être annoncé vrai malgré un arrêt coupé ou un code d’échec, car `arreter_service()` ne transmet pas son résultat à `apres_essai()` : corriger cette information de nettoyage.

8. **REMARQUE : le verrou et la fermeture anticipée restent cohérents dans le chemin ordinaire.**

   `pod/atelier/balayer.py:998`, `pod/atelier/lfm2-instances.sh:29`, `pod/atelier/servir.sh:72`.

   **Preuve :** le balayage libère son verrou dans `finally` et retire `balayer.pid`. Une sortie normale après blocage permet au script de demander `FERMER`. Le marqueur de carte non libérée interdit les démarrages. Les attentes de `tuer_groupes()` sont bornées ; leur défaut principal n’est pas une boucle infinie.

   **Correction :** conserver ces protections, en réparant B1 et le chemin indépendant de fermeture.

9. **REMARQUE : les grilles du 26B ne changent pas dans ce commit.**

   `pod/atelier/balayer.py:610`, `:658`, `:668`.

   **Preuve :** l’échéance externe et le nouvel ordre d’écriture dépendent de `essai_min`. Sans échéance, `lancer()` garde son attente antérieure. Le témoin 26B de cette séance reste lui aussi sur ce chemin antérieur.

   **Correction :** conserver ce périmètre pour les corrections du classement.

non louable : B1 groupe survivant encore compté ; B2 générateur interrompu encore compté saturé ; B3 arrêt budgétaire dépendant d’opérations bloquantes ; B4 dépense et conservation non garanties après récupération épuisée.