# Demande de relecture adverse du protocole v4 (pour la session Fable)

Tu es relecteur adverse. On ne te demande pas de corriger l'orthographe. On te demande de trouver ce qui ferait **démolir** cette expérience par un expert, avant qu'on dépense un dollar.

## Le projet en trois lignes
On mesure combien de clients un agent bancaire IA, qui agit par outils MCP sur une base, sert **bien** sur une seule H100. Puis on l'optimise marche par marche, jusqu'au kernel maison, pour une vidéo destinée aux CTO de banques. Les clients sont des robots au comportement connu, comme dans la vidéo « How Many Users Can a $12 Server Handle? ». Budget total : 150 $. Ce qui est déjà figé par Amir : 6 scénarios à parts égales, la H100, les seuils de délai.

## Lis les sources brutes, pas un résumé
- `banc/PROTOCOLE.md` : le protocole à relire.
- `banc/recherche-cas-usage.md` : les scénarios et leurs sources.
- `tickets/G4-utilisateur.md`, `tickets/G6-seuils.md`, `tickets/G9-regles-du-defi.md`, `tickets/R10-methodo-charge-et-stats.md` : les règles déjà tranchées.
- `PRE-ENREGISTREMENT.md` (v3) et `tickets/ADV1-gemini.md`, `ADV2-astra.md`, `ADV3-astra-direct.md` : l'ancien protocole et les trois revues adverses déjà faites. Ne refais pas leur travail. Dis ce que la v4 a perdu ou oublié en simplifiant.
- `outils/modele_capacite.py` et les mesures réelles du 22/10 dans `mesures/p0/` (`charge-mistral-l40s.jsonl`, `repos-mistral-results.json`, 27 Mo : lis-le par script, jamais en entier). Elles montrent ce qui s'est vraiment passé sous charge la dernière fois.
- Le code existant : `mcp_banque/charge.py`, `mcp_banque/serveur.py`, `mcp_banque/traces.py`.
- Les textes de référence à la source, pas de mémoire : les règles de MLPerf Inference (scénarios Server et Interactive), la documentation des métriques de vLLM, l'article et le code de τ²-bench sur les erreurs du client simulé, le dépôt TauIndianBankBench.

## Ta méthode
1. **Pré-mortem.** On est trois mois plus tard. La vidéo est sortie et un ingénieur senior de l'inférence l'a démolie publiquement en dix points. Écris ces dix points.
2. **Comment tricher.** Liste les façons de faire monter le chiffre sans servir mieux les clients : agent muet, robots trop faciles, règlement minuscule, palier choisi au bon moment, cache qui connaît les tâches, référence de départ truquée, et toutes les autres que tu trouves. Pour chacune, dis si le protocole l'attrape, et sinon, la règle la moins chère qui l'attraperait.
3. **Les calculs de coin de table, refaits par script** :
   - la taille d'échantillon d'une fenêtre de 15 minutes, et ce qu'elle permet de voir (délais au p99, pannes à 1 %, baisse de qualité) ;
   - le coût total de la campagne (paliers, répétitions, calme, robots) contre 150 $ ;
   - la cohérence du modèle de capacité avec les mesures du 22/10.
   Donne le code et les chiffres.
4. **La liste de contrôle d'un pro.** Compare le protocole point par point aux règles de MLPerf Inference et aux pratiques de test de charge (omission coordonnée, chauffe, régime stable, générateur qui ne doit pas être le goulot). Signale chaque écart.
5. **Le bon sens paysan.** Qu'est-ce qui va casser bêtement le jour J ? Pense à la variante de H100 louée, au réseau, aux limites de débit de l'API des robots, à la carte qui chauffe, à une version qui change, à l'arrêt automatique oublié, à la donnée perdue.
6. **Les questions ouvertes** (marquées [QUESTION] dans le protocole). Donne ton avis argumenté sur chacune.

## Ce qui prouve que tu as raison
Chaque objection s'appuie sur une source primaire (avec un lien), sur nos données (avec le chiffre recalculé et le code), ou sur un calcul que tu montres. Une objection sans preuve est marquée « intuition » et classée à part.

## Ce que tu rends
Un fichier `banc/RELECTURE-FABLE.md`, en français simple et sans jargon (définis chaque mot technique), qui contient :
1. un résumé de 10 lignes au plus ;
2. un tableau des problèmes trouvés : gravité (bloquant, important, mineur), preuve, correction la moins chère, et coût de la correction en temps et en dollars ;
3. les points du protocole que tu trouves trop lourds et qu'on peut supprimer sans danger ;
4. ton avis sur chaque [QUESTION].

N'écris aucun autre fichier, ne commite rien, ne loue rien et n'appelle aucune API payante.
