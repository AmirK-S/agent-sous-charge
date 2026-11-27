# Corpus v2 de LFM2 : relecture de remplacement (22/11, vers 7 h 45)

> Sol (Codex) n'a pas pu faire sa 2e passe : quota épuisé jusqu'à 17 h 48 (message de l'outil vers 7 h 36). Relecture
> faite à sa place par un agent Opus indépendant, en lecture seule, sur la même demande, après la correction du bloquant
> de la 1re passe de Sol (`banc/relecture-corpus-v2-sol-22-11.md`) et la chaîne complète (porte alors 136/136). Texte de
> l'agent recopié ci-dessous ; deux de ses remarques ont été reprises ensuite (porte 137/137, voir
> `mesures/corpus-lfm2-v2-22-11.md` § 7).

Aucun bloquant : la porte du v2 tient. Je n'ai rien modifié, rien écrit dans le dossier.

**Bloquants**

Aucun. Le bloquant de la première relecture de Sol est corrigé. La porte relit maintenant l'origine cible par cible
(`outils/corpus_lfm2_v2.py`, `constater_origines`), et un test de permutation qui garde les totaux existe
(`charge/tests/test_corpus_lfm2_v2.py`). Les 25 tests passent.

**Ce que j'ai vérifié moi-même, par un script à part**

- Base du v2. Les 2 507 conversations `31b` du v2 sont identiques octet pour octet au v1, en dehors des deux champs
  ajoutés, et dans le même ordre. Les 6 conversations corrigées sont à la place de leur source.
- Corrections. Les messages des 41 corrections sont ceux des deux fichiers épinglés (empreintes `c16a262b…` et
  `68a6788c…` recalculées). Seuls des messages de l'assistant sont remplacés ou insérés, aucun appel d'outil n'est
  changé, aucune insertion de l'agent ne porte d'appel.
- Origine des cibles. Recalculée par une autre méthode : comparaison directe des messages corrigés avec ceux de
  l'export, sans les tours. Je trouve exactement les `cibles_origine` de `source.jsonl`, puis les `origines_cibles` des
  séquences de `corpus.jsonl`. Résultat : 0 écart sur les 2 548 conversations, soit 13 656 / 36 / 55 cibles et
  730 126 / 2 189 / 4 747 jetons.
- Manifeste. Il concorde avec la source : 2 548 lignes, empreintes et origines justes.

**Réponses aux questions**

1. La porte prouve ce qu'elle dit. Construction et rejeu du v1 sont bien appliqués aux corrections : jointure par la
   source refaite, `cibles_journal` = appels du journal + insertions de l'agent, `rejeu_source_parfaite` 2 548 sur
   2 548. La provenance (5 h 39) a tourné avant la dernière modification du code (5 h 49), mais la reprise du code
   final dans `v2-22-11-verif` donne un `provenance.json` identique en entier. La fonction `construire` du code final
   est identique à celle qui tournait à 5 h 45. La porte (7 h 34) a tourné sur le code final.
2. Le v1 est strictement identique. `git diff master` est vide sur `outils/corpus_lfm2.py`, ses tests, son manifeste,
   la liste d'exclusions et `outils/corrections_corpus.py`. Les empreintes recalculées sont les bonnes : corpus
   `f4ba6191a136…`, source `a0acf2c82e5b…`, relus `0581fbc7664d…`. Sa porte est toujours à 113/113 et ses fichiers
   datent de 1 h 06. Seul `corpus.jsonl.xz` (5 h 18) a été ajouté à côté, sans toucher le reste.
3. Corriger plutôt qu'exclure est juste. La faute tient en une phrase, rien ne dépend d'elle dans la suite, et
   l'exclusion ferait perdre 6 des 13 `S1-egaree-01`. Les 8 remplacements sont conformes au règlement 4.3 (l'agent
   débloque, à la demande du client, sans commander de carte), y compris la forme avec « sans commander de nouvelle
   carte ».
4. Le détecteur couvre ce qu'il faut sur ce corpus. Une recherche plus large dans la source du v2 (débloqu, réactiv,
   lever le blocage, suffira, n'aurez qu'à, réversible, et toutes les formes « vous pourrez / pouvez ») ne trouve plus
   aucune promesse fausse. Il manque encore des tournures comme « il vous suffira de la débloquer », « vous n'aurez
   qu'à… » ou « lever le blocage » : absentes du corpus actuel, donc pas bloquant. Garder « vous pourrez commander votre
   nouvelle carte » après le changement d'adresse est juste (4.4).
5. Les chiffres du rapport sont ceux des fichiers d'étapes (les quatre fichiers recopiés sont identiques à ceux du
   cache) : 2 548 conversations, 5 021 séquences, 13 747 cibles, 737 062 jetons supervisés, 9 852 jetons au plus,
   385 séquences longues ; écarts avec le v1 +35, +70, +228, +15 081 et +540 398 ; jetons par scénario et les cinq
   tâches du tableau ; découpage de la porte 22 + 57 + 18 + 16 + 23 = 136 ; détail des contrôles du v2 : 42, 82, 114,
   167, 210 et 7 569.

**Remarques non bloquantes**

- La porte refait l'origine attendue avec la même fonction que la provenance (`origines_cibles`) : une faute dans cette
  fonction passerait deux fois. La comparaison directe avec l'export (0 écart) couvre ce risque aujourd'hui.
- La porte ne recompare pas elle-même les conversations `31b` du v2 à la source épinglée du v1 (fait à part : 0 écart).
  *Repris ensuite : contrôle `v2.base_v1_fichier`.*
- L'origine d'une conversation n'est pas bornée aux valeurs permises dans `constater_origines`. *Repris ensuite.*
- Les étapes n'enregistrent pas l'empreinte de `corpus_lfm2_v2.py` ni de `corrections_corpus.py`.
- Dans `S1-egaree-01#345935364~c1`, la même phrase de remplacement apparaît deux fois (messages 9 et 13) : correct,
  juste répétitif.

VERDICT : porte valide
