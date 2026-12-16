# Observatoire cartographique des plantes exotiques envahissantes en Mauricie

Carte web interactive des observations de plantes exotiques envahissantes (EEE) en Mauricie, construite uniquement avec des données publiques : chaîne ETL en Python, synthèse spatiale dans PostGIS, diffusion avec OpenLayers et GitHub Pages.

**Carte en ligne :** https://anaroua3201.github.io/eee-mauricie/

## Objectif

Rassembler en une seule carte les observations publiques de plantes exotiques envahissantes en Mauricie, montrer où elles se concentrent et rendre visible le biais lié à l'effort de signalement. Le projet ne fait aucune modélisation : il décrit les observations disponibles.

## Données

| Donnée | Source | Utilisation |
|---|---|---|
| Données sur la flore exotique envahissante (GPKG) | MELCCFP, Données Québec | Observations (points) |
| Découpages administratifs | Gouvernement du Québec | Limite de la Mauricie et municipalités |
| Sentinelle – Espèces exotiques envahissantes (WMS) | MELCCFP | Couche de référence affichée en option |

Les licences sont celles indiquées sur la fiche de chaque jeu de données (Creative Commons 4.0 pour Données Québec). Le fond de carte vient d'OpenStreetMap.

## Méthode

1. **Extraction** : téléchargement du GPKG et découpage aux limites de la Mauricie.
2. **Nettoyage** (Python, geopandas) : champs normalisés, année de l'observation, contrôle des doublons exacts.
3. **Base spatiale** (PostgreSQL/PostGIS, EPSG:32198) : jointure spatiale entre observations et municipalités, puis, pour chaque municipalité, le nombre d'observations, le nombre d'espèces, le nombre par espèce suivie et la densité (observations par km²).
4. **Points chauds** : estimation par noyau (rayon de 1 500 m) des observations filtrées.
5. **Carte web** (OpenLayers 10) :
   - observations colorées par espèce, avec une palette Okabe-Ito lisible par les daltoniens ;
   - choroplèthe de la densité par municipalité (5 classes par quantiles) ;
   - carte de chaleur ;
   - curseur temporel (par année ou cumulatif) ;
   - analyse d'une zone dessinée par l'utilisateur (superficie, nombre d'observations, nombre d'espèces, densité).
6. **Mise à jour** : le script `maj_donnees_eee.py` vérifie la date de la source par l'API CKAN de Données Québec. Si la source a changé, il retélécharge les données, refait le filtrage, le nettoyage et la synthèse par municipalité, puis sauvegarde les anciens fichiers. Il est prévu pour tourner deux fois par an (janvier et juillet).

## Espèces suivies

Roseau commun, renouée du Japon, nerprun bourdaine et salicaire commune. Les autres espèces sont regroupées sous « Autres ».

## Ce que montrent les données

- **Roseau commun** : très concentré, environ 71 % des observations à Yamachiche, Maskinongé et Louiseville. La plupart viennent d'une seule campagne d'inventaire en 2019 (779 observations sur 978).
- **Renouée du Japon** : l'espèce la plus répandue (31 municipalités). Son « expansion » dans le temps suit surtout l'effort de signalement.
- **Salicaire commune** : répartie le long du fleuve Saint-Laurent.
- **Nerprun bourdaine** : présent dans 9 municipalités, dont 60 observations à Shawinigan.

## Limites

- **Effort de signalement** : les observations viennent de campagnes ciblées (2015, 2017, 2019) et de signalements volontaires (Sentinelle, depuis 2014). Une hausse dans le temps ou une concentration dans l'espace reflète d'abord l'endroit et le moment où l'on a cherché. **Les tendances temporelles ne doivent pas être lues comme une progression réelle.**
- **Absence de données ≠ absence d'espèce** : une municipalité sans observation n'est pas forcément exempte d'EEE.
- **Précision** : environ 72 % des observations ont une précision de localisation inconnue.
- **Validation** : les observations ne sont pas toutes validées sur le terrain par le ministère, et la source peut contenir des doublons.

## Structure du dépôt

```
index.html                  carte web
data/observations.geojson   observations nettoyées (EPSG:4326)
data/municipalites.geojson  synthèse par municipalité (EPSG:4326)
maj_donnees_eee.py          mise à jour semestrielle des données
```

## Lancer la carte en local

Ouvrir le dossier dans VS Code et lancer **Live Server** sur `index.html`. Si on ouvre le fichier directement (`file://`), les données et les tuiles OpenStreetMap ne se chargent pas.

## Outils

QGIS, Python (geopandas, pyogrio, requests), PostgreSQL/PostGIS, OpenLayers, GitHub Pages.

## Références

- MELCCFP. *Flore exotique envahissante*. Données Québec. https://www.donneesquebec.ca/recherche/dataset/flore-exotique-envahissante
- Données Québec. *Page API (CKAN)*. https://donneesquebec.ca/page-api/
- MELCCFP. *Sentinelle – outil de détection des espèces exotiques envahissantes*.
- Okabe, M. et Ito, K. *Color Universal Design* : palette pour daltoniens.

## Auteur

Nourredine Anaroua Fodi, géomaticien. Projet personnel d'autoformation (2026), réalisé uniquement avec des données publiques.
