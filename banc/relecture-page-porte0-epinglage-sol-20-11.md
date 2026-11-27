**BLOQUANTS avant location :**

1. **Conversion insuffisamment contrôlée.** [x30.py:184](charge/x30.py:184) et [recouper_gabarit.py:122](pod/atelier/recouper_gabarit.py:122) ignorent `reponses_identiques`. Reproduction : 40 prompts identiques, **0 réponse identique sur 40**, contrôle accepté. Exiger aussi l’égalité des réponses, qui déterminent le travail de génération.

2. **Journaux potentiellement perdus à l’échéance.** Les candidats sont installés en fond par [installer.sh:154](pod/atelier/installer.sh:154). Après la sortie de l’installateur, ce job peut survivre à la séance ; [fin_machine.sh:76](charge/pod/fin_machine.sh:76) ne cible pas `candidats.pid`. L’archive peut donc être déclarée destructible pendant que des journaux évoluent encore. Arrêter et vérifier ce producteur avant archivage.

3. **Verdict comparatif abusif.** [verdict_porte0](charge/x30.py:2711) peut déclarer « échoue » lorsque le témoin 26B sature lui-même à 535/min. Le dénominateur historique reste inchangé ; le témoin n’invalide rien. Dans ce cas, imposer « indécis » ou mesurer une référence locale exploitable.

4. **Séquence non garantie après erreur.** [porte0-epinglage.sh:23](pod/atelier/porte0-epinglage.sh:23) conserve `c0` mais poursuit même s’il est non nul, notamment après refus du verrou. La seconde grille peut alors être ajoutée prématurément. Exiger le succès et vérifier la clôture des configurations de porte 0 avant l’ajout.

5. **Le plafond total reste conditionnel.** Sans récupération réussie, le disque reste facturé sans échéance finale automatique, explicitement au-delà des 48 h réservées. Les 11,2 $ ne constituent donc pas une borne mécanique définitive. Avec 13,42 $ annoncés, prévoir une résolution bornée préservant les journaux, ou reconnaître explicitement cet engagement résiduel.

**Améliorations bon marché :**

- Corriger les commandes [§ 6](pod/page-depense-porte0-epinglage.md:185) : sous zsh, `$SM` est traité comme un nom d’exécutable unique. Utiliser une fonction ou un tableau.
- Retirer « BF16 borne basse » et « a fortiori en FP8 » : aucun gain minimal de quantification n’est garanti ; la règle ×1,4 reste une hypothèse exploratoire.
- Borner aussi la conversion par un délai et actualiser les 110 Go descendants réservés avec les candidats.
- Aucun chemin Gemma cassé identifié à la lecture : tokenizer conservé dans la fusion, lancement et rejeu distingués des candidats.
- Vérification : 12 tests sans écriture passent, syntaxe shell valide. Deux autres tests exigent des fichiers temporaires interdits ici ; les trois répétitions complètes restent à établir sur le commit lancé.

**non louable**