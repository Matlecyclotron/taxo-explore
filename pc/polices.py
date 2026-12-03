#!/usr/bin/env python3
"""Convertit une police TrueType en police bitmap pour le Pico (avec accents).

Les polices du firmware (bitmap8...) n'ont que l'ASCII. On rend donc chaque
caractere sur le PC avec Pillow, sans anticrenelage (comme l'e-ink), et on le
stocke en segments horizontaux : le Pico dessine un segment par appel a
`rectangle` (pico/police.py). La maquette utilise le meme fichier : le rendu
PC et le rendu du cadre sont identiques.

    python pc/polices.py                       # -> pico/polices/sans-gras-1.bin ... -4.bin
    python pc/polices.py --echelles 1 2 3 4 5  # astro-weather-hub (chiffre Kp en taille 5)

Module commun a taxo-explore et astro-weather-hub : garder les deux copies
identiques (pico/police.py aussi).

Format (petit-boutiste) :
    b"PF1", echelle (1 o), nombre de caracteres n (2 o)
    n x [code (2 o), avance (1 o), position des segments (2 o), nb segments (1 o)]
    segments : [dy + 128, dx + 128, longueur] (3 o chacun), dy et dx relatifs
    au point (x, y) passe a text() (coin haut gauche, comme PicoGraphics).

Police : DejaVu Sans Bold (licence libre Bitstream Vera / domaine public, voir
pico/polices/LICENCE.txt).
"""

import os
import struct
import sys
import unicodedata

from PIL import Image, ImageDraw, ImageFont

ICI = os.path.dirname(os.path.abspath(__file__))
SORTIE = os.path.join(ICI, "..", "pico", "polices")
TTF = "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf"
LICENCE_TTF = "/usr/share/doc/fonts-dejavu-core/copyright"
ECHELLES = (1, 2, 3, 4)          # = parametre `scale` de layout.py
TAILLE_PAR_ECHELLE = 9           # taille de police (px) pour scale 1 (comme la maquette)

# ASCII, Latin-1, Latin etendu A (noms d'auteurs : Lukasz, Dvorak...) et
# ponctuation typographique.
CARACTERES = "".join(sorted(set(    # tries : le Pico cherche par dichotomie
    [chr(c) for c in range(0x20, 0x7F)]
    + [chr(c) for c in range(0xA0, 0x180)]
    + [chr(c) for c in (0x2009, 0x2013, 0x2014, 0x2018, 0x2019, 0x201A, 0x201C,
                        0x201D, 0x201E, 0x2022, 0x2026, 0x202F, 0x2032, 0x2033,
                        0x2039, 0x203A, 0x20AC, 0x2212)])))
JEU = set(CARACTERES)

_REMPLACEMENTS = {"‐": "-", "‑": "-", "­": "", "​": "",
                  " ": " ", " ": " ", " ": " ", " ": " "}


def pour_police(texte):
    """Texte limite aux caracteres de la police : les autres sont remplaces
    (decomposition Unicode : 'ǎ' -> 'a', '‑' -> '-') ou supprimes."""
    out = []
    for c in texte:
        c = _REMPLACEMENTS.get(c, c)
        if c in JEU or c == "":
            out.append(c)
            continue
        base = "".join(b for b in unicodedata.normalize("NFKD", c)
                       if not unicodedata.combining(b))
        out.append("".join(b for b in base if b in JEU))
    return "".join(out)


def segments(police, c, echelle):
    """Segments (dy, dx, longueur) du caractere, rendu comme la maquette
    historique : draw.text((x, y - echelle))."""
    marge = 4 * police.size
    im = Image.new("1", (6 * police.size, 6 * police.size), 0)
    d = ImageDraw.Draw(im)
    d.fontmode = "1"
    d.text((marge, marge - echelle), c, font=police, fill=1)
    px = im.load()
    out = []
    for yy in range(im.height):
        xx = 0
        while xx < im.width:
            if px[xx, yy]:
                debut = xx
                while xx < im.width and px[xx, yy]:
                    xx += 1
                out.append((yy - marge, debut - marge, xx - debut))
            else:
                xx += 1
    return out


def convertir(echelle, ttf=TTF):
    police = ImageFont.truetype(ttf, TAILLE_PAR_ECHELLE * echelle)
    index, donnees = [], bytearray()
    for c in CARACTERES:
        segs = segments(police, c, echelle)
        avance = int(round(police.getlength(c)))
        if len(segs) > 255:
            raise ValueError("%r : trop de segments (%d)" % (c, len(segs)))
        index.append(struct.pack("<HBHB", ord(c), avance, len(donnees) // 3, len(segs)))
        for dy, dx, n in segs:
            donnees += bytes((dy + 128, dx + 128, n))
    if len(donnees) // 3 > 0xFFFF:
        raise ValueError("police trop grande")
    return (b"PF1" + struct.pack("<BH", echelle, len(index))
            + b"".join(index) + bytes(donnees))


def main():
    import argparse
    ap = argparse.ArgumentParser(description="Polices bitmap avec accents pour le Pico")
    ap.add_argument("--echelles", type=int, nargs="+", default=list(ECHELLES),
                    help="valeurs de `scale` utilisees par layout.py (defaut 1 2 3 4)")
    args = ap.parse_args()
    os.makedirs(SORTIE, exist_ok=True)
    for e in args.echelles:
        b = convertir(e)
        chemin = os.path.join(SORTIE, "sans-gras-%d.bin" % e)
        with open(chemin, "wb") as f:
            f.write(b)
        print("%s : %d caracteres, %d octets" % (os.path.relpath(chemin), len(CARACTERES), len(b)))
    if os.path.exists(LICENCE_TTF):
        with open(LICENCE_TTF, encoding="utf-8") as f:
            texte = f.read()
        with open(os.path.join(SORTIE, "LICENCE.txt"), "w", encoding="utf-8") as f:
            f.write("Polices bitmap tirees de DejaVu Sans Bold (pc/polices.py).\n"
                    "Licence de la police d'origine :\n\n" + texte)
    else:
        print("Licence de DejaVu introuvable (%s)" % LICENCE_TTF, file=sys.stderr)


if __name__ == "__main__":
    main()
