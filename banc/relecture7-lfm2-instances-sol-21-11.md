Le défaut précis de la sixième relecture est corrigé : les 120 s de fin du générateur et les attentes par travailleur sont maintenant réservées. **La garantie complète reste insuffisante : quatre bloquants subsistent.**

Relecture de `6c0727e`, sans modification de fichier. Vérifications exécutées : 11 tests ciblés réussis et trois simulations de la fonction réelle `essai`, avec horloge, fichiers et processus simulés en mémoire.

1. **REMARQUE : la réserve oubliée est ajoutée correctement.**  
   `charge/bornes_essai.py:35`, `pod/atelier/balayer.py:304`, `charge/moteur_multi.py:702`.

   Preuve : fin du générateur = **258 s**, après générateur = **435 s**, admission normale = **2 143 s**, admission allongée = **2 518 s**, soit **35,72 et 41,97 min**. Les attentes de 120, 30 et 2 s conservent leurs anciennes valeurs. Correction : aucune pour cet oubli précis.

2. **BLOQUANT B1 : les préparatifs ne sont pas réellement bornés par la garde placée après eux.**  
   `charge/bornes_essai.py:14`, `pod/atelier/banc_moteur.py:375`, `charge/x30.py:1826`, `charge/x30.py:1849`, `charge/x30.py:2000`.

   `PREPARATIFS_MAX_S = 150` est une réserve, sans mécanisme interrompant les préparatifs à 150 s. `vider_cache` traite les instances successivement, autorise dix tentatives de remise à zéro et vérifie son échéance de drainage **après** la lecture HTTP. Les `urlopen(timeout=30)` et `urlopen(timeout=10)` limitent les opérations réseau ; ils ne donnent pas une échéance totale au corps lu par `read()`. Une réponse alimentée lentement peut donc dépasser ces valeurs.

   La garde de `banc_moteur.py:389` ne s’exécute qu’au retour de ces opérations. Le chien de garde n’est pas encore actif.

   Preuve expérimentale : avec fermeture à **2 143 s**, un vidage simulé revenant à **2 500 s** conduit la fonction réelle à écrire son résumé à **2 500 s**. La garde ultérieure ne protège pas ce chemin de refus.

   **Correction :** imposer une échéance absolue aux préparatifs, avec interruption effective des lectures, et réserver le temps du résumé même sur échec. Déduire cette échéance de la source commune.

3. **BLOQUANT B2 : après le générateur, plusieurs réserves ne sont pas des limites exécutoires.**  
   `pod/atelier/banc_moteur.py:522`, `pod/atelier/banc_moteur.py:536`, `pod/atelier/banc_moteur.py:556`, `pod/atelier/banc_moteur.py:598`.

   Le chien de garde surveille seulement le générateur. Une fois celui-ci terminé :

   * les relevés finaux utilisent encore `urlopen` puis `read()`, sans échéance totale ;
   * `traces_carte` copie intégralement les journaux MPS avant ses deux commandes bornées ;
   * le jugement relit plusieurs fois les journaux, calcule des empreintes, trie et analyse les itérations, sans limite temporelle.

   `RELEVES_FIN_S = 40`, `DIAGNOSTICS_MAX_S = 60` et surtout `RESUME_S = 30` ne suffisent donc pas à borner ces traitements.

   Preuve expérimentale : générateur terminé à **1 600 s**, puis quatre relevés finaux simulés de 600 s chacun : arrivée au jugement à **4 000 s**, fermeture prévue à **2 143 s**, aucun `essai.json` encore écrit.

   **Correction :** borner toute la finalisation par une échéance absolue, isoler les traitements interrompables, et écrire un résumé minimal lorsque les diagnostics ou l’analyse dépassent leur réserve.

4. **BLOQUANT B3 : un arrêt du service précède la ligne de résultats, sans réserve dans `bornes_essai.py`.**  
   `pod/atelier/balayer.py:576`, `pod/atelier/balayer.py:599`, `pod/atelier/balayer.py:711`, `pod/atelier/balayer.py:483`.

   Preuve : `apres_essai(ligne)` s’exécute **avant** `ecrire(ligne)`. Sur saturation, ou départ non propre, il appelle `servir.sh arreter`, attendu par `p.wait()` sans timeout.

   Cet arrêt contient notamment :

   * jusqu’à 60 s d’attente des processus, puis 60 s pour la mémoire, dans `commun.sh:40` ;
   * des attentes de libération des ports, dans `commun.sh:103` ;
   * la commande MPS `echo quit | nvidia-cuda-mps-control`, sans timeout, dans `servir.sh:36` ;
   * un `nvidia-smi` sans timeout, dans `commun.sh:33`.

   Aucun poste de `bornes_essai.py` ne couvre cette étape entre `essai.json` et `resultats.jsonl`. La marge de deux minutes ne borne pas une commande bloquée.

   **Correction :** écrire et synchroniser la ligne d’essai avant le nettoyage, puis enregistrer séparément son résultat ; borner aussi l’arrêt du service. Si l’ordre actuel est conservé, réserver explicitement cet arrêt jusqu’à l’écriture de la ligne.

5. **BLOQUANT B4 : le nettoyage du groupe est tenté, mais sa réussite n’est pas imposée.**  
   `pod/atelier/banc_moteur.py:226`, `pod/atelier/banc_moteur.py:497`, `pod/atelier/banc_moteur.py:506`.

   Le chemin ordinaire envoie bien `SIGKILL` au groupe entier. Cependant :

   * les erreurs de signal sont ignorées ;
   * après expiration de `q.wait(timeout=30)`, le code poursuit ;
   * `arreter_groupe` ne renvoie aucun succès ou échec ;
   * la dernière vérification peut écrire `"vivant": true`, puis le banc rend malgré tout son résumé ;
   * aucun `try/finally` n’englobe toute la période suivant `Popen` pour assurer le nettoyage et un résumé en cas d’exception.

   Preuve expérimentale par injection d’un arrêt inefficace : la fonction réelle écrit **`essai.json` et `"vivant": true`** dans `generateur.json`, puis retourne normalement.

   **Correction :** rendre l’état final du groupe explicite, interdire tout essai suivant si sa disparition n’est pas confirmée, et garantir par `finally` les tentatives de nettoyage et l’écriture d’un résumé minimal. Un signal envoyé ne constitue pas une preuve de disparition.

Voici l’inventaire complémentaire des attentes du chemin demandé. Les références aux bloquants ci-dessus donnent leur correction.

| Niveau | Fichier et ligne | Attente, couverture et correction |
|---|---|---|
| REMARQUE | `pod/atelier/verrou.py:28` | Verrou avec `LOCK_NB` : aucune attente du verrou. Rien à réserver. |
| À CORRIGER | `charge/x30.py:1942`, `banc_moteur.py:244` | Inventaire `ps` borné à 20 s ; arrêt des anciens pids avec boucle de 10 s. Englobés seulement dans les 150 s de préparatifs, sans borne globale exécutée. Inclure leurs limites dans la correction B1. |
| BLOQUANT | `charge/x30.py:1824`, `:1845`, `:1994` | Drainage, tentatives de vidage, pauses de 1 et 2 s, requêtes de départ : nombres ou boucles limités, mais lectures HTTP sans échéance totale. B1. |
| À CORRIGER | `banc_moteur.py:73`, `:398` | Relevés initiaux annoncés à 40 s. Garde suivante présente, mais elle n’interrompt pas une lecture bloquée. Appliquer la correction B1 aux relevés initiaux également. |
| REMARQUE | `banc_moteur.py:412` | Contrôle uvloop : timeout de 30 s, compté par `UVLOOP_MAX_S`, puis garde. Correct dans le fonctionnement normal de `subprocess`. |
| REMARQUE | `moteur_multi.py:632`, `:661`, `:666` | Initialisation, chargement du rejeu, éventuel HTTP, `spawn`, attente des travailleurs jusqu’à 300 s. Les 60 s annoncées ne sont pas imposées, mais cette période est couverte par le chien de garde externe ; garde supplémentaire une fois prêts. |
| À CORRIGER | `charge/moteur.py:273`, `:283`, `:295` | Chauffe, fenêtre et vidage sont comptés dans les phases. Les deux relevés HTTP de fenêtre ne disposent pas d’un poste distinct ; celui de fin précède le démarrage du vidage. Ajouter leur réserve explicite. Le chien de garde protège néanmoins leur dépassement. |
| REMARQUE | `charge/moteur.py:487`, `:510`, `:520`, `:544` | Attentes du rejeu, délais d’outil et HTTP des conversations : timeout total par tour ; certaines attentes entre tours durent davantage. Couvertes par les phases, l’annulation finale et le chien de garde. |
| REMARQUE | `moteur_multi.py:285`, `:365`, `:373`, `:384` | Réception des travailleurs, annulation des conversations, fermeture HTTP, rassemblement des tâches et envoyeur final : toutes n’ont pas de timeout local. Elles restent couvertes par l’attente du pilote et le chien de garde du groupe. |
| REMARQUE | `moteur_multi.py:554`, `:562`, `:702`, `:719`, `:723` | Rafraîchissement limité à 0,3 s ; événements et calendrier couverts par le chien. Fin à 120 s, jointures à 30 s par travailleur, envoyeurs à 2 s chacun : comptés explicitement dans `fin_generateur_s()`. |
| À CORRIGER | `charge/sondes.py:143`, `:156`, `:179`, `:395`, `moteur_multi.py:712` | Lectures des sondes GPU annulées à l’arrêt ; mesures CPU en fils et rassemblement des sondes sans timeout global ; HTTP des sondes limité par opération. `GEN_DIVERS_S = 10` n’est pas imposé. Le chien couvre le dépassement ; ajouter une vraie limite locale pour respecter les dix secondes annoncées. |
| REMARQUE | `banc_moteur.py:437`, `:443`, `:520` | Attente du profil, demi-fenêtre et commandes py-spy à 30 s : fil démon ; jointure limitée à 5 s, comptée. Le banc ne les attend donc pas indéfiniment. |
| À CORRIGER | `banc_moteur.py:98`, `:101`, `:110`, `:520` | Avec nsys : commandes à 60, 300 et 900 s, jointure à 1 200 s, absente de la réserve de 5 s. Hors du chemin LFM2 configuré, mais compatible avec l’option `--fin-au-plus-tard`. Refuser cette combinaison ou calculer sa réserve. |
| REMARQUE | `banc_moteur.py:165`, `:181`, `:185` | Thermique : commande à 20 s, attente interruptible, jointure à 30 s. Comptée par `THERMIQUE_ARRET_S`. |
| À CORRIGER | `banc_moteur.py:467`, `:501`, `:234` | Chien vérifié après une attente pouvant durer 5 s ; ensuite 30 s de `wait`, puis jusqu’à 11 s supplémentaires d’arrêt du groupe. Les 30 s réservées ne représentent pas toute cette séquence. Sur le chemin interrompu, la réserve restante est largement suffisante, mais il faut expliciter ce cumul. |
| REMARQUE | `banc_moteur.py:533`, `:138` | Analyse et export : 120 s chacun, comptés et activés seulement avec échéance. Deux commandes de diagnostic : 30 s chacune, comptées ; leurs copies préalables relèvent de B2. |
| À CORRIGER | `banc_moteur.py:544`, `:273` | Attente des codes de sortie : jusqu’à environ 10 s, sans poste distinct. La compter explicitement, au lieu de l’absorber implicitement dans le résumé de 30 s. |
| BLOQUANT | `banc_moteur.py:536`, `:645`, `balayer.py:483`, `:576`, `:255` | Jugement, écriture du résumé, attente du banc, arrêt du service avant résultat et synchronisation disque : aucune garde globale jusqu’au résultat durable. B2 et B3. |

**REMARQUE : comportement du 26B préservé dans ce commit.** Les contrôles restent conditionnés à l’échéance ; les substitutions des constantes du générateur gardent les mêmes valeurs. Les autres grilles ne changent pas.

**REMARQUE : page et grille concordent arithmétiquement**, avec 91 min attendues, 262 min au pire affiché et environ 2,42 / 6,99 $. Ces calculs ne prouvent pas les bornes réelles. L’affirmation « quoi qu’il arrive, `essai.json` est écrit avant la fermeture », dans `pod/page-depense-lfm2-instances.md:146`, doit être corrigée après résolution des bloquants.

**À CORRIGER : les tests ne démontrent pas la garantie du chien.** `charge/tests/test_lfm2_instances.py:425` vérifie la présence de son expression dans le source. Ajouter des tests exécutant ses branches : dépassement avant générateur, dépassement après générateur, arrêt inefficace, exception après `Popen`, et nettoyage avant ligne de résultats.

non louable : B1 préparatifs sans échéance effective ; B2 finalisation sans borne globale ; B3 arrêt du service non réservé avant la ligne de résultats ; B4 disparition du groupe non garantie et nettoyage sans finally.