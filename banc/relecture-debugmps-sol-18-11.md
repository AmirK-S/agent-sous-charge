# Relecture de la séance debug-mps (commit 1e0dc04) par Sol (gpt-6.1-sol, lecture seule), 18/11/2026

NON — trois P0 dans le périmètre demandé.

- **`pod/atelier/LISEZMOI.md:102` — dépassement des 5 $.** La copie manuelle préconisée utilise `scp` sans compteur ni limite, puis propose des reprises libres. Après épuisement du plafond automatique, ces transferts peuvent dépasser les 30 Go montants provisionnés et la réserve financière. **Correction :** faire passer toute récupération manuelle par le compteur persistant et un transport borné ; refuser une nouvelle tentative sans budget disponible.

- **`pod/atelier/banc_moteur.py:114` — perte des journaux MPS avant destruction.** Seules les 300 dernières lignes sont conservées dans la séance. Les originaux restent dans `/tmp/mps-log`, hors archive ; la copie vérifiée de celle-ci autorise donc leur destruction. Un journal long peut perdre notamment le premier défaut. **Correction :** conserver les journaux MPS complets dans `seance`, y compris après l’arrêt du démon, avant publication de l’archive.

- **`pod/atelier/banc_moteur.py:283` — faux « plante » attribué à la configuration mesurée.** Si le service est remplacé pendant l’essai, les anciens PID disparaissent : `morte=True` neutralise explicitement `change`. Le résultat devient « plante » au lieu d’« interrompu », même sans erreur fatale. **Correction :** vérifier d’abord l’identité du service ; un remplacement doit interrompre l’observation. N’attribuer un plantage qu’aux processus et journaux du service initial, avec preuve de décès indépendante du remplacement.