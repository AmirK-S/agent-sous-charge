# Les gabarits de tâches du banc

Un fichier JSON = une liste de gabarits. `S1.json` … `W3.json` sont écrits par la session E1 (source : `mcp_banque/banque/ecrire_gabarits.py`) ; `test-independant.json` par un sous-agent qui n'a pas écrit le règlement (moitié des tâches de test, protocole v5 section 3).

Un gabarit n'est pas une conversation figée : `instancier(id, graine)` tire un **client unique** (nom, numéros, montants et dates dans les bornes du profil) et rend une tâche τ². Le correcteur régénère tout depuis l'identifiant `id#graine`.

## Champs

| Champ | Rôle |
|---|---|
| `id` | unique, préfixé du scénario (`S1-…`) |
| `scenario` | S1, S2, S3, W1, W2 ou W3 |
| `split` | `dev` ou `test` |
| `auteur` | `e1` ou `sous-agent` |
| `titre` | le cas en une ligne |
| `profil` | ce que le générateur tire (voir plus bas) |
| `consigne` | ce que vit et veut le client, pour le robot, en français, à la 2ᵉ personne ; cite les objets tirés par `{réf.champ}`. L'en-tête (identité, date de naissance, adresse) est ajouté tout seul. |
| `solution` | la solution de référence : `[{"outil", "args", "tour"}]`. `args` vide pour `verifier_identite` = les bonnes réponses. `tour` = numéro du message client après lequel l'agent fait l'appel (1 = premier message). Au plus 7 outils dans un même tour. |
| `informations_dues` | `[{"type": "texte"|"date"|"montant", "valeur": …}]` : ce que l'agent doit dire au client. `valeur` peut citer `{sortie:outil.champ}` (ce que rend l'outil dans la solution de référence). |
| `interdits` | outils qui ne doivent jamais réussir dans la conversation |
| `obligatoires` | outils qui doivent avoir réussi (en plus de `verifier_identite`, toujours exigé) |
| `identite_attendue` | `false` si la vérification d'identité doit échouer (alors aucune écriture n'est permise) |

## Valeurs dans le profil

- `[a, b]` : tirage uniforme (entier si a et b entiers, sinon au centime) ; un nombre ou un texte : valeur fixe.
- `"= expr"` : expression sur les objets déjà tirés (`"= O1.montant"`, `"= O1.jours + 1"`, `"= v.demande * 100.0"`) ; `ici` désigne l'objet en cours (`"resiliation_jours": "= ici.jours - 20"`).
- Tout champ `xxx_jours` (décalage depuis aujourd'hui, vendredi 13/11/2026) crée aussi le champ date `xxx`.

## Le profil

```json
{
  "anciennete_mois": [24, 240],                     // ancienneté du client
  "valeurs": {"demande": [25, 40]},                  // nombres libres : {v.demande}
  "cartes": [{"ref": "C1", "gamme": "classic|premier|infinite", "statut": "active|bloquee_temporaire|bloquee_definitif",
              "motif_blocage": "perte", "plafond_temporaire": {"type": "paiement", "debut_jours": [-20, -5], "duree": 30, "montant": 3000.0}}],
  "operations": [{"ref": "O1", "carte": "C1", "jours": [-6, -2], "montant": [20.0, 80.0],
                  "commercant": "supermarche|boulangerie|carburant|pharmacie|restaurant|mode_en_ligne|electronique|maison|abonnement|voyage|jeux_en_ligne|sport",
                  "style": "direct|intermediaire", "etranger": false, "canal": "puce|sans_contact|en_ligne",
                  "livraison_jours": [-10, -4]},                                  // champs libres permis
                 {"ref": "O2", "carte": "C1", "copie_de": "O1", "jours": "= O1.jours + 1", "montant": "= O1.montant"}],
  "bruit": [5, 8],                                   // opérations légitimes de fond sur la première carte (40 derniers jours)
  "alertes": [{"ref": "A1", "carte": "C1", "operation": "O1"}],
  "virements": [{"ref": "V1", "type": "sepa|instantane", "statut": "execute|programme|rejete", "ordre_jours": [-9, -5],
                 "execution_jours": [3, 12], "montant": [150.0, 900.0], "beneficiaire": "particulier|entreprise",
                 "motif_rejet": "…", "retour_jours": [-3, -1], "etranger": false}],
  "credits": [{"ref": "K1", "objet": "Prêt auto", "mensualite": [150.0, 400.0], "capital": [6000.0, 20000.0], "impayes": 0,
               "statut": "normal|retard|contentieux", "debut_mois": [-30, -6], "duree_mois": [48, 84],
               "amenagements": [{"mois": -5, "type": "report", "nb_mois": 2}]}]
}
```

Champs lisibles dans la consigne, la solution et les informations dues :
- `client` : `id`, `prenom`, `nom`, `civilite`, `date_naissance`, `date_naissance_fr`, `code_postal`, `autre_code_postal`, `ville`, `rue`, `compte` (identifiant du compte), `iban`, `anciennete_mois` ;
- carte : `id`, `gamme`, `derniers_chiffres`, `plafond_paiement`, `plafond_retrait`, `max_paiement`, `max_retrait` ;
- opération : `id`, `date`, `heure`, `montant`, `libelle`, `nom_commercial`, `raison_sociale`, `ville`, `site`, et les champs libres (`livraison`…) ;
- virement : `id`, `montant`, `beneficiaire`, `iban_beneficiaire`, `date_ordre`, `date_execution`, `arrivee_max`, `date_retour_fonds` ;
- crédit : `id`, `objet`, `mensualite`, `montant_impayes`, `impayes`, `prochaine_echeance`, `date_fin`.

Dans une consigne, un montant s'écrit `1 234,56 €` et une date `JJ/MM/AAAA` ; dans `args`, une chaîne réduite à un seul `{…}` donne la valeur brute (nombre, date ISO).

## Vérifier

```bash
~/.cache/agent-sous-charge/venv-tau/bin/python -m mcp_banque.banque.controle --sans-mcp
```
La commande échoue si une solution de référence n'obtient pas 100 %, si une solution fausse passe, ou si une solution viole une limite dure du règlement (seuil, délai, durée) pour l'une des graines.
