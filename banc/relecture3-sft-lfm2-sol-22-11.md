non louable

**BLOQUANT restant**

- **`pod/loueur_outils.py:56-57`, utilisé par `pod/sft-lfm2-mac.sh:45` : destruction faussement confirmée.** Reproduction en mémoire : lecture d’instance vide en HTTP 200, puis liste de contrôle en HTTP 500. `etat_vast` renvoie pourtant « absente ». Le lanceur annonce alors « détruite (vérifié) » et propose de relouer. Si la destruction a échoué, les deux machines peuvent facturer et dépasser le plafond. **Correction :** renvoyer « illisible » si la contre-vérification échoue ou si sa liste est mal formée. Déclarer « absente » seulement sur une preuve explicite. Ajouter ce cas au test.

**Remarques**

- Les deux bloquants de mesure précédents sont levés. Le routeur exclut les réponses 500 et les réponses 200 sans `vllm:`. Vérifié en mémoire.
- **La borne k est correcte pour cette configuration suffix.** Dans la source locale, `suffix_decoding.py:83` limite les propositions à k. `scheduler.py:2508` conserve au moins le premier jeton avant de couper. Sur k + 1 jetons au maximum, au plus k disparaissent. `request_success_total` couvre les motifs de fin.
- L’encadrement contient les cas à 102 et 103 jetons pour 101 pas. Toutefois, `charge/sft_lfm2.py:139-140` arrondit au plus proche. Pour conserver des bornes strictes, arrondir la borne basse vers le bas et la haute vers le haut.
- `pod/sft-lfm2-mac.sh:45` ne garantit pas deux minutes réelles : les appels API s’ajoutent aux pauses. Utiliser une échéance globale.
- Huit tests sans écriture passent, ainsi que les vérifications en mémoire. Suite complète, tests torch et répétition non relancés. Aucun fichier modifié par moi.