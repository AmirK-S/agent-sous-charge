# Prêt à lancer : de la clé collée au premier chiffre mesuré

> Écrit le 01/11/2026 à partir du dossier (CARTE, PRE-ENREGISTREMENT v3, ticket P1, rapport P0 du 22/10, recettes `pod/`). Rien n'a été loué ni dépensé pour l'écrire. Les commandes se tapent depuis `Projets/agent-sous-charge/`. Les clés se saisissent par Amir, dans l'app Terminal, jamais dans le chat.

## 0. Trous bloquants (questions pour Amir, les plus courtes possible)

1. **G11 n'est pas tranché.** La carte dit « rien ne se loue avant la reformulation d'Amir » : on change de banc (TauIndianBankBench) ou on rejoue banking_knowledge tel quel en descriptif ? Ce fichier décrit la seule campagne déjà scriptée : la recette P0 sur banking_knowledge. Tu la relances comme telle ?
2. **Quel GPU pour cette première campagne : L40S seule (recette P0, 1,09 $/h chez Runpod) ou L40S et H100 le même jour (G2, environ 10 $ de plus) ?** Le dossier recommande la L40S et n'a pas tranché G2.
3. **Mistral seul, ou Mistral puis Gemma comme la nuit du 22/10 ?** Gemma ne tient pas sous charge sur une L40S (rapport P0) ; la jouer coûte environ 3 h de machine pour un repos à 6 %.
4. **Clé Runpod :** celle de `~/.runpod/config.toml` est acceptée par SkyPilot (vérifié à sec le 01/11). Celle du serveur MCP Runpod de Claude Code est rejetée (401) : on la laisse tomber ? Tout passe par SkyPilot ici.
5. **Clé OpenRouter :** le fichier `~/.config/openrouter/env` existe (23/10). Solde du compte (plafond 50 $) à vérifier par toi sur openrouter.ai avant le lancement, aucune recharge automatique.
6. **Nebius** : jeton expiré, donc SkyPilot ira chez Runpod. Tu veux le renouveler (spot à 0,85 $/h au lieu de 1,09 $/h, crédit déjà payé) ou on reste chez Runpod ce soir ?

Coût total attendu de la première campagne (recette P0 complète, L40S Runpod, Mistral puis Gemma, repos puis paliers) : **environ 10 $** (environ 8 h × 1,09 $/h, plus quelques dizaines de centimes d'OpenRouter) ; source : `mesures/P0-nuit-22-10.md` (7,60 $ pour la même recette en spot Nebius à 0,85 $/h), prix Runpod lu dans le catalogue SkyPilot le 01/11. Plafond accordé par Amir pour P0 : 80 $ (carte, 21/10) ; plafond de la recette `p0-repos-skypilot.yaml` : 10 $.

## 1. La séquence, une commande par étape

| # | Étape | Commande | Durée | Coût | Signe que ça a marché | Si ça échoue |
|---|---|---|---|---|---|---|
| 1 | Amir colle la clé Runpod (Terminal) | `printf '[default]\napi_key = "%s"\n' "$(read -rs 'k?Clé Runpod : '; echo $k)" > ~/.runpod/config.toml && chmod 600 ~/.runpod/config.toml` | 1 min | 0 | le fichier a 2 lignes, droits 600 | clé vide : recommencer ; clé rpa_ créée sur runpod.io, Settings, API Keys, droits lecture et écriture |
| 2 | Amir colle la clé OpenRouter (Terminal) | `umask 077; printf 'OPENROUTER_API_KEY=%s\n' "$(read -rs 'k?Clé OpenRouter : '; echo $k)" > ~/.config/openrouter/env` | 1 min | 0 | `wc -c ~/.config/openrouter/env` donne plus de 60 octets | clé créée sur openrouter.ai, Keys ; plafond du compte 50 $ |
| 3 | Vérifier les deux clés sans rien louer | `sky check runpod && curl -s https://openrouter.ai/api/v1/key -H "Authorization: Bearer $(cut -d= -f2 ~/.config/openrouter/env)"` | 30 s | 0 | « RunPod: enabled » et un JSON avec `usage` et `limit` | 401 Runpod : clé révoquée, étape 1 ; 401 OpenRouter : étape 2 |
| 4 | Tout vérifier à sec (imports, 97 tâches, fidélité MCP) | `bash pod/a-sec.sh` | 1 min | 0 | « À sec : tout passe. » | le script nomme le point en échec ; un ECHEC de suivi (étape 7 du § 0) ne bloque pas le lancement |
| 5 | GPU et prix attendus | `sky gpus list L40S --infra runpod` | 10 s | 0 | L40S Secure 1,09 $/h (lu le 01/11 ; G2 recommandait B, la L40S) | aucune L40S : attendre ou renouveler Nebius (`nebius iam get-access-token > ~/.nebius/NEBIUS_IAM_TOKEN.txt`) ; H100 Runpod à 2,89 $/h si G2 est joué |
| 6 | Lancer la machine et la campagne au repos (Mistral puis Gemma, 40 tâches × 4 essais) | `sky launch -c p0r pod/p0-repos-skypilot.yaml -i 15 --down -y` | 25 à 35 min avant le premier résultat (image D1 déjà construite ; poids 45 + 63 Go à télécharger), puis 3 à 4 h de jeu | 1,09 $/h, environ 4 à 5 $ pour le repos | `sky status` montre p0r UP ; dans le journal : « vLLM prêt en N s » puis « début p0-repos-mistral » | « Could not find nvcc » ou CUDA : hôte sans pilote 13.0, `sky down p0r` et relancer ; 402 ou solde : recréditer Runpod ; image ghcr privée : visibilité à repasser en public par Amir |
| 7 | Attendre vLLM et suivre | `sky logs p0r` | lecture | inclus | « vLLM prêt en N s » (25 à 800 s selon la mémoire vive) | plus de 20 min : la recette coupe seule (« vLLM ne répond pas après 20 min ») ; lire `~/workspace/vllm.log` par `ssh p0r` |
| 8 | Lancer les paliers de charge (Mistral, 2 à 24 conversations/min, 10 min chacun) | `sky exec p0r pod/p0-charge-skypilot.yaml` | 60 min de paliers + 15 min de vidage | environ 1,5 $ | « N conversations prévues sur 6 paliers », puis « palier k : début à … », puis « fin des paliers » | « vLLM absent » : vLLM est tombé, relire `vllm.log` ; `api_key must be set` : panne d'instrument connue (clé OpenRouter perdue dans un fil), comptée, pas bloquante |
| 9 | Rapatrier les mesures | `mkdir -p mesures/p0-$(date +%d-%m) && rsync -av p0r:~/workspace/{charge-mistral-l40s.jsonl,jouer-*.log,serveur-mcp-*.log,vllm.log} mesures/p0-$(date +%d-%m)/ && rsync -av p0r:~/workspace/tau2-bench/data/simulations/p0-repos-*.json mesures/p0-$(date +%d-%m)/` | 1 min | 0 | fichiers présents en local ; `grep -E "Average Reward" mesures/p0-*/jouer-*.log` donne le repos | machine déjà supprimée par `-i 15` : les résultats sont perdus ; d'où l'étape 9 avant l'étape 10, et jamais plus de 15 min d'inactivité |
| 10 | Arrêter la machine | `sky down p0r -y && sky status` | 1 min | 0 | `sky status` : aucune machine ; vérifier aussi sur runpod.io, Pods, qu'aucun pod ne reste | si `sky down` échoue : supprimer le pod dans la console Runpod, c'est lui qui facture |
| 11 | Premier résultat mesuré | `python3 -c "import json,sys;l=[json.loads(x) for x in open(sys.argv[1])];n=[x for x in l if x['note'] is not None];print(len(l),'conversations,',sum(x['note'] for x in n)/max(1,len(n)),'de réussite notée')" mesures/p0-*/charge-mistral-l40s.jsonl` | 5 s | 0 | un nombre de conversations et un taux de réussite par palier (analyse complète : `outils/analyser_p13.py` à adapter) | fichier vide : la charge n'a pas tourné, lire le journal de l'étape 8 |

Durée totale attendue : environ 5 à 6 h de machine, dont 1 h de téléchargements. Les étapes 6 à 8 tournent seules ; `-i 15 --down` supprime la machine après 15 min d'inactivité, l'étape 9 doit donc suivre l'étape 8 sans attendre.

## 2. Ce qui tourne à sec (vérifié le 01/11, 0 $)

- Imports de tout `mcp_banque/` (serveur, client, charge, fidélité, abandon, traces, les deux lanceurs τ³) dans l'environnement `~/.cache/agent-sous-charge/venv-tau` (Python 3.12.13).
- τ³-bench local au commit 96a3ef9 : 97 tâches banking_knowledge chargées ; partage 40 développement / 57 confirmation relu, tous les identifiants existent.
- Test de fidélité P1.5 rejoué : 0 écart sur 1 246 appels d'outils et 194 empreintes, en série (15,7 s) et à 8 en parallèle (13,1 s), latence MCP médiane 2,0 ms en série, p99 88 ms à 8.
- Générateur de charge `mcp_banque.charge` : s'importe et affiche son aide sans clé.
- SkyPilot 0.14.1 : Runpod activé avec la clé de `~/.runpod/config.toml` ; Nebius désactivé (jeton expiré) ; catalogue lu : L40S Secure 1,09 $/h, H100 Secure 2,89 $/h.

Tout cela est rejouable en une commande : `bash pod/a-sec.sh`.

## 3. Corrigé ou ajouté le 01/11

- Ajouté `pod/a-sec.sh` (mode à sec en une commande, serveur MCP sur le port 8771 pour ne pas toucher au 8765 d'une autre séance ; sorties dans `~/.cache/agent-sous-charge/`).
- Aucun script cassé trouvé dans le périmètre. Deux limites relevées, pas corrigées : `timeout` n'existe pas sur macOS (les recettes `pod/` tournent sous Linux, sans effet) ; `mcp_banque.charge` lit `donnees/partage-taches.json` en chemin relatif, il doit être lancé depuis la racine du projet (c'est ce que font les recettes).
- À sec, au premier essai, un serveur MCP écoutait déjà sur le port 8765 (lancé par une autre séance ou resté d'une séance passée) ; il a été arrêté en fin de test. Si une autre séance en dépendait, elle doit le relancer.

## 4. Ce que le dossier a décidé et que ce fichier ne redécide pas

| Point | Décision du dossier | Source |
|---|---|---|
| Carte | L40S 48 Go recommandée (option B), H100 non tranchée (G2 bloqué par G11) | `tickets/G2-gpu-impose.md`, CARTE |
| Fournisseur | SkyPilot, Nebius spot d'abord puis Runpod en repli (`any_of`) ; ce soir seul Runpod a une clé valide | REPRISE § Infrastructure, `pod/p0-repos-skypilot.yaml` |
| Image | `ghcr.io/amirk-s/agent-sous-charge-gpu:vllm0.32.0-tau96a3ef92`, hôte CUDA 13.0 | D1 |
| Modèles | Mistral Small 3.2 (révision 95a6d26c) en FP8, Gemma 4 31B (842da379) à 32 768 tokens | P1, P0 |
| Client simulé | `openrouter/openai/gpt-6-luna`, 0,0014 $ la conversation | G5 |
| Tâches | développement seulement (40), `donnees/partage-taches.json`, graine 300 | P1, 19/10 |
| Paliers | 2, 4, 8, 12, 16, 24 conversations/min, 10 min chacun, réflexion réaliste, vidage 15 min | `pod/p0-charge-skypilot.yaml`, G4 |
| Plafond | 80 $ pour P0 (Amir, 21/10) ; 10 $ écrits dans la recette du repos | CARTE |
