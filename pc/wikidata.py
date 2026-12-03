"""Requetes SPARQL Wikidata (https://query.wikidata.org/sparql).

Proprietes : P3186 TAXREF ID (= cd_nom), P846 GBIF taxon ID, P3151 iNaturalist
taxon ID, P18 image Commons, lien de site frwiki.
"""

from web import get_json

SPARQL = "https://query.wikidata.org/sparql"


def requete(sparql):
    d = get_json(SPARQL, {"query": sparql, "format": "json"}, espace="wikidata",
                 timeout=300, headers={"Accept": "application/sparql-results+json"})
    return [{k: v["value"] for k, v in b.items()} for b in d["results"]["bindings"]]


def taxref_vers_gbif():
    """[(cd_nom, cle GBIF), ...] pour les elements qui ont les deux identifiants."""
    lignes = requete("""
SELECT ?taxref ?gbif WHERE {
  ?item wdt:P3186 ?taxref ;
        wdt:P846 ?gbif .
}""")
    out = []
    for l in lignes:
        try:
            out.append((int(l["taxref"]), int(l["gbif"])))
        except ValueError:
            pass
    return out
