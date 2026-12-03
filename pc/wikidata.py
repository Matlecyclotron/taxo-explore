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


_REQ_LIENS = """
SELECT ?taxref ?item ?article ?image ?inat WHERE {
  VALUES ?taxref { %s }
  ?item wdt:P3186 ?taxref .
  OPTIONAL { ?article schema:about ?item ;
                      schema:isPartOf <https://fr.wikipedia.org/> . }
  OPTIONAL { ?item wdt:P18 ?image . }
  OPTIONAL { ?item wdt:P3151 ?inat . }
}"""

PAQUET = 300


def _titre_wikipedia(url):
    """'https://fr.wikipedia.org/wiki/Pic_noir' -> 'Pic noir'."""
    from urllib.parse import unquote
    return unquote(url.rsplit("/wiki/", 1)[1]).replace("_", " ")


def _fichier_commons(url):
    """'http://commons.wikimedia.org/wiki/Special:FilePath/A%20b.jpg' -> 'A b.jpg'."""
    from urllib.parse import unquote
    return unquote(url.rsplit("/", 1)[1])


def liens(cd_noms):
    """{cd_nom: {"items", "article", "images", "inat"}} pour les cd_nom donnes.

    Plusieurs elements Wikidata peuvent porter le meme cd_nom : on les garde
    tous (items) et on reunit leurs liens. article : titre frwiki (ou None),
    images : fichiers Commons P18 (liste), inat : identifiants iNaturalist.
    Requetes par paquets de PAQUET identifiants (cache : meme paquet, meme URL).
    """
    cd_noms = sorted(set(cd_noms))
    out = {}
    for i in range(0, len(cd_noms), PAQUET):
        paquet = cd_noms[i:i + PAQUET]
        valeurs = " ".join('"%d"' % cd for cd in paquet)
        for l in requete(_REQ_LIENS % valeurs):
            cd = int(l["taxref"])
            e = out.setdefault(cd, {"items": [], "article": None,
                                    "images": [], "inat": []})
            q = l["item"].rsplit("/", 1)[1]
            if q not in e["items"]:
                e["items"].append(q)
            if "article" in l and not e["article"]:
                e["article"] = _titre_wikipedia(l["article"])
            if "image" in l:
                f = _fichier_commons(l["image"])
                if f not in e["images"]:
                    e["images"].append(f)
            if "inat" in l and l["inat"] not in e["inat"]:
                e["inat"].append(l["inat"])
    return out
