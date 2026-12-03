#!/usr/bin/env python3
"""Genere une maquette PNG 800x480 de l'ecran, sans materiel.

Reutilise tel quel le code du Pico (pico/layout.py, espece.py) en lui
fournissant une fausse PicoGraphics et un faux jpegdec bases sur Pillow.
Lit les fiches de sd/especes/ (etape 5 : prepare_especes.py).

    python pc/render_mockup.py                         # espece du 2026-12-03
    python pc/render_mockup.py --date 2027-06-10 --vive -o pc/maquette_juin_2027.png
    python pc/render_mockup.py --index 42              # forcer une espece
"""

import argparse
import os
import sys

from PIL import Image, ImageDraw, ImageFont

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, "..", "pico"))
sys.modules.setdefault("network", type(sys)("network"))   # portail.py, hors Pico

import espece   # noqa: E402
import layout   # noqa: E402

# Couleurs approximatives des encres reelles (Pimoroni, palette "desaturee")
PALETTE = {
    0: (0, 0, 0),         # noir
    1: (255, 255, 255),   # blanc
    2: (58, 91, 70),      # vert
    3: (61, 59, 94),      # bleu
    4: (156, 72, 75),     # rouge
    5: (208, 190, 71),    # jaune
    6: (177, 106, 73),    # orange
    7: (255, 255, 255),   # "taupe"/clean
}
# Variante plus saturee pour mieux lire la maquette a l'ecran
PALETTE_VIVE = {0: (0, 0, 0), 1: (255, 255, 255), 2: (0, 160, 60), 3: (30, 60, 200),
                4: (220, 30, 30), 5: (255, 220, 0), 6: (255, 130, 0), 7: (255, 255, 255)}
# Couleurs "pures" vers lesquelles jpegdec trame (approximation)
PALETTE_TRAME = (0, 0, 0, 255, 255, 255, 0, 160, 60, 30, 60, 200,
                 220, 30, 30, 255, 220, 0, 255, 130, 0)

FONT_CANDIDATES = (
    "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf",
    "DejaVuSans-Bold.ttf", "arialbd.ttf", "Arial Bold.ttf",
)


class FakePicoGraphics:
    """Imitation minimale de picographics.PicoGraphics (DISPLAY_INKY_FRAME_7)."""

    def __init__(self, palette, width=800, height=480):
        self.palette = palette
        self.img = Image.new("RGB", (width, height), palette[1])
        self.draw = ImageDraw.Draw(self.img)
        self.draw.fontmode = "1"          # pas d'anti-aliasing, comme l'e-ink
        self.pen = palette[0]
        self._fonts = {}

    def _font(self, scale):
        if scale not in self._fonts:
            size = int(9 * scale)
            for path in FONT_CANDIDATES:
                try:
                    self._fonts[scale] = ImageFont.truetype(path, size)
                    break
                except OSError:
                    continue
            else:
                self._fonts[scale] = ImageFont.load_default(size)
        return self._fonts[scale]

    # --- API PicoGraphics utilisee par layout.py
    def set_font(self, name):
        pass

    def set_pen(self, idx):
        self.pen = self.palette[idx]

    def clear(self):
        self.draw.rectangle((0, 0, self.img.width, self.img.height), fill=self.pen)

    def rectangle(self, x, y, w, h):
        if w > 0 and h > 0:
            self.draw.rectangle((x, y, x + w - 1, y + h - 1), fill=self.pen)

    def circle(self, x, y, r):
        self.draw.ellipse((x - r, y - r, x + r, y + r), fill=self.pen)

    def line(self, x1, y1, x2, y2):
        self.draw.line((x1, y1, x2, y2), fill=self.pen)

    def pixel(self, x, y):
        self.draw.point((x, y), fill=self.pen)

    def triangle(self, x1, y1, x2, y2, x3, y3):
        self.draw.polygon(((x1, y1), (x2, y2), (x3, y3)), fill=self.pen)

    def text(self, s, x, y, wordwrap=-1, scale=1):
        self.draw.text((x, y - scale), s, font=self._font(scale), fill=self.pen)

    def measure_text(self, s, scale=1):
        return int(self._font(scale).getlength(s))

    def update(self):
        pass


class FakeJPEG:
    """Imitation de jpegdec.JPEG : tramage Floyd-Steinberg vers les 7 encres,
    puis affichage avec la palette de la maquette (encres ternes ou vives)."""

    def __init__(self, display):
        self.d = display
        self.chemin = None

    def open_file(self, chemin):
        if not os.path.exists(chemin):
            raise OSError("fichier absent : %s" % chemin)
        self.chemin = chemin

    def decode(self, x, y, scale=0, dither=True):
        im = Image.open(self.chemin)
        if im.info.get("progressive"):
            raise ValueError("JPEG progressif : jpegdec ne sait pas le lire")
        im = im.convert("RGB")
        pal = Image.new("P", (1, 1))
        pal.putpalette(PALETTE_TRAME + (0, 0, 0) * (256 - 7))
        q = im.quantize(palette=pal, dither=Image.Dither.FLOYDSTEINBERG if dither
                        else Image.Dither.NONE)
        couleurs = []
        for i in range(7):
            couleurs.extend(self.d.palette[i])
        q.putpalette(couleurs + [0, 0, 0] * (256 - 7))
        self.d.img.paste(q.convert("RGB"), (x, y))


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--date", default="2026-12-03", help="AAAA-MM-JJ")
    ap.add_argument("--index", type=int, help="numero de l'espece (sinon : celle du jour)")
    ap.add_argument("--sd", default=os.path.join(HERE, "..", "sd", "especes"),
                    help="dossier des fiches (sd/especes)")
    ap.add_argument("--vive", action="store_true", help="couleurs saturees")
    ap.add_argument("--portail", action="store_true",
                    help="ecran du portail de configuration du Wi-Fi")
    ap.add_argument("--erreur", help="message d'erreur de l'ecran du portail")
    ap.add_argument("-o", "--out", default=os.path.join(HERE, "maquette.png"))
    args = ap.parse_args()

    if args.portail:
        import config
        import portail
        disp = FakePicoGraphics(PALETTE_VIVE if args.vive else PALETTE)
        layout.draw_portail(disp, config.PORTAIL_NOM, config.PORTAIL_MOT_DE_PASSE,
                            portail.IP, args.erreur)
        disp.img.save(args.out)
        print("Maquette du portail ecrite : %s" % args.out)
        return

    y, m, d = (int(v) for v in args.date.split("-"))
    if args.index is None:
        k, fiche, jpg = espece.espece_du_jour(y, m, d, args.sd)
    else:
        k = args.index
        txt, jpg = espece.chemins(k, args.sd)
        fiche = espece.lire_cles(txt)

    disp = FakePicoGraphics(PALETTE_VIVE if args.vive else PALETTE)
    layout.draw_screen(disp, fiche, FakeJPEG(disp), jpg, (y, m, d))
    disp.img.save(args.out)
    print("Maquette ecrite : %s (espece %04d, %s)" % (args.out, k, fiche.get("nom")))


if __name__ == "__main__":
    main()
