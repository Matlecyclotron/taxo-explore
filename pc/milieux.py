"""Ligne 'milieu' de la fiche : ou vit l'espece, en une phrase simple.

Decision de Mathieu (etape 6) : code de milieu TAXREF + une phrase
vulgarisee redigee par Claude (API Anthropic) a partir des seules sources
deja collectees : code de milieu TAXREF, rubrique habitat de la fiche INPN,
section habitat de l'article Wikipedia, description affichee.

Les phrases sont generees par lot (Message Batches API, moitie prix) et mises
en cache dans pc/cache/milieux-ia/<cd_nom>.json avec une empreinte de la
demande : on ne regenere que si les sources ou la consigne changent.
Sans phrase (pas de cle API, refus, erreur), repli sur le code TAXREF seul.

Identifiants : ANTHROPIC_API_KEY, ou un profil `ant auth login`.
"""

import hashlib
import json
import os
import re
import time

import taxref
import textes
from web import CACHE

MODELE = "claude-sonnet-5-5"
EFFORT = "low"             # tache simple de reformulation
MAX_TOKENS = 4000
SOURCE_MAX = 4000          # caracteres par source (sections Wikipedia parfois tres longues)
PHRASE_MAX = 130           # caracteres, environ 3 lignes a l'ecran
DOSSIER = os.path.join(CACHE, "milieux-ia")
LOT = os.path.join(DOSSIER, "lot-en-cours.json")
SOURCE_AFFICHEE = "résumé IA d'après TAXREF, INPN, Wikipédia"

# Repli sans IA, d'apres le code habitat TAXREF seul
REPLIS = {
    1: "Vit en mer.",
    2: "Vit en eau douce.",
    3: "Vit sur la terre ferme.",
    4: "Vit en mer et en eau douce.",
    5: "Partage sa vie entre la mer et la terre ferme.",
    6: "Vit en eau saumâtre (lagunes, estuaires).",
    7: "Vit sur les terres, pas en mer.",
    8: "Vit sur la terre ferme et se reproduit en eau douce.",
}

CONSIGNE = """Tu ecris pour un cadre photo qui presente chaque jour au grand public \
une espece animale de France metropolitaine. Ta tache : une seule phrase qui dit \
dans quel milieu vit l'espece et ou l'on peut la trouver en France.

Regles :
- N'utilise que les informations des sources fournies. N'ajoute aucun fait qui \
n'y figure pas, meme si tu le connais, et rien d'autre que le lieu de vie \
(ni comportement, ni periode d'activite).
- Les indices de la description comptent aussi (par exemple "grimpe le long \
des troncs" : la ou il y a des arbres), sans aller au-dela de ce qu'ils disent.
- Sois concret quand les sources le permettent : type de lieu (fonds rocheux, \
haies, mares, vieux arbres, sous les pierres...), profondeur ou altitude, region.
- Si les sources decrivent surtout l'habitat hors d'Europe, garde ce qui vaut \
pour la France ou reste general.
- Si les sources ne disent rien de plus precis sur le lieu de vie que le code \
de milieu TAXREF, reponds exactement : AUCUN
- Mots de tous les jours ; pas de terme savant sans explication.
- %d caracteres au plus, une seule phrase, sans le nom de l'espece (il est deja \
affiche). Exemples de forme : "Fixee sur les rochers et sous les surplombs, de la \
surface a 30 m de profondeur." ; "Dans les haies, les lisieres et les jardins, \
pres des orties."
- Ne parle jamais des sources ni de ces regles. Reponds uniquement par la \
phrase (ou AUCUN), sans guillemets.""" % PHRASE_MAX
AUCUN = "AUCUN"


def sources(e, fiche_texte):
    """Textes fournis au modele pour une espece."""
    code = taxref.milieu(e["cd_nom"])
    f = textes.fiche_inpn(e["cd_nom"])
    inpn = textes.habitat_inpn(f["rubriques"]) if f else ""
    wiki = textes.habitat_wikipedia(e["article"]) if e.get("article") else ""
    return {
        "code": code,
        "milieu TAXREF": taxref.MILIEUX.get(code, "inconnu"),
        "habitat (fiche INPN)": inpn[:SOURCE_MAX],
        "habitat (Wikipedia)": wiki[:SOURCE_MAX],
        # Sans accents, comme lors de la generation de decembre 2026 : sinon
        # l'empreinte change et toutes les phrases seraient a refaire.
        "description": textes.sans_accents(fiche_texte),
    }


def demande(e, src):
    """Parametres de messages.create pour une espece."""
    parties = ["Espece : %s (%s), %s." % (e["nom"], e["latin"],
                                           textes.sans_accents(e["groupe"]))]
    for k in ("milieu TAXREF", "habitat (fiche INPN)", "habitat (Wikipedia)", "description"):
        if src[k]:
            parties.append("<%s>\n%s\n</%s>" % (k, src[k].strip(), k))
    return {
        "model": MODELE,
        "max_tokens": MAX_TOKENS,
        "output_config": {"effort": EFFORT},
        "system": CONSIGNE,
        "messages": [{"role": "user", "content": "\n\n".join(parties)}],
    }


def _empreinte(params):
    return hashlib.sha1(json.dumps(params, sort_keys=True, ensure_ascii=False)
                        .encode("utf-8")).hexdigest()


def _chemin(cd_nom):
    return os.path.join(DOSSIER, "%d.json" % cd_nom)


def nettoyer(phrase):
    """Phrase du modele -> ASCII, une phrase, ponctuee ; None si inutilisable."""
    # Si le modele s'est corrige ("Je corrige : ... Version conforme : ..."),
    # garder la derniere ligne non vide.
    lignes = [l for l in (phrase or "").splitlines() if l.strip()]
    p = textes.pour_affichage(lignes[-1] if lignes else "").strip().strip('"«» ').strip()
    if p.rstrip(".").upper() == AUCUN or re.search(
            r"(?i)\b(?:les|des|aux|ces) sources\b|sources? (?:fournies|ne )|\bconsigne", p):
        return ""                   # rien de precis : repli sur le code TAXREF
    p = re.sub(r"\s+", " ", p)
    if not p:
        return None
    if p[-1] not in ".!?":
        p += "."
    if len(p) > PHRASE_MAX + 20:
        p = textes.couper(p, PHRASE_MAX + 20)
    return p[0].upper() + p[1:]


def en_cache(cd_nom, params):
    """Phrase deja generee pour exactement cette demande ('' = rien de precis),
    None si elle manque (jamais demandee, refus ou erreur)."""
    try:
        with open(_chemin(cd_nom), encoding="utf-8") as f:
            d = json.load(f)
    except (OSError, ValueError):
        return None
    if d.get("empreinte") != _empreinte(params):
        return None
    # recalculee depuis la reponse brute : nettoyer() peut evoluer sans
    # nouvel appel a l'API (refus ou erreur : brut vide -> None)
    return nettoyer(d["brut"]) if d.get("brut") else None


def _enregistrer(cd_nom, params, brut):
    os.makedirs(DOSSIER, exist_ok=True)
    d = {"empreinte": _empreinte(params), "modele": params["model"],
         "brut": brut, "phrase": nettoyer(brut),
         "date": time.strftime("%Y-%m-%d")}
    with open(_chemin(cd_nom) + ".tmp", "w", encoding="utf-8") as f:
        json.dump(d, f, ensure_ascii=False)
    os.replace(_chemin(cd_nom) + ".tmp", _chemin(cd_nom))
    return d["phrase"]


def _texte_reponse(msg):
    if msg.stop_reason == "refusal":
        return None
    return "".join(b.text for b in msg.content if b.type == "text").strip() or None


def milieu_espece(e, fiche_texte):
    """{"milieu", "source_milieu"} depuis le cache (sans appel a l'API)."""
    src = sources(e, fiche_texte)
    phrase = en_cache(e["cd_nom"], demande(e, src))    # None, '' ou la phrase
    if phrase:
        return {"milieu": phrase, "source_milieu": SOURCE_AFFICHEE}
    if src["code"] in REPLIS:
        return {"milieu": REPLIS[src["code"]], "source_milieu": "TAXREF"}
    return None


def a_generer(fiches):
    """[(cd_nom, params)] des especes dont la phrase manque ou est perimee."""
    out = []
    for f in fiches:
        e = f["espece"]
        params = demande(e, sources(e, f["texte"]["texte"]))
        if en_cache(e["cd_nom"], params) is None:
            out.append((e["cd_nom"], params))
    return out


def generer_direct(demandes, journal=print):
    """Appels un par un (essai sur quelques especes, a plein tarif)."""
    import anthropic
    client = anthropic.Anthropic()
    for cd_nom, params in demandes:
        msg = client.messages.create(**params)
        phrase = _enregistrer(cd_nom, params, _texte_reponse(msg))
        journal("  %d : %s" % (cd_nom, phrase))


def generer_lot(demandes, journal=print, attente_s=60):
    """Lot asynchrone (moitie prix, en general moins d'une heure).

    L'identifiant du lot est garde dans pc/cache/milieux-ia/lot-en-cours.json :
    si le script est interrompu, la relance reprend le meme lot au lieu d'en
    soumettre (et payer) un second.
    """
    import anthropic
    from anthropic.types.message_create_params import MessageCreateParamsNonStreaming
    from anthropic.types.messages.batch_create_params import Request
    client = anthropic.Anthropic()
    par_cd = {str(cd): params for cd, params in demandes}

    if os.path.exists(LOT):
        with open(LOT, encoding="utf-8") as f:
            lot_id = json.load(f)["id"]
        journal("  reprise du lot %s" % lot_id)
    else:
        if not demandes:
            return
        lot = client.messages.batches.create(requests=[
            Request(custom_id=cd, params=MessageCreateParamsNonStreaming(**params))
            for cd, params in par_cd.items()])
        lot_id = lot.id
        os.makedirs(DOSSIER, exist_ok=True)
        with open(LOT, "w", encoding="utf-8") as f:
            json.dump({"id": lot_id, "nombre": len(par_cd)}, f)
        journal("  lot %s soumis : %d demandes" % (lot_id, len(par_cd)))

    while True:
        lot = client.messages.batches.retrieve(lot_id)
        if lot.processing_status == "ended":
            break
        n = lot.request_counts
        journal("  en cours : %d traitees, %d restantes"
                % (n.succeeded + n.errored, n.processing))
        time.sleep(attente_s)

    ok = echecs = 0
    for r in client.messages.batches.results(lot_id):
        params = par_cd.get(r.custom_id)
        if params is None:          # demande perimee depuis la soumission
            continue
        if r.result.type == "succeeded":
            _enregistrer(int(r.custom_id), params, _texte_reponse(r.result.message))
            ok += 1
        else:
            echecs += 1
    os.remove(LOT)
    journal("  %d phrases recues, %d echecs (relancer pour les reessayer)" % (ok, echecs))
