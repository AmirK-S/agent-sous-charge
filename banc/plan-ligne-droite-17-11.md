# Plan de la dernière ligne droite, 17/11/2026 (orchestrateur, après Sol et Fable)

> Avis croisés, rendus séparément sur le même brief (`banc/brief-ligne-droite-17-11.md`) :
> `banc/ligne-droite-sol-17-11.md` et `banc/ligne-droite-fable-17-11.md`. Deux points de Fable ont été vérifiés par
> l'orchestrateur dans les fichiers : MPS n'apparaît nulle part dans le dépôt, et le palier 299/min de la machine A a duré
> 55 min (10:31 contre 09:36 pour la fin du palier précédent), contre ≈ 31 min pour les autres.

## 1. Ce sur quoi les deux experts sont d'accord
- **×14,2 officiel est solide** : protocole gelé, deux machines, qualité appariée tenue. C'est le résultat du projet.
- **×30 n'est pas à portée avec ce montage.** Fable extrapole un plafond vers 430–520/min, soit ×19 à ×22 ; Sol donne
  moins de 25 % de chances d'atteindre ×30, même avec 40 à 100 $ de recherche. Il faudrait un nouveau projet
  (3e instance, modèle plus petit, automate).
- **Plus de campagne officielle avec robots.** Un chiffre plus haut avec robots demande un protocole v10 et 12 à 35 $,
  pour un gain mince dans la vidéo (« ×18 officiel » au lieu de « ×14,2 officiel, ×18 exploratoire »).
- **D'abord le gratuit**, puis au plus **une** séance de diagnostic, **≤ 6 $**, sans robots et sans criblage ni comparaison,
  seulement après une nouvelle relecture du code et un oui écrit d'Amir.
- **Le rejeu sans robots se publie comme exploratoire**, étiqueté comme tel : c'est honnête pour un public de CTO.

## 2. Ce que l'analyse gratuite de Fable a déjà trouvé (sur les données v9 de la machine A)
- **Un pas de calcul coûte ≈ 12,9 ms fixes + 0,044 ms par token.** À 328/min, 65 % du temps ne dépend pas de la charge.
  C'est la réponse partielle à « où va le temps », et elle était dans `/metrics`. Reste à savoir ce qu'il y a dans ces 12,9 ms.
- **La latence monte lentement** : +7 % de tour p95 pour +15 % de charge (5,33 → 5,69 s, pour 10 s permis).
- **Les deux instances ne tournent probablement pas en même temps sur la carte** : chaque requête avance toutes les
  ≈ 40 ms, soit deux pas. Sans MPS (le service NVIDIA qui permet à deux processus de partager la carte simultanément),
  les deux moteurs se partagent la carte par tranches de temps. C'est déduit des rythmes, pas observé : c'est le suspect
  numéro un, et c'est **nouveau**.
- **Le premier token perd ≈ 0,12 s avant le moteur** (frontal, routeur ou flux) : second suspect.
- **Fuite de coût jamais vue** : le palier 299 de A a duré 55 min et coûté ≈ 6,8 $ de robots au lieu de ≈ 3,8. En régime
  normal, on paie déjà ≈ 31 min de robots pour 15 min de fenêtre mesurée.
- Le retard du générateur est confirmé par le ramasse-miettes (385 des 392 retards). Le correctif est déjà écrit.

## 3. Le plan

**Étape 1, 0 $, maintenant.**
L'analyse complète « où va le temps », écrite dans `mesures/analyse-v9-17-11.md` :
- la droite du coût par pas sur A, B et la v8 (31B) ;
- les histogrammes complets ;
- `vllm.log` (graphes CUDA capturés, avertissements) ;
- la preuve, ou la réfutation, de l'alternance des deux instances ;
- la cause des 55 min du palier 299 ;
- le coût réel par palier et par conversation réussie.

Arrêt quand le tableau est écrit. Ce qui manque s'écrit « inconnu ».

**Étape 2, 0 $.** Les livrables :
- le coût par 1 000 conversations réussies (≈ 0,10 $ de carte), comparé à une API hébergée au tarif daté, en estimation ;
- le tableau de bord de toutes les séances ;
- le scénario de la vidéo.

**Étape 3, 0 $.** Porte technique avant toute location :
- Sol relit le commit `9ede152` de la séance de clôture et corrige le défaut qu'il voit encore : les bornes de la fenêtre
  nsys, avec une horloge commune aux deux moteurs.
- La séance est réduite à l'étape D :
  - 328/min sans profilage, puis avec ;
  - une montée en rejeu 378 → 438 → 500 jusqu'au premier échec ;
  - nsys des deux instances ;
  - le CPU par fil.
- On y ajoute **un seul bras MPS** : le même 328/min, puis la même montée, avec le service MPS allumé. C'est un réglage
  de lancement, sans changement de code moteur. Il n'est fait que s'il reste du budget dans l'échéance. Cet ajout vient de
  l'orchestrateur et doit être relu par Sol à cette étape.
- Sans feu vert de Sol, on s'arrête ici.

**Étape 4, ≤ 6 $, facultative : seulement sur un oui écrit d'Amir et un dépôt Vast fait par lui.**
- Une H100, sans robots.
- L'échéance est absolue, calculée sur 6 $ tout compris.
- Arrêt immédiat dans quatre cas :
  - le générateur dépasse 50 ms au premier palier ;
  - l'installation est trop longue ;
  - les profils sont inexploitables ;
  - nos journaux atteignent 5 $.

Ce qu'on en tire :
- le plafond exploratoire mesuré ;
- le contenu des 12,9 ms fixes ;
- la réponse à « MPS aide-t-il ? ».

Même avec un gagnant, il n'y a ni rallonge ni confirmation officielle. Le gagnant devient la conclusion : la prochaine
pièce à changer, et pourquoi.

**Plafond de ce plan : 6 $ nouveaux au plus, soit un projet à ≈ 297 $. Sans oui, 0 $, et on s'arrête à l'étape 3.**

## 4. La vidéo
- La progression : ×1 → ×7,6 (31B) → **au moins ×14,2 officiel** (26B distillé, deux instances, agent « maxi »), puis le
  plafond exploratoire s'il est mesuré.
- **≈ 0,10 $ de carte pour 1 000 conversations.** Coût d'exploitation, coût des robots de test et coût total de recherche
  sont montrés séparément.
- « Où va le temps » : la droite des 65 % de coût fixe par pas, puis le profil s'il est pris.
- Les erreurs assumées :
  - le générateur mal instrumenté ;
  - les robots payés hors fenêtre ;
  - la campagne lancée sans profil ;
  - le dépassement de ≈ 21 $.
- Ce qu'il faudrait pour ×30, et pourquoi on ne l'a pas fait.

## 5. Ce qui reste incertain
- L'extrapolation du plafond repose sur quatre paliers proches et une seule machine : un effondrement brutal est possible.
- L'alternance des deux instances est déduite, pas observée. Le gain de MPS est inconnu ; il peut être nul.
- Les probabilités des deux experts sont des jugements, pas des mesures.
