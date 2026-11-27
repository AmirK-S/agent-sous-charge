# Fiche de décision pour Amir : la forme de la mesure officielle v10 (22/11/2026)

> Détaille le § 4.3 de `banc/plan-strategique-22-11.md`. Rien n'est loué. Cette décision ne dépend pas du gagnant
> (26B ou LFM2) : elle peut se prendre avant la fin de la location 1. Elle engage une dépense et un gel : il faut un oui
> écrit d'Amir. Tous les montants sont **projetés**, par la méthode du devis v9 ; aucun n'est un devis ferme.
> Relue par Sol avec le plan : `banc/relecture2-plan-strategique-sol-22-11.md` (« à corriger », corrigé), puis
> `banc/relecture3-plan-strategique-sol-22-11.md` (« bon pour décision », aucun bloquant).

## La question, en une phrase

Pour le chiffre officiel de la v10, combien de machines et combien de paliers avec des robots vivants veux-tu payer :
3 paliers sur 2 machines, 2 paliers sur 2 machines, ou 2 paliers sur 1 machine ?

## Le tableau blanc, en cinq lignes

1. Un **palier** = un débit fixe de clients tenu 25 min (10 de chauffe, 15 de mesure), jugé tenu ou non.
2. Les **robots vivants** (clients simulés par un modèle payé chez OpenRouter) coûtent 0,43 m$ par conversation.
3. Le coût suit donc le débit : un palier coûte 6,61 $ à 615/min, 10,75 $ à 1 000/min.
4. Plus de paliers = le plafond mieux encadré. Plus de machines = la preuve que le chiffre ne tient pas à un hôte.
5. Le **rejeu** (trafic enregistré, gratuit) sert à chercher le palier avant ; il ne remplace pas les robots pour l'officiel.

## D'où viennent les chiffres

- Méthode et prix unitaires : `pod/page-depense-campagne26-h100.md` § 3 (palier de 25 min, 0,43 m$ par conversation,
  calme et rampes de capacité 1,7 $ pour deux machines, cartes à 1,8 $/h : 11,9 $ pour 2 paliers par machine, 15,0 $
  pour 3).
- Calcul : 615 × 25 = 15 375 conversations, × 0,00043 $ = 6,61 $. 1 000 × 25 = 25 000, × 0,00043 $ = 10,75 $.
- Une seule machine : la carte A du devis v9 à 2 paliers fait 2 h 40, soit 4,8 $ ; calme et rampe pour une machine,
  la moitié de 1,7 $, soit 0,85 $.
- Deux débits d'exemple : 615/min si le 26B gagne, 1 000/min si LFM2 gagne. Le vrai débit sera celui du palier trouvé à
  la séance « gagnant » ; le coût se recalcule alors par la même règle.
- Les heures de carte du devis v9 contiennent déjà l'attente prévue de la machine B pendant la grille de A.
- **Ce que le calcul ne contient pas** : un palier rejoué parce que l'instrument a raté, une attente supplémentaire
  d'une machine, une rampe de capacité des robots plus chère à haut débit, la relecture sémantique. La v9 a fini à 76,5 $
  pour 42 $ prévus, soit 1,8 fois le devis (`mesures/campagne26-h100-17-11.md` § 4). La colonne « avec l'aléa de la
  v9 » applique ce 1,8 : c'est un repère du pire déjà vécu, pas une prévision.

## Les trois options

| | Option 1 : 3 paliers × 2 machines | Option 2 : 2 paliers × 2 machines | Option 3 : 2 paliers × 1 machine |
|---|---|---|---|
| Robots, 26B vers 615/min | 6 × 6,61 = 39,7 $ | 4 × 6,61 = 26,4 $ | 2 × 6,61 = 13,2 $ |
| Calme et rampes | 1,7 $ | 1,7 $ | 0,85 $ |
| Cartes | 15,0 $ | 11,9 $ | 4,8 $ |
| **Total, 26B vers 615/min** | **environ 56 $** | **environ 40 $** | **environ 19 $** |
| **Total, LFM2 vers 1 000/min** | 64,5 + 1,7 + 15,0 = **environ 81 $** | 43,0 + 1,7 + 11,9 = **environ 57 $** | 21,5 + 0,85 + 4,8 = **environ 27 $** |
| Avec l'aléa de la v9 (× 1,8) | 101 $ et 146 $ | 72 $ et 102 $ | 34 $ et 49 $ |
| Ce qu'on peut dire publiquement | « Au moins X clients par heure sur une seule H100, conforme aux critères du banc, aucune faute grave confirmée par le contrôle sémantique sur les conversations contrôlées, **reproduit sur deux machines**. » Une borne haute (« le plafond est entre X et Y ») seulement si le troisième palier montre une saturation du candidat lui-même, instrument valide, résultat donné machine par machine ; un palier raté par le générateur ou les robots ne donne aucune borne. | La même phrase « au moins X », avec les mêmes mots sur la qualité et le contrôle sémantique, « reproduit sur deux machines ». Pas d'encadrement du plafond par des robots : seulement « le palier du dessus a été cherché en rejeu ». | « Au moins X clients par heure, mesuré **sur une machine** », mêmes mots sur la qualité et le contrôle sémantique. Rien sur la reproductibilité. |
| Ce qu'on ne peut pas dire | Rien de plus que la grille. | Où est le plafond en trafic vivant. | Que le chiffre se retrouve sur un autre hôte. |
| Risque propre | Le plus cher ; trois paliers par machine donnent plus d'occasions de rejeu payant. | Si le palier revendiqué tombe en vivant, il reste celui du dessous ; si les deux tombent sur une machine, rien n'est publiable sans une dépense de plus. | Un hôte défaillant fausse tout : la v8 a demandé six locations pour une paire saine (`REPRISE.md`, 16/11) et l'atelier du 19/11 a jeté une machine qui chauffait (`mesures/atelier-xn-19-11.md` § 1). |

Dans les trois options : robots vivants sur tout le trafic, au débit revendiqué ; qualité au calme et verdict
sémantique sur chaque machine ; aucun chiffre au-delà du dernier palier qui passe tout. La forme « fond de rejeu et
échantillon de robots » est écartée de l'officiel (Sol, `banc/relecture-plan-strategique-sol-22-11.md`).

## Ce que les mesures passées disent du choix

- **Deux machines ont déjà servi à quelque chose** : écart entre machines de 2,7 % en v8 et de 0 % en v9
  (`REPRISE.md` 16/11, `mesures/campagne26-h100-17-11.md` § 1). C'est ce qui permet d'écrire « reproduit ».
- **Le palier trouvé en repérage peut tomber en vivant** : la v8 a perdu 12 à 15 % entre le repérage et le test en
  direct (`pod/page-depense-campagne26-h100.md` § 2). D'où deux paliers au moins : le revendiqué et celui du dessous.
- **Le rejeu n'est pas le trafic vivant** : il garde l'historique du 26B et a 479 jetons de prompt de moins que le vrai
  client (`pod/page-depense-sft-lfm2.md` § 2). L'écart des deux paliers doit couvrir cette différence.

## Recommandation

**Option 2 : deux paliers sur deux machines**, environ 40 $ si le 26B gagne, environ 57 $ si LFM2 gagne, avec un
plafond mécanique à écrire dans la page de dépense.

Raisons :
- Elle garde « reproduit sur deux machines », la seule partie de la phrase publique qu'on ne peut pas rattraper après.
- Elle laisse tomber l'encadrement du plafond par des robots, qui coûte 16 à 24 $ de plus et n'ajoute qu'une borne
  haute ; la vidéo a besoin de « au moins X », pas de l'intervalle.
- Le second palier est placé sous le premier, à un écart à fixer au gel, pour qu'un chiffre puisse rester publiable si
  le palier revendiqué tombe. Les 12 à 15 % perdus par la v8 sont un repère pour le 31B, pas une garantie : pour LFM2,
  dont le rejeu garde l'historique du 26B, l'écart entre rejeu et vivant est inconnu, et les deux paliers peuvent tomber.

Si le budget prime : l'option 3 divise la dépense par deux, et le compte rendu doit alors dire « une machine » dans
la phrase du titre.

## Ce qui doit être vrai avant de payer, quelle que soit l'option

Liste du § 4.2 du plan : jeu final protégé, règle sémantique et seuil de qualité gelés, générateur prouvé au débit visé,
test de capacité des robots (37 appels/s à 615/min, 58 à 963/min, projeté ; 33,12 tenus en v9), dépense suivie par nos
journaux, machines ordonnancées sans attente. Sans le test de capacité des robots, aucune des trois options n'est
louable au-dessus de 600/min.

## Ce qu'on demande à Amir

Une réponse : option 1, 2 ou 3. Le montant exact lui sera redonné dans la page de dépense de la v10, une fois le
gagnant et son palier connus, pour un oui écrit avant la location.
