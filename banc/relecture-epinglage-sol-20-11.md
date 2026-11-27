**Pas louable tel quel : le mécanisme mérite l’essai, mais ses contrôles doivent être durcis avant dépense.**

Défauts bloquants :
1. **Validation trop permissive** : [`jonctions_verifiees`](<<DEPOT>/charge/x30.py:1939>) accepte deux copies du même moteur, un seul bloc et zéro acquisition. Je l’ai reproduit : `ok=True`. Exiger deux services/PID attendus et vivants, relevés récents, 511 blocs avec répartition exacte, acquisition confirmée et absence d’erreur du crochet. La fonction n’est appelée que dans les tests : brancher ce contrôle dans l’essai.
2. **Vidage et réarmement insuffisamment garantis** : le crochet se désarme avant de connaître le succès du vidage, puis se réarme à toute admission, sans savoir si GPU et hôte sont effectivement vidés. `vider_cache` tente même le reset après expiration du drainage. Interdire toute reprise après échec et exiger le succès des deux caches avant chauffe.
3. **Références non protégées contre toutes les exceptions** : après `touch`, une exception pendant la relecture est avalée sans restitution, car `self.blocs` n’est pas encore renseigné. Encadrer l’acquisition par une restitution garantie et tester cette panne.
4. **Plan d’essai incorrectement présenté comme équilibré** : T E E T T E donne deux premières positions à T, une à E. Trois paires ne peuvent pas équilibrer exactement les positions. Corriger cette affirmation et qualifier le résultat d’exploratoire.

Mes six exigences précédentes, confrontées au [crochet](<<DEPOT>/charge/crochets_vllm.py:180>) :
- **Préfixe** : hachage chaîné à L, groupes et granularités traités ; LoRA explicitement exclu. Deux requêtes distinctes identifient un préfixe répété, mais ne prouvent pas qu’il s’agit du préfixe bancaire attendu : ajouter une chauffe connue et sa vérification.
- **Blocs nuls** : traités, avec refus avant `touch` si un bloc manque ou est nul.
- **Référence unique équilibrée** : traitée sur le chemin normal, état `epingle` empêchant les acquisitions répétées ; réserve d’exception ci-dessus.
- **Acquisition effective** : traitée par `RUNNING`, allocation réussie et `num_computed_tokens − num_in_flight_tokens ≥ L`. Ce n’est plus une simple présence dans l’index.
- **Vidage et réarmement** : restitution avant reset présente ; garantie de cycle complet encore incomplète.
- **MPS** : état par gestionnaire et fichier par PID présents ; preuve automatique des deux moteurs encore insuffisante.

**Le simulateur est une reconstruction conditionnelle, pas une prédiction indépendante.**
Il reprend le ralentissement mesuré des mêmes essais, à la même heure : retrouver l’heure des épisodes apporte donc une preuve limitée.
Sans ce facteur, il manque largement la falaise. Le « −91 % » soutient le mécanisme sous perturbation imposée, sans établir le gain réel.
L’affirmation « défavorable à l’épinglage » reste une hypothèse : contention MPS, copies et taille des lots changent ensemble.
Le critère `realisme` impose surtout des seuils absolus, sans tolérance sur durée, nombre ou synchronisation des épisodes ; il ne suffit pas à valider le contrefactuel.
Avant GPU : tester gratuitement facteurs décalés, perturbations indépendantes, plusieurs débits de copie et calibration sur des essais distincts.

**Essai conseillé après corrections : progressif et mutualisé.**
À 1,75 $/h supposé, 2 h 55 donnent bien 5,10 $ de calcul ; détailler les ≈ 14 minutes supplémentaires par passage au-delà des 360 + 300 secondes, puis ajouter copie, stockage et marge d’arrêt.
Commencer par T E E T : arrêter pour panne du crochet ou absence de falaise témoin ; poursuivre les deux passages prévus seulement si le mécanisme est observable. Deux paires restent un criblage.
Conserver chauffe 360 s et fenêtre 300 s : raccourcir risque surtout de manquer le phénomène. Ajouter au verdict premier token, expirations et stabilité ; le p95 seul ne démontre pas que 615/min est tenu.
Trois gains sur trois donnent p = 0,125 au test des signes unilatéral : preuve mécanistique exploratoire, aucune confirmation de capacité ou de qualité.
**Oui, même location que la porte 0 du moonshot**, en séquence, avec arrêt complet des moteurs, contrôle mémoire et thermique entre expériences. Mutualiser installation et poids du 26B, jamais les charges simultanées.
Préparer convertisseur, grille et contrôles avant location ; prévoir alors ≈ 3 h 25 à 3 h 55, soit ≈ 6 à 6,9 $ de calcul au tarif supposé, hors aléas. Page de dépense commune et nouveau oui écrit restent nécessaires.