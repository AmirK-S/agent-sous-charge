# Troisième relecture de la séance de clôture (commit 209857e) par Sol (gpt-6.1-sol, lecture seule), 17/11/2026

NON — le commit 209857e ne garantit ni la conservation de tous les journaux ni le plafond de 6 $.

**P0 restants**

- **Récupération sans budget et sans arrêt garanti** — `pod/louer_vast.py:389–410`. La garde redémarre immédiatement après l’arrêt, même avec le Mac hors ligne. Trois essais peuvent ajouter démarrage, attente SSH et copie d’une heure. Un `TimeoutExpired` de `copier_depuis` sort sans réarrêter l’instance. **Correction :** attendre le retour effectif du Mac, réserver le coût de récupération, imposer une échéance et garantir l’arrêt dans un `finally`, avec protection distante.

- **Deux récupérateurs concurrents** — `pod/louer_vast.py:478` et `pod/essai-h100-mac.sh:359–380`. La garde et le suivi peuvent redémarrer/copier simultanément ; l’un peut détruire pendant la copie de l’autre. La minuterie ajoutée par le suivi ne reçoit plus `MINUTERIE_SANS_COPIE=archiver`, ni les paramètres d’archive. **Correction :** un seul propriétaire de la récupération, verrou partagé et protocole explicite entre tous les gardiens ; conserver partout la règle archive puis arrêt.

- **Archive Mac créée pendant les écritures** — `pod/louer_vast.py:320–323`. Cette voie n’arrête ni la séance ni les processus GPU avant `tar`, ignore son résultat, puis calcule une empreinte même après échec. Une archive incomplète peut ainsi passer la vérification ultérieure (`:415`) et autoriser la destruction. **Correction :** arrêter et vérifier les producteurs, archiver temporairement, contrôler chaque retour, puis publier archive et empreinte atomiquement.

- **Preuve finale périmée acceptée** — `pod/louer_vast.py:274–278`. La seule existence du fichier local autorise la destruction. Une reprise efface le `COPIE_OK` distant (`pod/cloture-26b.sh:95`), mais conserve cette preuve locale : la garde peut détruire de nouveaux journaux. **Correction :** lier la preuve à l’instance, à l’exécution et au manifeste final figé ; l’invalider avant toute reprise.

- **Plafond de trafic non imposé et suppression de données** — `pod/cloture-26b.sh:852–859`. L’élagage final n’empêche pas les copies précédentes de dépasser les 10 Go réservés ; il supprime des captures brutes sans preuve de leur sauvegarde. **Correction :** compter et limiter les octets transférés, préserver tout fichier non confirmé copié, arrêter la production avant saturation.

- **Protection distante tardive** — `pod/louer_vast.py:735–760`. Avant SSH, seule la garde Mac protège la location. Mac déconnecté pendant le démarrage : aucune minuterie distante n’est encore armée. **Correction :** protection installée au démarrage de l’instance, indépendante du premier SSH.

**Non bloquants et état des anciens points**

- Les anciens P0 MPS, contrôle des arrêts et validation nsys sont substantiellement corrigés. L’environnement reste dans le shell principal, la carte bloquée interdit les services suivants, et les traces doivent être exploitables.
- Attribution à MPS reformulée comme hypothèse ; référence U passée à `retenu-*` ; téléchargement figé surveillé.
- `charge/cloture.py:1491–1499` compare encore des genoux potentiellement interrompus et sélectionne la première capture sans filtrer `exploitable`. Publier des bornes et une comparaison à débit identique.
- La réserve de 48 h existe, mais le stockage au-delà reste facturé ; `caffeinate` ne garantit pas l’éveil couvercle fermé. La promesse « perte au pire deux minutes » doit être retirée.
- Relecture statique du diff ; aucun test exécuté, fichier modifié, location ni clé lue.