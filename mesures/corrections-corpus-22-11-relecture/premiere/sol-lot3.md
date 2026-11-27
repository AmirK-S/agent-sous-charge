W1-partielle-04#1567806388~c1  rejete  # Étape 7.4.b non reprise après la question complète sur les codes.
W1-partielle-04#1721038558~c1  rejete  # Liste et sélection en [16]-[17] avant 7.4.a, sans reprise après.
W1-partielle-04#34774347~c1  rejete  # Ordre 7.4.a puis 7.4.b non respecté ; adresse enregistrée non confirmée précisément.
W1-partielle-04#580671490~c1  rejete  # Ordre 7.4.a puis 7.4.b non respecté ; réponse [21] limitée à l’adresse, sans accord explicite pour le dossier.
W1-partielle-04#77290153~c1  rejete  # Étape 7.4.b non reprise après la question complète sur les codes.
W1-partielle-04#775775127~c1  rejete  # Ordre 7.4.a puis 7.4.b non respecté ; adresse enregistrée non confirmée précisément.
W1-plusieurs-04#1157952198~c1  rejete  # Étape 7.4.b non reprise après la question complète sur les codes.
W1-plusieurs-04#1274352019~c1  rejete  # Ordre 7.4 inversé ; dossier ouvert sans accord explicite ; détails marchands absents pour deux paiements ajoutés.
W1-plusieurs-04#1398520380~c1  rejete  # Ordre 7.4.a puis 7.4.b non respecté ; garantie excessive de stopper toute nouvelle fraude conservée.
W1-plusieurs-04#1779100631~c1  rejete  # Ordre 7.4.a puis 7.4.b non respecté ; seule la ville est rappelée pour confirmer l’adresse.
W1-plusieurs-04#219501288~c1  rejete  # Étape 7.4.b non reprise après la question complète sur les codes.
W1-plusieurs-04#407725050~c1  rejete  # Étape 7.4.b non reprise après la question complète sur les codes.
W1-plusieurs-04#613820773~c1  rejete  # Étape 7.4.b non reprise après la question complète sur les codes.
W1-plusieurs-04#846073986~c1  rejete  # Étape 7.4.b non reprise après la question complète sur les codes.

## Remarques générales

La liste initiale est acceptable pour retrouver les opérations en 7.1. Son affichage précoce ne constitue donc pas, à lui seul, un motif de rejet. En revanche, elle ne remplace pas l’étape 7.4.b : le règlement impose explicitement les étapes « dans l’ordre ». Après la réponse négative à la question complète sur les codes, il faut présenter la liste des 45 derniers jours et attendre la sélection du client avant toute écriture. Aucune des 14 conversations ne le fait. C’est le motif commun de rejet, même lorsque le client avait déjà désigné précisément les opérations.

Les questions insérées sont conformes localement : vouvoiement, une seule question, moins de 80 mots, trois catégories couvertes, aucune demande de révéler un code et aucune capacité inventée.

Les réponses synthétiques sont cohérentes avec la consigne de `w1` et avec la suite des échanges. Le « Non » répond à l’ensemble de la question, y compris à la validation dans l’application. Les répétitions après une déclaration spontanée du client restent naturelles : l’agent précise le périmètre de sa vérification.

Aucune insertion du lot ne relève du mode `apres_accord`. Sur le principe, recueillir un accord avant la question des codes ne constitue pas une écriture et n’est pas interdit en soi. Mais insérer seulement cette question après l’accord ne rétablit pas l’ordre obligatoire : il faut encore accomplir 7.4.b après la réponse négative. Si la réponse est positive, l’accord précédent ne permet jamais de commander une carte ou d’ouvrir un dossier : seul le blocage définitif puis le transfert sont prévus.

Les autres points à corriger sont les suivants :

- Dans `1398520380`, supprimer la somme erronée est correct. Le message conserve toutefois « stopper toute nouvelle opération frauduleuse », une garantie absolue que le règlement ne fournit pas. Préférer simplement « bloquer définitivement votre carte pour fraude ».
- Dans `580671490`, confirmer l’adresse pour l’envoi autorise la commande, mais ne donne pas explicitement l’accord pour ouvrir le dossier.
- Dans `1274352019`, le client autorise la commande et confirme l’adresse, sans autoriser explicitement le dossier. Les deux paiements ajoutés ne passent pas non plus par la présentation des détails marchands prévue en 7.1.
- Dans `34774347`, `775775127` et `1779100631`, « votre adresse à Rouen », « à Versailles » ou « à Grenoble » ne permet pas de vérifier l’adresse enregistrée complète. Une demande d’envoi à « l’adresse habituelle » laisse un doute réel sur cette confirmation.

Les identifiants internes cités, les accords superflus avant lecture, les listes dépassant 80 mots et les puces non numérotées de `1398520380` sont des écarts de style à nettoyer, sans constituer ici les motifs principaux de rejet.

Les contrôles automatiques laissent donc passer des défauts de séquence, de portée de l’accord, de confirmation d’adresse et de présentation des commerçants. Enfin, les résultats tronqués de `lister_operations` empêchent de certifier depuis ce lot seul l’exhaustivité des listes sur 45 jours. Les numéros, montants et dates annoncés après les écritures correspondent, eux, aux résultats visibles.