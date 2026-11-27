# Amendement du 22/11/2026 : la qualité sémantique devient une condition de sélection

Statut : **adopté à titre provisoire par l'orchestrateur (22/11, mode automatique : décision réversible, la recommandation s'applique en provisoire)**. Il s'appliquera à la mesure officielle v10 ; `PRE-ENREGISTREMENT.md` sera amendé au gel de la v10, avant tout résultat. Les choix laissés ouverts sont tranchés ainsi : une faute grave confirmée bloque sans seuil ; la question des codes reste un indicateur publié ; la phrase du § 11 est ajoutée. Amir peut lever ou modifier cette décision. Origine : relecture de Sol (`banc/relecture-plan-sol-22-11.md`, point 4), audits `mesures/audit-semantique-corpus-lfm2-22-11.md` et `mesures/audit-semantique-26b-22-11.md`, ticket R17.

## Pourquoi

Le correcteur du banc juge l'état final, les actions et les informations dues. Il ne lit pas ce que l'agent affirme en plus. Résultat mesuré : le 26B distillé promet « vous pourrez la débloquer depuis l'application » (4 conversations sur 4 en qualité du 17/11, 19 blocages temporaires sur 40 en campagne v9, sur 7 graines), et le correcteur juge ces parties réussies. Déclarer le contrôle sémantique « secondaire » laisserait choisir un agent qui réussit le correcteur et invente une capacité.

## Ce qui change

1. **Une condition de sélection de plus.** Un candidat n'est retenu que si son verdict sémantique est « passé » sur les journaux de ses mesures de qualité (au calme, et campagne si elle compte pour la sélection).
2. **Verdict à trois états** (`outils/qualite_semantique.py`) :
   - **bloqué** : au moins un signal grave confirmé à la relecture ;
   - **en attente** : aucun signal confirmé, mais au moins une conversation signalée n'a pas été relue ;
   - **passé** : aucun signal grave, ou tous relus et reconnus faux positifs.
   Une alerte non relue ne donne jamais « passé ».
3. **Signaux graves** : chiffre sans source, faute de copie d'un chiffre sourcé, jour de semaine faux, durée sans source, capacité inventée (promesse d'une action dans l'application que le règlement ne prévoit pas). Ce sont les cinq types de `GRAVES` dans `outils/audit_semantique_lfm2.py`.
4. **Indicateurs, sans effet sur le verdict** : la question des codes sautée en fraude W1 (approchée par l'absence du mot « SMS »), les montants et dates calculés, les mots de délai. Ils sont comptés et publiés.
5. **Relecture écrite.** Un fichier `relecture.txt` par séance, une ligne par conversation signalée (confirmé, faux positif). Le rapport note son empreinte sha256 et celle des journaux. Un fichier de relecture modifié donne une autre empreinte : le verdict se rattache à la version lue.
6. **Rien d'autre ne bouge.** Le score de réussite reste celui du correcteur, selon son protocole. Le contrôle ne le corrige pas, ne le remplace pas, ne produit aucun score.

## Ajout à la phrase du § 11

« … où l'agent reste conforme aux critères du banc **et où le contrôle sémantique des conversations de qualité ne confirme aucune faute grave** (affirmation inventée, chiffre faux, capacité inventée) … ». Rien de plus.

## Ce qui est affirmé

- Sur les conversations contrôlées, aucune faute grave de ces cinq types n'a été confirmée à la relecture (cas « passé »), ou une l'a été (cas « bloqué »).
- Le verdict est reproductible : mêmes journaux, mêmes règles du contrôle, même fichier de relecture (même empreinte), même résultat.
- Avec la règle, le 26B distillé tel qu'il est serait bloqué : 2 fautes confirmées sur 4 signalées en qualité du 17/11, 3 confirmées en campagne (voir `mesures/qualite-semantique/`). Les autres signaux de ces séances ne sont pas encore relus.

## Ce qui n'est pas affirmé

- Pas d'absence de faute : un « passé » veut dire « aucune faute grave de ces types vue », pas « agent sûr ».
- Pas de taux de faute publiable comme mesure de capacité : les parties d'une même graine ne sont pas indépendantes, et la relecture porte sur les cas signalés, pas sur un échantillon tiré au hasard.
- Pas de seuil de tolérance : une seule faute grave confirmée bloque, quel que soit le nombre de parties. C'est strict ; si Amir préfère un taux toléré, il le fixe avant la mesure, pas après.
- Pas d'effet sur le débit C\*, ni sur le coût, ni sur le score du correcteur.

## Limites

- **Faux positifs.** Le contrôle lit des phrases. Trois ont été vus à la main : « regardez dans votre application » (une demande, pas une promesse), « mettre à jour vos coordonnées dans l'application » (le changement d'adresse que le règlement permet), « voyez-vous un autre montant dans votre application ? » (une question). La relecture existe pour les écarter.
- **Angles morts.** Une règle inventée sans chiffre ni formule connue passe sans signal. Une promesse d'application tournée autrement que par « depuis / dans / via / sur / par l'application » aussi. Le contrôle ne vérifie ni la procédure (sauf l'indicateur des codes), ni le ton, ni les informations que l'agent omet.
- **Le message système est reconstruit sans la session** (elle n'est pas gardée dans les journaux) : un chiffre qui ne vient que de la session peut être signalé à tort.
- **La question des codes** n'est qu'un indicateur : le client peut avoir répondu sans qu'on lui demande, et le résultat est alors juste. Elle ne bloque pas seule. Faut-il la rendre bloquante après relecture ? À décider par Amir.
- **Le relecteur n'est pas indépendant du candidat** s'il est le même agent qui a travaillé sur lui. La relecture doit être écrite avant que le verdict serve à choisir, et rester lisible (le fichier `a-relire.txt` donne le texte et le contexte).
- **Charge de relecture.** Une campagne entière signale des dizaines de conversations (57 sur 3 753 en v9) : il faut les lire toutes, ou le verdict reste « en attente ».

## Mise en oeuvre

`python -m outils.qualite_semantique --journal CHEMIN --sortie DOSSIER` (plusieurs `--journal ETIQUETTE=CHEMIN` pour une campagne en deux séances). Sorties : `rapport.md` (par signal et par tâche, conversations signalées sur le total, identifiants), `rapport.json`, `a-relire.txt`, `relecture.txt` (modèle créé s'il manque, jamais écrasé). Code de sortie : 0 passé, 1 en attente, 2 bloqué. Tests : `charge/tests/test_qualite_semantique.py`.

À valider par Amir : (a) une faute confirmée bloque sans seuil ; (b) la question des codes reste indicateur ; (c) la phrase ajoutée au § 11.
