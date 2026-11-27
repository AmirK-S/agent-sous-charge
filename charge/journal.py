"""Journal léger de la séance : une ligne JSON par événement, écrite au fil de l'eau (protocole v5, §5, §13).

Un seul processus écrit (le générateur). Chaque ligne a un champ `type` :
  seance       en-tête (configuration, empreintes, graine)
  prevue       une conversation du calendrier (écrite AVANT le début : chaque conversation prévue a sa ligne)
  appel        un appel au modèle (heure prévue, envoi, premier token, fin, tokens neufs/générés/cache)
  outil        un appel d'outil (début, fin, erreur)
  tour         un tour du client (prévu, envoi réel, fin, appels, résultat)
  robot        une génération du robot (latence, tokens, coût, empreinte du fournisseur)
  conversation la fin d'une conversation (résultat, note) ; une conversation prévue sans cette ligne
               est comptée « non finie », donc en échec, par l'analyse
  sonde        un relevé périodique (vLLM, carte, CPU, en vol, orphelines)
  palier       les bornes d'un palier (chauffe, fenêtre, fin du vidage)
  incident     une panne de l'instrument

Les écritures passent par un tampon vidé chaque seconde (et à la fermeture) : le disque ne ralentit jamais
la boucle d'événements.
"""
import json
import os


class Journal:
    def __init__(self, chemin: str) -> None:
        os.makedirs(os.path.dirname(os.path.abspath(chemin)), exist_ok=True)
        self.chemin = chemin
        self._f = open(chemin, "w", encoding="utf-8")
        self._tampon: list[str] = []
        self.lignes = 0

    def ecrire(self, type_: str, **champs) -> None:
        champs["type"] = type_
        self._tampon.append(json.dumps(champs, ensure_ascii=False, separators=(",", ":")))
        self.lignes += 1

    def vider(self) -> None:
        if self._tampon:
            self._f.write("\n".join(self._tampon) + "\n")
            self._tampon.clear()
            self._f.flush()

    def fermer(self) -> None:
        self.vider()
        self._f.close()


def lire(chemin: str) -> list[dict]:
    with open(chemin, encoding="utf-8") as f:
        return [json.loads(l) for l in f if l.strip()]
