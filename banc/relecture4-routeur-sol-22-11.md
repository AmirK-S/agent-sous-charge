**Pas encore bon pour l’atelier : un blocage dans H11Borne.**

- **Bloquant — en-têtes sans borne réelle** (`routeur.py:166`). `super().data_received()` annule le minuteur à chaque paquet, puis tu le réarmes : un octet régulier suffit à garder un en-tête incomplet indéfiniment. Autre trou : un en-tête partiel déjà reçu en pipeline hérite du keepalive après la réponse précédente, donc **120 s au lieu de 60 s** par défaut. Deux cas reproduits avec uvicorn 0.38.0. Il faut une échéance conservée et gérer aussi la reprise du pipeline.

- **Non bloquant pour les completions — `/tokenize` échappe au délai** (`routeur.py:361`). Son `await requete.body()` reste illimité ; H11Borne désarme son minuteur dès que les en-têtes sont complets.

- **Non bloquant — tests trop optimistes** (`test_routeur_22_11.py:303`). Le client « qui ne lit pas » reçoit une réponse minuscule, puis le test lit : aucune saturation des tampons ni contre-pression vérifiée. Manquent aussi keepalive réutilisé, pipeline, SSE dépassant les délais et validation Linux à six processus.

- **Non bloquant — fragilités des tests.** À la ligne 228, comparer les dossiers à une liste prise **après démarrage** ne détecte pas le dossier du routeur resté présent. Les ports libres puis relâchés et les seuils de latence fixes peuvent aussi produire des échecs intermittents.

**Le reste paraît correct à la lecture** : sonde conditionnée par `--mesures`, instantanés et registre cohérents ; délai du corps limité à sa lecture, 408 avec fermeture ; aucun minuteur ajouté pendant une réponse SSE active. Le chargement par nom et l’environnement fonctionnent avec le chemin multiprocessus.

Suite complète non exécutée dans cet environnement en lecture seule. **Corriger H11Borne avant l’atelier.**