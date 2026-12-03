"""Prepare le contenu de la carte SD de l'ecran "Espece du jour".

Etape 1 (selection) : especes valides de TAXREF v18, avec un nom francais,
reliees a GBIF par Wikidata (P3186 -> P846) et observees en France
metropolitaine d'apres GBIF.

Etape 2 (liens) : pour chaque espece retenue, Wikidata donne le titre de
l'article Wikipedia FR, les images Commons (P18) et l'identifiant iNaturalist
(P3151). Les especes sans article ni source de photo sont ecartees.

Etape 3 (textes) : fiche INPN si elle existe, sinon resume Wikipedia FR ;
accents retires, texte coupe sur une fin de phrase.

Etape 4 (photos) : iNaturalist d'abord, Commons en secours ; licence CC ou
domaine public ; animal detoure (rembg) sur fond blanc, cadre centre sur lui.
Exclusions manuelles dans pc/exclusions.txt, d'apres la planche-contact.

    python pc/prepare_especes.py --stats
    python pc/prepare_especes.py --apercu 20
    .venv/bin/python pc/prepare_especes.py --photos     # + planches dans pc/planches/
"""

import argparse
import collections
import os
import random
import sys

ICI = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, ICI)

import gbif      # noqa: E402
import photos    # noqa: E402
import taxref    # noqa: E402
import textes    # noqa: E402
import wikidata  # noqa: E402

# Classe (ou embranchement si pas de classe) -> libelle francais court.
GROUPES = {
    "Aves": "Oiseaux", "Mammalia": "Mammiferes", "Amphibia": "Amphibiens",
    "Squamata": "Reptiles", "Testudines": "Reptiles", "Reptilia": "Reptiles",
    "Actinopterygii": "Poissons", "Elasmobranchii": "Poissons",
    "Petromyzonti": "Poissons", "Insecta": "Insectes", "Arachnida": "Araignees",
    "Chilopoda": "Myriapodes", "Diplopoda": "Myriapodes",
    "Malacostraca": "Crustaces", "Gastropoda": "Mollusques",
    "Bivalvia": "Mollusques", "Cephalopoda": "Mollusques",
}

SEUIL_OBS = 100
GRAINE = 20261203        # graine fixe du melange (apercu, puis ordre des jours)


def groupe(e):
    return GROUPES.get(e["classe"]) or e["classe"] or e["phylum"] or "?"


def selection(dossier_taxref, regne="Animalia", seuil_obs=SEUIL_OBS, journal=print):
    """Especes retenues : [{cd_nom, nom, latin, ..., gbif, obs}], triees par cd_nom."""
    journal("Lecture de TAXREF...")
    especes = taxref.lire_especes(dossier_taxref, regne)
    journal("  %d especes valides avec un nom francais" % len(especes))

    journal("Correspondance TAXREF -> GBIF (Wikidata)...")
    par_cd = collections.defaultdict(set)
    for cd, cle in wikidata.taxref_vers_gbif():
        par_cd[cd].add(cle)
    journal("  %d especes reliees a GBIF"
            % sum(1 for cd in especes if par_cd.get(cd)))

    journal("Observations en France metropolitaine (GBIF)...")
    if regne != "Animalia":
        raise SystemExit("regne %s : cle GBIF a ajouter dans gbif.py" % regne)
    obs = gbif.especes_observees(journal=journal)
    journal("  %d especes GBIF observees" % len(obs))

    retenues = []
    for cd in sorted(especes):
        cles = sorted(par_cd.get(cd, ()))
        n = sum(obs.get(k, 0) for k in cles)
        if n >= seuil_obs:
            e = dict(especes[cd], cd_nom=cd, gbif=cles, obs=n)
            e["groupe"] = groupe(e)
            retenues.append(e)
    journal("  %d especes retenues (au moins %d observations)" % (len(retenues), seuil_obs))
    return retenues


def ajouter_liens(retenues, journal=print):
    """Ajoute article / images / inat ; ne garde que les especes qui ont un
    article Wikipedia FR et au moins une source de photo (Commons ou iNat)."""
    journal("Liens Wikidata (article, images, iNaturalist)...")
    liens = wikidata.liens(e["cd_nom"] for e in retenues)
    gardees = []
    for e in retenues:
        l = liens.get(e["cd_nom"], {})
        e["wikidata"] = l.get("items", [])
        e["article"] = l.get("article")
        e["images"] = l.get("images", [])
        e["inat"] = l.get("inat", [])
        if e["article"] and (e["images"] or e["inat"]):
            gardees.append(e)
    journal("  %d especes avec un article Wikipedia FR et une source de photo"
            % len(gardees))
    return gardees


def afficher_stats(retenues):
    print()
    print("Repartition par groupe :")
    c = collections.Counter(e["groupe"] for e in retenues)
    for g, n in c.most_common(25):
        print("  %-16s %5d" % (g, n))
    print()
    print("Par nombre d'observations :")
    for s in (100, 500, 1000, 10000):
        print("  >= %-6d %5d especes" % (s, sum(1 for e in retenues if e["obs"] >= s)))
    print()
    print("Exemples (une espece sur %d) :" % max(1, len(retenues) // 15))
    for e in retenues[::max(1, len(retenues) // 15)]:
        print("  %7d  %-28s %-28s %-11s %7d obs  wiki: %s"
              % (e["cd_nom"], e["nom"][:28], e["latin"][:28], e["groupe"][:11],
                 e["obs"], e["article"]))


def lignes_fiche(e, t, photo=None):
    """Lignes 'cle=valeur' de la fiche NNNN.txt (texte deja sans accents)."""
    lignes = [
        "nom=" + textes.sans_accents(e["nom"]),
        "latin=" + textes.sans_accents(e["latin"]),
        "groupe=" + textes.sans_accents("%s - %s" % (e["groupe"], e["famille"])
                                        if e["famille"] else e["groupe"]),
    ]
    if t["taille"]:
        lignes.append("taille=" + t["taille"])
    lignes.append("texte=" + t["texte"])
    lignes.append("source_texte=" + t["source_texte"])
    if photo:
        lignes.append("photo=" + photo)
    return lignes


def apercu(retenues, n):
    """Affiche n fiches tirees au hasard (graine fixe), sans photo."""
    hasard = random.Random(GRAINE)
    echantillon = hasard.sample(retenues, min(n, len(retenues)))
    sans_texte = 0
    for e in echantillon:
        t = textes.texte_espece(e)
        print()
        print("# cd_nom %d, %d observations, article : %s"
              % (e["cd_nom"], e["obs"], e["article"]))
        if not t:
            sans_texte += 1
            print("# -> ecartee : pas de texte d'au moins %d caracteres" % textes.TEXTE_MIN)
            continue
        print("\n".join(lignes_fiche(e, t, "(etape 4)")))
    print()
    print("%d fiches sur %d ont un texte." % (len(echantillon) - sans_texte, len(echantillon)))


EXCLUSIONS = os.path.join(ICI, "exclusions.txt")


def preparer_fiches(retenues, journal=print):
    """Texte puis photo pour chaque espece ; ne garde que les especes completes.

    Renvoie [{"espece", "texte", "photo"}], dans l'ordre de `retenues`.
    """
    journal("Textes...")
    avec_texte = []
    for e in retenues:
        t = textes.texte_espece(e)
        if t:
            avec_texte.append((e, t))
    journal("  %d especes avec un texte" % len(avec_texte))

    journal("Informations photo (iNaturalist, Commons)...")
    inat = photos.infos_inat(i for e, _ in avec_texte for i in e["inat"])
    commons = photos.infos_commons(f for e, _ in avec_texte for f in e["images"])
    exclusions = photos.lire_exclusions(EXCLUSIONS)

    journal("Photos (telechargement, detourage, recadrage)...")
    fiches = []
    for n, (e, t) in enumerate(avec_texte):
        ph = photos.photo_espece(e, commons, inat, exclusions.get(e["cd_nom"], ()))
        if ph:
            fiches.append({"espece": e, "texte": t, "photo": ph})
        if n % 100 == 0:
            journal("  %d / %d" % (n, len(avec_texte)))
    detourees = sum(1 for f in fiches if f["photo"]["detouree"])
    journal("  %d especes avec texte et photo (%d detourees, %d photo entiere)"
            % (len(fiches), detourees, len(fiches) - detourees))
    return fiches


def main():
    p = argparse.ArgumentParser(description=__doc__,
                                formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("--taxref", default=os.path.join(ICI, "..", "data", "dwca-taxref"),
                   help="dossier de l'archive Darwin Core TAXREF decompressee")
    p.add_argument("--regne", default="Animalia")
    p.add_argument("--min-obs", type=int, default=SEUIL_OBS,
                   help="observations GBIF minimales en metropole (defaut %d)" % SEUIL_OBS)
    p.add_argument("--stats", action="store_true",
                   help="affiche la selection d'especes et s'arrete")
    p.add_argument("--apercu", type=int, metavar="N",
                   help="affiche N fiches en texte, sans photo, et s'arrete")
    p.add_argument("--photos", action="store_true",
                   help="prepare textes et photos, puis la planche-contact (pc/planches/)")
    a = p.parse_args()

    retenues = selection(a.taxref, a.regne, a.min_obs)
    retenues = ajouter_liens(retenues)
    if a.stats:
        afficher_stats(retenues)
        return
    if a.apercu:
        apercu(retenues, a.apercu)
        return
    if a.photos:
        import planche_contact
        fiches = preparer_fiches(retenues)
        for chemin in planche_contact.planches(fiches):
            print(chemin)
        return
    raise SystemExit("Ecriture de sd/ : etape 5, pas encore ecrite.")


if __name__ == "__main__":
    main()
