# Relecture de Sol sur la v10 gelée (23/11/2026, de 16 h 20 à 16 h 45) : « louable » à la sixième passe

Une seule question posée à chaque passe : « qu'est-ce qui invaliderait cette mesure ou forcerait à la refaire ? »
(`codex exec -s read-only`, consigne identique, plus la liste des corrections de la passe précédente). Sol n'a modifié
aucun fichier. Chaque point a été corrigé avec un test (`charge/tests/test_gel_v10.py`) avant la passe suivante.

| Passe | Verdict | Points | Correction |
|---|---|---|---|
| 1 | à corriger | B : plan de relecture non lié aux journaux du résultat (un ancien plan pouvait donner « tenue ») ; B : zéro événement « agent » accepté pour un palier multi-processus ; I : verdicts « banc: » effacés avant la comparaison (désaccords perdus) | `plan_v10`, `ecarts_plan` (empreintes, parties, alertes, échantillons recalculés ; un plan ne se réécrit jamais) ; chaque travailleur annoncé par l'en-tête doit attester son contexte, une fois ; verdicts bruts gardés, `fautes_du_banc` publié |
| 2 | à corriger | B : textes du palier du chiffre non vérifiés (un fichier vide passait) ; B : un rapport illisible comptait « rejeté » (`|| echo rejete`) ; I : textes coupés à 4 000 caractères pour les relecteurs ; I : palier sans générateur annoncé accepté ; I : page § 8 vide | `etat_textes_palier` (les textes que la règle du moteur garde, tous là) et partie « borne » exigée ; rapport illisible = instrument ; résultats d'outil entiers ; `controle_envoi_actif(multi=True)` ; page remplie au gel |
| 3 | à corriger | B : à la reprise, une tentative interrompue lue après un verdict plus récent ; m : borne de boucle déclenchée à tort | `tentatives()` triée par numéro de tentative ; la borne compte les tentatives lancées |
| 4 | à corriger | B : un signal entre le verdict écrit et la levée du piège ajoutait « instrument » ; I : le second rejeu de 615 refusé par le budget arrêtait tout sans jouer 523 ; I : `_grille` (le chiffre) ne lisait pas les tentatives comme la reprise | le piège n'écrit rien si la ligne existe, un verdict l'emporte sur « instrument » pour un même dossier ; en descendant, un palier non admis par le budget laisse jouer celui du dessous (`prochain --sans`) ; `_grille` et `tentatives` partagent `_tentatives_detail` |
| 5 | à corriger | B : 615 refusé par le budget puis 523 validé donnait « au moins » sans « limitée par l'instrument » ; I : désaccord « banc:deblocage » contre « aucune » | `budget-non-admis.txt` lu par `limite_machine` ; règle des désaccords écrite (amendement, point 8), `banc:deblocage` refusé |
| 6 | **louable** | aucun point qui invaliderait la mesure ou forcerait à la refaire | |

Texte de la sixième passe : « Verdict : louable. Je n'ai trouvé, dans cette sixième passe, aucun point étayé qui
invaliderait la mesure ou imposerait de la refaire. En particulier, les deux corrections annoncées de la passe 5 sont
présentes : le refus budgétaire est enregistré et pris en compte dans la limite, et la règle des désaccords avec une faute
du banc est fixée dans l'amendement. »

Limite : relecture statique (l'environnement de Sol ne peut pas lancer les tests) ; la suite complète et la répétition à
sec ont été jouées à part (`pod/page-depense-v10.md` § 8).
