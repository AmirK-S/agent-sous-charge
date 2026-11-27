**Je retiens trois bloquants : un faux verdict possible lorsque le témoin échoue, une admission des essais incompatible avec l’échéance réelle, et un plafond financier qui ne borne pas toute la dépense annoncée.** Aucun fichier modifié.

1. **BLOQUANT : un témoin interrompu peut faire prononcer un faux échec de LFM2.**  
   `charge/x30.py:2800`, `pod/atelier/balayer.py:375`. La seule invalidation du témoin est `lent = any(... == SATURE)`. Tout témoin présent qui ne sature pas reçoit donc la note « le 26B tient », même après `observation_interrompue`, chauffe insuffisante ou plantage.

   **Preuve :** reproduction en mémoire avec témoin 535 interrompu et LFM2 963 saturé : note « le 26B tient son débit de référence », candidat `echoue`, porte `fermée`. Un démarrage du témoin refusé laisse aussi continuer les candidats sans témoin mesuré.

   **Correction :** exiger un témoin explicitement `TENU` avant de prononcer un échec comparatif. Sinon rendre « indécis, témoin non validé », éventuellement après une tentative supplémentaire budgétée. Le cas du témoin réellement saturé est déjà correctement traité.

2. **BLOQUANT : le contrôle de temps peut lancer un essai presque immédiatement coupé.**  
   `pod/atelier/balayer.py:310`, `:737`, `pod/x30-26b.sh:166`. `reste_s()` compte jusqu’à `fin_seance`, mais l’atelier ferme à `fin_seance - FERMETURE_S`, soit **cinq minutes avant**. Le seuil d’admission moteur vaut seulement six minutes (`balayer.py:53`).

   **Preuve :** avec 6 min 10 restantes selon `reste_s()`, l’essai est accepté alors que l’atelier le tuera environ 1 min 10 plus tard. Les essais LFM2 archivés prennent pourtant environ 13 minutes.

   Le chemin `temps` laisse également la configuration ouverte (`balayer.py:904`), puis `lfm2-instances.sh:23` refuse de fermer. Contrairement à la page, tableau et fermeture immédiate ne suivent donc pas nécessairement.

   **Correction :** compter jusqu’à l’échéance réelle de l’atelier, réserver la durée du passage normal ou allongé avant son lancement, puis écrire une issue terminale « non joué, temps » et fermer proprement lorsque la séance ne peut plus avancer.

3. **BLOQUANT : « 5,80 $ au plus tout compris » n’est pas la borne effective avec le dépôt conseillé.**  
   `pod/page-depense-lfm2-instances.md:121`, `:131`, `:152`.

   **Preuve :** la page propose environ 7 $ de crédit, puis reconnaît que « le crédit prépayé est alors la seule borne » et que les 1,20 $ supplémentaires paieront du disque **au-delà du plafond**. Après copie et récupération échouées, le stockage peut donc porter cette séance au-delà de 5,80 $. Les tentatives d’arrêt continuent aussi tant que l’API refuse l’arrêt (`charge/pod/fin_machine.sh:162`).

   **Correction :** annoncer séparément le budget nominal de 5,80 $ et l’engagement résiduel pouvant consommer le crédit disponible. Si 5,80 $ doit rester une borne absolue, prévoir une politique explicite de fin du stockage compatible avec cette borne.

4. **À CORRIGER : le pire budgété oublie le rejeu de x4 et sous-estime le rejeu allongé.**  
   `pod/atelier/grilles/lfm2-instances.yaml:43`, `:61`, `pod/atelier/balayer.py:484`.

   **Preuve :** x4 porte lui aussi `decisif: true` et peut donc être rejoué une fois. Le tableau ne compte que le rejeu de x3. Pour un rejeu allongé, le code double la chauffe maximale et multiplie la fenêtre par 1,5 : **600 + 225 secondes**, auxquelles s’ajoutent le vidage et les contrôles. Les 14 minutes annoncées « au pire » ne couvrent pas ce chemin.

   Les durées ordinaires restent cohérentes avec l’archive : témoin d’environ 22 minutes, installation LFM2 de 197 secondes, services et essais LFM2 de l’ordre de 15 à 16 minutes.

   **Correction :** chiffrer les deux rejeux possibles et distinguer durée observée, estimation attendue et maximum autorisé. Tester les admissions avec ces durées et une horloge simulée.

5. **À CORRIGER : le profilage des graphes ne garantit pas l’absence de dépassement mémoire.**  
   `pod/page-depense-lfm2-instances.md:68`, `charge/x30.py:724`.

   **Preuve :** la page affirme qu’« une estimation trop basse réduit le cache ». Or `gpu_worker.py:741` soustrait **l’estimation** pour dimensionner le cache ; la capture réelle arrive ensuite, à `:962`. Une sous-estimation laisse donc trop de cache alloué. La source reconnaît explicitement une possible sous-estimation et propose une marge de 150 Mio (`:991`).

   Autre nuance : les 0,23 Gio imprimés comme pic d’activation comprennent déjà l’estimation des graphes, via `peak_activation_memory = transient_peak_headroom + cudagraph_memory_estimate_applied` (`gpu_worker.py:735`). Le calcul actuel est conservateur sur ce point, mais sa présentation sépare imparfaitement les postes.

   **Correction :** retirer la garantie d’absence d’OOM et distinguer activation transitoire, estimation et capture réelle. Exploiter les relevés réels avant d’interpréter une saturation comme une limite de débit.

6. **REMARQUE : les mesures mémoire sont justes ; x4 reste une hypothèse étroite.**  
   `charge/x30.py:114`, `:743`, `pod/page-depense-lfm2-instances.md:80`.

   **Preuve :** les quatre journaux confirment 16,08 Gio consommés, 0,23 Gio imprimés pour l’activation, 0,12 Gio de graphes, 20,93 Gio de cache et 1 823 346 jetons. Le maximum d’occupation est bien 3,1 %.

   Sous MPS, `request_memory()` calcule chaque budget sur **la mémoire totale de la carte**, puis vérifie la mémoire encore libre (`vllm/v1/worker/utils.py:724`). Les parts 0,313 et 0,235 sont donc correctement interprétées. Le démarrage séquentiel évite aussi de profiler pendant le chargement simultané des autres instances.

   Les 95 k jetons exigés pour x4 représentent environ **1,095 Gio**, contre 1,21 Gio calculés : seulement **0,115 Gio de marge dans ce calcul**. Cette extrapolation depuis un trafic déjà saturé ne prouve pas l’absence de préemptions au débit désormais servi.

   **Correction proposée :** conserver x4 comme essai exploratoire, avec vérification du cache réellement alloué et relevé des préemptions. Remplacer « un manque […] pas en panne » (`page:94`) par une formulation couvrant aussi refus au démarrage et OOM.

7. **REMARQUE : graphes 512 acceptés, sans piège particulier identifié pour MNS 72 ou 96.**  
   `pod/atelier/grilles/lfm2-instances.yaml:58`, `:61`, `vllm/config/vllm.py:2470`.

   **Preuve :** l’option CLI existe ; 72 et 96 appartiennent à la grille de captures. Le dispatcher limite les captures FULL au nombre de séquences et conserve les captures PIECEWISE plus grandes. Les découpes autour de `short_conv` et de l’attention sont bien présentes : élargir la capture ne met pas ces opérations dans le graphe des pas mixtes.

   Les **51 tailles concernent PIECEWISE** ; il faut ajouter les captures FULL, soit 15 pour MNS 96 et 12 pour MNS 72. Le coût mémoire et le temps à 512 restent extrapolés, pas mesurés.

   **Correction proposée :** préciser ces nombres et présenter le gain comme partiel. Pour le relevé « 21 291 pas NONE », fournir le filtre employé : mon recomptage brut des quatre journaux donne 42 535 occurrences comptabilisées, environ 81,4 % à ≤ 512 et 97,7 % à ≤ 1 024. Les proportions annoncées sont proches, le total exact n’est pas directement reproductible.

8. **À CORRIGER : les configurations non jouées disparaissent du verdict promis.**  
   `charge/x30.py:2794`, `pod/page-depense-lfm2-instances.md:163`, `:182`.

   **Preuve :** `verdict_porte0()` ne lit que les lignes `type == "essai"` et retourne `None` sans essai candidat. Un refus au service, une indisponibilité ou x4 sauté après réussite de x3 ne produit donc pas la ligne de verdict par configuration annoncée. Si les deux services sont refusés, aucune partie PORTE 0 n’est produite par cette fonction.

   **Correction :** construire le bilan à partir de la grille, des états de configuration et des essais. Afficher explicitement « non joué, service refusé », « non joué, temps » ou « sauté, x3 a passé ».

9. **À CORRIGER : un passage exploratoire devient une “base confirmée”.**  
   `pod/atelier/balayer.py:735`, `:775`.

   **Preuve :** la branche `decisif` appelle toujours `fin_de_config()`. Sans base existante, un seul tenu écrit une ligne `type: "base"` et le message `BASE CONFIRMÉE`. `X30_ABAB_MAX=0` ne bloque pas cette première branche.

   **Correction :** sortir les configurations `decisif` du mécanisme de promotion de la base. Leur résultat doit rester un criblage exploratoire, conformément à la page.

10. **À CORRIGER avant lancement : le code relu n’est pas celui envoyé actuellement.**  
    `pod/essai-h100-mac.sh:199`, `pod/page-depense-lfm2-instances.md:171`.

    **Preuve :** le lancement réel transmet `git archive HEAD`. Or les modifications sont non commitées et le script, la grille et les tests sont non suivis. La répétition à sec utilise au contraire les fichiers suivis **et non suivis** (`:197`). Les commandes actuelles peuvent donc réussir à sec puis envoyer une version dépourvue de ce scénario.

    **Correction :** commiter l’ensemble relu avant location et vérifier dans l’archive de `HEAD` la présence du script, de la grille et des modifications.

Pour le reste de l’outillage, **REMARQUE : aucune limite supplémentaire à trois instances identifiée**. Le routeur utilise `len(amonts)` ; les PID, cibles de collecte et `place_reelle` parcourent les instances ; le contrôle MPS compare les clients M+C à `n` ; l’arrêt vérifie désormais le routeur et les quatre ports ; la fin machine arrête les arbres et les processus GPU. `decisif`, `si_echoue` et `ARRETE_APRES` donnent bien l’enchaînement attendu sur le chemin normal.

Validation effectuée : **12 tests sans écriture réussis**, syntaxe Bash valide. Les simulations actuelles (`charge/tests/test_lfm2_instances.py:214`) imposent un temps disponible quasi infini et n’exercent ni le témoin réel, ni l’arrêt réel après saturation, ni les échéances problématiques.

**non louable : témoin non validé pouvant produire un faux échec, admission temporelle incompatible avec la fermeture réelle, plafond de 5,80 $ non garanti tout compris.**