**Le bloquant temporel n’est pas entièrement levé : trois chemins permettent encore de dépasser le temps admis ou de retarder la fermeture.** Le verdict avec témoin non validé et la présentation de l’engagement financier sont corrigés. Aucun fichier modifié.

1. **BLOQUANT : les durées d’admission restent inférieures aux durées autorisées par le banc.**  
   [balayer.py:282](pod/atelier/balayer.py#L282), [balayer.py:761](pod/atelier/balayer.py#L761), [banc_moteur.py:42](pod/atelier/banc_moteur.py#L42).

   **Preuve :** `essai_min: 14` réserve 840 secondes, mais le premier passage autorise 300 secondes de chauffe, 150 de fenêtre et 600 de vidage, soit **17 min 30**, avant les contrôles. Le rejeu réserve 19 min 36, contre **23 min 45** avec chauffe 600, fenêtre 225 et vidage 600. Le vidage peut même monter à 1 200 secondes selon les observations (`charge/x30.py:1111`). Ces phases sont bien successives (`charge/moteur.py:264`, `:276`, `:295`).

   **Correction :** calculer l’admission depuis les durées effectivement transmises au banc, vidage et contrôles compris, ou borner explicitement ces durées pour respecter l’enveloppe annoncée. Recalculer ensuite les pires du budget. Les deux rejeux sont désormais comptés, mais leurs 20 minutes ne couvrent pas tous les chemins autorisés.

2. **BLOQUANT : un redémarrage dans `jouer_config` échappe à la réserve du service neuf.**  
   [balayer.py:713](pod/atelier/balayer.py#L713), [balayer.py:761](pod/atelier/balayer.py#L761), [balayer.py:765](pod/atelier/balayer.py#L765).

   **Preuve :** après une observation interrompue avec départ non propre, `ARRETE_APRES` fournit l’identité du service arrêté. Le contrôle réserve seulement l’essai, puis `servir_pour()` redémarre le service, sans nouveau contrôle avant `essai()`.

   Simulation en mémoire : **20 minutes avant fermeture**, redémarrage simulé de 10 minutes, puis admission d’un essai ordinaire prévu pour 14 minutes alors qu’il n’en reste que **10**. Le contrôle de `_tourner` ne protège pas ce rejeu interne.

   **Correction :** décider du prochain passage avant tout démarrage, réserver service neuf plus essai lorsqu’un redémarrage est nécessaire, puis revérifier le temps après le service. Tester avec une horloge qui avance pendant le démarrage.

3. **BLOQUANT : une sortie « temps » lance encore un témoin de clôture.**  
   [balayer.py:853](pod/atelier/balayer.py#L853), [balayer.py:388](pod/atelier/balayer.py#L388), [lfm2-instances.yaml:56](pod/atelier/grilles/lfm2-instances.yaml#L56).

   **Preuve :** `cloture: si_temps` signifie encore qu’après `_tourner() == "temps"`, `tourner()` appelle `jouer_temoin("cloture")`, même sans `--cloture`. Reproduction en mémoire : cet appel a bien lieu. Le témoin est également accepté avec **16 minutes jusqu’à `fin_seance`**, soit seulement **11 minutes avant fermeture**, car son admission utilise toujours `reste_s()`.

   Le script ne reçoit donc pas immédiatement la main pour écrire le bilan et `FERMER`. Ce témoin supplémentaire n’est pas budgété et contredit « ni témoin de clôture ».

   **Correction :** représenter explicitement l’absence de témoin de clôture pour cette grille. Pour les autres grilles, conserver leur politique de clôture mais contrôler son admission jusqu’à la fermeture réelle, avec une durée adaptée.

4. **À CORRIGER : le bilan ne conserve pas toujours l’état et la raison promis.**  
   [porte0_close.py:46](charge/porte0_close.py#L46), [porte0_close.py:50](charge/porte0_close.py#L50), [balayer.py:928](pod/atelier/balayer.py#L928).

   **Preuve :** dès qu’un candidat possède un verdict, sa ligne ignore `etat` et `raison`. Un essai ambigu suivi d’un rejeu refusé faute de temps affiche donc seulement `indecis`. Un refus de service est enregistré comme `refuse`, mais son motif reste dans le journal. Une configuration jamais atteinte reçoit le libellé générique « temps ou arrêt ».

   **Correction :** persister le motif de sortie, puis afficher systématiquement état, raison et verdict éventuel. Distinguer une configuration jamais jouée d’une recherche commencée puis interrompue.

5. **REMARQUE : l’effet sur les autres grilles est limité, mais la protection reste partielle.**  
   [balayer.py:924](pod/atelier/balayer.py#L924), [balayer.py:729](pod/atelier/balayer.py#L729), [balayer.py:888](pod/atelier/balayer.py#L888).

   Les 18 grilles se chargent correctement. Les configurations ordinaires perdent désormais cinq minutes disponibles, conformément à l’échéance réelle. Le plafond épinglé passe par sa branche dédiée : **aucune double soustraction identifiée**. En revanche, endurance, témoins et confirmations internes conservent plusieurs contrôles fondés sur `reste_utile_s()` ou `reste_s()`.

   **Correction :** traiter ces admissions par chemin, sans remplacer globalement `reste_s()`, dont le plafond épinglé dépend déjà.

Les autres corrections sont acquises : témoin présent jamais tenu sans faux échec, repli historique sans témoin, `decisif` hors promotion en base, formulations mémoire et captures corrigées, engagement nominal et résiduel distingués. Le script ferme bien après un retour zéro sans `balayer.pid`, configurations encore ouvertes comprises ; il laisse ouvert sur erreur ou balayage concurrent. La fusion dans master reste une condition préalable explicite, pas encore satisfaite par ce HEAD.

Validation : **13 tests sans écriture réussis**, syntaxe Bash valide, simulations supplémentaires en mémoire. La suite complète et la répétition à sec n’ont pas été exécutées dans cet environnement en lecture seule.

**non louable : durées d’admission insuffisantes, redémarrage sans réserve ni recontrôle, témoin de clôture lancé sur sortie « temps ».**