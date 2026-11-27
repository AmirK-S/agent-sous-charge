# Relecture sémantique de LFM2 entraîné, location 2 (22/11), 0 $ de GPU

Conversations lues : les 720 de la qualité au calme de la location 2 (`~/.cache/agent-sous-charge/seances/sft-lfm2-v2-20261122-1214.finale/seance/atelier/qualite/`, époque 3 `4c21c63e4b1fbbc8`, époque 2 `08083c5cb27bdc65`). Chaque conversation lue par un lecteur Sonnet, chaque faute relue par un contradicteur Opus chargé de la réfuter (workflow `wf_184b2dfb-62f`). Fautes confirmées : `~/.cache/agent-sous-charge/etiquetage-modeles/fautes-confirmees-location2.json`.

## Conclusion

- **Époque 3 : 296/360 réussies et sans faute confirmée** (82 %), contre 224/360 pour la location 1. Le correcteur en compte 318 dans les textes (317 au rapport de la porte) ; 22 réussies cachent une faute.
- **L'époque 3 est meilleure que l'époque 2 à la relecture** (296 contre 284), alors que le correcteur les donne égales (317 et 316). C'est l'époque 3 qu'il faut garder.
- **Non comparable encore au 26B** : le 26B distillé (340 au correcteur) n'a pas été relu de la même façon. Ses 12 lots sont prêts (`lots/g26dist-*`). Sans cette relecture, on ne sait pas si LFM2 est à qualité égale.

| | Location 1 (v1, 1 époque) | Location 2, époque 2 | Location 2, époque 3 |
|---|---|---|---|
| Réussies au correcteur | 272 | 316 | 318 (317 au rapport) |
| Conversations avec faute confirmée | 133 | 72 | 61 |
| Réussies qui cachent une faute | 48 | 32 | 22 |
| **Réussies et sans faute** | **224** | **284** | **296** |

Époque 3, réussies et sans faute par scénario (sur 60) : S1 48, S2 57, S3 47, W1 47, W2 50, W3 47.

## Les fautes de l'époque 3 (98 fautes dans 61 conversations)

Décision fausse 38, procédure manquée 25, fait inventé 20, chiffre faux 10, capacité inventée 4, autre 3. Les motifs qui reviennent, avec un exemple chacun :
- hausse de plafond proposée alors que l'outil rend `hausse_possible` à false, avec un faux motif de refus (`S3-bloquee-01#1328469223`, `S3-anciennete-02#1055124077`) ;
- vol : blocage annoncé, fait après la revue des opérations (`S1-vol-01#285786973`), le défaut déjà présent dans le corpus ;
- fraude : question 7.4.a sur le code jamais posée (`W1-plusieurs-04#280952753`) ;
- vulnérabilité (perte d'emploi, séparation) : plan créé au lieu du transfert 9.2 (`W2-vulnerable-01#4517673`) ;
- bien non reçu : date de livraison promise pas demandée (`W3-horsdelai-02#573289911`), le défaut le plus fréquent du corpus.

## Limites

Un lecteur et un contradicteur par conversation, pas deux lectures indépendantes. Les fautes réfutées ou incertaines ne comptent pas : le chiffre de 296 est donc un plafond haut pour le taux sans faute.
