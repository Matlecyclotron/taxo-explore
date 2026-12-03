"""Textes des fiches : fiche INPN (prioritaire) ou resume Wikipedia FR.

Tout le nettoyage se fait ici, sur PC : HTML des fiches INPN, retrait des
accents (la police bitmap8 du Pico n'en a pas), coupe sur une fin de phrase.
"""

import re
import unicodedata
from html.parser import HTMLParser

from web import ErreurHTTP, get_json

WIKIPEDIA = "https://fr.wikipedia.org/w/api.php"
INPN = "https://taxref.mnhn.fr/api/taxa/%d/factsheet"

TEXTE_MAX = 500          # caracteres, a ajuster d'apres la maquette
TEXTE_MIN = 120          # en dessous, l'espece est ecartee

# Rubriques INPN mises bout a bout pour le texte, dans cet ordre.
RUBRIQUES_TEXTE = ("Diagnose", "Description", "Biologie et éthologie",
                   "Biologie", "Biogéographie et écologie", "Écologie")

# Sections Wikipedia qui completent une introduction trop courte.
SECTIONS_WIKIPEDIA = ("Description", "Morphologie", "Caractéristiques",
                      "Description physique", "Aspect")


# ------------------------------------------------------------ caracteres

_REMPLACEMENTS = {
    "œ": "oe", "Œ": "Oe", "æ": "ae", "Æ": "Ae", "ß": "ss",
    "’": "'", "‘": "'", "‚": "'", "´": "'", "`": "'",
    "«": '"', "»": '"', "“": '"', "”": '"', "„": '"',
    "–": "-", "—": "-", "‑": "-", "−": "-",
    "…": "...", "×": "x", "°": " deg", "µ": "u", "½": "1/2", "¼": "1/4",
    " ": " ", " ": " ", " ": " ", "​": "",
}


def pour_affichage(texte):
    """Texte pour l'ecran : accents gardes, caracteres absents de la police
    du cadre (pc/polices.py) remplaces ou supprimes, espaces resserres."""
    from polices import pour_police
    texte = re.sub(r"[\u00a0\u2009\u202f]", " ", texte)
    return re.sub(r" {2,}", " ", pour_police(texte)).strip()


def sans_accents(texte):
    """Texte ASCII imprimable : accents retires, ligatures et guillemets
    remplaces, caracteres restants supprimes."""
    for a, b in _REMPLACEMENTS.items():
        texte = texte.replace(a, b)
    texte = unicodedata.normalize("NFKD", texte)
    texte = "".join(c for c in texte if not unicodedata.combining(c))
    texte = "".join(c for c in texte if 32 <= ord(c) < 127)
    return re.sub(r" {2,}", " ", texte).strip()


def couper(texte, maximum=TEXTE_MAX):
    """Coupe sur la derniere fin de phrase avant `maximum` caracteres.
    S'il n'y en a aucune, coupe sur un mot et termine par '...'."""
    if len(texte) <= maximum:
        return texte
    debut = texte[:maximum + 1]
    fins = [m.end() for m in re.finditer(r"[.!?](?=\s|$)", debut)]
    fins = [f for f in fins if f >= maximum // 3]
    if fins:
        return debut[:fins[-1]].strip()
    return debut[:maximum - 3].rsplit(" ", 1)[0].rstrip(" ,;:") + "..."


_PARENTHESE = re.compile(r"\s*\([^()]*\)")


def alleger(texte):
    """Retire les parentheses (noms latins, auteurs, prononciation...) et les
    appels de note restants : place gagnee sur un petit ecran."""
    texte = _PARENTHESE.sub("", texte)
    texte = re.sub(r"\[\d+\]", "", texte)
    texte = re.sub(r"\s+([,.;:])", r"\1", texte)
    # espace manquant apres une fin de phrase : 'mm.Colorations', '18g.Elle'
    texte = re.sub(r"(\w\w[.!?])([A-ZÀ-Ý])", r"\1 \2", texte)
    return re.sub(r"\s{2,}", " ", texte).strip()


# ------------------------------------------------------------ Wikipedia

def _paragraphes(texte):
    return [p.strip() for p in texte.split("\n") if p.strip()]


def texte_wikipedia(titre):
    """Introduction de l'article, completee si elle est courte par la section
    Description (ou equivalente). Texte brut, ou None."""
    d = get_json(WIKIPEDIA, {"action": "query", "prop": "extracts",
                             "explaintext": 1, "exsectionformat": "wiki",
                             "redirects": 1, "titles": titre,
                             "format": "json", "formatversion": 2},
                 espace="wikipedia-texte")
    pages = d.get("query", {}).get("pages", [])
    if not pages or pages[0].get("missing"):
        return None
    brut = pages[0].get("extract") or ""
    # Decoupage en sections : [intro, (titre, niveau, texte), ...]
    morceaux = re.split(r"\n(={2,}) *([^=\n]+?) *={2,}\n", "\n" + brut)
    intro = _paragraphes(morceaux[0])
    sections = []
    for k in range(1, len(morceaux) - 2, 3):
        sections.append((morceaux[k + 1], len(morceaux[k]), morceaux[k + 2]))
    texte = " ".join(intro)
    if len(texte) < TEXTE_MAX:
        for n, (nom, niveau, contenu) in enumerate(sections):
            if niveau == 2 and nom in SECTIONS_WIKIPEDIA:
                # la section et ses sous-sections
                suite = [contenu]
                for nom2, niveau2, contenu2 in sections[n + 1:]:
                    if niveau2 <= 2:
                        break
                    suite.append(contenu2)
                texte = " ".join([texte] + _paragraphes("\n".join(suite))).strip()
                break
    return texte or None


SECTIONS_HABITAT = re.compile(r"(?i)habitat|milieu|[ée]cologie")


def habitat_wikipedia(titre):
    """Texte de la section habitat de l'article (Habitat, Repartition et
    habitat, Ecologie...), ou ''. Meme requete (et meme cache) que
    texte_wikipedia."""
    d = get_json(WIKIPEDIA, {"action": "query", "prop": "extracts",
                             "explaintext": 1, "exsectionformat": "wiki",
                             "redirects": 1, "titles": titre,
                             "format": "json", "formatversion": 2},
                 espace="wikipedia-texte")
    pages = d.get("query", {}).get("pages", [])
    brut = (pages[0].get("extract") or "") if pages else ""
    morceaux = re.split(r"\n(={2,}) *([^=\n]+?) *={2,}\n", "\n" + brut)
    for k in range(1, len(morceaux) - 2, 3):
        if SECTIONS_HABITAT.search(morceaux[k + 1]):
            return morceaux[k + 2]
    return ""


def habitat_inpn(rubriques):
    """Rubrique habitat d'une fiche INPN (Biogeographie et ecologie...), ou ''."""
    for titre, texte in rubriques.items():
        if SECTIONS_HABITAT.search(titre):
            return texte
    return ""


# ------------------------------------------------------------ INPN

class _Rubriques(HTMLParser):
    """'<h4>Taille</h4>texte<h4>Diagnose</h4>texte' -> {titre: texte}."""

    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.rubriques = {}
        self._titre = None
        self._dans_titre = False
        self._morceaux = []

    def _fermer(self):
        if self._titre is not None:
            # Paragraphes reunis ; un point si la ponctuation manque entre eux.
            t = ""
            for p in "".join(self._morceaux).split("\n"):
                p = re.sub(r"\s+", " ", p).strip()
                if not p:
                    continue
                if t and t[-1] not in ".!?:;,":
                    t += "."
                t = (t + " " + p).strip()
            if t:
                self.rubriques[self._titre] = t
        self._morceaux = []

    def handle_starttag(self, tag, attrs):
        if tag in ("h1", "h2", "h3", "h4", "h5"):
            self._fermer()
            self._dans_titre = True
            self._titre = ""
        elif tag in ("br", "p", "li", "div"):
            self._morceaux.append("\n")

    def handle_endtag(self, tag):
        if tag in ("h1", "h2", "h3", "h4", "h5"):
            self._dans_titre = False
            self._titre = self._titre.strip()

    def handle_data(self, data):
        if self._dans_titre:
            self._titre += data
        else:
            self._morceaux.append(data)

    def close(self):
        super().close()
        self._fermer()


def fiche_inpn(cd_nom):
    """{"rubriques": {titre: texte}, "auteur": str} ou None (pas de fiche).

    Une erreur du serveur (site en panne) n'est pas mise en cache : renvoie
    None et la fiche sera retentee au prochain lancement.
    """
    try:
        d = get_json(INPN % cd_nom, espace="inpn", absent_ok=True, essais=2,
                     headers={"Accept": "application/hal+json"})
    except ErreurHTTP:
        return None
    if not d or not d.get("text"):
        return None
    p = _Rubriques()
    p.feed(d["text"])
    p.close()
    return {"rubriques": p.rubriques, "auteur": (d.get("author") or "").strip()}


def taille_inpn(rubriques):
    """'Taille : 14-16,5 cm Envergure : 24-29 cm.' -> '14 a 16,5 cm, envergure 24 a 29 cm'."""
    t = rubriques.get("Taille") or rubriques.get("Taille/poids") or rubriques.get("Taille et poids")
    if not t:
        return None
    t = re.sub(r"(?i)\btaille\s*:\s*", "", t)
    t = re.sub(r"\s*:\s*", " ", t)
    t = re.sub(r"(\d)\s*-\s*(\d)", r"\1 a \2", t)
    t = re.sub(r"\s+(Envergure|Poids|Longueur|Hauteur)\b", lambda m: ", " + m.group(1).lower(), t)
    t = re.sub(r"\.\s*,", ",", t)          # '28 a 36 cm., envergure' -> 'cm, envergure'
    t = t.strip(" .")
    return t if len(t) <= 60 else None


AUTEUR_MAX = 40


def auteur_inpn(a):
    """Auteur(s) d'une fiche INPN, court pour la ligne de credits :
    parentheses retirees (organismes), 'X et al.' si trop long."""
    a = a or ""
    while True:
        b = re.sub(r"\s*\([^()]*\)", "", a)
        if b == a:
            break
        a = b
    a = re.sub(r"(?i)^(compilee?s?|redigee?s?|realisee?s?) par\s+", "", a)
    a = re.sub(r"\s+a partir d.*$", "", a)
    a = re.sub(r"\s+", " ", a).strip(" .,;")
    if len(a) > AUTEUR_MAX:
        premier = re.split(r",| & | et ", a)[0].strip(" .,;")
        a = premier + " et al." if len(premier) <= AUTEUR_MAX - 7 else premier[:AUTEUR_MAX - 3] + "..."
    return a


# Phrase collee a la precedente sans point dans les fiches INPN :
# "...creees par l'Homme Dans sa forme..." -> "...par l'Homme. Dans sa forme..."
_DEBUT_PHRASE = re.compile(
    r"(?<=[a-zà-ÿ)]) (?=(?:Le|La|Les|Il|Elle|Ils|Elles|Dans|Son|Sa|Ses|Cette|Ce|Cet|"
    r"Une|Un|Leur|Leurs|On|Chez|Sur|Au|Aux|Les|C'est|Sous|Tete|Tête|Corps|Ailes|Pattes) "
    r"|L'[a-zà-ÿ])")


def _ponctuer(t):
    return _DEBUT_PHRASE.sub(". ", t)


def texte_inpn(rubriques):
    """Rubriques descriptives mises bout a bout jusqu'a TEXTE_MAX environ."""
    morceaux = []
    for r in RUBRIQUES_TEXTE:
        if r in rubriques:
            t = _ponctuer(rubriques[r].strip())
            if t and t[-1] not in ".!?":
                t += "."
            morceaux.append(t)
            if len(" ".join(morceaux)) >= TEXTE_MAX:
                break
    return " ".join(morceaux) or None


# ------------------------------------------------------------ fiche

# ------------------------------------------------------------ vulgarisation

# Termes de specialiste (texte sans accents, minuscules). Racines : 'elytr'
# couvre elytre, elytres, elytral... Une fiche INPN qui en est truffee est
# une cle de determination, pas un texte pour le salon.
JARGON = (
    "pronotum", "elytr", "scutell", "sternit", "sternum", "tergit", "pygidi",
    "mesonot", "metanot", "mesothora", "metathora", "prothora", "propode",
    "cerque", "imago", "pubescen", "ponctu", "tarse", "tibia", "femur",
    "nervur", "carene", "apex", "apical", "basal", "lateraux", "laterale",
    "transverse", "massue", "funicule", "scape", "article", "segment",
    "glabre", "convexe", "chelicer", "pedipal", "prosoma", "opisthosom",
    "epigyne", "bulbe", "spermath", "genitalia", "edeage", "uncus", "valve",
    "cellule discoidale", "costal", "sous-costal", "antenn", "rostre",
    "operculaire", "ombilic", "suture", "columell", "peristome", "spire",
    "ecaille", "nageoire", "rayons", "dorsale", "anale", "caudale",
    "pectorale", "ventrale", "lateral", "dents", "macula", "tache discale",
)

SEUIL_JARGON = 4.0       # termes pour 100 mots, au-dela : Wikipedia


def jargon(texte):
    """Nombre de termes techniques pour 100 mots."""
    mots = re.findall(r"[a-z][a-z'-]*", sans_accents(texte).lower())
    if not mots:
        return 0.0
    t = " " + " ".join(mots) + " "
    n = sum(t.count(" " + j) for j in JARGON)
    return 100.0 * n / len(mots)


def _preparer(brut):
    texte = couper(pour_affichage(alleger(brut)))
    return texte if len(texte) >= TEXTE_MIN else None


def texte_espece(e, seuil_jargon=SEUIL_JARGON):
    """{"texte", "source_texte", "taille", "jargon"} pour une espece, ou None.

    e : dictionnaire de prepare_especes (cd_nom, article...).
    Fiche INPN si elle est assez vulgarisee (score de jargon <= seuil), sinon
    Wikipedia. Si Wikipedia n'a pas de texte suffisant, on se rabat sur la
    fiche INPN, meme technique. La taille vient toujours de l'INPN.
    """
    taille = None
    inpn = None
    f = fiche_inpn(e["cd_nom"])
    if f:
        taille = taille_inpn(f["rubriques"])
        brut = texte_inpn(f["rubriques"])
        texte = _preparer(brut) if brut else None
        if texte:
            auteur = auteur_inpn(pour_affichage(f["auteur"]))
            source = "Fiche INPN" + (" (%s)" % auteur if auteur else "")
            inpn = {"texte": texte, "source_texte": pour_affichage(source),
                    "jargon": round(jargon(texte), 1)}
    taille = pour_affichage(taille) if taille else None
    if inpn and inpn["jargon"] <= seuil_jargon:
        return dict(inpn, taille=taille)
    brut = texte_wikipedia(e["article"]) if e.get("article") else None
    texte = _preparer(brut) if brut else None
    if texte:
        return {"texte": texte, "source_texte": "Wikipédia (CC BY-SA)",
                "taille": taille, "jargon": round(jargon(texte), 1)}
    if inpn:
        return dict(inpn, taille=taille)
    return None
