**Verdict : à corriger.**

**Point bloquant**

- [pod/reparation-26b-mac.sh:31](<DEPOT>/pod/reparation-26b-mac.sh:31) et [outils/reparation_26b_v2.py:244](<DEPOT>/outils/reparation_26b_v2.py:244) : le lanceur accepte une porte v2 qui ne contient que les contrôles présents, pourvu que `masque_exact` y figure. Or `controler(..., avec_v1=False)` peut écrire une porte « passée » sans aucun des contrôles v1 sur les conversations. Un jeu ayant un masque conforme mais des textes non autorisés pourrait donc être certifié par cette voie puis accepté par le lanceur. La porte actuellement présente contient bien 57 contrôles sans écart : ce constat concerne la garantie du mécanisme, pas une falsification constatée du jeu. **Correction proposée** : interdire qu’un contrôle partiel produise une porte de lancement, et exiger dans le lanceur l’ensemble exact des contrôles obligatoires v1 et v2, avec leurs comptes attendus. Ajouter un test qui retire les contrôles v1 d’une porte autrement valide et vérifie le refus.

**Points importants**

- [pod/atelier/reparation-26b.sh:139](<DEPOT>/pod/atelier/reparation-26b.sh:139) : à la reprise, si ciblée et calme du témoin existent, que sa mesure de dérive manque et que ses poids ont disparu, le journal annonce à tort que seul le bras consigne est abandonné. `temoin_requis` reste ensuite vrai et la séance s’arrête faute de témoin. L’arrêt protège le verdict, mais le diagnostic et la reprise annoncée sont faux. Distinguer explicitement dérive témoin manquante et bras consigne inachevé, puis tester ce cas.

- [pod/atelier/reparation-26b.sh:193](<DEPOT>/pod/atelier/reparation-26b.sh:193) : la borne de 33 à 42 minutes porte sur la boucle d’entraînement et sa validation initiale, après chargement du modèle. Le processus extérieur dispose de `borne + 15` minutes, tandis que le calcul réserve ensuite 40 minutes plus 5. La fusion peut elle-même attendre jusqu’à 30 minutes. Ces gardes évitent de fusionner un adaptateur partiel, mais les durées réservées ne garantissent pas que toutes les mesures et la copie finiront. Tester les reprises et les dépassements de chargement, d’entraînement et de fusion avec une échéance réaliste, et décrire ces valeurs comme des réserves plutôt que des durées garanties.

- [banc/reparation-26b-v2-23-11.md:46](<DEPOT>/banc/reparation-26b-v2-23-11.md:46) : le déplacement de la v1 est mesuré, mais les trois « causes » ne sont pas isolées expérimentalement. Le taux de `5e-5`, la chauffe et la répétition élargie forment une hypothèse raisonnable pour un essai unique, pas un réglage validé par comparaison. La somme des taux ne mesure pas directement la dose de correction sous Adam, avec mélange des exemples, normalisation et écrêtage. Présenter également les probabilités et les intervalles prédits comme des estimations subjectives, avec leur méthode si elle existe.

- [pod/page-depense-reparation-26b-v2.md:59](<DEPOT>/pod/page-depense-reparation-26b-v2.md:59) : les additions sont cohérentes : 186 minutes dans le tableau pessimiste, 880 conversations et environ 0,35 $ de robots à 0,39 $ pour 1 000. Le budget de location annoncé de 5,85 $ découle de la réserve de 3,15 $. Le plafond de 9 $ reste cependant conditionné au fonctionnement effectif de l’arrêt, de la copie et de la destruction, ainsi qu’aux réserves de trafic et de disque : la page prévoit elle-même l’absence de destruction si la copie n’est pas vérifiée. Éviter de présenter cette borne comme une garantie absolue en cas de défaillance externe.

**Remarques mineures**

- Le masque reconstruit conserve le texte et retire les appels identifiés comme enchaînés. La porte enregistrée vérifie aussi l’égalité des jetons et l’origine sur les 2 584 conversations. Je n’ai pas trouvé d’exemple concret de texte modifié par le masque.
- `juger` appelle bien le verdict v1 avant C6 : C6 ne transforme pas un refus v1 en acceptation. Les comptes C6 comparent les totaux des populations appariées, conformément aux seuils écrits.
- Les défauts ajoutés dans le script machine correspondent aux réglages v1. La répétition v2 complète et la relecture sans bloquant restent d’ailleurs cochées comme conditions préalables dans la page : elles ne doivent pas être présentées ailleurs comme déjà acquises.
- Les commandes de la page sont cohérentes avec le déroulement prévu, sous réserve de remplacer les paramètres entre chevrons par les valeurs réelles et de relire le crédit avant location.

Relecture effectuée en lecture seule. Je n’ai modifié aucun fichier ni relancé la construction, la porte ou la répétition, qui écrivent des fichiers.