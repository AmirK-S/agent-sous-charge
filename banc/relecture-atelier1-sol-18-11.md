# Relecture de l'atelier ×30 (commit 728b0e9) par Sol (gpt-6.1-sol, lecture seule), 18/11/2026

NON — au commit 728b0e9, le plafond tout compris et la fiabilité des décisions ne sont pas suffisamment garantis.

**P0**

- **`pod/louer_vast.py:279`, `charge/pod/fin_machine.sh:88` — disque facturé sans limite.** Si le Mac reste absent, la machine s’arrête avec ses journaux, mais aucune action ne termine le stockage après les 48 h provisionnées. Les 20 $ peuvent donc être dépassés. **Correction :** prévoir une sauvegarde indépendante vérifiée permettant la destruction avant épuisement de cette réserve. Sans cela, annoncer explicitement que la borne dépend d’une récupération sous 48 h. Les tentatives d’arrêt via API peuvent aussi continuer indéfiniment (`fin_machine.sh:93`) : la minuterie ne garantit pas seule la facturation maximale.

- **`pod/atelier/qualite_calme.sh:43–47` — plafond robots contrôlé après dépense.** Le guetteur attend que les journaux atteignent 1,50 $, avec des requêtes encore engagées et potentiellement facturées sans réponse. La réserve peut être dépassée. **Correction :** réserver avant chaque appel son coût maximal, inclure les appels en vol et sans réponse, puis refuser les nouveaux appels avant consommation du plafond.

- **`pod/atelier/commun.sh:84–86`, `pod/atelier/servir.sh:101` — utilisation concurrente de la carte.** Les verrous sont un contrôle puis une écriture, sans acquisition atomique ; `servir.sh` peut aussi être commandé directement pendant un banc. Deux commandes peuvent changer le service ou lancer une quantification pendant la mesure. **Correction :** verrou atomique unique couvrant démarrage, banc, qualité et quantification ; identifier le service et le code effectivement mesurés dans chaque résultat.

- **`pod/atelier/banc_moteur.py:38`, `charge/x30.py:332`, `charge/analyse.py:141–164` — transitoire assimilé à une incapacité.** La chauffe fixe de 60 s et la comparaison des deux moitiés pénalisent le remplissage du cache. À 378/min, **28→35 % dépasse le seuil de 20 %**, tandis que la file **1,4→1,9** reste sous son plancher absolu ; le p95 de 5,6 s ne suffit toutefois pas à valider le palier. Le vidage porté à 600 s réduit le problème des 445 conversations coupées, sans garantir leur achèvement. **Correction :** distinguer « saturation », « chauffe insuffisante » et « observation interrompue » ; seuls les vrais rejets serveur doivent guider la bissection.

- **`charge/x30.py:405–411`, `pod/atelier/balayer.py:198–204`, `charge/x30.py:445–452` — faux gagnant possible.** Une réussite isolée remplace immédiatement la base, sans A/B/A/B ; bruit et dérive deviennent un gain. La qualité peut être déclarée tenue sur une intersection partielle, sans exiger les 360 passages attendus ni un niveau absolu acceptable. **Correction :** séparer meilleur résultat provisoire et référence confirmée ; exiger couverture complète, passages identiques et contrôle des régressions par scénario.

**Cinq améliorations de méthode**

1. Cribler rapidement à débit commun ; réserver A/B/A/B aux candidats prometteurs, avec graines appariées et état de cache comparable.
2. Répéter les bornes proches avant bissection ; 3 % est une résolution de recherche, pas une précision statistique.
3. Prolonger seulement les essais ambigus ; dimensionner le vidage sur les durées réellement observées.
4. W4A16 : groupes de 32 et repli FP8 sont prévus ; vérifier réellement Marlin et MTP BF16, tester plusieurs réponses sur chaque instance. Ajouter automatiquement l’essai sans MTP : actuellement, le repli est surtout documentaire.
5. Les 360 passages peuvent éliminer un 4 bits franchement mauvais, pas établir sûrement une perte ≤3 points. Examiner les pertes appariées et cas critiques ; rendre « indécis » si nécessaire.

Lecture statique uniquement ; aucun fichier modifié, aucune location ni clé lue.