"""Planche-contact des photos preparees, pour reperer les detourages rates.

Chaque vignette porte le cd_nom et l'identifiant de la photo : pour ecarter
une photo, ajouter '<cd_nom> <photo>' dans pc/exclusions.txt et relancer
prepare_especes.py --photos (le candidat suivant est alors essaye).
Une bordure rouge signale un detourage rate (photo entiere recadree).
"""

import os

from PIL import Image, ImageDraw, ImageFont

ICI = os.path.dirname(os.path.abspath(__file__))
DOSSIER = os.path.join(ICI, "planches")

COLONNES, LIGNES = 10, 8           # 80 especes par page
L, H = 160, 192                    # vignettes (zone photo 400x480 reduite)
LEGENDE = 34
MARGE = 6


def _police(taille):
    for chemin in ("/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf", "DejaVuSans.ttf"):
        try:
            return ImageFont.truetype(chemin, taille)
        except OSError:
            pass
    return ImageFont.load_default()


def planches(fiches, dossier=DOSSIER):
    """Ecrit pc/planches/planche_NN.png ; renvoie la liste des chemins."""
    os.makedirs(dossier, exist_ok=True)
    for ancien in os.listdir(dossier):
        if ancien.startswith("planche_") and ancien.endswith(".png"):
            os.remove(os.path.join(dossier, ancien))
    f_nom, f_id = _police(11), _police(10)
    par_page = COLONNES * LIGNES
    chemins = []
    for page in range(0, len(fiches), par_page):
        lot = fiches[page:page + par_page]
        img = Image.new("RGB", (COLONNES * (L + MARGE) + MARGE,
                                LIGNES * (H + LEGENDE + MARGE) + MARGE), (60, 60, 60))
        d = ImageDraw.Draw(img)
        for k, f in enumerate(lot):
            x = MARGE + (k % COLONNES) * (L + MARGE)
            y = MARGE + (k // COLONNES) * (H + LEGENDE + MARGE)
            ph = f["photo"]
            with Image.open(ph["chemin"]) as im:
                img.paste(im.convert("RGB").resize((L, H), Image.LANCZOS), (x, y))
            if not ph["detouree"]:
                d.rectangle((x, y, x + L - 1, y + H - 1), outline=(230, 40, 40), width=3)
            e = f["espece"]
            d.text((x, y + H + 2), e["nom"][:26], fill=(255, 255, 255), font=f_nom)
            d.text((x, y + H + 17), "%d %s" % (e["cd_nom"], ph["fichier"][:22]),
                   fill=(200, 200, 120), font=f_id)
        chemin = os.path.join(dossier, "planche_%02d.png" % (page // par_page + 1))
        img.save(chemin)
        chemins.append(chemin)
    return chemins
