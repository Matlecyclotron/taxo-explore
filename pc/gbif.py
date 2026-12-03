"""Presence en France metropolitaine d'apres les observations GBIF.

Le code pays FR de GBIF exclut l'outre-mer (GF, RE, YT, GP, MQ, NC, PF...).
On compte les observations par espece (facette speciesKey). L'API limite
facetLimit a 1 000 par page et facetOffset a 10 000 (mesure en decembre 2026),
soit 11 000 especes au plus par filtre : on decoupe par classe, puis par ordre.
Les parametres prefixes (speciesKey.facetLimit) sont ignores par l'API : on
utilise facetLimit / facetOffset, communs a la seule facette demandee.
"""

from web import get_json

API = "https://api.gbif.org/v1/occurrence/search"
PAGE = 1000
MAX_DECALAGE = 10000
ANIMALIA = 1


def _facette(champ, filtres, decalage=0, limite=PAGE):
    params = dict(filtres, limit=0, facet=champ, facetLimit=limite,
                  facetOffset=decalage)
    d = get_json(API, params, espace="gbif")
    for f in d.get("facets", []):
        return [(int(c["name"]), c["count"]) for c in f["counts"]]
    return []


def _especes_sous(filtres):
    """Toutes les especes sous un filtre, ou None si la pagination ne suffit pas."""
    out = {}
    decalage = 0
    while decalage <= MAX_DECALAGE:
        page = _facette("speciesKey", filtres, decalage)
        for k, n in page:
            out[k] = n
        if len(page) < PAGE:
            return out
        decalage += PAGE
    return None


NIVEAUX = ("phylumKey", "classKey", "orderKey", "familyKey")


def _total(filtres):
    return get_json(API, dict(filtres, limit=0), espace="gbif")["count"]


def _decouper(filtres, niveau, journal):
    """Especes sous `filtres`, en decoupant par rangs successifs si besoin.

    Les observations sans cle au rang de decoupage sont perdues. Au rang de
    l'embranchement, ce sont des observations non identifiees (sans espece).
    Plus bas, ce peut etre des especes reelles : les poissons osseux n'ont pas
    de classe dans le referentiel GBIF. Les pertes sont journalisees.
    """
    res = _especes_sous(filtres)
    if res is not None:
        return res
    if niveau >= len(NIVEAUX):
        raise RuntimeError("%s : impossible de lister toutes les especes" % filtres)
    champ = NIVEAUX[niveau]
    groupes = _facette(champ, filtres, limite=PAGE)
    perte = _total(filtres) - sum(c for _, c in groupes)
    if perte:
        journal("  taxon %s : %d observations sans %s" % (filtres["taxon_key"], perte, champ))
    res = {}
    for cle, _ in groupes:
        res.update(_decouper(dict(filtres, taxon_key=cle), niveau + 1, journal))
    return res


# Filtres communs a toutes les requetes d'observations :
#  - coordonnees dans la boite metropole + Corse (ecarte les donnees d'outre-mer
#    saisies avec le code FR et les specimens de musee sans coordonnees) ;
#  - presence confirmee (pas les donnees d'absence) ;
#  - ni specimen vivant (zoos, aquariums, elevages), ni fossile.
FILTRES_METROPOLE = {
    "decimalLatitude": "41.2,51.2",
    "decimalLongitude": "-5.3,9.7",
    "occurrenceStatus": "PRESENT",
    "basisOfRecord": ["HUMAN_OBSERVATION", "MACHINE_OBSERVATION",
                      "PRESERVED_SPECIMEN", "MATERIAL_SAMPLE",
                      "OBSERVATION", "OCCURRENCE"],
}


def especes_observees(pays="FR", taxon=ANIMALIA, journal=print):
    """{speciesKey GBIF: nombre d'observations en France metropolitaine}."""
    filtres = dict(FILTRES_METROPOLE, country=pays, taxon_key=taxon)
    return _decouper(filtres, 0, journal)


def nom_espece(cle):
    """Nom latin canonique d'une espece GBIF (un appel par espece, en cache)."""
    d = get_json("https://api.gbif.org/v1/species/%d" % cle, espace="gbif-especes",
                 absent_ok=True)
    if not d:
        return None
    return d.get("canonicalName") or d.get("species")
