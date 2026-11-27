# `charge/` : les clients robots, la charge et l'observabilité (E2)

Tout se lance depuis la racine du dépôt, avec l'environnement τ³ (hors du Bureau) :
`V=~/.cache/agent-sous-charge/venv-tau/bin/python`.

## La répétition à sec (le contrôle technique d'E2)
```bash
~/.cache/agent-sous-charge/venv-tau/bin/python -m charge.repetition
```
Environ 12 minutes, sans GPU, sans clé, sans un centime (`--rapide` : environ 6 minutes). Code de sortie 0 si tout passe. Elle joue un palier complet avec au moins 100 robots dans la fenêtre, recalcule ses chiffres par un code indépendant, relève le retard d'envoi, vérifie que la règle du régime stable rejette une surcharge volontaire, que les robots raccrochent en direct et que la sonde voit des générations orphelines chez un serveur volontairement défectueux. Sortie : `~/.cache/agent-sous-charge/repetition/<date>/` (journaux, `rapport.json`, `tableau.html`, `controle.json`).

Tests unitaires : `$V -m unittest charge.tests.test_noyau charge.tests.test_pod`.

## Les pièces
| Fichier | Rôle |
|---|---|
| `banc.py` | la **seule** interface avec le banc d'E1 ; `faux_banc.py` (à sec) et `banc_e1.py` (contrat E1 v1) la remplissent |
| `robots.py` | robot IA (GPT-6 Luna, fournisseur OpenAI épinglé, température 0) et robots scriptés (à sec) |
| `reflexion.py` | 238 mots/min, 36 mots/min, pause de 2 à 5 s, comptée après la génération du robot |
| `calendrier.py` | arrivées de Poisson, blocs de 6, tirages communs ; graine officielle : `$V -m charge.calendrier tirer` |
| `moteur.py` | la séance : paliers (chauffe, fenêtre, vidage), conversations, patience de 30 s en direct |
| `agent.py`, `modele.py` | le tour de l'agent (8 appels au plus) et la mesure de chaque appel en flux, côté client |
| `sondes.py` | relevés chaque seconde : vLLM, appels en vol et orphelines, carte (nvidia-smi, dcgmi), CPU |
| `traces.py` | traces OpenTelemetry pour 5 % des conversations (Phoenix ou fichier) |
| `analyse.py` | les chiffres et la validation d'un palier (section 7), l'interpolation de la limite, les pannes sur deux séances |
| `verif_main.py` | le recalcul indépendant, et `tours-fenetre-palier0.csv` pour refaire le p95 dans un tableur |
| `tableau.py` | le tableau de bord en direct (processus à part) : `$V -m charge.tableau DOSSIER --port 8200` |
| `faux_agent.py` | faux serveur compatible OpenAI à vitesse réglable, avec la physique d'un serveur à lots |
| `cout_robots.py`, `derive.py` | le coût réel d'une conversation de robot (OpenRouter) et les 10 témoins de dérive |
| `pod/` | minuterie, manifeste, copie, lancement du générateur, déroulé d'une séance (`SEANCE.md`) |
| `NSIGHT.md` | la procédure de profilage au palier de rupture (écrite, pas jouée) |

## Une séance réelle (sur le pod, tout par `localhost`)
```bash
bash charge/pod/lancer-generateur.sh --banc e1 --robot ia --paliers 4,6,8 --sortie /workspace/seance/reperage
```
Puis `$V -m charge.analyse /workspace/seance/reperage/journal.jsonl`. Le déroulé complet, dans l'ordre, est dans `pod/SEANCE.md`.
