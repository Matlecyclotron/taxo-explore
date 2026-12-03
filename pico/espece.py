# Choix de l'espece du jour et lecture de sa fiche sur la carte SD.
#
# sd/especes/index.txt : nombre=N (+ version, graine)
# sd/especes/NNNN.txt  : une ligne 'cle=valeur' par champ, ASCII
# sd/especes/NNNN.jpg  : photo 400x480, JPEG baseline
#
# Fichiers lus ligne a ligne : rien n'est charge en entier.

import dates

DOSSIER = "/sd/especes"


def lire_cles(chemin):
    """Fichier 'cle=valeur' -> dict (lu ligne a ligne)."""
    out = {}
    with open(chemin) as f:
        for ligne in f:
            ligne = ligne.rstrip("\r\n")
            i = ligne.find("=")
            if i > 0:
                out[ligne[:i]] = ligne[i + 1:]
    return out


def nombre_especes(dossier=DOSSIER):
    return int(lire_cles(dossier + "/index.txt")["nombre"])


def numero_du_jour(y, m, d, n):
    """Meme espece toute la journee ; aucune repetition avant n jours."""
    return dates.days_from_civil(y, m, d) % n


def chemins(numero, dossier=DOSSIER):
    base = "%s/%04d" % (dossier, numero)
    return base + ".txt", base + ".jpg"


def espece_du_jour(y, m, d, dossier=DOSSIER):
    """-> (numero, fiche dict, chemin du JPEG)."""
    n = nombre_especes(dossier)
    k = numero_du_jour(y, m, d, n)
    txt, jpg = chemins(k, dossier)
    return k, lire_cles(txt), jpg
