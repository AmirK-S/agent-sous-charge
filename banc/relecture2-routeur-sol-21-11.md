## BLOQUANTS

1. **B2 reste ouvert : deux accusés peuvent supprimer des conversations jamais transmises.** [charge/routeur.py:290](<DEPOT>/charge/routeur.py:290), appels lignes 328 et 351.

   L’envoi périodique et `/routeur` peuvent prendre chacun un instantané contenant `[a]`. Le premier accusé retire `a`. Une nouvelle conversation `b` arrive. Le second accusé retire alors `b`, car `acquitter()` supprime un nombre d’éléments en tête, sans vérifier leur identité. `b` reste dans les conversations déjà vues et ne sera jamais remise en attente.

   **Reproduit en mémoire avec les fonctions de l’application :** attente vide, superviseur contenant seulement `a`.

   **Correctif :** retirer uniquement les identifiants effectivement acquittés, par exemple avec un ensemble en attente et `difference_update()`, ou utiliser des positions absolues avec un accusé monotone. Ajouter un test entrelaçant deux transmissions et une nouvelle conversation.

2. **B3 reste partiellement ouvert : les clients du banc simple n’ont aucune escalade vers SIGKILL.** [charge/banc_routeur.py:292](<DEPOT>/charge/banc_routeur.py:292).

   Après `terminate()` et `join(10)`, le nettoyage continue sans vérifier le client. Un client suspendu par SIGSTOP reste vivant : SIGTERM demeure en attente. Il peut ensuite bloquer la sortie de Python, qui attend ses enfants `multiprocessing`.

   Autre trou dans la même garantie : [charge/banc_routeur_reel.py:130](<DEPOT>/charge/banc_routeur_reel.py:130) abandonne les groupes suivants si `arreter_groupe()` lève son `SystemExit` de vérification. Le banc simple peut également sauter le nettoyage des amonts dans ce cas.

   **Correctif :** après le délai, tuer puis attendre et vérifier chaque client. Nettoyer toutes les ressources même lorsqu’un nettoyage échoue, puis signaler les échecs réunis à la fin.

## À AMÉLIORER

- **Les CPU individuels du routeur sont neutralisés par le relevé total.** [charge/sondes.py:312](<DEPOT>/charge/sondes.py:312). La ligne totale met à jour `self.prec` pour chaque enfant. Les lignes individuelles repassent avec le même instant `t` : leur intervalle est nul et leur CPU devient `None`. Calculer les différences une fois, puis les réutiliser. Le relevé des fils reste distinct et permet bien au détecteur de voir un fil saturé.

- **Une fenêtre contenant un relevé intérieur incomplet reste acceptée.** [charge/cloture.py:367](<DEPOT>/charge/cloture.py:367). Seules les deux extrémités sont vérifiées. Reproduit avec trois relevés, dont celui du milieu est incomplet. Pour appliquer la règle annoncée, vérifier tous les relevés de la fenêtre.

- **« Une seconde au plus perdue » est trop affirmatif.** [charge/routeur.py:347](<DEPOT>/charge/routeur.py:347). La seconde d’attente commence après l’échange, qui peut lui-même subir plusieurs secondes de délai. Indiquer une seconde nominale et exposer l’ancienneté du dernier instantané au décès.

Sept tests sans écriture exécutés passent. Aucun double envoi identifié dans le chemin de reprise de connexion. Les performances Linux à 300 appels/s et la comparaison 26B restent à mesurer ; leur absence ne constitue pas ici un bloquant. Aucun fichier modifié.

pas bon pour l'atelier