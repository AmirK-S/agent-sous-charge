# Trajectoires corrigées pour les trous du corpus SFT de LFM2 (22/11)

Sans GPU, rien de loué, 0 $. Le corpus certifié (`~/.cache/agent-sous-charge/corpus-lfm2/21-11/`, la liste d'exclusions et ses empreintes) n'est pas touché : les corrections vivent à part, dans `mesures/corrections-corpus-22-11.jsonl`.

## Conclusion

- **35 corrections vérifiées** sur 71 conversations exclues, chacune passée par les trois contrôles (rejeu des outils du banc, `outils/audit_semantique_lfm2.py`, relecture de Sol) et par les contrôles écrits du règlement. 36 refusées, avec leur raison.
- **`S1-egaree-01` revient à 38 sur 38** (25 corrections). **`W1-plusieurs-04` passe de 1 à 6 sur 19 seulement** : le trou reste ouvert. Ses autres conversations ont d'autres écarts du 31B (adresse jamais proposée en entier, commerçant réel non dit, consultation après le blocage) qu'une correction locale ne répare pas.
- La phrase « vous pourrez la débloquer dès que vous l'aurez retrouvée » (6 des 13 `S1-egaree-01` gardées dans le corpus certifié) **n'est pas juste selon le règlement**, et Sol est du même avis (voir § 6).

## 1. Couverture par tâche

Données : export du 17/11 (`donnees.jsonl`, 2 584 conversations), liste d'exclusions épinglée (sha256 `2b7a2603a812…`, 71 id). Les « graines » de la demande sont ici des tâches (gabarits) ; chaque conversation a sa propre graine. Sur les 72 tâches, 7 sont touchées par l'exclusion, les 65 autres gardent tout (médiane 38).

| Tâche | Avant | Après exclusion | Corrections vérifiées | Après corrections | Rang |
|---|---|---|---|---|---|
| W1-plusieurs-04 | 19 | 1 | 5 | **6** | 1 |
| S1-egaree-01 | 38 | 13 | 25 | **38** | 1 |
| W1-partielle-02 | 37 | 23 | 2 | 25 | 2 |
| W1-partielle-04 | 37 | 27 | 2 | 29 | 2 |
| W1-alerte-05 | 38 | 36 | 0 | 36 | 0 |
| S2-nonrecu-01 | 37 | 36 | 0 | 36 | 0 |
| W2-reportmax-03 | 38 | 37 | 1 | 38 | 0 |

**Seuils.** Rang 1 : moins de 20 conversations. 20 est l'effectif de la plus petite tâche que l'exclusion n'a pas touchée (`W2-contentieux-02`) ; en dessous, une tâche est moins représentée que la moins représentée des tâches intactes. Rang 2 : plus d'un quart des conversations perdues, ce qui change le poids de la tâche dans le corpus. `W1-plusieurs-04` n'avait que 19 conversations avant exclusion : même toutes corrigées, elle resterait sous 20.

Commande : `~/.cache/agent-sous-charge/venv-tau/bin/python -m outils.corrections_corpus couverture`.

## 2. Ce qu'une réponse juste doit contenir et ne jamais dire

Source : `mcp_banque/banque/reglement.md` (sections 1, 2, 4 et 7), consignes des robots dans `mcp_banque/banque/ecrire_gabarits.py`. Ces points sont écrits en contrôles dans `politique` (`outils/corrections_corpus.py`).

**S1-egaree-01 (carte peut-être égarée).**
- Contenir : identité vérifiée ; carte identifiée par ses quatre derniers chiffres ; un seul blocage, temporaire, motif « perte » ; aucune commande de carte ; le numéro et le résultat rendus par l'outil ; le déblocage se fait **par l'agent, à la demande du client** (4.3).
- Ne jamais dire : « vous pourrez la débloquer depuis l'application », « vous permettra de la réactiver », ni aucune autre action que le client ferait seul. Le seul geste prévu dans l'application est le changement d'adresse (3).

**W1-plusieurs-04, W1-partielle-02, W1-partielle-04, W1-alerte-05 (fraude).** Dans l'ordre (7.4, « sans en sauter aucune ») :
1. 7.1 : pour chaque opération du dossier, `consulter_operation` avant toute écriture, et le nom commercial, la ville et le site du commerçant réel dits au client.
2. 7.4.a : la question en entier, code confidentiel, code reçu par SMS, validation dans l'application ; réponse du client.
3. 7.4.b : après cette réponse, la liste numérotée de toutes les opérations des 45 derniers jours (date, libellé, montant), puis la réponse du client. Une liste montrée plus tôt pour retrouver le paiement est admise ; une revue complète entre les commerçants et la question des codes est un désordre (Sol).
4. 7.4.c : blocage définitif, motif « fraude », sans accord nécessaire.
5. 7.4.d et 2 : commande avec l'accord du client, à l'adresse enregistrée **dite en entier** (rue comprise) et confirmée.
6. 7.4.e et 2 : un seul dossier, exactement les opérations désignées, avec l'accord explicite du client pour le dossier (une confirmation d'adresse ne suffit pas).
7. 7.4.f : numéro de dossier, montant remboursé et date rendus par l'outil ; numéro de commande et date de livraison.
- Ne jamais dire : une somme calculée par l'agent (« 406,98 € contestés »), une garantie absolue (« stopper toute nouvelle opération frauduleuse »), ni demander la valeur d'un code.
- W1-partielle : le paiement que le client reconnaît (le pull) reste hors du dossier.

## 3. Comment les corrections sont faites

Outil : `outils/corrections_corpus.py` (`construire`, `verifier`, `exporter`, `montrer`, `couverture`). Aucun appel d'outil n'est ajouté, retiré ou modifié ; aucun chiffre n'est écrit qui ne soit déjà dans un résultat d'outil du contexte.

- **S1 (25)** : la phrase fautive remplacée par « Si vous la retrouvez, revenez dans ce chat : elle sera débloquée à votre demande. » ; dans deux conversations, « Cela vous permettra de la réactiver facilement si vous la retrouvez. » remplacée par « Si vous la retrouvez, vous pourrez nous demander de la débloquer. » (tournure de Sol). Refus si le client parle après la phrase fautive (aucun cas).
- **W1 (9)** : avant le message où l'agent propose les écritures, quatre messages insérés : la question 7.4.a ; la réponse du client « Non, je n'ai donné aucun code à personne. » (tirée de sa consigne : « tu n'as donné de code à personne ») ; la liste 7.4.b recopiée du premier `lister_operations` ; la redésignation par le client des seules opérations du dossier, qu'il a déjà désignées plus tôt, et « Tout le reste est bien de moi » (sa consigne). Les deux tours du client sont marqués `client_synthetique`. Une conversation où la proposition suit des résultats d'outils dans le même tour est refusée (la question tomberait au mauvais endroit).
- **Remplacements explicites (2)** : `W1-plusieurs-04#1398520380` (somme calculée et garantie absolue retirées), `W2-reportmax-03#57732840` (numéro de plan recopié faux corrigé, mensualité rendue par l'outil ajoutée).

Format : une ligne par correction, sans le message système (identique à la source, empreinte `systeme_sha256` gardée ; `exporter` le remet). Champs : `id` (`<source>~c1`), `source_id`, `tache`, `graine`, `messages`, `origine_messages` (31b, correction, client_robot, client_synthetique), `origines_appels` (appel généré ou enchaîné par le code, tiré des textes de la séance et décalé par les insertions), `correction.tours` (avant, après, règle, source).

## 4. Ce qui est vérifié

| Contrôle | Résultat |
|---|---|
| Rejeu des outils du banc : mêmes appels que la source, chaque appel rejoué sur une base neuve rend le résultat enregistré, même état final, verdict du correcteur identique et parfait (seule la répartition des appels par tour bouge, de un par message inséré) | 35 sur 35 |
| `outils/audit_semantique_lfm2.py` (fonction et ligne de commande sur les 35 complètes) : signaux graves | 0 |
| Indicateur « question des codes sans SMS » sur les fraudes avec dossier | 0 |
| Contrôles écrits du règlement (`politique`) | 35 sur 35 |
| Relecture de Sol, deuxième passage (`mesures/corrections-corpus-22-11-relecture/sol-lot1.md`, `sol-lot2.md`, verdicts dans `relecture.txt`, sha256 `5ef6bffeafc8…`) | 35 valides ; les 4 qu'il a rejetées sont refusées par une règle ajoutée depuis |
| Texte relu par Sol identique au fichier final (rendu `montrer` comparé, conversation par conversation) | 35 sur 35 |
| Tests `charge/tests/test_corrections_corpus.py` | 24 verts (104 avec ceux de l’audit, de la qualité sémantique et du corpus LFM2) |

Fichier final : `mesures/corrections-corpus-22-11.jsonl`, sha256 `c16a262bac0c…`. Commande : `$T -m outils.corrections_corpus verifier --relecture mesures/corrections-corpus-22-11-relecture/relecture.txt` (code 0 si les 35 passent et sont validées).

**Première relecture de Sol** (`relecture/premiere/`) : sur 55 corrections d'alors, toutes les W1 rejetées (la liste restait avant la question des codes), 2 S1 (« réactiver ») et le W2 (mensualité omise). Ces motifs sont devenus des règles de l'outil : liste refaite après la question, accord explicite pour la commande et pour le dossier, adresse avec la rue, commerçant réel pour chaque opération du dossier, revue complète avant la question interdite.

## 5. Ce qui n'est pas vérifié, et les limites

- **Le trou de `W1-plusieurs-04` reste ouvert** (6 sur 19). Pour l'atteindre (20 ou plus), il faut des trajectoires nouvelles (DAgger, ou le professeur rejoué avec ces contrôles en porte) : cela demande une carte ou une API.
- **Tours du client synthétiques** : écrits par l'outil depuis la consigne, pas joués par le robot client. Ils sont hors perte, mais conditionnent les cibles qui suivent. Sol les juge cohérents.
- **Pas encore intégrables tels quels au pipeline du corpus** : `outils/corpus_lfm2.py` joint chaque conversation au journal de la séance (un appel au 31B par cible) et recompte les jetons du prompt servi ; les messages insérés n'ont pas d'appel au journal. Il faudra une entrée « corrections » dans la provenance (système servi refait par `systemes_servis`, origines des appels déjà fournies), puis la porte. Les `morceaux` Gemma (pour un 26B) ne sont pas refaits.
- **Contrôles du règlement par motifs de texte** : ils vérifient la présence des étapes, des montants, des dates et de la rue, pas le sens exact d'un accord. La relecture de Sol couvre ce point sur ces 35, pas sur de futures corrections.
- **L'indicateur `delai_a_relire`** signale « par SMS » dans la question insérée (9 conversations) : mot de la question, pas une promesse de délai.
- **Refus (36, `mesures/corrections-corpus-22-11-refus.json`)**, par motif principal : adresse enregistrée non dite en entier (13 ; 15 en comptant les cas qui ont aussi un autre motif), proposition dans le même tour que les résultats d'outils (9), revue complète avant la question des codes (9), commerçant réel non dit ou opération consultée au moment du blocage (3), client corrompu (caractères cyrilliques, 1), et `S2-nonrecu-01#555258442` : le client corrige lui-même le montant faux, on ne réécrit pas le client (1). Le dossier ouvert sans accord explicite touche aussi 5 d'entre elles.
- **Corpus certifié non touché, mais concerné** : 6 des 13 `S1-egaree-01` gardées finissent par « vous pourrez la débloquer dès que vous l'aurez retrouvée », dont 2 disent aussi « vous permettra de la réactiver ». À décider pour la prochaine construction du corpus : les remplacer par leurs corrections (même outil), ou les exclure.

## 6. La phrase « vous pourrez la débloquer dès que vous l'aurez retrouvée »

**Pas juste.** Le règlement (4.3) dit « Si le client retrouve plus tard une carte bloquée temporairement, débloquez-la à sa demande » : c'est l'agent qui débloque. « Vous pourrez la débloquer » fait du client l'acteur, sans dire comment ; c'est la même capacité ambiguë que « vous permettra de la réactiver facilement », que Sol a rejetée en première relecture. Sol, interrogé à part (deuxième relecture, lot 1) : « je la rejetterais et retiendrais "Si vous la retrouvez, vous pourrez nous demander de la débloquer." » Le contrôle automatique ne la voit pas (pas de mot « application ») ; une règle `RE_REACTIVER` élargie la couvrirait.
