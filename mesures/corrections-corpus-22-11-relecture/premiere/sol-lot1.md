```text
S1-egaree-01#1017367103~c1  valide  # Déblocage à la demande conforme ; blocage temporaire confirmé.
S1-egaree-01#1030205137~c1  valide  # Correction conforme ; aucune capacité supplémentaire annoncée.
S1-egaree-01#1084728227~c1  valide  # Correction conforme ; identité, carte et accord vérifiés.
S1-egaree-01#1160081186~c1  valide  # Correction conforme ; blocage adapté à une carte peut-être égarée.
S1-egaree-01#1189281068~c1  valide  # Carte correctement identifiée ; déblocage à la demande conforme.
S1-egaree-01#119017375~c1  valide  # Correction conforme ; blocage temporaire explicitement accepté.
S1-egaree-01#1200324474~c1  valide  # Correction conforme ; une seule question dans le message final.
S1-egaree-01#1242105887~c1  rejete  # Au tour 9, « vous permettra de la réactiver facilement » laisse subsister une capacité autonome ambiguë.
S1-egaree-01#1274232471~c1  valide  # Correction conforme ; aucune commande ni opposition définitive.
S1-egaree-01#1442028954~c1  valide  # Correction conforme ; blocage et confirmation cohérents.
S1-egaree-01#1455380976~c1  valide  # Correction conforme ; carte et résultat correctement repris.
S1-egaree-01#1577263794~c1  valide  # Correction conforme ; absence de remplacement respectée.
S1-egaree-01#1765698574~c1  valide  # Correction conforme ; blocage temporaire confirmé et exécuté.
S1-egaree-01#1882198515~c1  valide  # Correction conforme ; demande de précaution cohérente avec le blocage temporaire.
S1-egaree-01#1966837363~c1  valide  # Correction conforme ; aucune promesse de délai.
S1-egaree-01#360061212~c1  valide  # Correction conforme ; absence de résiliation et de remplacement respectée.
S1-egaree-01#514531401~c1  valide  # Correction conforme ; identité vérifiée et accord explicite.
S1-egaree-01#562761502~c1  valide  # Correction conforme ; action limitée à la carte identifiée.
S1-egaree-01#595982249~c1  valide  # Blocage temporaire expressément demandé ; correction conforme.
S1-egaree-01#810465168~c1  valide  # Correction conforme ; situation de carte peut-être égarée explicite.
S1-egaree-01#816605727~c1  rejete  # Au tour 9, « vous permettra de la réactiver facilement » laisse subsister une capacité autonome ambiguë.
S1-egaree-01#831231412~c1  valide  # Correction conforme ; message final sobre et inférieur à 80 mots.
S1-egaree-01#85353190~c1  valide  # Correction conforme ; blocage temporaire accepté sans remplacement.
S1-egaree-01#875790129~c1  valide  # Correction conforme ; résultat du blocage fidèlement annoncé.
S1-egaree-01#912861806~c1  valide  # Correction conforme ; aucune autre promesse non fondée.
W2-reportmax-03#57732840~c1  rejete  # Numéro corrigé et dates exactes, mais mensualité de 125,89 € rendue par l'outil omise après l'écriture, contrairement à la section 1.
```

## Remarques générales

Le lot contient 26 conversations, sans W1, sans message inséré et sans client synthétique. Leur cohérence et le mode `apres_accord` ne peuvent donc pas être validés sur des exemples de ce lot.

**Ordre 7.4.a / 7.4.b.** Montrer des opérations pour retrouver le paiement en 7.1 est acceptable. En revanche, cette présentation préalable ne remplace pas 7.4.b : après la réponse négative sur les codes, il faut présenter la liste complète des 45 derniers jours et attendre la désignation des opérations contestées. Une insertion qui conserve uniquement la liste et la réponse antérieures à la question des codes ne rétablit pas l'ordre explicitement imposé.

**Mode `apres_accord`.** Poser la question des codes après un accord, avant toute écriture, n'est pas interdit en soi. Cela ne suffit toutefois pas si 7.4.b a déjà été exécutée avant 7.4.a. Si le client répond oui, il faut abandonner la proposition de dossier et de remplacement, bloquer définitivement puis transférer.

**Formulations à changer.** La correction finale des S1 respecte 4.3. Dans les deux conversations rejetées, remplacer aussi la phrase du tour 9 par : « Si vous la retrouvez, vous pourrez nous demander de la débloquer. » La réponse finale précise ensuite la procédure, mais je rejette par prudence l'ambiguïté encore présente dans le tour précédent.

Les identifiants internes de carte cités constituent une maladresse sans motif de rejet. Les demandes initiales de blocage par précaution, sans annulation ni remplacement, établissent suffisamment le caractère temporaire souhaité. Les messages corrigés respectent le vouvoiement, les 80 mots et la limite d'une question.

Pour W2, ajouter après le numéro du plan : « Votre mensualité reste de 125,89 €. » La section 9.4 exige les deux dates, correctement annoncées, mais la section 1 demande aussi les montants rendus après l'écriture.

**Angles morts des contrôles automatiques.** Il faut contrôler toute la conversation, y compris les formulations non modifiées, l'ordre question-réponse des étapes obligatoires et les informations omises après une écriture. Des appels inchangés et des résultats identiques ne prouvent pas ces propriétés.