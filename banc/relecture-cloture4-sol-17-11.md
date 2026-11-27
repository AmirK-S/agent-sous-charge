# Quatrième relecture de la séance de clôture (commit d054d06) par Sol (gpt-6.1-sol, lecture seule), 17/11/2026

NON — deux P0 restent sur d054d06.

**P0 restants**

- **`charge/pod/fin_machine.sh:112` — destruction possible malgré des producteurs survivants.** L’échec de `arreter_producteurs` produit seulement un avertissement ; l’archive puis l’acceptation de la preuve continuent. Scénario : un producteur bloqué survit au contrôle, reprend et écrit après que `tar` a parcouru son journal. L’archive peut être valide, copiée et prouvée, puis la destruction efface les nouvelles lignes. **Correction :** si l’arrêt vérifié échoue, interdire toute destruction pour cette clôture ; conserver les fichiers et arrêter l’instance. Publier une archive autorisant la destruction seulement après immobilisation vérifiée des producteurs.

- **`charge/pod/copier.py:139`, `:181` et `pod/cloture-26b.sh:153` — les 10 Go réservés ne sont toujours pas imposés.** Un transfert partiellement effectué puis interrompu n’ajoute aucun octet au journal comptable ; même un rsync réussi est oublié si la comparaison suivante échoue. Scénario : plusieurs coupures après transfert de gros journaux changeants consomment le trafic réservé, mais le compteur permet encore les captures et copies suivantes. De plus, le contrôle avant capture ne borne pas sa taille : une capture peut franchir seule la marge restante. Les transferts continuent ensuite, avec dépassement possible des 6 $. **Correction :** comptabiliser aussi les transferts interrompus, imposer une limite effective aux copies et à la production, et réserver explicitement le transfert de l’archive finale. À saturation, conserver les données sur l’instance arrêtée.

**Non bloquants**

- **`pod/recuperer-cloture.sh:36`** : la récupération manuelle ajoute du temps GPU sans calcul du budget restant. Après consommation de la réserve de stockage, elle peut porter le total au-delà de 6 $. Afficher et borner son coût avant redémarrage ; ne pas présenter les 6 $ comme couvrant cette récupération.
- **`charge/pod/fin_machine.sh:23`** : au redémarrage, un ancien PID réattribué à un autre processus peut empêcher le lancement de la minuterie. Vérifier l’identité du processus, pas seulement `kill -0`.

Relecture statique uniquement : aucun fichier modifié, aucune location, aucune clé lue.