#!/usr/bin/env bash
# Plan B de la séance « folie » (11/11 : aucune H100 de Vast à 500 Go de RAM ; au Japon, 252 Go et 1/8 de l'hôte) : la
# même séance (pod/folie-h100-mac.sh, ROLE=folie) sur une machine d'environ 252 Gio, l'hôte réduit à 150 Gio.
# Budget de la mémoire du conteneur (≈ 251,9 Gio pour 257 963 Mo annoncés) : l'hôte du connecteur simple est de la mémoire
# épinglée, comptée en entier par le cgroup ; restent ≈ 100 Gio pour vLLM (moteur et API, 20 à 25 Gio), le générateur et
# le serveur d'outils (≈ 3 Gio), le chargement des poids par le cache de pages (62 Go pour le 31B, 52 pour le 26B,
# récupérables mais comptés) et une marge d'environ 20 Gio. Le 26B passe en premier (son cache par token est quatre fois
# plus petit : l'hôte compte moins) ; le 31B est joué en descriptif, « hôte non comparable à la finale » (FOLIE_31B=saute
# pour le sauter). Les --env se cumulent (essai-h100-mac.sh) : ceux d'ici s'ajoutent à ROLE=folie.
#   python pod/louer_vast.py --seance folie-252 --enchainer
set -uo pipefail
ICI="$(cd "$(dirname "$0")" && pwd)"
exec bash "$ICI/folie-h100-mac.sh" --nom "folie-252-h100-$(date +%Y%m%d-%H%M)" \
  --env "HOTE_GIO=${HOTE_GIO_252:-150} MEMOIRE_MIN_GIO=240 FOLIE_31B=${FOLIE_31B:-descriptif}" "$@"
