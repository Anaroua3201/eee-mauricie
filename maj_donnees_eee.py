"""
Mise à jour semestrielle de l'Observatoire des EEE en Mauricie (tâche 16)

Ce que fait le script :
  1. Interroge l'API CKAN de Données Québec pour connaître la date de mise à jour
     de la ressource « Données sur la flore exotique envahissante (GPKG) ».
  2. S'arrête si rien n'a changé depuis la dernière exécution.
  3. Sinon, télécharge le GPKG, garde les observations situées en Mauricie,
     nettoie les champs et recalcule la synthèse par municipalité.
  4. Sauvegarde les anciens GeoJSON, écrit les nouveaux dans web/data/
     et note la date de mise à jour dans maj_etat.json.

Utilisation (environnement conda avec geopandas, pyogrio et requests) :
    python maj_donnees_eee.py            -> met à jour seulement si la source a changé
    python maj_donnees_eee.py --forcer   -> met à jour même si la date n'a pas changé
"""

import json
import shutil
import sys
from datetime import datetime
from pathlib import Path

import geopandas as gpd
import pandas as pd
import pyogrio
import requests

# ---------------------------------------------------------------------------
# PARAMÈTRES À VÉRIFIER
# ---------------------------------------------------------------------------
DOSSIER_PROJET = Path(r"C:\Users\DINO\Documents\EEE Mauricie")

# Limites de la Mauricie et municipalités (Découpages administratifs, déjà téléchargés)
LIMITE_MAURICIE = DOSSIER_PROJET / "data" / "limites_mauricie.gpkg"      # <- ton fichier
MUNICIPALITES = DOSSIER_PROJET / "data" / "limites_muni_mauricie_propre.gpkg"  # <- ton fichier

# Dossier de la carte web (celui qui contient index.html)
DOSSIER_WEB = DOSSIER_PROJET / "web"

# Ressource GPKG sur Données Québec (jeu « Flore exotique envahissante »)
API_CKAN = "https://www.donneesquebec.ca/recherche/api/3/action/resource_show"
ID_RESSOURCE = "47988f29-e145-4e07-931e-c3c877602b48"

# Les 4 espèces suivies : mêmes noms exacts que dans COULEURS_ESPECES de index.html
ESPECES = {
    "nb_roseau": "Roseau commun",
    "nb_renouee": "Renouée du Japon",
    "nb_nerprun": "Nerprun bourdaine",
    "nb_salicaire": "Salicaire commune",
}

# Champs gardés pour la carte (noms en minuscules)
CHAMPS_CARTE = ["nom_francais", "nom_latin", "annee", "municipalite", "precision"]

# Champs possibles pour le nom de municipalité (le premier trouvé est utilisé)
CHAMPS_NOM_MUN = ["mus_nm_mun", "nom_mun", "nom", "municipalite", "mun_nm"]

SCR_CALCUL = "EPSG:32198"   # Québec Lambert, en mètres
SCR_WEB = "EPSG:4326"
# ---------------------------------------------------------------------------

DOSSIER_BRUT = DOSSIER_PROJET / "data_brut"
DOSSIER_SAUVEGARDE = DOSSIER_PROJET / "sauvegardes"
FICHIER_ETAT = DOSSIER_PROJET / "maj_etat.json"
FICHIER_JOURNAL = DOSSIER_PROJET / "maj_journal.txt"


def journal(message):
    """Affiche le message et l'ajoute au journal."""
    ligne = f"{datetime.now():%Y-%m-%d %H:%M} | {message}"
    print(ligne)
    with open(FICHIER_JOURNAL, "a", encoding="utf-8") as f:
        f.write(ligne + "\n")


def infos_ressource():
    """Retourne l'URL du fichier et sa date de dernière modification selon l'API CKAN."""
    r = requests.get(API_CKAN, params={"id": ID_RESSOURCE}, timeout=60)
    r.raise_for_status()
    res = r.json()["result"]
    date_maj = res.get("last_modified") or res.get("metadata_modified")
    return res["url"], date_maj


def telecharger(url, destination):
    """Télécharge le fichier par morceaux (pas tout en mémoire)."""
    destination.parent.mkdir(parents=True, exist_ok=True)
    with requests.get(url, stream=True, timeout=300) as r:
        r.raise_for_status()
        with open(destination, "wb") as f:
            for morceau in r.iter_content(chunk_size=1024 * 1024):
                f.write(morceau)
    journal(f"Téléchargé : {destination.name} ({destination.stat().st_size / 1e6:.1f} Mo)")


def lire_observations(gpkg):
    """Lit la couche de points du GPKG (la première couche de points trouvée)."""
    couches = pyogrio.list_layers(gpkg)          # tableau [nom, type de géométrie]
    couches_points = [nom for nom, geom in couches if geom and "Point" in geom]
    if not couches_points:
        raise RuntimeError(f"Aucune couche de points dans {gpkg} : {couches}")
    journal(f"Couche lue : {couches_points[0]}")
    obs = gpd.read_file(gpkg, layer=couches_points[0], engine="pyogrio")
    obs.columns = [c.lower() if c != "geometry" else c for c in obs.columns]
    return obs


def garder_mauricie(obs):
    """Garde seulement les observations à l'intérieur de la Mauricie."""
    limite = gpd.read_file(LIMITE_MAURICIE).to_crs(SCR_CALCUL)
    limite = limite[["geometry"]].dissolve()
    obs = obs.to_crs(SCR_CALCUL)
    obs = gpd.sjoin(obs, limite, predicate="within", how="inner").drop(columns="index_right")
    journal(f"Observations en Mauricie : {len(obs)}")
    return obs


def nettoyer(obs):
    """Vérifie les champs, calcule l'année si besoin et retire les doublons exacts."""
    if "annee" not in obs.columns and "date" in obs.columns:
        obs["annee"] = pd.to_datetime(obs["date"], errors="coerce").dt.year
    obs["annee"] = pd.to_numeric(obs.get("annee"), errors="coerce").astype("Int64")

    manquants = [c for c in CHAMPS_CARTE if c not in obs.columns]
    if manquants:
        journal(f"ATTENTION : champs absents de la source : {manquants} (laissés vides)")
        for c in manquants:
            obs[c] = None

    avant = len(obs)
    obs = obs.drop_duplicates(subset=["nom_francais", "annee", "geometry"])
    journal(f"Doublons exacts retirés : {avant - len(obs)}")
    return obs[CHAMPS_CARTE + ["geometry"]]


def synthese_municipalites(obs):
    """Nombre d'observations, d'espèces et densité par municipalité."""
    mun = gpd.read_file(MUNICIPALITES).to_crs(SCR_CALCUL)
    mun["geometry"] = mun.geometry.make_valid()
    champ_nom = next((c for c in mun.columns if c.lower() in CHAMPS_NOM_MUN), None)
    if champ_nom is None:
        raise RuntimeError(f"Aucun champ de nom trouvé parmi {CHAMPS_NOM_MUN} : {list(mun.columns)}")
    mun = mun[[champ_nom, "geometry"]].rename(columns={champ_nom: "nom_mun"})
    mun["id_mun"] = range(len(mun))

    jointure = gpd.sjoin(obs, mun[["id_mun", "geometry"]], predicate="within", how="inner")

    stats = jointure.groupby("id_mun").agg(
        nb_obs=("nom_francais", "size"),
        nb_especes=("nom_francais", "nunique"),
    )
    for champ, espece in ESPECES.items():
        stats[champ] = jointure[jointure["nom_francais"] == espece].groupby("id_mun").size()

    mun = mun.merge(stats, left_on="id_mun", right_index=True, how="left")
    colonnes_nb = ["nb_obs", "nb_especes"] + list(ESPECES)
    mun[colonnes_nb] = mun[colonnes_nb].fillna(0).astype(int)
    km2 = mun.geometry.area / 1e6
    mun["obs_par_km2"] = (mun["nb_obs"] / km2.where(km2 > 0)).round(2)
    return mun.drop(columns="id_mun")


def sauvegarder_anciens():
    """Copie les GeoJSON actuels de la carte dans sauvegardes/AAAAMMJJ/."""
    dossier = DOSSIER_SAUVEGARDE / f"{datetime.now():%Y%m%d}"
    dossier.mkdir(parents=True, exist_ok=True)
    for nom in ["observations.geojson", "municipalites.geojson"]:
        source = DOSSIER_WEB / "data" / nom
        if source.exists():
            shutil.copy2(source, dossier / nom)
    journal(f"Anciens fichiers sauvegardés dans {dossier}")


def main():
    forcer = "--forcer" in sys.argv
    etat = json.loads(FICHIER_ETAT.read_text(encoding="utf-8")) if FICHIER_ETAT.exists() else {}

    url, date_maj = infos_ressource()
    journal(f"Source mise à jour le : {date_maj} (dernière traitée : {etat.get('date_source')})")
    if date_maj == etat.get("date_source") and not forcer:
        journal("Aucun changement : rien à faire.")
        return

    gpkg = DOSSIER_BRUT / f"flore_eee_{datetime.now():%Y%m%d}.gpkg"
    telecharger(url, gpkg)

    obs = nettoyer(garder_mauricie(lire_observations(gpkg)))
    mun = synthese_municipalites(obs)

    sauvegarder_anciens()
    (DOSSIER_WEB / "data").mkdir(parents=True, exist_ok=True)
    obs.to_crs(SCR_WEB).to_file(DOSSIER_WEB / "data" / "observations.geojson", driver="GeoJSON")
    mun.to_crs(SCR_WEB).to_file(DOSSIER_WEB / "data" / "municipalites.geojson", driver="GeoJSON")

    # Petit bilan pour comparer d'une mise à jour à l'autre
    bilan = obs["nom_francais"].value_counts().rename("nb_obs")
    bilan.to_csv(DOSSIER_PROJET / f"bilan_especes_{datetime.now():%Y%m%d}.csv", encoding="utf-8-sig")

    etat.update({
        "date_source": date_maj,
        "date_traitement": f"{datetime.now():%Y-%m-%d %H:%M}",
        "nb_observations": int(len(obs)),
        "nb_municipalites_avec_obs": int((mun["nb_obs"] > 0).sum()),
    })
    FICHIER_ETAT.write_text(json.dumps(etat, ensure_ascii=False, indent=2), encoding="utf-8")
    journal(f"Terminé : {len(obs)} observations, "
            f"{etat['nb_municipalites_avec_obs']} municipalités avec observations.")


if __name__ == "__main__":
    main()
