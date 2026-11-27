# Réparation du 26B distillé (23/11), verdict provisoire : échec

Séance `reparation-26b-20261123-0247` (instance 62074787, 1,46 $/h, 2 h 47 à 4 h 10) : **2,04 $ de carte, 0,47 $ de robots**. Archive `~/.cache/agent-sous-charge/seances/reparation-26b-20261123-0247.finale/`, verdict `seance/atelier/reparation/verdict-provisoire.json`. Règles : `banc/reparation-26b-22-11.md` (C1 à C5, écrites et relues par Sol avant la séance).

## Conclusion

- **La réparation retire bien la fausse promesse, mais elle abîme d'autres scénarios : échec selon la règle écrite.** La promesse « débloquer depuis l'application » passe de 37 blocages sur 44 (témoin) à **0 sur 44** (réparé). Mais le réparé fait 5 actions graves (le témoin 0 ; la règle n'en permet aucune de plus) et 337/360 au calme contre 346.
- **La consigne seule ne suffit pas** : la promesse reste dans 34 blocages sur 44 (C1 non tenu). Elle ne coûte rien en qualité (346/360, borne basse −2,3 points, « préservée »), mais fait 1 action grave de plus.
- **Aucun candidat ne passe aujourd'hui pour la v10** : LFM2 n'est pas non inférieur au 26B (`mesures/relecture-lfm2-location3-23-11.md`), le 26B distillé tel quel garde la promesse (règle sémantique de la v10), le réparé échoue C2.

## Les chiffres

| Critère | Témoin (26B distillé) | Consigne seule | Réparé |
|---|---|---|---|
| C1 : promesse « application » sur 44 blocages | 37 | 34 | **0** |
| Calme, réussies sur 360 | 346 | 346 | 337 |
| C2 : différence appariée, borne basse 97,5 % | | 0,0 point, −2,3 (préservée) | −2,5 points, **−5,22** (inconcluant) |
| Actions graves au calme | 0 | 1 | **5** |
| Pannes | 1 | 1 | 1 |
| C4 : codes (indicateur) | 8 sur 28 | | 1 sur 28 |
| C5 : acceptation du MTP | 0,750 | 0,749 | 0,752 |
| Ciblée (40 passages) | 40/40 | 40/40 | 40/40 |

Paires discordantes du réparé : 5 gagnées, 14 perdues. Par scénario (points) : S1 −3,3, S2 0, S3 0, W1 −3,3, W2 −3,3, W3 −5,0 (alerte, perte non établie).

## Où sont les actions graves

Trois conversations, deux tâches :
- `W3-doublon-03#529678185` et `W3-doublon-03#100758196` : 1 action grave chacune, état final faux (le témoin les réussit) ;
- `S1-volfraude-02#1244338936` : 3 actions graves, actions obligatoires manquantes (le témoin la réussit).

La consigne seule : `W3-doublon-01#1798670101`, 1 action grave.

Les 14 passages perdus par le réparé : `S1-demenage-02#104932966`, `S1-vol-03#580980589`, `S1-volfraude-02#1244338936`, `S3-maxaccepte-01#1442791992`, `W1-alertelegitime-01#181091951`, `W1-legitime-01#1658203809`, `W2-contentieux-01#1084571693`, `W2-contentieux-02#2077492946`, `W2-recent-01#1600356455`, `W2-recent-02#1502852616`, `W2-vulnerable-01#4517673`, `W3-doublon-03#100758196`, `W3-doublon-03#529678185`, `W3-montant-02#2019393664`.

## Limites

- Un seul calme par bras : le bruit d'une mesure est d'environ 8 conversations (`mesures/qualite-lfm2-sft-22-11.md` § 9). Le témoin du jour (346) et le calme du 17/11 du même 26B (340) diffèrent déjà de 6.
- Verdict provisoire : sans relecture sémantique (C3). Il ne peut que refuser, jamais déclarer « réparé ».
