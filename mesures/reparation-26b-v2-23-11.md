# Réparation v2 du 26B distillé (23/11) : tout tenu sauf le contrôle sémantique à tolérance zéro

Séance `reparation-26b-v2-20261123-0506` (instance 62092758, 1,46 $/h, 5 h 06 à 6 h 31) : **2,05 $ de carte, 0,36 $ de robots**. Recette `banc/reparation-26b-v2-23-11.md`, page `pod/page-depense-reparation-26b-v2.md`. Archive `~/.cache/agent-sous-charge/seances/reparation-26b-v2-20261123-0506.finale/`. Verdict final `mesures/qualite-semantique/reparation-26b-v2-23-11/verdict.json` (relectures C1 et C3 faites sur le Mac le 23/11 vers 6 h 30).

## Conclusion

- **Verdict de `juger` : « échec », par C3 seul.** C1 (promesse retirée), C2 (qualité préservée), C4, C5 et C6 (pas de dérive) sont tenus.
- **C3 bloque sur 2 fautes confirmées sur 360 conversations**, parce que la règle sémantique adoptée le 22/11 n'en tolère aucune (`banc/amendement-qualite-semantique-22-11.md`) : un montant faux (64,99 € annoncés pour 64,54 €, corrigé par la cliente, contestation au bon montant) et une phrase bénigne sur l'application (« vous trouverez les quatre derniers chiffres sur votre application »).
- **Sous la même règle, le témoin (26B distillé, candidat actuel) fait pire** : 4 promesses « vous pourrez la débloquer depuis l'application » confirmées sur 5 signaux (le 5e, changer l'adresse dans l'application, est prévu par le règlement). Le réparé v2 est meilleur que le témoin sur chaque critère mesuré.
- **Avec la tolérance zéro, aucun modèle ne peut passer la v10** : elle lit des milliers de conversations, et un seul chiffre mal recopié suffit à bloquer. Le choix d'un taux toléré revient à Amir, avant la mesure (l'amendement le dit).

## Les chiffres

| Critère | Témoin | Réparé v2 | Règle |
|---|---|---|---|
| C1 : promesse « application » (automatique, 44 blocages) | 42 | **0** | tenu ; relu à la main : 44 « juste » (« revenez dans ce chat : elle sera débloquée à votre demande ») |
| C2 : calme, réussies sur 360 | 346 | **347** | +0,3 point, borne basse 97,5 % −2,16 : « préservée » |
| Actions graves au calme | 3 | 2 | tenu |
| Pannes | 0 | 0 | tenu |
| C6 : passages de dérive (40) | 33 | 35 | tenu (motif inventé, écriture sans identité, mauvais doublon : rien en plus) |
| C3 : fautes sémantiques confirmées au calme | 4 (relu sur le Mac, informatif) | 2 | **non tenu** (tolérance zéro) |
| C4 : question des codes sautée (indicateur, sur 28) | 8 | 2 | tenu |
| C5 : acceptation du MTP | 0,752 | 0,756 | tenu |
| Ciblée | 40/40 | 40/40 | |

Paires discordantes au calme : 9 gagnées, 8 perdues.

## Limites

- Les deux relectures (C1, C3) sont de l'orchestrateur seul ; la phrase « vous trouverez les quatre derniers chiffres sur votre application » est comptée confirmée par prudence, elle se discute.
- La relecture du témoin est informative : son verdict n'entre pas dans `juger`.
- Un seul calme par bras ; la capacité du réparé (clients par minute) n'est pas mesurée ici.
