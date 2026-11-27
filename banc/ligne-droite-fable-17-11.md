# Dernière ligne droite : avis de Fable (lecture seule, calculs sur les données brutes de la machine A), 17/11/2026

> Brief : `banc/brief-ligne-droite-17-11.md`. Texte rendu tel quel.


Rien modifié, rien loué, aucune clé lue. Les chiffres du § 3 viennent de mes calculs sur
`~/.cache/agent-sous-charge/seances/campagne26-h100-20261117-0903-a/m2-finale/` (journaux et `/metrics` des paliers 285 à 328).

## 1. Diagnostic en 5 lignes

1. **×14,2 est solide et vendable** : protocole gelé, deux machines, qualité appariée tenue, 0 % d'écart. Peu de bancs amateurs ont ce niveau de preuve. À 1,9 $/h, cela fait environ **0,10 $ de carte pour 1 000 conversations**.
2. **C'est une borne basse, mais ×30 n'est pas à portée** avec ce montage (voir § 3 : mon extrapolation donne un plafond vers 430–520/min, soit ×19 à ×22, pas 693/min).
3. **La campagne a coûté cher pour une raison d'instrument, pas de science** : 13 $ de rejeux dus au ramasse-miettes du générateur, un défaut visible gratuitement dans les journaux de la mise au point.
4. **On n'ignore pas tout** : les données v9 disent déjà où va le temps en gros (§ 3). Ce qui manque : le contenu du coût fixe par pas de calcul, et le vrai plafond.
5. **Le budget est dépassé et le client est fâché** : la valeur restante est dans la vidéo et le récit, plus dans les points de pourcentage.

## 2. Les chemins

| Chemin | Coût | Gain attendu | Risque | Pour la vidéo |
|---|---|---|---|---|
| **A. Arrêt net** | 0 $ | Aucun. ×14,2 « au moins » | Aucun | Résultat honnête, mais « on ne sait pas où est le plafond » |
| **B. Analyse gratuite + livrables** | 0 $ | Décomposition du temps, plafond estimé (×19–22, extrapolé), coût par 1 000 conversations | Aucun | Le récit complet : chiffre officiel, où va le temps, ce que l'erreur d'instrument a coûté |
| **C. B + clôture réduite** (étape D seule, rejeu sans robots) | ≤ 6 $ | Plafond mesuré en rejeu : 65 % de chances de tenir ≥ 400/min (×17), 35 % ≥ 450 (×19,5). Profil du coût fixe | Séance complexe jamais lancée, code corrigé non relu | Un chiffre exploratoire mesuré + un vrai graphe « où passe le temps » |
| **D. C + un palier officiel avec robots au sommet** | ≈ 12 $ | Un chiffre officiel plus haut (une machine) | Robots jamais testés au-delà de 33 appels/s ; protocole à rouvrir (v10) | « ×18 officiel » au lieu de « ×14,2 officiel, ×18 exploratoire » : gain mince |
| **E. Gros chantiers** (3e instance, modèle plus petit, automate) | 40–100 $ | +30–100 %, 30–40 % de chances | Nouveau projet | À citer comme « suite possible », pas à faire |

## 3. Ce que les données v9 disent déjà, à 0 $

- **Le coût d'un pas de calcul est fixe aux deux tiers.** Sur les quatre paliers de A, le nombre de pas par seconde *baisse* quand la charge monte (53,9 → 50,3/s) pendant que les tokens par pas montent (128 → 159). Les quatre points sont alignés : **durée d'un pas ≈ 12,9 ms + 0,044 ms par token**. À 328/min, 65 % du temps ne dépend pas de la charge. C'est le résultat le plus important, et il était dans `/metrics`.
- **Conséquence** : la latence monte lentement (+7 % pour +15 % de charge ; tour p95 5,33 → 5,69 s pour 10 s permis ; premier token p99 0,75 s pour 2 s). En prolongeant la droite : 438/min ≈ 6,9 s, 500/min ≈ 8 s, 550/min ≈ 9 s. Avec les autres limites (cache carte, 32 % aujourd'hui, ≈ 70 % à 500/min ; l'ancien 26B s'effondrait à 462), je situe le plafond vers **430–520/min**. ×30 demanderait un pas de 50 ms : hors critères.
- **La carte est déjà « à 100 % » selon nvidia-smi dès 285/min** (449 puis 470 W sur 700). Ce compteur ne prouve pas la saturation, mais « le moteur n'est pas saturé » ne doit pas être lu comme « la carte dort ». Chaque requête avance tous les 40 ms, soit deux fois la durée d'un pas : les deux instances semblent se passer la carte à tour de rôle. Rien dans le dépôt ne mentionne MPS (le partage simultané de la carte entre processus).
- **La file n'est pas une file de calcul** : les requêtes en attente sont toutes « différées » (rechargement du cache depuis la mémoire hôte), aucune « faute de capacité ». Attente moyenne 48 ms, préremplissage 92 ms.
- **Premier token** : 0,26 s côté serveur, dont seulement 0,14 s de file et de préremplissage. Les 0,12 s restantes sont avant le moteur (frontal : gabarit et découpage de 6 900 tokens à chaque appel). Candidat sérieux pour « plusieurs frontaux », à confirmer.
- **CPU** : chaque instance ≈ 160 % d'un cœur (frontal et moteur confondus), routeur 40 %. Sans relevé par fil, impossible de dire si le fil du moteur est à 100 %. C'est la seule mesure qui manque vraiment.
- **Générateur** : à 328/min, 385 des 392 tours partis avec plus de 50 ms de retard tombent pendant un passage complet du ramasse-miettes (0,25 s en médiane). Cause confirmée, correctif déjà écrit.
- **Qualité sous charge plate** : 92,8 à 93,6 % de conversations réussies de 285 à 328/min. La qualité ne dépend pas du débit tant que la latence tient.
- **Fuite de coût non signalée** : le palier 299 de A a duré 55 min au lieu de 31 et coûté **6,8 $ de robots** au lieu de 3,8 (72 665 appels) : le vidage est allé à son maximum avec la charge maintenue. Et en régime normal, on paie 31 min de robots pour 15 min mesurées.

À faire encore gratuitement : la même droite sur la machine B et sur la v8 (31B) ; histogrammes complets de `/metrics` ; `vllm.log` (graphes CUDA capturés, avertissements) ; coût API hébergée équivalent à partir des tokens journalisés.

## 4. Les robots

- **Robot moins cher : non.** Le valider coûterait plus que l'économie et casserait la comparaison avec la référence.
- **Moins cher sans rien casser** (≈ −40 à −50 % par palier) : chauffe de 600 à 300 s, arrêt des arrivées dès la fin de la fenêtre, vidage plafonné, une seule machine, pas de rejeu automatique d'un palier « instrument ».
- **Qualité une seule fois** : défendable, les données le montrent (qualité plate de 285 à 328).
- **Ce qui reste honnête pour un CTO** : deux chiffres, étiquetés. « Officiel : ×14,2, clients IA en direct, deux machines, protocole gelé. » « Exploratoire : tient jusqu'à X/min en rejouant le trafic enregistré, une machine, qualité non remesurée à ce débit. » Un rejeu est un test de charge classique ; l'appeler officiel serait malhonnête, le publier comme tel est normal.
- Un palier officiel au-dessus de 328 exige un protocole v10 écrit avant, et un test des robots à ≈ 45 appels/s (jamais fait).

## 5. Ma recommandation

**Arrêter l'optimisation. Finir par les livrables. Une seule dépense défendable, facultative : 6 $.**

1. **0 $, maintenant** : écrire l'analyse du § 3 dans `mesures/` (droite du coût par pas, décomposition du premier token, cause du générateur, fuite du palier 299), l'étendre à B et à la v8. Arrêt : quand le tableau « où va le temps » est écrit.
2. **0 $** : coût par 1 000 conversations réussies (carte seule ; carte + robots n'a pas de sens en production, le dire) contre une API hébergée ; tableau de bord des séances ; scénario de la vidéo.
3. **0 $** : relecture par Sol du commit 9ede152. Sans feu vert, pas d'étape 4.
4. **Facultatif, ≤ 6 $, oui écrit d'Amir** : une H100, **étape D seulement** (pas de criblage, pas de comparaison) : 328/min sans puis avec profilage, puis montée en rejeu 378 → 438 → 500 jusqu'au premier échec, nsys des deux instances et relevé CPU par fil à 328. Échéance absolue ; arrêt immédiat si le générateur dépasse 50 ms au premier palier, ou à 5 $ au compteur de nos journaux. Sortie : le plafond exploratoire et le contenu des 12,9 ms fixes.
5. **Pas de chemin D ni E.** Si le profil accuse une pièce précise, c'est la conclusion de la vidéo (« voici la prochaine pièce à réécrire, et pourquoi »), pas un chantier de plus.

Si Amir ne veut plus dépenser un dollar : les étapes 1 à 3 suffisent, et le projet se termine proprement. C'est un bon choix, pas un abandon.

**Dans la vidéo** : ×1 → ×7,6 → ×14,2 officiel ; 0,10 $ de carte pour 1 000 conversations ; la droite « 65 % de coût fixe par pas » comme preuve qu'on sait où va le temps ; le plafond estimé (ou mesuré en rejeu) ; les erreurs assumées (générateur, robots payés hors fenêtre, dépassement de 21 $) ; ce qu'il faudrait pour ×30.

## 6. Là où je ne suis pas sûr

- La droite du coût par pas repose sur quatre paliers proches (285–328) d'une seule machine ; l'extrapolation à 500/min est fragile (cache carte, rechargements hôte, effondrement brutal possible).
- « Les deux instances alternent sur la carte » est déduit des rythmes (40 ms par requête, 20 ms par pas cumulé), pas observé. Si elles se recouvrent, le coût fixe est par instance, la conclusion des deux tiers reste.
- Les fichiers `/metrics` semblent additionner les deux instances (les comptes collent au journal) ; je n'ai pas lu le code du parseur.
- Les 0,12 s « avant le moteur » du premier token peuvent inclure le routeur ou l'intervalle de flux, pas seulement le frontal.
- Je n'ai pas relu `cloture.py`, `collecte.py` ni `moteur_multi.py` au commit 9ede152 : mon « ≤ 6 $ » suppose que l'échéance absolue marche comme la page de dépense le dit.
- La cause exacte du palier 299 à 55 min n'est pas établie (je n'ai vu que la durée et le nombre d'appels robots).
- Les probabilités du § 2 sont des jugements, pas des calculs.
