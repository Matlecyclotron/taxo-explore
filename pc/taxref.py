"""Lecture de TAXREF v18 (archive Darwin Core publiee sur GBIF).

Archive : https://ipt.gbif.fr/archive.do?r=taxref, decompressee dans
data/dwca-taxref/ (taxon.txt, vernacularname.txt, meta.xml).
"""

import csv
import os
import re

csv.field_size_limit(10 ** 8)

# Colonnes de taxon.txt (verifiees sur meta.xml de la v18).
COLONNES = ("id", "taxonID", "scientificNameID", "acceptedNameUsageID",
            "parentNameUsageID", "originalNameUsageID", "scientificName",
            "acceptedNameUsage", "kingdom", "phylum", "class", "order",
            "superfamily", "family", "subfamily", "tribe", "subtribe", "genus",
            "subgenus", "specificEpithet", "infraspecificEpithet",
            "cultivarEpithet", "taxonRank", "scientificNameAuthorship",
            "vernacularName", "taxonRemarks", "references")

_ARTICLE = re.compile(r"\s*\((?:Le|La|Les|L'|L’)\)\s*$", re.IGNORECASE)


def nettoyer_nom_vernaculaire(brut):
    """'Salamandre tachetee (La), Salamandre commune' -> 'Salamandre tachetee'.

    TAXREF donne parfois plusieurs noms separes par une virgule : on garde le
    premier, qui est le nom principal.
    """
    nom = brut.split(",")[0].strip()
    nom = _ARTICLE.sub("", nom).strip()
    return nom[:1].upper() + nom[1:] if nom else ""


def _lignes(chemin):
    with open(chemin, encoding="utf-8", newline="") as f:
        r = csv.reader(f, delimiter="\t", quoting=csv.QUOTE_NONE)
        entete = next(r)
        for ligne in r:
            yield dict(zip(entete, ligne))


def noms_vernaculaires_fr(dossier):
    """cd_nom -> premier nom francais de vernacularname.txt (France ou metropole)."""
    noms = {}
    for l in _lignes(os.path.join(dossier, "vernacularname.txt")):
        if l["language"] != "Français":
            continue
        if l["countryCode"] not in ("France", "France métropolitaine"):
            continue
        noms.setdefault(l["id"], l["vernacularName"])
    return noms


def lire_especes(dossier, regne="Animalia"):
    """Especes valides du regne demande, avec un nom vernaculaire francais.

    Renvoie {cd_nom (int): {nom, latin, auteur, phylum, classe, ordre, famille}}.
    Pas de filtre geographique ici : l'archive n'a pas de statut de presence.
    """
    secours = noms_vernaculaires_fr(dossier)
    especes = {}
    for l in _lignes(os.path.join(dossier, "taxon.txt")):
        if l["taxonRank"] != "species" or l["kingdom"] != regne:
            continue
        if l["taxonID"] != l["acceptedNameUsageID"]:
            continue                      # synonyme
        brut = l["vernacularName"] or secours.get(l["taxonID"], "")
        nom = nettoyer_nom_vernaculaire(brut)
        if not nom:
            continue
        especes[int(l["taxonID"])] = {
            "nom": nom,
            "latin": l["scientificName"],
            "auteur": l["scientificNameAuthorship"],
            "phylum": l["phylum"],
            "classe": l["class"],
            "ordre": l["order"],
            "famille": l["family"],
        }
    return especes


# ------------------------------------------------------------ API (milieu)

API = "https://taxref.mnhn.fr/api/taxa/%d"
MILIEUX = {   # code habitat TAXREF (https://taxref.mnhn.fr/api/habitats)
    1: "marin", 2: "eau douce", 3: "terrestre", 4: "marin et eau douce",
    5: "marin et terrestre", 6: "eau saumatre", 7: "continental",
    8: "terrestre et eau douce",
}


def milieu(cd_nom):
    """Code habitat TAXREF (1 a 8) d'une espece, ou None.

    Champ absent de l'archive GBIF : un appel a l'API TAXREF par espece
    (mis en cache). Une erreur serveur n'est pas mise en cache (API instable).
    """
    from web import ErreurHTTP, get_json
    try:
        d = get_json(API % cd_nom, espace="taxref-api", absent_ok=True, essais=2,
                     headers={"Accept": "application/hal+json"})
    except ErreurHTTP:
        return None
    try:
        return int((d or {}).get("habitat"))
    except (TypeError, ValueError):
        return None
