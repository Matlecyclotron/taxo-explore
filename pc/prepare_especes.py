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

Etape 5 (carte SD) : especes completes (texte + photo) dans un ordre fixe
(graine), ecrites dans sd/especes/NNNN.txt + NNNN.jpg, avec index.txt.

    python pc/prepare_especes.py --stats
    python pc/prepare_especes.py --apercu 20
    .venv/bin/python pc/prepare_especes.py --photos     # + planches dans pc/planches/
    .venv/bin/python pc/prepare_especes.py              # remplit sd/
    .venv/bin/python pc/prepare_especes.py --nombre 365
    .venv/bin/python pc/prepare_especes.py --milieux 20  # essai : 20 phrases IA en direct
    .venv/bin/python pc/prepare_especes.py --milieux     # toutes les phrases, par lot
"""

import argparse
import collections
import hashlib
import os
import random
import shutil
import sys
import time

ICI = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, ICI)

import gbif      # noqa: E402
import milieux   # noqa: E402
import photos    # noqa: E402
import polices   # noqa: E402
import taxref    # noqa: E402
import textes    # noqa: E402
import wikidata  # noqa: E402

# Libelle francais court du groupe : d'abord l'ordre (reptiles sans classe
# dans TAXREF, arachnides a separer), puis la classe, puis l'embranchement.
ORDRES = {
    "Squamata": "Reptiles", "Chelonii": "Reptiles", "Testudines": "Reptiles",
    "Araneae": "Araignées", "Scorpiones": "Scorpions",
    "Ixodida": "Acariens", "Trombidiformes": "Acariens",
}
CLASSES = {
    "Aves": "Oiseaux", "Mammalia": "Mammifères", "Amphibia": "Amphibiens",
    "Reptilia": "Reptiles", "Squamata": "Reptiles", "Testudines": "Reptiles",
    "Actinopterygii": "Poissons", "Elasmobranchii": "Poissons",
    "Holocephali": "Poissons", "Petromyzonti": "Poissons",
    "Leptocardii": "Céphalocordés",
    "Ascidiacea": "Ascidies", "Thaliacea": "Salpes",
    "Insecta": "Insectes", "Entognatha": "Collemboles", "Arachnida": "Arachnides",
    "Chilopoda": "Myriapodes", "Diplopoda": "Myriapodes",
    "Malacostraca": "Crustacés", "Hexanauplia": "Crustacés",
    "Copepoda": "Crustacés", "Branchiopoda": "Crustacés",
    "Gastropoda": "Mollusques", "Bivalvia": "Mollusques", "Cephalopoda": "Mollusques",
    "Polychaeta": "Annélides", "Clitellata": "Annélides",
    "Anthozoa": "Cnidaires", "Hydrozoa": "Cnidaires", "Scyphozoa": "Méduses",
    "Tentaculata": "Cténophores",
    "Echinoidea": "Oursins", "Holothuroidea": "Holothuries",
    "Asteroidea": "Étoiles de mer", "Ophiuroidea": "Ophiures",
    "Gymnolaemata": "Bryozoaires", "Phylactolaemata": "Bryozoaires",
    "Sipunculidea": "Siponcles",
}
EMBRANCHEMENTS = {
    "Platyhelminthes": "Vers plats", "Xenacoelomorpha": "Vers plats",
    "Annelida": "Annélides", "Cnidaria": "Cnidaires", "Mollusca": "Mollusques",
    "Echinodermata": "Échinodermes", "Bryozoa": "Bryozoaires",
}

SEUIL_OBS = 100
GRAINE = 20261203        # graine fixe : apercu et ordre des jours


def groupe(e):
    return (ORDRES.get(e["ordre"]) or CLASSES.get(e["classe"])
            or EMBRANCHEMENTS.get(e["phylum"]) or e["classe"] or e["phylum"] or "?")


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


def lignes_fiche(e, t, photo=None, milieu=None):
    """Lignes 'cle=valeur' de la fiche NNNN.txt (texte deja sans accents)."""
    lignes = [
        "nom=" + textes.pour_affichage(e["nom"]),
        "latin=" + textes.pour_affichage(e["latin"]),
        "groupe=" + textes.pour_affichage("%s - %s" % (e["groupe"], e["famille"])
                                        if e["famille"] else e["groupe"]),
    ]
    if t["taille"]:
        lignes.append("taille=" + t["taille"])
    if milieu:
        lignes.append("milieu=" + milieu["milieu"])
    lignes.append("texte=" + t["texte"])
    lignes.append("source_texte=" + t["source_texte"])
    if milieu:
        lignes.append("source_milieu=" + milieu["source_milieu"])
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
    journal("Milieux (code TAXREF, phrases IA en cache)...")
    for f in fiches:
        f["milieu"] = milieux.milieu_espece(f["espece"], f["texte"]["texte"])
    journal("  %d phrases IA, %d codes TAXREF seuls, %d sans milieu" % (
        sum(1 for f in fiches if f["milieu"] and f["milieu"]["source_milieu"] != "TAXREF"),
        sum(1 for f in fiches if f["milieu"] and f["milieu"]["source_milieu"] == "TAXREF"),
        sum(1 for f in fiches if not f["milieu"])))
    detourees = sum(1 for f in fiches if f["photo"]["detouree"])
    journal("  %d especes avec texte et photo (%d detourees, %d photo entiere)"
            % (len(fiches), detourees, len(fiches) - detourees))
    return fiches


SD = os.path.join(ICI, "..", "sd")


def cle_ordre(cd_nom):
    """Rang pseudo-aleatoire fixe d'une espece : ajouter ou retirer une espece
    ne bouleverse pas l'ordre des autres (contrairement a un shuffle)."""
    return hashlib.sha1(("%d-%d" % (GRAINE, cd_nom)).encode()).hexdigest()


def verifier_lignes(lignes, cd_nom):
    """Le Pico lit des lignes 'cle=valeur' en UTF-8, limitees aux caracteres
    de sa police (pc/polices.py)."""
    for l in lignes:
        cle, egal, valeur = l.partition("=")
        if not egal or not valeur or "\n" in l or "\r" in l:
            raise ValueError("cd_nom %d : ligne invalide %r" % (cd_nom, l))
        hors = [c for c in l if c not in polices.JEU]
        if hors:
            raise ValueError("cd_nom %d : caracteres %r absents de la police dans %r"
                             % (cd_nom, hors, l))


def ecrire_sd(fiches, nombre=None, dossier=SD, journal=print):
    """Ecrit dossier/especes/ (NNNN.txt, NNNN.jpg, index.txt) et dossier/liste.txt.

    Le dossier especes/ est reconstruit entierement (dossier temporaire puis
    remplacement) : aucune fiche perimee ne peut y rester.
    """
    fiches = sorted(fiches, key=lambda f: cle_ordre(f["espece"]["cd_nom"]))
    if nombre:
        fiches = fiches[:nombre]
    final = os.path.join(dossier, "especes")
    tmp = final + ".tmp"
    shutil.rmtree(tmp, ignore_errors=True)
    os.makedirs(tmp)
    liste = []
    for i, f in enumerate(fiches):
        e = f["espece"]
        lignes = lignes_fiche(e, f["texte"], f["photo"]["credit"], f.get("milieu"))
        verifier_lignes(lignes, e["cd_nom"])
        with open(os.path.join(tmp, "%04d.txt" % i), "w", encoding="utf-8",
                  newline="\n") as out:
            out.write("\n".join(lignes) + "\n")
        shutil.copyfile(f["photo"]["chemin"], os.path.join(tmp, "%04d.jpg" % i))
        liste.append("%04d\t%d\t%s\t%s" % (i, e["cd_nom"], textes.pour_affichage(e["nom"]),
                                           e["latin"]))
    with open(os.path.join(tmp, "index.txt"), "w", encoding="ascii", newline="\n") as out:
        out.write("nombre=%d\nversion=%s\ngraine=%d\n"
                  % (len(fiches), time.strftime("%Y-%m-%d"), GRAINE))
    shutil.rmtree(final, ignore_errors=True)
    os.replace(tmp, final)
    with open(os.path.join(dossier, "milieux.txt"), "w", encoding="utf-8", newline="\n") as out:
        out.write("# numero\tsource\tnom\tmilieu (a relire)\n")
        for i, f in enumerate(fiches):
            m = f.get("milieu") or {}
            out.write("%04d\t%s\t%s\t%s\n" % (
                i, "IA" if m.get("source_milieu", "TAXREF") != "TAXREF" else "TAXREF",
                textes.pour_affichage(f["espece"]["nom"]), m.get("milieu", "")))
    with open(os.path.join(dossier, "liste.txt"), "w", encoding="utf-8", newline="\n") as out:
        out.write("# numero\tcd_nom\tnom\tlatin (pour le PC, pas pour la carte SD)\n")
        out.write("\n".join(liste) + "\n")
    journal("%d especes ecrites dans %s" % (len(fiches), os.path.normpath(final)))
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
    p.add_argument("--milieux", type=int, nargs="?", const=0, metavar="N",
                   help="redige les phrases de milieu par IA : N especes en direct "
                        "(essai), ou toutes par lot si N est omis")
    p.add_argument("--nombre", type=int, metavar="N",
                   help="n'ecrire que N especes dans sd/ (defaut : toutes)")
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
    fiches = preparer_fiches(retenues)
    if a.milieux is not None:
        demandes = milieux.a_generer(fiches)
        print("Phrases de milieu a rediger : %d" % len(demandes))
        if a.milieux:
            milieux.generer_direct(demandes[:a.milieux])
        else:
            milieux.generer_lot(demandes)
        return
    ecrire_sd(fiches, a.nombre)


if __name__ == "__main__":
    main()
