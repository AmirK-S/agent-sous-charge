# Étiquetage complet du corpus v2 (22/11), 0 $ de GPU

Corpus lu : `~/.cache/agent-sous-charge/corpus-lfm2/v2-22-11/source.jsonl` (2 548 conversations du professeur 31B, toutes jugées parfaites par le correcteur du banc, sha 723d017a89f1…). C'est le corpus de la location 2.

## Conclusion

- **200 conversations sur 2 548 (7,8 %) signalées par au moins un lecteur. 62 jugées graves par les deux lecteurs, 45 par un seul.** Le correcteur les a toutes validées : il ne lit que l'état final.
- **Deux défauts viennent du banc, pas du modèle :**
  - `consulter_operation` rend `credit_provisoire_possible` calculé sur le **montant entier** de l'opération (`mcp_banque/banque/outils.py:274`), alors que le règlement 8.4 parle du **seul montant contesté**. En montant incorrect (55 € contestés sur 157 €), l'agent répète « pas de crédit provisoire » ; `ouvrir_contestation` applique ensuite la bonne règle, l'état final passe. Environ 24 conversations W3.
  - Des messages du client simulé contiennent du raisonnement parasite ou sont vides (`S1-identite-02#537445681`, `S1-vol-03#1771998613`, `S1-vol-03#1166723930`).
- **W3 (litiges) concentre les fautes : 78 signalées.** C'est aussi le pire scénario de LFM2 entraîné (39/60). Lien probable, non prouvé.
- **Les appels de consultation enchaînés après `verifier_identite` ne sont pas des fautes** : ils sont posés par le code (variante « calcule ») et retirés des cibles d'entraînement (`outils/corpus_lfm2.py:273`, `sans_enchaines`). Les premiers lots les avaient signalés ; tous ces signalements sont retirés du décompte.

## Méthode

1. Lots de 40 conversations (règlement commun lu une fois, bloc session et messages numérotés) : `~/.cache/agent-sous-charge/etiquetage-v2/lots/`, consigne `CONSIGNE.md`.
2. **Passe A**, Sonnet, un agent par scénario : 2 548 conversations. **Passe B**, Opus, indépendante (sans lire A) : 2 296 (S2 arrêté à 3 lots sur 12, à 13 h, pour réduire l'usage ; A n'y trouvait rien).
3. Croisement par script (`croisement.json` dans le même dossier), signalements `appel_suspect` retirés.

## Accord des deux passes (2 296 conversations lues deux fois)

| A \ B | ok | douteux | grave |
|---|---|---|---|
| ok | 2 096 | 48 | 39 |
| douteux | 6 | 39 | 1 |
| grave | 0 | 5 | 62 |

Opus est plus sévère que Sonnet (39 graves vus seulement par B). Aucune conversation grave pour A n'est jugée correcte par B.

## Les fautes qui reviennent

| Scénario | Faute | Cas | Règle |
|---|---|---|---|
| S1 | Mot portugais dans un message (« algumaune », « alguma ») | 16, graves aux deux | français correct |
| S1 | Carte volée : blocage annoncé, fait après la revue des opérations | ≈ 27, douteux | 2 |
| W3 | Date de livraison promise jamais demandée (bien non reçu) | ≈ 50 (B), 22 (A) | 8.2.a, 8.2.c |
| W3 | « Pas de crédit provisoire » ou « supérieur à 150 € » à tort | ≈ 24 | 8.4, champ trompeur de l'outil |
| W2 | « C'est tout à fait possible » avant lecture, puis refus (aménagement de moins de 12 mois) | 11 | 9.2 |
| W2 | Étalement proposé à une cliente en séparation (vulnérabilité) | 1 | 9.2 |
| W1 | Adresse non confirmée avant `commander_carte` | ≈ 9 | 7.4.d, 4.4 |
| W1 | « Code confidentiel » dit pour un code SMS | 6 | 7.4.a |
| S3 | 4 000 € annoncés au lieu de 6 500 € demandés, corrigé ensuite | 1 | 1 |

## Ce que ça change

- **Corpus v3** : retirer ou corriger les 62 graves aux deux et relire les 45 graves d'un seul côté. Corriger ou retirer les conversations avec un mot portugais et le texte parasite du client.
- **Le champ `credit_provisoire_possible`** : le corriger rendrait le banc juste, mais changerait la mesure entre la v9 et la v10. **Décision à prendre avant la v10, pas en passant.**
- **Limites** : les lecteurs Sonnet ont lu une partie des lots répétitifs en version condensée, contrôlée par script (montants, identifiants) ; Opus a confié des lots W3 à des sous-agents Opus. Un lecteur peut manquer une faute ; deux lecteurs d'accord rendent les graves solides, les douteux restent à trancher.
