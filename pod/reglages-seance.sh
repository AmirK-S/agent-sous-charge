#!/usr/bin/env bash
# Réglages persistants d'une séance, chargé par « source » après les valeurs par défaut du script de la séance, avec
# REGLAGES_NOMS (la liste des variables) et SEANCE.
# Premier lancement : les valeurs effectives sont écrites dans $SEANCE/reglages.env (une ligne NOM=valeur, protégée
# par printf %q). Reprise (le fichier existe) : il est relu et l'emporte sur l'environnement ; une valeur différente
# dans l'environnement est signalée, pas appliquée (REGLAGES_NEUFS=1 pour réécrire le fichier avec l'environnement).
# Le 09/11, une relance à la main (« xargs -0 -a environ env -i bash marches-h100.sh » : xargs ajoute les variables à
# la fin, comme arguments du script, et env -i vide l'environnement) a repris HOTE_GIO=400 par défaut au lieu de 200.
# Après le chargement, REGLAGES_RESUME contient « NOM=valeur … » pour l'en-tête du journal, REGLAGES_NOTES les écarts.
mkdir -p "$SEANCE"
REGLAGES_FICHIER="$SEANCE/reglages.env"
REGLAGES_NOTES=""
if [ -f "$REGLAGES_FICHIER" ] && [ "${REGLAGES_NEUFS:-0}" != 1 ]; then
  for _n in $REGLAGES_NOMS; do
    _env="${!_n-}"
    _ligne=$(grep "^$_n=" "$REGLAGES_FICHIER" | tail -1)
    [ -n "$_ligne" ] || continue
    eval "$_ligne"
    [ "${!_n-}" != "$_env" ] && REGLAGES_NOTES="$REGLAGES_NOTES $_n (environnement : ${_env:-vide}, séance : ${!_n-})"
  done
  REGLAGES_ORIGINE="relus dans $REGLAGES_FICHIER (reprise)"
else
  : > "$REGLAGES_FICHIER"
  for _n in $REGLAGES_NOMS; do printf '%s=%q\n' "$_n" "${!_n-}" >> "$REGLAGES_FICHIER"; done
  REGLAGES_ORIGINE="écrits dans $REGLAGES_FICHIER (premier lancement)"
fi
REGLAGES_RESUME=""
for _n in $REGLAGES_NOMS; do REGLAGES_RESUME="$REGLAGES_RESUME $_n=${!_n-}"; done
REGLAGES_RESUME="${REGLAGES_RESUME# }"
unset _n _env _ligne
