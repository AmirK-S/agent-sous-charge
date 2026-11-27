**Non. Le début du plan est bon. Mais sa porte de décision est mauvaise.** Un LFM2 brut lent avec `suffix` ne condamne pas le LFM2 entraîné. Et un LFM2 brut rapide ne prouve aucune capacité à qualité égale.

Je garderais les travaux gratuits. Je remplacerais ensuite la chaîne automatique par des étapes conditionnelles.

**1. Ce que les preuves permettent de dire**

| Statut | Résultat |
|---|---|
| **Mesuré** | Le 26B tient 615 clients/min avec épinglage en exploration, sans mesure de qualité dans ces essais. À 659, le résultat n’est pas reproductible. |
| **Mesuré** | LFM2 brut sature à 963/min avec le routeur actuel. Ce routeur empêche de conclure sur la capacité du modèle seul. |
| **Simulé** | Les 3,04 et 3,48 jetons par pas viennent des réponses du **31B**, tokenisées pour LFM2, avec une approximation de `suffix`. |
| **Projeté** | Les 1 250 à 1 780 clients/min reposent notamment sur un coût de vérification inconnu. Ce ne sont pas des bornes garanties. |
| **Inconnu** | La qualité de LFM2, son acceptation réelle avec `suffix`, puis sa capacité après entraînement. |

Sources : [plafond épinglé](<DEPOT>/mesures/plafond-epinglage-21-11.md), [essai LFM2](<DEPOT>/mesures/lfm2-instances-21-11.md), [étude de spéculation](<DEPOT>/banc/speculation-lfm2-22-11.md).

Il manque donc une comparaison complète : **le meilleur débit tenu, avec les réponses du modèle concerné, à qualité et latences comparables**. Le nombre de jetons par pas aide au diagnostic. Il ne suffit pas pour choisir.

**2. Mesurer `suffix` avant le SFT : utile, mais pour une autre question**

Le SFT est l’entraînement supervisé sur les conversations retenues.

**Oui à un contrôle technique avant le SFT. Non à une porte éliminatoire de débit sur le modèle brut.**

L’acceptation dépend des suites de jetons proposées et des réponses effectivement produites. Le SFT change ces réponses. Il peut changer leur répétitivité, leur longueur et les appels d’outils. Rien dans les preuves ne garantit le sens de ces changements.

Le test avant entraînement peut vérifier :

- que `suffix` démarre dans notre image ;
- que la spéculation ne corrompt pas les sorties ;
- que le routeur réparé suit ;
- combien coûte réellement la vérification sur cette carte ;
- si le modèle brut gagne dans cette configuration précise.

Il ne peut pas établir :

- le débit du modèle entraîné ;
- son taux d’acceptation futur ;
- sa qualité ;
- l’intérêt final de LFM2 face au 26B.

**Le test à 3 $ peut donc produire une conclusion technique utile. Il ne peut pas décider seul de l’abandon de LFM2.** Un échec de démarrage condamne cette configuration logicielle. Une faible acceptation condamne seulement ce couple modèle brut et proposeur.

Il faut aussi un témoin LFM2 **sans spéculation, avec le nouveau routeur**. Sinon, impossible de séparer le gain du routeur de celui de `suffix`. Je commencerais par `k=4`. `k=6` viendrait seulement si le premier essai fonctionne et laisse une question utile.

Pour économiser les démarrages, je privilégierais ce contrôle au début de la première location d’entraînement. La mesure décisive de vitesse viendrait après le SFT.

**3. Oui, essayer `suffix` sur le 26B mérite un comparatif court**

Ce serait un **remplacement du MTP**, pas leur combinaison. La source locale décrit un seul proposeur par configuration.

La simulation ancienne donne des nombres de jetons par pas voisins entre suffixes seuls et MTP. Cela ne prouve pas une égalité de vitesse. Le MTP calcule des propositions avec un modèle auxiliaire. `suffix` a d’autres coûts, notamment côté processeur et ordonnancement.

Il faut comparer les clients servis, les latences et le travail de carte. Pas seulement l’acceptation. Cette piste présente un avantage : elle cherche un gain sur un agent dont la qualité a déjà été mesurée. [Étude b1](<DEPOT>/banc/b1-speculation-hybride.md).

Je ferais d’abord la simulation gratuite sur les **traces de développement du 26B distillé actuel**. L’ancienne simulation ne suffit pas pour le représenter. Puis un essai court si elle laisse une chance crédible de gain.

**4. Ce qui manque, et ce que je retirerais**

**La qualité sémantique doit pouvoir bloquer la sélection.** La déclarer seulement « secondaire » permettrait encore de choisir un agent qui réussit le correcteur tout en promettant une capacité inexistante.

L’audit constate cette promesse dans 19 blocages temporaires sur 40 en campagne du 26B distillé. Ces parties couvrent 7 graines fautives, pas 19 observations indépendantes. Le score historique reste celui de son protocole. Mais il ne suffit plus pour soutenir la nouvelle affirmation de qualité. [Audit du 26B](<DEPOT>/mesures/audit-semantique-26b-22-11.md).

**Le contrôle automatique ne certifie pas l’absence de faute.** Il a des faux positifs et des angles morts. Les fautes confirmées doivent bloquer. Les alertes doivent être relues. L’absence du mot « SMS » reste un indicateur de procédure, pas une preuve suffisante à elle seule.

**Le corpus filtré a un trou de couverture.** `W1-plusieurs-04` ne garde qu’une conversation. Je préparerais des corrections ou des trajectoires vérifiées pour ce trou avant de compter sur un futur DAgger. Le professeur 31B doit lui aussi être contrôlé : il est la source des fautes découvertes. Le correcteur actuel seul ne suffit donc pas à valider ses corrections. [Audit du corpus](<DEPOT>/mesures/audit-semantique-corpus-lfm2-22-11.md).

**La simulation de suffixes doit mieux reproduire le service.** Elle utilise un seul index global. Le code vLLM crée un cache de suffixes dans chaque moteur. Avec plusieurs instances, les réponses disponibles pour proposer sont réparties entre ces caches. Il faut simuler ce partage, la chauffe et l’ordre d’arrivée.

Je retirerais du chemin automatique :

- le DAgger systématique après le SFT ;
- la redistillation systématique du 26B ;
- le deuxième réglage de `suffix` sans résultat utile du premier ;
- toute campagne officielle avant le choix du gagnant.

Enfin, **963/min n’est plus un seuil économique évident**. Le document d’entraînement relève déjà qu’il ne représente plus que ×1,57 face à 615. Il faut comparer LFM2 au meilleur 26B disponible, avec un gain qui dépasse le bruit.

**5. La redistillation du 26B vaut-elle son coût ?**

**Comme solution de repli crédible, oui. Comme dépense automatique après LFM2, non.**

Le SFT du 26B a déjà apporté un gain mesuré de qualité. La séance réussie a coûté environ 6,9 $ de carte et 2 $ de robots. C’est un repère historique, pas le devis d’une nouvelle séance. LFM2 est estimé à 3 à 8 $ pour le SFT et la qualité, mais sa réussite reste inconnue. [Plan d’entraînement](<DEPOT>/banc/entrainement-lfm2-21-11.md).

La redistillation du 26B chercherait surtout à réparer la qualité. Aucun gain de débit n’est démontré. Exclure les mauvaises traces ne garantit pas non plus que le défaut disparaîtra.

Avant un entraînement complet, je préparerais une correction ciblée du comportement et des exemples vérifiés. Puis je mesurerais la disparition des fautes et les régressions. Si un nouvel entraînement devient nécessaire, il faut aussi réparer les défauts de l’export : consignes de variante absentes et appels ajoutés par le code inclus dans la supervision.

**6. Plan corrigé**

Les coûts ci-dessous sont des estimations existantes ou des repères mesurés. Une étape non chiffrée n’a pas de budget implicitement autorisé.

| Étape | Coût | Ce qu’elle tranche | Critère d’arrêt |
|---|---|---|---|
| **Réparer l’instrument et préciser la qualité** | **0 $ de location** | Routeur, connexions, mesures côté client, règles communes de sélection. | Aucun essai payant tant que l’instrument ou les règles restent ambigus. |
| **Reprendre les simulations et la couverture du corpus** | **0 $ de location** | `suffix` sur les traces actuelles, caches séparés par moteur, trous de couverture et corrections vérifiées. | Pas de SFT avec une porte de corpus défaillante. Pas de développement supplémentaire de spéculation sans question précise. |
| **Contrôle technique sur carte** | **Enveloppe de 3 $ du plan**, si location séparée. Sinon intégré à la séance suivante, à rechiffrer. | Compatibilité, justesse, routeur, coût de vérification. Témoin puis `suffix k=4`. | Arrêt de cette configuration si sorties corrompues ou incompatibilité. Faible débit brut : diagnostic, sans condamnation du modèle entraîné. |
| **Premier SFT LFM2 et qualité au calme** | **3 à 8 $ estimés dans le document** | LFM2 peut-il apprendre le banc avec cette recette ? Mesurer aussi sa vitesse d’entraînement dès le début. | Arrêt au plafond prévu. Le seuil existant de 310/360 est une porte de poursuite, pas une preuve de qualité égale au 26B. |
| **Mesurer LFM2 entraîné sur son propre trafic** | **Environ 0,5 à 1 $ supplémentaires pour les essais suffixes selon l’étude**, dans une location ouverte. Ensemble de la séance à chiffrer. | Gain réel sans spéculation puis avec `suffix`, capacité et latences. | Pas de DAgger coûteux si la capacité reste sans avantage utile. Pas de sélection si la qualité échoue. |
| **Comparer `suffix` au MTP du 26B, si la simulation le justifie** | **À chiffrer**, sans lui attribuer automatiquement le coût des essais LFM2. | Peut-on accélérer le candidat existant sans nouvel entraînement ? | Garder le MTP si le gain ne dépasse pas le bruit ou si la justesse échoue. |
| **Financer une seule correction de qualité** | **DAgger avec le 31B : devis manquant.** L’ancienne hypothèse de 5 à 12 $ concernait le 26B professeur. **Redistillation 26B : devis manquant**, avec le repère historique ci-dessus. | LFM2 proche du but : DAgger ciblé. LFM2 sans avantage : réparation du 26B. | Arrêt si les faiblesses ciblées ne reculent pas, si les régressions dépassent la règle prévue ou si le budget est atteint. Remesurer le trafic après toute modification. |
| **Confirmer un seul gagnant** | **12 à 35 $ annoncés dans le plan**, à recalculer pour le modèle retenu et les robots nécessaires. | Capacité avec qualité sous charge, latences et stabilité. | Aucun chiffre revendiqué au-delà du dernier palier qui satisfait toutes les conditions annoncées. |

**Ma recommandation : garder la préparation gratuite, limiter le prétest à la faisabilité technique, puis acheter une première réponse sur la qualité de LFM2.** Le DAgger et la redistillation du 26B doivent ensuite être des branches conditionnelles. Les financer tous les deux par défaut serait le principal gaspillage du plan.