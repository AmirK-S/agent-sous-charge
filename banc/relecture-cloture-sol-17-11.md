# Relecture de la séance de clôture par Sol (gpt-6.1-sol, lecture seule), 17/11/2026

> Sur la branche worktree-agent-a348b15b42a382844 au commit 64ad34b. Texte rendu tel quel.

**Pas de feu vert en l’état.** La conception progresse nettement, mais plusieurs défauts peuvent produire un mauvais diagnostic ou dépasser les 12 $. Lecture seule respectée ; aucun essai lancé, aucune location.

**1. La conception tient-elle la revue ?**

- Oui pour l’architecture : instrument d’abord, rejeu sans robots, deux candidats maximum, règles préécrites, exports par palier et distinction explicite entre exploration et officiel.
- Oui pour reconnaître que deux paires restent exploratoires. Cela ne satisfait toutefois pas les six paires recommandées ; le seuil de trois dans `paires()` ne suffit pas à réparer cette limite.
- Le résultat officiel fourni — 285–328/min, file moyenne 1,6, cache à 32 % — ne désigne aucun goulot. Le diagnostic doit partir de cet état ; les commentaires « 300 = genou » sont désormais dépassés.
- Le plafond de 12 $ est une estimation, pas encore une garantie couvrant démarrage, copie, incident et reprise.

**2. Corrections indispensables AVANT de louer, par priorité**

**P0 — Corriger les mesures qui commandent les décisions.**

- **GPU :** seule l’instance 1 est tracée, mais `qui_limite()` utilise son union de noyaux comme occupation de toute la carte, devant `nvidia-smi`. L’instance 2 peut remplir ses trous : faux diagnostic CPU possible.
- `nsys_trous()` divise par l’intervalle premier–dernier noyau, pas par les 25 s capturées ; il omet les silences aux bords et utilise la fin du dernier noyau commencé, potentiellement différente de la fin maximale. Mesurer les deux moteurs sur une fenêtre explicite.
- **Routeur :** `ArbreProcessus.releve()` relève les fils seulement pour moteur/API/lanceur. Le routeur n’a donc jamais `part_fil_sature` exploitable : la branche « routeur » de `qui_limite()` est inaccessible.
- **Python :** un fil moteur occupé à 90 % ne prouve pas que Python limite : il peut exécuter du natif. Sans confirmation par les piles, rendre « fil moteur occupé », avec diagnostic incertain.
- **Collecte :** après allègement, aucun nouveau témoin ne vérifie que la perturbation est revenue sous le seuil. Le premier token de référence reste celui du palier lourd, puis sert à juger des candidats allégés.
- Refaire le témoin avec l’instrumentation retenue. Une seule comparaison successive sans/avec mélange aussi effet de collecte et évolution du cache.
- **NUMA :** `.get('noeud_carte') or ''` transforme le nœud **0**, parfaitement valide, en nœud inconnu. Corriger ; une affinité NUMA ne corrige pas non plus un quota CPU insuffisant.

**P0 — Fermer réellement le budget.**

- La minuterie commune démarre après des préparatifs ; à échéance, elle peut encore attendre **600 s** la copie. Le calcul « 10 +345 +5 min » ne couvre pas ce chemin, ni forcément l’installation.
- Si la minuterie est morte, la reprise commune relance sa durée entière ; l’arrêt sans copie conserve un disque facturable, et la récupération peut redémarrer la machine.
- Utiliser une échéance absolue issue du début de facturation, déduire toutes les marges et compter stockage/transferts/récupération. Réconcilier cette échéance avec `debut-minuterie.txt`.

**P1 — Sécuriser générateur, journaux et reprises.**

- Le partage modulo N et la sélection centralisée du réservoir sont cohérents. Mais le test d’équivalence compare seulement les clients communs et les instants relatifs : il ne prouve pas l’égalité du calendrier complet, des frontières de fenêtre ou des changements de palier.
- Les tubes utilisent `send()` synchrone dans les boucles : un travailleur bloqué peut bloquer le pilote. Ajouter surveillance de décès, échanges bornés et invalidation explicite du palier.
- Le débit « offert » compte les lignes `prevue` du pilote après mise en tube, pas les arrivées effectivement prises en charge. Réconcilier les numéros prévus/reçus/terminés.
- La fusion charge tous les journaux en mémoire, échoue sur une ligne tronquée et efface les originaux après fusion. Conserver les sources ; tester interruption, travailleur mort et fusion interrompue.
- Après un rejeu pour défaut d’instrument, `instrument.json` relit le dossier initial ; `criblage_seance()` distingue `p345` et `p345-r1` au lieu de retenir le dernier essai. Un succès de reprise peut être ignoré.
- Des étapes et candidats sont marqués terminés même quand le temps manque ; distinguer « complet », « incomplet », « incompatible » et reprendre seulement le travail manquant.

**P1 — Rendre le choix des candidats défendable.**

- `criblage()` peut choisir un bras dont le palier au genou est rejeté : il contrôle son premier token, sans exiger `pg.etat == valide`. Exiger toutes les conditions et un instrument sain.
- Les graines identiques à chaque passage réutilisent les mêmes données entre criblage et comparaison ; prévoir des graines fraîches, appariées au sein de chaque paire.
- Les capacités seulement bornées par la grille sont réduites à un dernier débit accepté dans l’intervalle statistique. Publier aussi les encadrements et éviter une conclusion ferme sur des passages incomplets.
- La collecte ne conserve pas les `/metrics` bruts continus annoncés, seulement des métriques sélectionnées ; les captures ponctuelles ne remplacent pas cet historique.
- La décomposition soustrait des moyennes portant sur des populations différentes ; elle ajoute aussi le retard d’injection à un tour mesuré depuis l’envoi. La présenter comme approximation, sans attribution causale précise.
- Les délais de `capacite_robots.py` améliorent la protection, mais `wait_for()` attend l’annulation ; le coût des requêtes sans réponse reste inconnu. Hors rejeu, ce plafond n’est donc pas strict.

**3. Décision**

Corriger les P0 et P1 ci-dessus, puis vérifier les chemins d’échec et de reprise sur le commit exact. La répétition à sec force genou et gagnant : elle valide l’enchaînement, pas la justesse du diagnostic. Ensuite, feu vert possible pour **diagnostic + criblage exploratoires**, avec budget réellement borné ; aucune nouvelle capacité officielle ni qualité validée par ce rejeu.